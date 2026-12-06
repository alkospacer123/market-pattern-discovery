from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import smtplib

import pytest

from cc import v20_contract
from cc import v20_monitor as mon
import v20_monitor as cli

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def report(at, *, result="PASS", code="WAIT_NEXT_M15_OPEN", switch="ARMED", task="RUNNING"):
    engine = "FAULT" if result == "FAULT" else "HALTED" if switch == "HALTED" else "UNKNOWN"
    status = engine
    return {"robot_id": "V20_SHALLOW", "status": status,
            "status_reason": "LOCAL_EXPOSURE_DATA_MISSING" if status == "UNKNOWN" else "SOURCE_ENGINE_STATE",
            "reason": "LOCAL_REPORT", "observed_at": at, "heartbeat_at": at,
            "cycle": 10, "positions_local": None, "stops_local": None, "unresolved_local": None,
            "engine_state": engine, "task_state": task, "kill_switch": switch,
            "last_error_code": code if result == "FAULT" else "NONE",
            "events": ({"at": at, "cycle": 10, "result": result, "code": code},),
            "account_alias": "V20-SHALLOW"}


def test_ttl_and_history_contract_unchanged():
    assert v20_contract.TTL == 300
    history = Path(__file__).parents[1] / "deployment" / "v20_jsonl_history.py"
    assert v20_contract.sha256(history.read_bytes()).hexdigest() == "b6274466a50ed28fc0e36354399821e9f98d588e9543b4f9e372618fd8c4845c"


def test_normal_unknown_armed_is_not_an_incident():
    state = mon.initial_state()
    events = mon.process_cycle(state, {"V20_SHALLOW": report(NOW), "V20_OBV": report(NOW), "V20_INSIDE": report(NOW)}, NOW)
    assert events == []
    assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "ARMED"
    assert state["incidents"] == {}


def test_transient_fault_alerts_and_recovers_without_engineering():
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FINAM")}, NOW)
    assert [event["type"] for event in first] == ["ALERT"]
    later = NOW + timedelta(seconds=30)
    recovered = mon.process_cycle(state, {"V20_SHALLOW": report(later)}, later)
    assert [event["type"] for event in recovered] == ["RECOVERY"]
    assert not any(event["type"] == "AGENT_REQUEST" for event in first + recovered)
    incident = next(iter(state["incidents"].values()))
    assert incident["active"] is False and incident["closed_reason"] == "RECOVERED"


def test_persistent_fault_deduplicates_after_restart(tmp_path):
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FINAM")}, NOW)
    mon.atomic_json(tmp_path / "state.json", state)
    state = mon.load_state(tmp_path / "state.json")
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, result="FAULT", code="FAULT_FINAM")}, later)
    third = mon.process_cycle(state, {"V20_SHALLOW": report(later, result="FAULT", code="FAULT_FINAM")}, later)
    assert [event["type"] for event in first] == ["ALERT"]
    assert [event["type"] for event in second] == ["AGENT_REQUEST"]
    assert third == []
    incident = next(iter(state["incidents"].values()))
    assert incident["count"] == 3 and incident["alerted"] and incident["agent_requested"]


def test_pending_requires_two_consecutive_observations():
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="PENDING", code="ENTRY_ACK_AWAIT_BROKER_FILL")}, NOW)
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, result="PENDING", code="ENTRY_ACK_AWAIT_BROKER_FILL")}, later)
    assert first == []
    assert [event["type"] for event in second] == ["ALERT", "AGENT_REQUEST"]


def test_source_failure_does_not_refresh_robots_or_publish_old_data():
    state = mon.initial_state()
    first = mon.process_cycle(state, {}, NOW, refresh_error="READONLY_EXPORT_FAILED_CC02_INVALID_OBSERVATION")
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {}, later, refresh_error="READONLY_EXPORT_FAILED_CC02_INVALID_OBSERVATION")
    assert first == []
    assert [event["type"] for event in second] == ["ALERT", "AGENT_REQUEST"]
    assert set(state["robots"]) == {mon.MONITOR}
    assert all(event["evidence"]["observed_at"] is None for event in second)


def test_expected_pause_is_not_unexpected_halted():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    paused = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, later,
        control_events=({"schema": "cc.v20.audit.v1", "utc": (NOW + timedelta(minutes=1)).isoformat(),
                         "robot": "v20-shallow", "phase": "finished", "result": "verified_pause"},))
    assert paused == []
    assert state["robots"]["V20_SHALLOW"]["assessment"]["healthy"] is True


def test_unexpected_halted_needs_confirmation_then_engineering():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    first = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, later)
    third_time = later + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(third_time, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, third_time)
    assert [event["type"] for event in first] == ["ALERT"]
    assert [event["type"] for event in second] == ["AGENT_REQUEST"]


def test_baseline_halted_and_short_stale_are_not_engineering_emergencies():
    state = mon.initial_state()
    assert mon.process_cycle(state, {"V20_SHALLOW": report(NOW, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, NOW) == []
    stale = report(NOW)
    stale["heartbeat_at"] = NOW - timedelta(seconds=301)
    assert mon.process_cycle(state, {"V20_SHALLOW": stale}, NOW) == []


def test_task_not_running_is_alert_and_persistent_diagnosis():
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, task="READY")}, NOW)
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, task="READY")}, later)
    assert [event["type"] for event in first] == ["ALERT"]
    assert [event["type"] for event in second] == ["AGENT_REQUEST"]


def test_daily_report_is_deterministic_and_deduplicated():
    state = mon.initial_state()
    early = NOW.replace(hour=14, minute=59)
    assert not mon.daily_due(state, early)
    due = NOW.replace(hour=15, minute=0)
    assert mon.daily_due(state, due)
    event = mon.daily_event(state, [], due)
    assert event["event_id"] == "daily:2026-12-06"
    assert "без участия ИИ" in event["body"]
    assert "kimi" not in event["body"].lower()
    assert not mon.daily_due(state, due)


class FakeSMTP:
    def __init__(self, *, fail_mail=False, fail_data=False, disconnect=False):
        self.fail_mail = fail_mail
        self.fail_data = fail_data
        self.disconnect = disconnect
        self.calls = []

    def starttls(self, context):
        self.calls.append("starttls")

    def login(self, username, password):
        self.calls.append("login")

    def mail(self, sender):
        if self.fail_mail:
            return 550, b"no"
        return 250, b"ok"

    def rcpt(self, recipient):
        return 250, b"ok"

    def data(self, message):
        if self.disconnect:
            raise smtplib.SMTPServerDisconnected("lost")
        if self.fail_data:
            raise smtplib.SMTPDataError(554, b"no")
        self.calls.append("data")
        return 250, b"queued"

    def quit(self):
        self.calls.append("quit")


def policy():
    return {"email_enabled": True, "host": "smtp.invalid", "port": 587, "security": "starttls",
            "sender": "cc@example.invalid", "recipients": ["owner@example.invalid"],
            "username": "cc", "password": "synthetic"}


def notification():
    event = {"event_id": "alert:" + "a" * 24, "type": "ALERT", "robot": "V20_SHALLOW",
             "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {"observed_at": NOW.isoformat(), "heartbeat_at": NOW.isoformat(),
             "task_state": "RUNNING", "kill_switch": "ARMED", "cycle": 1, "last_error_code": "FAULT_FINAM"}}
    return mon.notification(event, NOW)


def test_smtp_success_and_deduplicated_outbox(tmp_path):
    mon.enqueue_notifications(tmp_path, [{"event_id": notification()["event_id"], "type": "ALERT",
        "robot": "V20_SHALLOW", "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
        "at": NOW.isoformat(), "evidence": notification()}], NOW)
    paths = list(tmp_path.glob("*.json"))
    assert len(paths) == 1
    smtp = FakeSMTP()
    result = mon.process_outbox(tmp_path, policy(), smtp_factory=lambda *args, **kwargs: smtp)
    assert result["sent"] == ["alert:" + "a" * 24]
    assert smtp.calls == ["starttls", "login", "data", "quit"]
    assert not list(tmp_path.glob("*.json"))
    assert len(list((tmp_path.parent / "sent").glob("*.json"))) == 1


def test_smtp_envelope_failure_retries_next_run_without_duplicate(tmp_path):
    document = notification()
    mon.atomic_json(tmp_path / "message.json", document)
    result = mon.process_outbox(tmp_path, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_mail=True))
    assert result["retry"] == [document["event_id"]]
    assert json.loads((tmp_path / "message.json").read_text())["attempts"] == 1
    assert not (tmp_path.parent / "unknown").exists()


def test_smtp_unknown_after_data_is_not_blindly_retried(tmp_path):
    document = notification()
    mon.atomic_json(tmp_path / "message.json", document)
    result = mon.process_outbox(tmp_path, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(disconnect=True))
    assert result["unknown"] == [document["event_id"]]
    assert not list(tmp_path.glob("*.json"))
    assert len(list((tmp_path.parent / "unknown").glob("*.json"))) == 1


def test_smtp_data_rejection_is_terminal(tmp_path):
    document = notification()
    mon.atomic_json(tmp_path / "message.json", document)
    result = mon.process_outbox(tmp_path, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_data=True))
    assert result["failed"] == [document["event_id"]]
    assert len(list((tmp_path.parent / "failed").glob("*.json"))) == 1


def test_control_event_reader_is_bounded_and_typed(tmp_path):
    path = tmp_path / "audit.jsonl"
    rows = [{"schema": "cc.v20.audit.v1", "utc": NOW.isoformat(), "robot": "v20-shallow",
             "phase": "finished", "result": "verified_pause", "request_id": "x"},
            {"schema": "cc.v20.audit.v1", "utc": NOW.isoformat(), "robot": "v20-shallow",
             "phase": "began", "result": "preflight_pass", "request_id": "x"}]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\nnot-json\n")
    events = mon.read_control_events(path)
    assert len(events) == 1 and events[0]["result"] == "verified_pause"


def test_run_once_persists_state_and_email_is_independent(tmp_path):
    paths = {"monitor": tmp_path / "monitoring", "history": tmp_path / "history",
             "outbox": tmp_path / "outbox", "requests": tmp_path / "requests",
             "audit": tmp_path / "audit.jsonl", "policy": tmp_path / "policy.json",
             "activation": tmp_path / "activation.json"}
    calls = []
    result = cli.run_once(paths=paths, now=NOW,
        refresh=lambda: calls.append("refresh") or "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        starter=lambda name: (_ for _ in ()).throw(AssertionError("agent must stay disabled")),
        policy=cli.default_policy(), activation=False, force_daily=True)
    assert result["result"] == "MONITOR_PASS"
    assert result["agent"] == "NOT_REQUESTED"
    assert calls == ["refresh"]
    assert (tmp_path / "monitoring" / "state.json").is_file()
    assert result["delivery"]["disabled"] == ["daily:2026-12-06"]
    assert len(list(paths["outbox"].glob("*.json"))) == 1
    second = cli.run_once(paths=paths, now=NOW,
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        policy=cli.default_policy(), activation=False)
    assert second["events"] == []


def test_agent_request_cancelled_on_recovery(tmp_path):
    event = {"event_id": "agent:" + "b" * 24, "type": "AGENT_REQUEST", "robot": "V20_SHALLOW",
             "incident_id": "b" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {}}
    mon.enqueue_agent_requests(tmp_path, [event])
    mon.cancel_agent_request(tmp_path, event["incident_id"])
    assert mon.read_json(tmp_path / (event["incident_id"] + ".json"))["status"] == "CANCELLED"


def test_activation_requires_all_hashes_and_checks(tmp_path):
    from autonomous.activation import CHECKS, digest, validate_activation
    names = {"policy_sha256": "agent-policy.json", "worker_sha256": "engineering_agent.py",
             "sandbox_sha256": "sandbox.py", "child_sha256": "sandbox_child.py",
             "prompt_sha256": "engineering_agent.md"}
    value = {"schema_id": "cc.v20.engineering-activation.v1", "approved": True,
             "upstream_push": False, "fork_push": True, "appcontainer_sid": "S-1-15-2-1-2-3-4",
             "isolation_checks": {key: True for key in CHECKS}}
    for key, name in names.items():
        (tmp_path / name).write_text(name)
        value[key] = digest(tmp_path / name)
    mon.atomic_json(tmp_path / "activation.json", value)
    assert validate_activation(tmp_path / "activation.json", tmp_path)["approved"] is True
    (tmp_path / "sandbox.py").write_text("changed")
    with pytest.raises(ValueError, match="HASH_MISMATCH"):
        validate_activation(tmp_path / "activation.json", tmp_path)


def test_default_policy_fail_closed(tmp_path):
    assert cli.load_policy(tmp_path / "missing.json")["agent_enabled"] is False


@pytest.mark.skipif(os.name != "nt", reason="NOT_VERIFIED: Windows DPAPI required")
def test_dpapi_roundtrip_uses_only_current_user_dummy(tmp_path):
    from cc.v20_dpapi import protect, unprotect_file
    path = tmp_path / "dummy.dpapi"
    path.write_bytes(protect(b"synthetic-not-a-secret"))
    assert unprotect_file(path) == b"synthetic-not-a-secret"


def test_receiver_exception_becomes_source_incident_not_process_crash(tmp_path):
    paths = {"monitor": tmp_path / "monitoring", "history": tmp_path / "history",
             "outbox": tmp_path / "outbox", "requests": tmp_path / "requests",
             "audit": tmp_path / "audit.jsonl", "policy": tmp_path / "policy.json",
             "activation": tmp_path / "activation.json"}
    def failed_receiver(now):
        raise OSError("synthetic receiver failure")
    result = cli.run_once(paths=paths, now=NOW, refresh=lambda: "READONLY_EXPORT_PASS",
                          receiver=failed_receiver, policy=cli.default_policy(), activation=False)
    assert result["result"] == "MONITOR_SOURCE_ERROR"
    assert result["source_error"] == "RECEIVER_UNAVAILABLE"
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["robots"][mon.MONITOR]["assessment"]["kind"] == "SOURCE"
