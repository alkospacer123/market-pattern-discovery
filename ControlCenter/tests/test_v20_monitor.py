from datetime import datetime, timedelta, timezone
from email.parser import Parser
import json
import os
from pathlib import Path
import smtplib
import ssl
import subprocess
import sys

import pytest

from cc import v20_contract
from cc import v20_monitor as mon
from autonomous import engineering_agent as worker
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


def test_transient_fault_is_journal_only_without_email_or_agent(tmp_path):
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FINAM")}, NOW)
    assert first == []
    later = NOW + timedelta(seconds=30)
    recovered = mon.process_cycle(state, {"V20_SHALLOW": report(later)}, later)
    assert [event["type"] for event in recovered] == ["RECOVERY_OBSERVED"]
    assert recovered[0]["event_id"].startswith("recovery-observed:")
    assert not any(event["type"] in ("ALERT", "RECOVERY", "AGENT_REQUEST") for event in first + recovered)
    mon.enqueue_notifications(tmp_path, recovered, NOW)
    assert not list(tmp_path.glob("*.json"))
    daily = mon.daily_event(state, recovered, NOW)
    assert "RECOVERY_OBSERVED" not in daily["body"]
    assert "FAULT_FINAM" not in daily["body"]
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
    assert first == []
    assert [event["type"] for event in second] == ["ALERT"]
    assert third == []
    incident = next(iter(state["incidents"].values()))
    assert incident["count"] == 3 and incident["alerted"] and not incident["agent_requested"]


def test_pending_requires_two_consecutive_observations():
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="PENDING", code="ENTRY_ACK_AWAIT_BROKER_FILL")}, NOW)
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, result="PENDING", code="ENTRY_ACK_AWAIT_BROKER_FILL")}, later)
    assert first == []
    assert [event["type"] for event in second] == ["ALERT"]


def test_source_failure_does_not_refresh_robots_or_publish_old_data():
    state = mon.initial_state()
    first = mon.process_cycle(state, {}, NOW, refresh_error="READONLY_EXPORT_FAILED_CC02_INVALID_OBSERVATION")
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {}, later, refresh_error="READONLY_EXPORT_FAILED_CC02_INVALID_OBSERVATION")
    assert first == []
    assert [event["type"] for event in second] == ["ALERT"]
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


def test_unexpected_halted_alerts_once_without_engineering():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    first = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, later)
    third_time = later + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(third_time, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, third_time)
    assert [event["type"] for event in first] == ["ALERT"]
    assert second == []


def test_baseline_halted_and_short_stale_are_not_engineering_emergencies():
    state = mon.initial_state()
    assert mon.process_cycle(state, {"V20_SHALLOW": report(NOW, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, NOW) == []
    stale = report(NOW)
    stale["heartbeat_at"] = NOW - timedelta(seconds=301)
    assert mon.process_cycle(state, {"V20_SHALLOW": stale}, NOW) == []


def test_task_not_running_is_one_alert_without_persistent_diagnosis():
    state = mon.initial_state()
    first = mon.process_cycle(state, {"V20_SHALLOW": report(NOW, task="READY")}, NOW)
    later = NOW + timedelta(minutes=30)
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, task="READY")}, later)
    assert [event["type"] for event in first] == ["ALERT"]
    assert [event["type"] for event in second] == []


def test_daily_report_is_deterministic_and_deduplicated():
    state = mon.initial_state()
    early = NOW.replace(hour=14, minute=59)
    assert not mon.daily_due(state, early)
    due = NOW.replace(hour=15, minute=0)
    assert mon.daily_due(state, due)
    event = mon.daily_event(state, [], due)
    assert event["event_id"] == "daily:2026-12-06"
    assert "Мониторинг" in event["body"]
    assert "агент" not in event["body"].lower()
    assert "kimi" not in event["body"].lower()
    assert not mon.daily_due(state, due)


class FakeSMTP:
    def __init__(self, *, fail_mail=False, fail_data=False, disconnect=False, data_response=None):
        self.fail_mail = fail_mail
        self.fail_data = fail_data
        self.disconnect = disconnect
        self.data_response = data_response
        self.tls_context = None
        self.calls = []

    def starttls(self, context):
        self.tls_context = context
        self.calls.append("starttls")

    def login(self, username, password):
        self.calls.append("login")

    def mail(self, sender):
        if self.fail_mail:
            return self.fail_mail if isinstance(self.fail_mail, int) else 550, b"no"
        return 250, b"ok"

    def rcpt(self, recipient):
        return 250, b"ok"

    def data(self, message):
        if self.disconnect:
            raise smtplib.SMTPServerDisconnected("lost")
        if self.fail_data:
            raise smtplib.SMTPDataError(self.fail_data if isinstance(self.fail_data, int) else 554, b"no")
        self.calls.append("data")
        return self.data_response or (250, b"queued")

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
    result = mon.process_outbox(tmp_path, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_mail=451))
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
    document = dict(notification(), event_id="alert:" + "d" * 24, incident_id="d" * 24)
    root = tmp_path / "terminal-outbox"
    root.mkdir(parents=True)
    mon.atomic_json(root / "message.json", document)
    result = mon.process_outbox(root, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_data=True))
    assert result["failed"] == [document["event_id"]]
    assert len(list((root.parent / "failed").glob("*.json"))) == 1


@pytest.mark.parametrize("code, expected", [(451, "retry"), (554, "failed")])
def test_smtp_direct_data_response_is_never_misclassified_as_sent(tmp_path, code, expected):
    root = tmp_path / "outbox"
    root.mkdir()
    document = notification()
    mon.atomic_json(root / "message.json", document)
    result = mon.process_outbox(root, policy(),
                                smtp_factory=lambda *args, **kwargs: FakeSMTP(data_response=(code, b"no")))
    assert result[expected] == [document["event_id"]]
    assert result["sent"] == []
    if expected == "retry":
        assert mon.read_json(root / "message.json")["attempts"] == 1
    else:
        assert not list(root.glob("*.json"))
        assert len(list((root.parent / "failed").glob("*.json"))) == 1


@pytest.mark.parametrize("mode", ["ssl", "starttls"])
def test_smtp_both_tls_modes_verify_certificate_and_hostname(tmp_path, monkeypatch, mode):
    captured = {}
    smtp = FakeSMTP()
    def factory(*args, **kwargs):
        captured.update(kwargs)
        return smtp
    monkeypatch.setattr(mon.smtplib, "SMTP_SSL" if mode == "ssl" else "SMTP", factory)
    result = mon.smtp_deliver(dict(policy(), security=mode), notification())
    assert result == "SENT"
    context = smtp.tls_context if mode == "starttls" else captured.get("context")
    assert context is not None
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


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
    assert result["delivery"]["disabled"] == ["daily:2026-12-05"]
    assert result["delivery"]["suppressed"] == ["daily:2026-12-05"]
    assert not list(paths["outbox"].glob("*.json"))
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["daily_delivery"] == "DISABLED"
    history = next(paths["history"].glob("*.jsonl"))
    assert mon.read_history(history)[0]["notification_status"] == "DISABLED"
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
             "prompt_sha256": "engineering_agent.md", "publisher_sha256": "publisher.py"}
    value = {"schema_id": "cc.v20.engineering-activation.v4", "approved": True,
             "upstream_push": True, "host_login": "alkospacer123", "publisher_guard": True,
             "execution_mode": "host_owner", "effective_admin": False,
             "readiness_checks": {key: True for key in CHECKS}}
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


def test_armed_pending_then_halted_is_unexpected_not_recovery():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="PENDING", code="ENTRY_ACK_AWAIT_BROKER_FILL")}, NOW)
    later = NOW + timedelta(minutes=30)
    events = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, later)
    assert [event["type"] for event in events] == ["ALERT"]
    assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "HALTED_UNEXPECTED"


def test_fault_then_halted_is_unexpected_not_recovery():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FINAM")}, NOW)
    later = NOW + timedelta(minutes=30)
    events = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")}, later)
    assert [event["type"] for event in events] == ["ALERT"]
    assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "HALTED_UNEXPECTED"


def test_agent_activation_imports_from_installed_sibling_layout(tmp_path):
    from autonomous.activation import CHECKS, digest
    autonomous = tmp_path / "autonomous"
    autonomous.mkdir()
    (autonomous / "activation.py").write_text((Path(__file__).parents[1] / "autonomous" / "activation.py").read_text())
    value = {"schema_id": "cc.v20.engineering-activation.v4", "approved": True,
             "upstream_push": True, "host_login": "alkospacer123", "publisher_guard": True,
             "execution_mode": "host_owner", "effective_admin": False,
             "readiness_checks": {key: True for key in CHECKS}}
    for key, name in (("policy_sha256", "agent-policy.json"), ("worker_sha256", "engineering_agent.py"),
                      ("sandbox_sha256", "sandbox.py"), ("child_sha256", "sandbox_child.py"),
                      ("prompt_sha256", "engineering_agent.md"), ("publisher_sha256", "publisher.py")):
        (autonomous / name).write_text(name)
        value[key] = digest(autonomous / name)
    receipt = tmp_path / "activation.json"
    mon.atomic_json(receipt, value)
    outside = tmp_path / "outside"
    outside.mkdir()
    panel = Path(__file__).parents[1]
    script = "import json,sys;sys.path.insert(0,r'" + str(panel) + "');import v20_monitor as cli;print(json.dumps(cli.agent_activation(r'" + str(receipt) + "',r'" + str(autonomous) + "')['approved']))"
    result = subprocess.run([sys.executable, "-I", "-B", "-c", script], cwd=outside,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "true"


def test_superseded_emits_replacement_and_cancels_old_request(tmp_path):
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FIRST")}, NOW)
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW, result="FAULT", code="FAULT_FIRST")}, NOW)
    later = NOW + timedelta(minutes=30)
    events = mon.process_cycle(state, {"V20_SHALLOW": report(later, result="FAULT", code="FAULT_SECOND")}, later)
    assert [event["type"] for event in events] == ["SUPERSEDED"]
    assert events[0]["event_id"].startswith("superseded:")
    old_id = events[0]["incident_id"]
    mon.enqueue_agent_requests(tmp_path, [{"event_id": "agent:" + old_id, "type": "AGENT_REQUEST",
        "robot": "V20_SHALLOW", "incident_id": old_id, "kind": "FAULT", "code": "FAULT_FIRST",
        "at": NOW.isoformat(), "evidence": {}}])
    mon.cancel_agent_request(tmp_path, old_id)
    assert mon.read_json(tmp_path / (old_id + ".json"))["status"] == "CANCELLED"


def test_cancel_agent_request_shares_worker_lock(tmp_path):
    event = {"event_id": "agent:" + "b" * 24, "type": "AGENT_REQUEST", "robot": "V20_SHALLOW",
             "incident_id": "b" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {}}
    mon.enqueue_agent_requests(tmp_path, [event])
    with mon.file_gate(tmp_path.parent / "agent.lock") as acquired:
        assert acquired is True
        assert mon.cancel_agent_request(tmp_path, event["incident_id"]) == "BUSY"
    assert mon.cancel_agent_request(tmp_path, event["incident_id"]) == "CANCELLED"


def test_reconcile_restores_missing_side_effects_and_prunes_closed(tmp_path):
    state = mon.initial_state()
    for index in range(140):
        incident_id = f"{index:024x}"
        state["incidents"][incident_id] = {"incident_id": incident_id, "active": False,
            "closed_at": f"2026-01-{index % 28 + 1:02d}T00:00:00+00:00",
            "alerted": True, "agent_requested": True}
    state["incidents"]["active"] = {"incident_id": "active", "active": True,
        "alerted": True, "agent_requested": True}
    (tmp_path / "requests").mkdir()
    (tmp_path / "outbox").mkdir()
    mon.atomic_json(tmp_path / "requests" / "active.json", {})
    mon.atomic_json(tmp_path / "outbox" / (mon.sha256("alert:active".encode("ascii")).hexdigest() + ".json"), {})
    mon.reconcile_state(state, tmp_path / "outbox", tmp_path / "requests")
    assert len(state["incidents"]) == 129
    assert state["incidents"]["active"]["alerted"] is True
    assert all(not incident.get("alerted") for incident in state["incidents"].values() if not incident["active"])
    assert all(not incident.get("agent_requested") for incident in state["incidents"].values() if not incident["active"])


def test_outbox_duplicate_is_allowed_at_capacity(tmp_path):
    document = notification()
    mon.atomic_json(tmp_path / (mon.sha256(document["event_id"].encode("ascii")).hexdigest() + ".json"), document)
    for index in range(mon.MAX_OUTBOX_FILES - 1):
        mon.atomic_json(tmp_path / (f"{index:064x}" + ".json"), dict(document, event_id=f"event-{index}"))
    event = {"event_id": document["event_id"], "type": "ALERT", "robot": "V20_SHALLOW",
             "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {}}
    mon.enqueue_notifications(tmp_path, [event], NOW)
    assert len(list(tmp_path.glob("*.json"))) == mon.MAX_OUTBOX_FILES


def test_smtp_sending_stage_is_unknown_without_retry(tmp_path):
    document = dict(notification(), event_id="alert:" + "c" * 24, incident_id="c" * 24, delivery_stage="SENDING")
    root = tmp_path / "sending-outbox"
    root.mkdir(parents=True)
    mon.atomic_json(root / "message.json", document)
    result = mon.process_outbox(root, policy(), smtp_factory=lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("SMTP must not be called after an unknown crash")))
    assert result["unknown"] == [document["event_id"]]
    assert not list(root.glob("*.json"))


def test_smtp_4xx_retries_and_5xx_is_terminal(tmp_path):
    first = notification()
    first_root = tmp_path / "first" / "outbox"
    first_root.mkdir(parents=True)
    mon.atomic_json(first_root / "message.json", first)
    result = mon.process_outbox(first_root, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_data=451))
    assert result["retry"] == [first["event_id"]]
    second = notification()
    second_root = tmp_path / "second" / "outbox"
    second_root.mkdir(parents=True)
    mon.atomic_json(second_root / "message.json", second)
    result = mon.process_outbox(second_root, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_data=550))
    assert result["failed"] == [second["event_id"]]
    third = notification()
    third_root = tmp_path / "third" / "outbox"
    third_root.mkdir(parents=True)
    mon.atomic_json(third_root / "message.json", third)
    result = mon.process_outbox(third_root, policy(), smtp_factory=lambda *args, **kwargs: FakeSMTP(fail_mail=550))
    assert result["failed"] == [third["event_id"]]


def test_daily_catchup_uses_slot_date_not_current_date():
    state = mon.initial_state()
    assert not mon.daily_due(state, NOW.replace(hour=21, minute=7))
    state["daily_enqueued_date"] = "2026-12-05"
    assert mon.daily_due(state, NOW.replace(hour=21, minute=7))
    event = mon.daily_event(state, [], NOW.replace(hour=21, minute=7))
    assert event["event_id"] == "daily:2026-12-06"
    state["daily_enqueued_date"] = "2026-12-06"
    assert not mon.daily_due(state, NOW.replace(hour=21, minute=7))
    next_day = NOW + timedelta(days=1, hours=3)
    assert mon.daily_due(state, next_day)
    next_event = mon.daily_event(state, [], next_day)
    assert next_event["event_id"] == "daily:2026-12-07"


def test_full_outbox_is_drained_before_new_daily(tmp_path):
    paths = {"monitor": tmp_path / "monitoring", "history": tmp_path / "history",
             "outbox": tmp_path / "outbox", "requests": tmp_path / "requests",
             "audit": tmp_path / "audit.jsonl", "policy": tmp_path / "policy.json",
             "activation": tmp_path / "activation.json"}
    paths["outbox"].mkdir(parents=True)
    template = notification()
    for index in range(mon.MAX_OUTBOX_FILES):
        document = dict(template, event_id="old-" + str(index), message_id="old-" + str(index) + "@control-center.local")
        mon.atomic_json(paths["outbox"] / (f"{index:064x}.json"), document)
    smtp = FakeSMTP()
    result = cli.run_once(paths=paths, now=NOW,
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        policy=policy(), activation=False, smtp_factory=lambda *args, **kwargs: smtp,
        force_daily=True)
    assert result["result"] == "MONITOR_PASS"
    assert "daily:2026-12-05" in result["delivery"]["sent"]


def test_reconcile_daily_missing_recreates_report_and_preserves_due_slot(tmp_path):
    state = mon.initial_state()
    state["daily_enqueued_date"] = "2026-12-06"
    mon.reconcile_state(state, tmp_path / "outbox", tmp_path / "requests")
    assert state["daily_enqueued_date"] == "2026-12-05"
    assert not mon.daily_due(state, NOW)
    assert mon.daily_due(state, NOW.replace(hour=15, minute=0))
    after_reboot = NOW + timedelta(hours=12)
    assert mon.daily_due(state, after_reboot)
    assert mon.daily_event(state, [], after_reboot)["event_id"] == "daily:2026-12-06"


def test_pending_requests_include_running_for_restart_recovery(tmp_path):
    request = mon.agent_request({"incident_id": "a" * 24, "at": NOW.isoformat(),
        "robot": "V20_SHALLOW", "kind": "FAULT", "code": "FAULT_FINAM", "evidence": {}})
    request.update(status="RUNNING", phase="KIMI_STARTED")
    mon.atomic_json(tmp_path / ("a" * 24 + ".json"), request)
    assert [path.name for path in tmp_path.glob("*.json")] == ["a" * 24 + ".json"]
    assert cli.queued_requests(tmp_path) == [tmp_path / ("a" * 24 + ".json")]


def test_cancel_busy_reconciles_already_completed_request(tmp_path):
    event = {"incident_id": "a" * 24, "at": NOW.isoformat(), "robot": "V20_SHALLOW",
             "kind": "FAULT", "code": "FAULT_FINAM", "evidence": {}}
    document = mon.agent_request(event)
    document.update(status="COMPLETED", pr_verified=True)
    mon.atomic_json(tmp_path / ("a" * 24 + ".json"), document)
    with mon.file_gate(tmp_path.parent / "agent.lock"):
        assert mon.cancel_agent_request(tmp_path, event["incident_id"]) == "BUSY"
    result = mon.read_json(tmp_path / ("a" * 24 + ".json"))
    assert result["status"] == "CANCELLED"
    assert result["failure"] == "CANCELLED_BY_RECOVERY"
    assert result["pr_verified"] is False


def test_retired_worker_and_recovery_leave_legacy_queue_intact(tmp_path, monkeypatch):
    paths = disposable_paths(tmp_path)
    paths["requests"].mkdir()
    old = paths["requests"] / ("a" * 24 + ".json")
    old.write_bytes(b'{"status":"QUEUED"}')
    def forbidden(*args, **kwargs):
        raise AssertionError("obsolete agent path")
    monkeypatch.setattr(cli, "launch_diagnostics", forbidden)
    for offset in (0, 30, 60, 90):
        def receive(now):
            return {r: report(now, result="FAULT", code="FAULT_FINAM") if offset < 60
                    else report(now) for r in mon.ROBOTS}
        result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset),
            refresh=lambda: "READONLY_EXPORT_PASS", receiver=receive,
            policy=dict(cli.default_policy(), agent_enabled=True), activation={},
            starter=forbidden, task_reader=forbidden)
        assert result["agent"] == "NOT_REQUESTED"
    assert list(paths["requests"].iterdir()) == [old]
    assert old.read_bytes() == b'{"status":"QUEUED"}'
    assert worker.main() == 0


def test_lock_free_reconcile_cancels_completed_request(tmp_path):
    event = {"incident_id": "a" * 24, "at": NOW.isoformat(), "robot": "V20_SHALLOW",
             "kind": "FAULT", "code": "FAULT_FINAM", "evidence": {}}
    document = mon.agent_request(event)
    document.update(status="COMPLETED", pr_verified=True, finished_at=NOW.isoformat())
    mon.atomic_json(tmp_path / ("a" * 24 + ".json"), document)
    pending = tmp_path / "cancel-pending"
    pending.mkdir()
    mon.atomic_json(pending / ("a" * 24 + ".json"),
                    {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                     "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    state = mon.initial_state()
    state["incidents"][event["incident_id"]] = {
        "incident_id": event["incident_id"], "active": False, "closed_at": NOW.isoformat(),
        "closed_reason": "RECOVERED", "alerted": False, "agent_requested": True}
    mon.reconcile_state(state, tmp_path / "outbox", tmp_path)
    result = mon.read_json(tmp_path / ("a" * 24 + ".json"))
    assert result["status"] == "CANCELLED"
    assert result["failure"] == "CANCELLED_BY_RECOVERY"
    assert result["pr_verified"] is False
    assert not (pending / ("a" * 24 + ".json")).exists()


def disposable_paths(root):
    engineering_policy = root / "engineering-policy.json"
    mon.atomic_json(engineering_policy, {
        "schema_id": worker.POLICY_SCHEMA, "upstream": worker.UPSTREAM,
        "python_executable": str(root / "tools/python/python.exe"),
        "kimi_executable": str(root / "tools/kimi/kimi.exe"), "gh_executable": str(root / "tools/gh/gh.exe"),
        "git_executable": str(root / "tools/git/cmd/git.exe"), "work_root": str(root / "incidents"),
        "agent_home": str(root / "home"), "kimi_home": str(root / "owner/.kimi-code"), "publisher_home": str(root / "publisher-home"),
        "publisher_work": str(root / "publisher-work"), "timeout_seconds": 5400})
    return {"monitor": root / "monitoring", "history": root / "history",
            "outbox": root / "outbox", "requests": root / "requests",
            "audit": root / "audit.jsonl", "policy": root / "policy.json",
            "activation": root / "activation.json", "engineering_policy": engineering_policy}


def test_disabled_email_never_accumulates_outbox_or_loses_incident_history(tmp_path):
    paths = disposable_paths(tmp_path)
    def active_slot(index):
        return NOW.replace(hour=4, minute=7) + timedelta(days=index // 34, minutes=30 * (index % 34))
    for index in range(260):
        def receiver(now, index=index):
            return {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                  code=f"FAULT_{index // 2}") for robot in mon.ROBOTS}
        result = cli.run_once(paths=paths, now=active_slot(index),
                              refresh=lambda: "READONLY_EXPORT_PASS", receiver=receiver,
                              policy=cli.default_policy(), activation=False)
        assert result["result"] == "MONITOR_PASS"
    assert not list(paths["outbox"].glob("*.json"))
    state = mon.load_state(paths["monitor"] / "state.json")
    assert len(state["incidents"]) <= 130
    assert sum(incident["active"] for incident in state["incidents"].values()) == 1
    result = cli.run_once(paths=paths, now=active_slot(260),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                           code="FAULT_129") for robot in mon.ROBOTS},
        policy=cli.default_policy(), activation=False, force_daily=True)
    assert result["delivery"]["suppressed"] == [result["events"][-1]]
    assert result["events"][-1].startswith("daily:")
    records = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in records) == 130
    assert sum(event["type"] == "SUPERSEDED" for event in records) == 129
    daily = next(event for event in records if event["type"] == "DAILY")
    assert "активных инцидентов: 1" in daily["body"]
    assert "Пропущено из-за отключения почты или полной очереди:" in daily["body"]
    assert all(event.get("notification_status") == "DISABLED"
               for event in records if event["type"] in ("ALERT", "RECOVERY", "SUPERSEDED", "DAILY"))
    template = notification()
    for index in range(mon.MAX_OUTBOX_FILES):
        document = dict(template, event_id=f"disabled-old-{index}",
                        message_id=f"disabled-old-{index}@control-center.local")
        mon.atomic_json(paths["outbox"] / (f"{index:064x}.json"), document)
    result = cli.run_once(paths=paths, now=active_slot(260) + timedelta(days=1),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        policy=cli.default_policy(), activation=False)
    assert result["result"] == "MONITOR_PASS"
    assert len(list(paths["outbox"].glob("*.json"))) == mon.MAX_OUTBOX_FILES
    assert result["delivery"]["suppressed"]
    assert mon.load_state(paths["monitor"] / "state.json")["daily_delivery"] == "DISABLED"
    rows = [event for path in sorted(paths["history"].glob("*.jsonl")) for event in mon.read_history(path)]
    assert rows[-1]["type"] == "DAILY" and rows[-1]["notification_status"] == "DISABLED"


def test_full_outbox_with_smtp_down_never_blocks_monitoring_or_history(tmp_path):
    paths = disposable_paths(tmp_path)
    smtp = FakeSMTP(fail_mail=451)
    factory = lambda *args, **kwargs: smtp
    for offset in (0, 30):
        cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset), refresh=lambda: "READONLY_EXPORT_FAILED",
                     receiver=lambda now: {}, policy=policy(), activation=False, smtp_factory=factory)
    template = notification()
    for index in range(mon.MAX_OUTBOX_FILES - 1):
        document = dict(template, event_id=f"old-{index}", message_id=f"old-{index}@control-center.local")
        mon.atomic_json(paths["outbox"] / (f"{index:064x}.json"), document)
    cli.run_once(paths=paths, now=NOW + timedelta(minutes=60),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT", code="FAULT_FINAM") for robot in mon.ROBOTS},
        policy=policy(), activation=False, smtp_factory=factory)
    result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=90),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT", code="FAULT_FINAM") for robot in mon.ROBOTS},
        policy=policy(), activation=False, smtp_factory=factory, force_daily=True)
    assert result["result"] == "MONITOR_PASS"
    assert result["delivery"]["suppressed"] == [event_id for event_id in result["events"]
        if event_id.startswith(("alert:", "recovery:", "superseded:", "daily:"))]
    assert len(list(paths["outbox"].glob("*.json"))) == mon.MAX_OUTBOX_FILES
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["daily_delivery"] == "OUTBOX_FULL"
    assert len(state["incidents"]) == 4
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in rows) == 4
    assert sum(event["type"] == "RECOVERY" for event in rows) == 1
    assert sum(event["type"] == "DAILY" for event in rows) == 1
    cli.run_once(paths=paths, now=NOW + timedelta(minutes=120),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT", code="FAULT_FINAM") for robot in mon.ROBOTS},
        policy=policy(), activation=False, smtp_factory=factory)
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "DAILY" for event in rows) == 1
    assert sum(event["type"] == "ALERT" for event in rows) == 4
    assert not list(paths["requests"].glob("*.json"))


def test_terminal_duplicate_is_removed_without_smtp_retry(tmp_path):
    root = tmp_path / "outbox"
    root.mkdir()
    document = notification()
    mon.atomic_json(root / "duplicate.json", document)
    terminal = tmp_path / "sent"
    terminal.mkdir()
    mon.atomic_json(terminal / "duplicate.json", document)
    result = mon.process_outbox(root, policy(), smtp_factory=lambda *args, **kwargs: (_ for _ in ()).throw(
        AssertionError("duplicate terminal notification must not be sent")))
    assert result["sent"] == [document["event_id"]]
    assert not list(root.glob("*.json"))
    assert (terminal / "duplicate.json").is_file()


def test_daily_report_is_bounded_and_marks_suppressed_notifications():
    history = [{"at": NOW.isoformat(), "type": "ALERT", "robot": "V20_SHALLOW",
                "kind": "FAULT", "code": f"FAULT_{index:03d}",
                "notification_status": "OUTBOX_FULL"} for index in range(mon.MAX_DAILY_EVENTS + 20)]
    event = mon.daily_event(mon.initial_state(), history, NOW)
    assert "событий за 24 ч: 120" in event["body"]
    assert event["body"].count(" email=OUTBOX_FULL") == mon.MAX_DAILY_EVENTS
    assert "FAULT_000" not in event["body"]
    assert "FAULT_119" in event["body"]
    assert "полная история сохранена" in event["body"]
    assert len(event["body"].encode("utf-8")) < 131072


def test_stale_agent_flag_cannot_launch_diagnostics_or_block_email(tmp_path):
    paths = disposable_paths(tmp_path)
    smtp = FakeSMTP()
    def receiver(now):
        faults = {"V20_SHALLOW"} if now == NOW else set(mon.ROBOTS)
        return {robot: report(now, result="FAULT" if robot in faults else "PASS",
                              code="FAULT_FINAM") for robot in mon.ROBOTS}
    email_policy = dict(policy(), agent_enabled=True, diagnostics_task=cli.DIAGNOSTICS_TASK)
    cli.run_once(paths=paths, now=NOW, refresh=lambda: "READONLY_EXPORT_PASS", receiver=receiver,
                 policy=email_policy, activation={}, smtp_factory=lambda *args, **kwargs: smtp)
    cli.run_once(paths=paths, now=NOW + timedelta(minutes=30),
        refresh=lambda: "READONLY_EXPORT_PASS", receiver=receiver, starter=lambda name: 0,
        policy=email_policy, activation={}, smtp_factory=lambda *args, **kwargs: smtp)
    def timeout(name):
        raise AssertionError("unexpected dispatch")
    result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=60),
        refresh=lambda: "READONLY_EXPORT_PASS", receiver=receiver, starter=timeout,
        policy=email_policy, activation={}, smtp_factory=lambda *args, **kwargs: smtp)
    assert result["result"] == "MONITOR_PASS"
    assert result["agent"] == "NOT_REQUESTED"
    assert len(result["delivery"]["sent"]) == 2
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in rows) == 3
    assert sum(event["type"] == "AGENT_REQUEST" for event in rows) == 0


@pytest.mark.parametrize("email_enabled", [False, True])
def test_crash_after_state_replays_without_duplicate_incident_or_email(tmp_path, monkeypatch, email_enabled):
    paths = disposable_paths(tmp_path)
    original = cli.replay_pending_history
    def crash_before_history(state, history_root, state_path):
        if state.get("pending_history"):
            raise RuntimeError("synthetic crash before history")
        original(state, history_root, state_path)
    monkeypatch.setattr(cli, "replay_pending_history", crash_before_history)
    smtp = FakeSMTP()
    email_policy = policy() if email_enabled else cli.default_policy()
    with pytest.raises(RuntimeError, match="synthetic crash before history"):
        for offset in (0, 30):
            cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset), refresh=lambda: "READONLY_EXPORT_PASS",
                receiver=lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                                   code="FAULT_FINAM") for robot in mon.ROBOTS},
                policy=email_policy, activation=False, smtp_factory=lambda *args, **kwargs: smtp)
    state = mon.load_state(paths["monitor"] / "state.json")
    incident_id = state["robots"]["V20_SHALLOW"]["active_incident_id"]
    assert len(state["pending_history"]) == 1
    assert not list(paths["history"].glob("*.jsonl"))
    assert not list(paths["outbox"].glob("*.json"))
    monkeypatch.setattr(cli, "replay_pending_history", original)
    result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=60),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                           code="FAULT_FINAM") for robot in mon.ROBOTS},
        policy=email_policy, activation=False, smtp_factory=lambda *args, **kwargs: smtp)
    assert result["result"] == "MONITOR_PASS"
    state = mon.load_state(paths["monitor"] / "state.json")
    assert set(state["incidents"]) == {incident_id}
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in rows) == 1
    assert smtp.calls.count("data") == int(email_enabled)
    assert len(list((tmp_path / "sent").glob("*.json"))) == int(email_enabled)


def test_crash_after_history_replays_without_duplicate_event(tmp_path, monkeypatch):
    paths = disposable_paths(tmp_path)
    original = cli.atomic_json
    state_path = paths["monitor"] / "state.json"
    seen = {"pending": False}
    def crash_before_clear(path, value):
        if Path(path) == state_path and value.get("pending_history"):
            seen["pending"] = True
        if Path(path) == state_path and seen["pending"] and not value["pending_history"]:
            raise RuntimeError("synthetic crash after history")
        original(path, value)
    monkeypatch.setattr(cli, "atomic_json", crash_before_clear)
    with pytest.raises(RuntimeError, match="synthetic crash after history"):
        for offset in (0, 30):
            cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset), refresh=lambda: "READONLY_EXPORT_PASS",
                receiver=lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                                   code="FAULT_FINAM") for robot in mon.ROBOTS},
                policy=cli.default_policy(), activation=False)
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert len(rows) == 1
    assert mon.load_state(state_path)["pending_history"]
    monkeypatch.setattr(cli, "atomic_json", original)
    result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=60),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                           code="FAULT_FINAM") for robot in mon.ROBOTS},
        policy=cli.default_policy(), activation=False)
    assert result["result"] == "MONITOR_PASS"
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in rows) == 1
    assert len(mon.load_state(state_path)["incidents"]) == 1
    assert mon.load_state(state_path)["pending_history"] == []


def test_suppressed_daily_is_replayed_after_crash_and_counts_current_cycle(tmp_path, monkeypatch):
    paths = disposable_paths(tmp_path)
    original = cli.replay_pending_history
    def crash_before_history(state, history_root, state_path):
        if state.get("pending_history"):
            raise RuntimeError("synthetic daily crash")
        original(state, history_root, state_path)
    monkeypatch.setattr(cli, "replay_pending_history", crash_before_history)
    with pytest.raises(RuntimeError, match="synthetic daily crash"):
        cli.run_once(paths=paths, now=NOW, refresh=lambda: "READONLY_EXPORT_PASS",
                     receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
                     policy=cli.default_policy(), activation=False, force_daily=True)
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["daily_delivery"] == "DISABLED"
    assert len(state["pending_history"]) == 1
    assert not list(paths["history"].glob("*.jsonl"))
    monkeypatch.setattr(cli, "replay_pending_history", original)
    result = cli.run_once(paths=paths, now=NOW, refresh=lambda: "READONLY_EXPORT_PASS",
                          receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
                          policy=cli.default_policy(), activation=False)
    assert result["events"] == []
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert len(rows) == 1 and rows[0]["type"] == "DAILY"
    assert rows[0]["notification_status"] == "DISABLED"
    assert "Пропущено из-за отключения почты или полной очереди: 1" in rows[0]["body"]
    assert not list(paths["outbox"].glob("*.json"))


@pytest.mark.parametrize("mode", ["RECOVERY", "SUPERSEDED"])
@pytest.mark.parametrize("after_write", [False, True])
def test_crash_around_outbox_preserves_recovery_and_superseded(tmp_path, monkeypatch, mode, after_write):
    paths = disposable_paths(tmp_path)
    smtp = FakeSMTP()
    def faulty(code):
        return lambda now: {robot: report(now, result="FAULT" if robot == "V20_SHALLOW" else "PASS",
                                         code=code) for robot in mon.ROBOTS}
    healthy = lambda now: {robot: report(now) for robot in mon.ROBOTS}
    for offset in (0, 30):
        cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset), refresh=lambda: "READONLY_EXPORT_PASS",
                     receiver=faulty("FAULT_FIRST"), policy=policy(), activation=False,
                     smtp_factory=lambda *args, **kwargs: smtp)
    original_commit = cli.commit_notification_plan
    original_atomic = cli.atomic_json
    state_path = paths["monitor"] / "state.json"
    if after_write:
        def crash_after_outbox(path, value):
            if Path(path) == state_path and value.get("pending_notifications") == []:
                raise RuntimeError("synthetic crash after outbox")
            original_atomic(path, value)
        monkeypatch.setattr(cli, "atomic_json", crash_after_outbox)
    else:
        def crash_before_outbox(*args):
            raise RuntimeError("synthetic crash before outbox")
        monkeypatch.setattr(cli, "commit_notification_plan", crash_before_outbox)
    with pytest.raises(RuntimeError, match="synthetic crash"):
        cli.run_once(paths=paths, now=NOW + timedelta(minutes=60),
                     refresh=lambda: "READONLY_EXPORT_PASS",
                     receiver=healthy if mode == "RECOVERY" else faulty("FAULT_SECOND"),
                     policy=policy(), activation=False, smtp_factory=lambda *args, **kwargs: smtp)
    state = mon.load_state(state_path)
    assert state["pending_history"] == []
    assert len(state["pending_notifications"]) == 1
    assert len(list(paths["outbox"].glob("*.json"))) == (len(state["pending_notifications"]) if after_write else 0)
    monkeypatch.setattr(cli, "commit_notification_plan", original_commit)
    monkeypatch.setattr(cli, "atomic_json", original_atomic)
    result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=90),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=healthy if mode == "RECOVERY" else faulty("FAULT_SECOND"),
        policy=policy(), activation=False, smtp_factory=lambda *args, **kwargs: smtp)
    assert result["result"] == "MONITOR_PASS"
    state = mon.load_state(state_path)
    assert state["pending_notifications"] == []
    assert len(state["incidents"]) == (1 if mode == "RECOVERY" else 2)
    rows = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert sum(event["type"] == "ALERT" for event in rows) == (1 if mode == "RECOVERY" else 2)
    assert sum(event["type"] == mode for event in rows) == 1
    assert smtp.calls.count("data") == (2 if mode == "RECOVERY" else 3)
    assert len(list((tmp_path / "sent").glob("*.json"))) == (2 if mode == "RECOVERY" else 3)


def test_protective_halt_with_fault_cycle_alerts_immediately_without_agent():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    protective = report(later, switch="HALTED", result="FAULT",
                        code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")
    events = mon.process_cycle(state, {"V20_SHALLOW": protective}, later)
    assert [event["type"] for event in events] == ["ALERT"]
    assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "HALTED_UNEXPECTED"
    assert protective["engine_state"] == "FAULT"
    assert protective["kill_switch"] == "HALTED"
    repeated = mon.process_cycle(state, {"V20_SHALLOW": report(later + timedelta(minutes=30), switch="HALTED", result="FAULT",
        code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")}, later + timedelta(minutes=30))
    assert repeated == []


def test_fault_code_with_halt_switch_waits_for_second_confirmation():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    first = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="FAULT", code="FAULT_FINAM")}, later)
    assert first == []
    second = mon.process_cycle(state, {"V20_SHALLOW": report(later, switch="HALTED", result="FAULT", code="FAULT_FINAM")}, later + timedelta(minutes=30))
    assert [event["type"] for event in second] == ["ALERT"]


def test_unconfirmed_halt_evidence_does_not_start_agent_immediately():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    stale = report(later, switch="HALTED", result="FAULT", code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")
    stale["heartbeat_at"] = later - timedelta(seconds=301)
    assert mon.process_cycle(state, {"V20_SHALLOW": stale}, later) == []
    mismatch = report(later, switch="HALTED", result="FAULT", code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")
    mismatch["last_error_code"] = "FAULT_FINAM"
    assert mon.process_cycle(state, {"V20_SHALLOW": mismatch}, later) == []
    contradiction = report(later, switch="HALTED", result="FAULT", code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")
    contradiction["status_reason"] = "LOCAL_POSITION_WITHOUT_STOPS"
    assert mon.process_cycle(state, {"V20_SHALLOW": contradiction}, later) == []


def test_operator_pause_does_not_hide_a_protective_fault():
    state = mon.initial_state()
    mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    later = NOW + timedelta(minutes=30)
    protective = report(later, switch="HALTED", result="FAULT",
                        code="HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR")
    events = mon.process_cycle(state, {"V20_SHALLOW": protective}, later,
        control_events=({"schema": "cc.v20.audit.v1", "utc": (NOW + timedelta(minutes=1)).isoformat(),
                         "robot": "v20-shallow", "phase": "finished", "result": "verified_pause"},))
    assert [e["type"] for e in events] == ["ALERT"]
    assert state["robots"]["V20_SHALLOW"]["assessment"]["healthy"] is False


class CaptureSMTP(FakeSMTP):
    def data(self, message):
        self.message = message
        return super().data(message)


def delivered_message(document):
    smtp = CaptureSMTP()
    result = mon.smtp_deliver(policy(), document, smtp_factory=lambda *args, **kwargs: smtp)
    assert result == "SENT"
    return Parser().parsestr(smtp.message)


def test_multipart_alternative_and_legacy_plain_fallback():
    document = notification()
    message = delivered_message(document)
    assert message.get_content_type() == "multipart/alternative"
    parts = message.get_payload()
    assert [part.get_content_type() for part in parts] == ["text/plain", "text/html"]
    assert "FAULT_FINAM" in parts[0].get_payload(decode=True).decode("utf-8")
    assert "FAULT_FINAM" in parts[1].get_payload(decode=True).decode("utf-8")
    assert "06.12.2026 15:00:00 МСК" in parts[0].get_payload(decode=True).decode("utf-8")
    assert ".000000" not in parts[0].get_payload(decode=True).decode("utf-8")
    legacy = {key: value for key, value in document.items() if key != "body_html"}
    legacy_message = delivered_message(legacy)
    assert legacy_message.get_content_type() == "text/plain"
    assert "FAULT_FINAM" in legacy_message.get_payload(decode=True).decode("utf-8")


def daily_html_fixture():
    state = mon.initial_state()
    mon.process_cycle(state, {
        "V20_SHALLOW": report(NOW),
        "V20_OBV": report(NOW, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES"),
        "V20_INSIDE": report(NOW),
    }, NOW)
    first = mon.process_cycle(state, {
        "V20_SHALLOW": report(NOW + timedelta(minutes=30)),
        "V20_OBV": report(NOW + timedelta(minutes=30), switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES"),
        "V20_INSIDE": report(NOW + timedelta(minutes=30), result="FAULT", code="FAULT_DAILY"),
    }, NOW + timedelta(minutes=30))
    second = mon.process_cycle(state, {
        "V20_SHALLOW": report(NOW + timedelta(minutes=60)),
        "V20_OBV": report(NOW + timedelta(minutes=60), switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES"),
        "V20_INSIDE": report(NOW + timedelta(minutes=60), result="FAULT", code="FAULT_DAILY"),
    }, NOW + timedelta(minutes=60))
    due = NOW.replace(hour=15)
    event = mon.daily_event(state, first + second, due, notification_status="QUEUED",
                            agent_status={"enabled": True, "receipt": False}, include_html=True)
    return event, state


def assert_daily_without_agent(document):
    for field in ("body", "body_html"):
        text = document[field].lower()
        assert "мониторинг" in text
        for token in ("агент", "agent", "activation receipt", "kimi", "python",
                      "участия ии", "запуска ии", "детерминированн"):
            assert token not in text, token


def test_daily_ignores_legacy_jobs_before_counts_and_display_limit():
    from copy import deepcopy
    alert = {"type": "ALERT", "at": NOW.isoformat(), "robot": "V20_OBV",
             "kind": "TASK", "code": "TASK_READY", "notification_status": "QUEUED"}
    jobs = [dict(alert, type="AGENT_REQUEST", notification_status="DISABLED")
            for _ in range(mon.MAX_DAILY_EVENTS)]
    history = [alert, *jobs, dict(alert, type="AGENT_LAUNCH", notification_status="OUTBOX_FULL")]
    original = deepcopy(history)
    clean = mon.daily_event(mon.initial_state(), [alert], NOW, include_html=True)
    for status in (None, {"retired": True}, {"enabled": False, "receipt": True}):
        daily = mon.daily_event(mon.initial_state(), history, NOW, agent_status=status, include_html=True)
        assert daily == clean
        assert_daily_without_agent(daily)
        assert all("TASK_READY" in daily[key] for key in ("body", "body_html"))
    assert history == original


def test_daily_html_has_required_sections_colors_and_msk():
    event, state = daily_html_fixture()
    html = event["body_html"]
    plain = event["body"]
    assert event["event_id"] == "daily:2026-12-06"
    for value in ("Shallow", "OBV", "Inside", "ARMED", "HALTED", "FAULT", "FAULT_DAILY",
                  "Последняя активность", "Задача и переключатель", "Активные инциденты", "События за 24 часа",
                  "MONITOR_OK", "READONLY_EXPORT_PASS"):
        assert value in html, value
    assert 'class="badge good">ARMED' in html
    assert 'class="badge muted">HALTED' in html
    assert 'class="badge bad">FAULT' in html
    assert "Мониторинг" in html
    assert "06.12.2026 18:00:00 МСК" in html
    assert ".000000" not in html and ".000000" not in plain
    assert "Активные инциденты" in plain
    assert_daily_without_agent(event)
    assert "http://" not in html and "https://" not in html and "<script" not in html
    assert "body_html" not in mon.daily_event(state, [], NOW)


def test_daily_html_is_bounded_and_contains_only_latest_events():
    history = [{"at": NOW.isoformat(), "type": "ALERT", "robot": "V20_SHALLOW",
                "kind": "FAULT", "code": f"FAULT_{index:03d}",
                "notification_status": "OUTBOX_FULL"} for index in range(mon.MAX_DAILY_EVENTS + 20)]
    event = mon.daily_event(mon.initial_state(), history, NOW, include_html=True)
    html = event["body_html"]
    assert "FAULT_000" not in html
    assert "FAULT_119" in html
    assert "Показаны последние 100 из 120" in html
    assert len(html.encode("utf-8")) < 131072
    document = mon.notification(event, NOW)
    assert len(json.dumps(document, ensure_ascii=True).encode("ascii")) < 131072


@pytest.mark.parametrize("event_type,tone,title", [
    ("ALERT", "bad", "АВАРИЯ"),
    ("RECOVERY", "good", "ВОССТАНОВЛЕНИЕ"),
    ("SUPERSEDED", "warn", "ИНЦИДЕНТ ЗАМЕНЁН"),
])
def test_incident_html_variants_escape_dynamic_values(event_type, tone, title):
    event = {"event_id": event_type.lower() + ":" + "a" * 24, "type": event_type,
             "robot": "V20_SHALLOW", "incident_id": "a" * 24, "kind": "FAULT",
             "code": "FAULT_<script>alert(\"code\")</script>", "at": NOW.isoformat(),
             "evidence": {"observed_at": NOW.isoformat(), "heartbeat_at": NOW.isoformat(),
                          "task_state": "RUNNING", "kill_switch": "ARMED", "cycle": 10,
                          "last_error_code": "FAULT_<script>alert(\"code\")</script>",
                          "positions_local": None, "stops_local": None, "unresolved_local": None,
                          "events": [{"at": NOW.isoformat(), "cycle": 10, "result": "FAULT",
                                      "code": "FAULT_<script>alert(\"code\")</script>"}]}}
    document = mon.notification(event, NOW)
    html = document["body_html"]
    assert title in html
    assert f'class="badge {tone}">FAULT' in html
    assert "FAULT_&lt;script&gt;" in html
    assert "<script" not in html
    assert "06.12.2026 15:00:00 МСК" in html and ".000000" not in html
    assert "a" * 24 in html and "RUNNING" in html and "ARMED" in html
    assert "Позиции по локальным данным" in html and "Последние события цикла" in html
    assert "не подтверждение FINAM" in html and "<table" not in html


def test_run_once_daily_html_is_only_in_outbox_not_state_or_history(tmp_path):
    paths = disposable_paths(tmp_path)
    smtp = FakeSMTP()
    email_policy = dict(policy(), agent_enabled=True, diagnostics_task=cli.DIAGNOSTICS_TASK)
    result = cli.run_once(paths=paths, now=NOW.replace(hour=15),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        policy=email_policy, activation=False,
        smtp_factory=lambda *args, **kwargs: smtp, force_daily=True)
    assert result["result"] == "MONITOR_PASS"
    sent = list((tmp_path / "sent").glob("*.json"))
    assert len(sent) == 1
    document = mon.read_json(sent[0])
    assert "Control Center" in document["body_html"]
    assert_daily_without_agent(document)
    assert "body_html" not in document["body"]
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["pending_history"] == []
    assert b'"body_html"' not in (paths["monitor"] / "state.json").read_bytes()
    history = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert history and all("body_html" not in event for event in history)


def test_crash_before_daily_outbox_replays_html_without_duplicate(tmp_path, monkeypatch):
    paths = disposable_paths(tmp_path)
    smtp = FakeSMTP()
    email_policy = dict(policy(), agent_enabled=True, diagnostics_task=cli.DIAGNOSTICS_TASK)
    def crash_before_outbox(*args):
        raise RuntimeError("synthetic crash before daily outbox")
    monkeypatch.setattr(cli, "commit_notification_plan", crash_before_outbox)
    with pytest.raises(RuntimeError, match="synthetic crash before daily outbox"):
        cli.run_once(paths=paths, now=NOW.replace(hour=15),
            refresh=lambda: "READONLY_EXPORT_PASS",
            receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
            policy=email_policy, activation=False,
            smtp_factory=lambda *args, **kwargs: smtp, force_daily=True)
    state = mon.load_state(paths["monitor"] / "state.json")
    pending_daily = next(event for event in state["pending_notifications"] if event["type"] == "DAILY")
    assert "body_html" in pending_daily
    assert not list(paths["outbox"].glob("*.json"))
    history = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert len([event for event in history if event["type"] == "DAILY"]) == 1
    assert all("body_html" not in event for event in history)
    assert smtp.calls == []
    monkeypatch.setattr(cli, "commit_notification_plan", mon.commit_notification_plan)
    result = cli.run_once(paths=paths, now=NOW.replace(hour=15),
        refresh=lambda: "READONLY_EXPORT_PASS",
        receiver=lambda now: {robot: report(now) for robot in mon.ROBOTS},
        policy=email_policy, activation=False,
        smtp_factory=lambda *args, **kwargs: smtp)
    assert result["result"] == "MONITOR_PASS"
    sent = list((tmp_path / "sent").glob("*.json"))
    assert len(sent) == 1
    document = mon.read_json(sent[0])
    assert "body_html" in document and "Ежедневный отчёт" in document["body_html"]
    assert smtp.calls.count("data") == 1
    history = [event for path in paths["history"].glob("*.jsonl") for event in mon.read_history(path)]
    assert len([event for event in history if event["type"] == "DAILY"]) == 1
    assert all("body_html" not in event for event in history)
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["pending_notifications"] == [] and state["pending_history"] == []
    assert b'"body_html"' not in (paths["monitor"] / "state.json").read_bytes()


def launch_request(tmp_path):
    paths = disposable_paths(tmp_path)
    event = {"event_id": "agent:" + "a" * 24, "type": "AGENT_REQUEST", "robot": "V20_SHALLOW",
             "incident_id": "a" * 24, "kind": "FAULT", "code": "FAULT_FINAM",
             "at": NOW.isoformat(), "evidence": {"observed_at": NOW.isoformat()}}
    mon.enqueue_agent_requests(paths["requests"], [event])
    return paths, paths["requests"] / ("a" * 24 + ".json")


def ready_task():
    return {"state": "Ready", "enabled": True, "last_run_utc": None, "last_result": 267011}


def launch_policy():
    return dict(cli.default_policy(), agent_enabled=True)


@pytest.fixture(autouse=True)
def isolate_monitor_runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "export_gate", lambda: mon.file_gate(tmp_path / "test-export.lock"))


def launch_records(paths):
    root = paths["monitor"] / "launch-attempts"
    return [event for path in root.glob("*.jsonl") for event in mon.read_history(path)]


def accept_request(request_path, at=NOW):
    request = mon.read_json(request_path)
    request.update(status="RUNNING", started_at=at.isoformat(), phase="PREPARING")
    mon.atomic_json(request_path, request)


def test_launch_uses_oldest_due_request_without_acl_setup(tmp_path, monkeypatch):
    paths, newer = launch_request(tmp_path)
    older = newer.with_name("b" * 24 + ".json")
    value = mon.read_json(newer)
    value.update(request_id="b" * 24, created_at=(NOW - timedelta(minutes=1)).isoformat())
    mon.atomic_json(older, value)
    assert cli.queued_requests(paths["requests"]) == [older, newer]
    calls = []
    def starter(name):
        calls.append(name)
        accept_request(older, NOW)
        return 0
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter,
        task_reader=lambda name: dict(ready_task(), last_run_utc=NOW.isoformat() if calls else None))
    assert result == "STARTED" and calls == [cli.DIAGNOSTICS_TASK]
    assert launch_records(paths)[-1]["request_id"] == "b" * 24


def test_queued_requests_honor_retry_delay(tmp_path):
    paths, request_path = launch_request(tmp_path)
    value = mon.read_json(request_path)
    value.update(phase="RETRY_WAIT", next_retry_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())
    mon.atomic_json(request_path, value)
    assert cli.queued_requests(paths["requests"]) == []
    value["next_retry_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    mon.atomic_json(request_path, value)
    assert cli.queued_requests(paths["requests"]) == [request_path]


def test_launch_pending_cancel_uses_worker_without_provisioning_or_kimi(tmp_path):
    paths, request_path = launch_request(tmp_path)
    accept_request(request_path)
    marker = request_path.parent / "cancel-pending" / request_path.name
    marker.parent.mkdir()
    mon.atomic_json(marker, {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                             "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
    calls = []
    def starter(name):
        calls.append(name)
        worker.apply_cancel_pending(request_path.parent, finish_running=True)
        return 0
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter,
        task_reader=lambda name: dict(ready_task(), last_run_utc=(NOW + timedelta(seconds=1)).isoformat() if calls else None))
    assert result == "CANCELLED" and calls == [cli.DIAGNOSTICS_TASK]
    assert mon.read_json(request_path)["status"] == "CANCELLED"
    assert not marker.exists()
    assert launch_records(paths)[-1]["task_started"] is True


def test_launch_requires_task_and_worker_acceptance_and_logs_attempt(tmp_path):
    paths, request_path = launch_request(tmp_path)
    starter_calls = []
    def starter(name):
        starter_calls.append(name)
        accept_request(request_path)
        return 0
    def reader(name):
        if not starter_calls:
            return ready_task()
        return {"state": "RUNNING", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "STARTED"
    assert starter_calls == [cli.DIAGNOSTICS_TASK]
    records = launch_records(paths)
    assert len(records) == 2
    assert records[0]["result"] == "ATTEMPTING" and records[0]["phase"] == "COMMAND"
    assert records[1]["result"] == "STARTED" and records[1]["phase"] == "RESULT"
    assert records[1]["return_code"] == 0 and records[1]["error_class"] is None
    assert records[1]["task_started"] is True and records[1]["worker_accepted"] is True
    assert records[1]["request_id"] == "a" * 24
    assert all("stdout" not in record and "stderr" not in record for record in records)


def test_launch_accepts_advanced_scheduler_timestamp_before_request_creation(tmp_path, monkeypatch):
    paths, request_path = launch_request(tmp_path)
    ticks = iter((0.0, 0.0, 11.0))
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    calls = []
    def starter(name):
        calls.append(name)
        accept_request(request_path, NOW + timedelta(seconds=1))
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        return {"state": "Ready", "enabled": True,
                "last_run_utc": (NOW - timedelta(seconds=6)).isoformat(), "last_result": 1}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "STARTED"
    terminal = launch_records(paths)[-1]
    assert terminal["task_started"] is True and terminal["worker_accepted"] is True


def test_launch_ignores_scheduler_rounding_when_worker_is_fresh(tmp_path, monkeypatch):
    paths, request_path = launch_request(tmp_path)
    ticks = iter((0.0, 0.0, 11.0))
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    calls = []
    def starter(name):
        calls.append(name)
        accept_request(request_path, NOW + timedelta(milliseconds=500))
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        return {"state": "Ready", "enabled": True,
                "last_run_utc": (NOW + timedelta(seconds=1)).isoformat(), "last_result": 0}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "STARTED"
    terminal = launch_records(paths)[-1]
    assert terminal["task_started"] is True and terminal["worker_accepted"] is True


def test_launch_rejects_worker_older_than_request_despite_advanced_task(tmp_path, monkeypatch):
    paths, request_path = launch_request(tmp_path)
    ticks = iter((0.0, 0.0, 11.0))
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    calls = []
    def starter(name):
        calls.append(name)
        accept_request(request_path, NOW - timedelta(seconds=1))
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        return {"state": "Ready", "enabled": True,
                "last_run_utc": (NOW - timedelta(seconds=6)).isoformat(), "last_result": 1}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "START_UNCONFIRMED"
    terminal = launch_records(paths)[-1]
    assert terminal["task_started"] is True and terminal["worker_accepted"] is False
    assert terminal["error_class"] == "WORKER_ACCEPTANCE_MISSING"


@pytest.mark.parametrize("advance_task", [False, True])
def test_launch_never_reports_started_without_task_or_worker_proof(tmp_path, monkeypatch, advance_task):
    paths, request_path = launch_request(tmp_path)
    ticks = iter([0.0, 0.0, 11.0])
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    calls = []
    def starter(name):
        calls.append(name)
        return 0
    def reader(name):
        if advance_task and calls:
            return {"state": "Ready", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
        return ready_task()
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "START_UNCONFIRMED"
    records = launch_records(paths)
    terminal = records[-1]
    assert terminal["return_code"] == 0
    assert terminal["task_started"] is advance_task
    assert terminal["worker_accepted"] is False
    assert terminal["error_class"] == ("WORKER_ACCEPTANCE_MISSING" if advance_task else "TASK_START_UNPROVEN")
    assert mon.read_json(request_path)["status"] == "QUEUED"


@pytest.mark.parametrize("mode", ["nonzero", "disabled", "timeout"])
def test_launch_failure_has_bounded_safe_error_class(tmp_path, mode):
    paths, request_path = launch_request(tmp_path)
    calls = []
    def starter(name):
        calls.append(name)
        if mode == "timeout":
            raise subprocess.TimeoutExpired("synthetic", 1)
        return 1
    def reader(name):
        return dict(ready_task(), enabled=mode != "disabled")
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    records = launch_records(paths)
    terminal = records[-1]
    assert len(calls) == (0 if mode == "disabled" else 1)
    assert terminal["error_class"] == {"nonzero": "SCHTASKS_RETURN_CODE",
                                      "disabled": "TASK_DISABLED", "timeout": "TIMEOUT"}[mode]
    assert terminal["result"] == ("START_FAILED_1" if mode == "nonzero" else "START_FAILED")
    assert terminal["task_started"] is False and terminal["worker_accepted"] is False
    if mode == "disabled":
        assert len(records) == 1 and records[0]["phase"] == "PRECHECK"


def test_launch_does_not_duplicate_a_running_task(tmp_path):
    paths, request_path = launch_request(tmp_path)
    accept_request(request_path)
    def starter(name):
        raise AssertionError("duplicate Task start is forbidden")
    def reader(name):
        return {"state": "RUNNING", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "ALREADY_RUNNING"
    records = launch_records(paths)
    assert len(records) == 1 and records[0]["phase"] == "PRECHECK"
    assert records[0]["result"] == "ALREADY_RUNNING"
    assert records[0]["task_started"] is True and records[0]["worker_accepted"] is True


def test_launch_after_unknown_late_worker_state_does_not_restart_kimi(tmp_path):
    paths, request_path = launch_request(tmp_path)
    accept_request(request_path)
    request = mon.read_json(request_path)
    request["phase"] = "KIMI_STARTED"
    mon.atomic_json(request_path, request)
    def starter(name):
        raise AssertionError("late worker outcome must not be restarted")
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter,
                                    task_reader=lambda name: dict(ready_task(), last_run_utc=NOW.isoformat(), last_result=0))
    assert result == "RECOVERY_REQUIRED"
    records = launch_records(paths)
    assert len(records) == 1 and records[0]["result"] == "RECOVERY_REQUIRED"
    assert records[0]["worker_accepted"] is True


def test_launch_cancellation_during_readback_is_not_overwritten(tmp_path):
    paths, request_path = launch_request(tmp_path)
    calls = []
    def starter(name):
        calls.append(name)
        return 0
    def reader(name):
        if calls:
            assert mon.cancel_agent_request(request_path.parent, "a" * 24) == "CANCELLED"
        return ready_task()
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter,
                                    task_reader=reader)
    assert result == "CANCELLED"
    assert len(calls) == 1
    request = mon.read_json(request_path)
    assert request["status"] == "CANCELLED" and request["failure"] == "CANCELLED_BY_RECOVERY"
    assert not (request_path.parent / "cancel-pending" / request_path.name).exists()
    terminal = launch_records(paths)[-1]
    assert terminal["result"] == "CANCELLED" and terminal["error_class"] == "RECOVERY_CANCELLED"
    assert terminal["worker_accepted"] is False


def test_launch_retry_after_restart_keeps_same_request_and_attempt_history(tmp_path, monkeypatch):
    paths, request_path = launch_request(tmp_path)
    stale = mon.read_json(request_path)
    stale.update(status="RUNNING", phase="PREPARING",
                 started_at=(NOW - timedelta(hours=1)).isoformat())
    mon.atomic_json(request_path, stale)
    ticks = iter([0.0, 0.0, 11.0])
    real_monotonic, real_sleep = cli.time.monotonic, cli.time.sleep
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)
    first_calls = []
    def first_starter(name):
        first_calls.append(name)
        return 0
    def first_reader(name):
        if not first_calls:
            return ready_task()
        return {"state": "Ready", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
    first = cli.launch_diagnostics(launch_policy(), paths, activation={},
                                   starter=first_starter, task_reader=first_reader)
    assert first == "START_UNCONFIRMED"
    monkeypatch.setattr(cli.time, "monotonic", real_monotonic)
    monkeypatch.setattr(cli.time, "sleep", real_sleep)
    request = mon.read_json(request_path)
    assert request["status"] == "RUNNING"
    assert request["started_at"] == (NOW - timedelta(hours=1)).isoformat()
    calls = []
    def starter(name):
        calls.append(name)
        accept_request(request_path, NOW + timedelta(seconds=60))
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        return {"state": "RUNNING", "enabled": True,
                "last_run_utc": (NOW + timedelta(seconds=60)).isoformat(), "last_result": 0}
    second = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert second == "STARTED"
    records = launch_records(paths)
    assert len(records) == 4
    assert len({record["attempt_id"] for record in records}) == 2
    assert all(record["request_id"] == "a" * 24 for record in records)
    assert len(list(paths["requests"].glob("*.json"))) == 1


def test_no_launch_or_request_even_with_legacy_activation(tmp_path):
    paths = disposable_paths(tmp_path)
    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected agent call")
    for offset in (0, 30):
        result = cli.run_once(paths=paths, now=NOW + timedelta(minutes=offset),
            refresh=lambda: "READONLY_EXPORT_PASS",
            receiver=lambda now: {r: report(now, result="FAULT", code="FAULT_FINAM") for r in mon.ROBOTS},
            policy=dict(launch_policy(), email_enabled=False), activation={},
            starter=forbidden, task_reader=forbidden)
        assert result["agent"] == "NOT_REQUESTED"
    assert not list(paths["requests"].glob("*.json"))
    assert not list(paths["history"].glob("*launch*"))


def test_task_snapshot_normalizes_real_windows_state_case(monkeypatch):
    result = subprocess.CompletedProcess(args=[], returncode=0, stdout=json.dumps({
        "state": "Running", "enabled": True, "last_run_utc": None, "last_result": 267011}), stderr="")
    monkeypatch.setattr(cli.subprocess, "run", lambda *args, **kwargs: result)
    snapshot = cli.diagnostics_task_snapshot(cli.DIAGNOSTICS_TASK)
    assert snapshot["state"] == "RUNNING"
    assert snapshot["enabled"] is True and snapshot["last_run_utc"] is None


def test_launch_cancelled_after_worker_acceptance_is_not_reported_started(tmp_path):
    paths, request_path = launch_request(tmp_path)
    calls = []
    def starter(name):
        calls.append(name)
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        accept_request(request_path)
        marker = request_path.parent / "cancel-pending" / request_path.name
        marker.parent.mkdir(parents=True, exist_ok=True)
        mon.atomic_json(marker, {"schema_id": "cc.v20.cancel-request.v1", "request_id": "a" * 24,
                                 "status": "CANCEL_REQUESTED", "cancel_requested_at": NOW.isoformat()})
        return {"state": "RUNNING", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "CANCELLED"
    request = mon.read_json(request_path)
    assert request["status"] == "RUNNING" and request.get("failure") is None
    assert request["started_at"] == NOW.isoformat() and request["phase"] == "PREPARING"
    assert (request_path.parent / "cancel-pending" / request_path.name).is_file()
    terminal = launch_records(paths)[-1]
    assert terminal["result"] == "CANCELLED" and terminal["worker_accepted"] is True


def test_launch_consumed_cancel_marker_is_terminal_cancelled(tmp_path):
    paths, request_path = launch_request(tmp_path)
    calls = []
    def starter(name):
        calls.append(name)
        return 0
    def reader(name):
        if not calls:
            return ready_task()
        accept_request(request_path)
        request = mon.read_json(request_path)
        request.update(status="CANCELLED", cancelled_at=NOW.isoformat(), failure="CANCELLED_BY_RECOVERY")
        mon.atomic_json(request_path, request)
        return {"state": "RUNNING", "enabled": True, "last_run_utc": NOW.isoformat(), "last_result": 0}
    result = cli.launch_diagnostics(launch_policy(), paths, activation={}, starter=starter, task_reader=reader)
    assert result == "CANCELLED"
    assert not (request_path.parent / "cancel-pending" / request_path.name).exists()
    request = mon.read_json(request_path)
    assert request["status"] == "CANCELLED" and request["failure"] == "CANCELLED_BY_RECOVERY"
    terminal = launch_records(paths)[-1]
    assert terminal["result"] == "CANCELLED" and terminal["worker_accepted"] is True



@pytest.mark.parametrize("hour,minute", [(0, 0), (0, 7), (5, 37), (6, 59)])
def test_night_skip_precedes_all_monitor_io(tmp_path, hour, minute):
    now = datetime(2026, 12, 10, hour, minute, tzinfo=mon.MSK)
    root = tmp_path / "must-not-be-created"
    paths = {key: root / key for key in ("monitor", "history", "outbox", "requests", "audit", "policy", "activation")}
    def forbidden(*args, **kwargs):
        pytest.fail("night cycle must not call any external operation")
    assert cli.run_once(paths=paths, now=now, refresh=forbidden, receiver=forbidden,
                        starter=forbidden, smtp_factory=forbidden, task_reader=forbidden) == {"result": "MONITOR_NIGHT_SKIP"}
    assert not root.exists()


@pytest.mark.parametrize("robot", mon.ROBOTS)
def test_morning_fault_is_not_robot_specific(robot):
    state = mon.initial_state()
    now = datetime(2026, 12, 10, 7, 7, tzinfo=mon.MSK)
    for at in (now, now + timedelta(minutes=30)):
        events = mon.process_cycle(state, {r: report(at, result="FAULT" if r == robot else "PASS",
            code="FAULT_FINAM_HTTP_503" if r == robot else "WAIT_NEXT_M15_OPEN") for r in mon.ROBOTS}, at)
    request = next(e for e in events if e["type"] == "ALERT")
    assert request["robot"] == robot
    assert set(request["fleet_context"]) == set(mon.ROBOTS)
    assert request["fleet_context"][robot]["kind"] == "FAULT"
    assert all(request["fleet_context"][r]["assessment_at"] == mon.utc_text(at) for r in mon.ROBOTS)
    assert all(request["fleet_context"][r]["kind"] == "ARMED" for r in mon.ROBOTS if r != robot)


def test_fleet_context_missing_never_reuses_previous_observation():
    state = mon.initial_state()
    now = NOW
    mon.process_cycle(state, {r: report(now, result="FAULT", code="FAULT_FINAM_HTTP_503") for r in mon.ROBOTS}, now)
    later = now + timedelta(minutes=30)
    events = mon.process_cycle(state, {"V20_OBV": report(later, result="FAULT", code="FAULT_FINAM_HTTP_503")}, later)
    request = next(e for e in events if e["type"] == "ALERT")
    assert request["fleet_context"]["V20_SHALLOW"] is None
    assert request["fleet_context"]["V20_INSIDE"] is None
    assert request["fleet_context"]["V20_OBV"]["kind"] == "FAULT"


@pytest.mark.parametrize("hour,minute", [(22, 0), (23, 37)])
def test_evening_monitor_preserves_queue_without_late_agent(tmp_path, hour, minute):
    paths = disposable_paths(tmp_path)
    now = datetime(2026, 12, 10, hour, minute, tzinfo=mon.MSK)
    def forbidden(*args, **kwargs):
        pytest.fail("late Diagnostics launch")
    result = cli.run_once(paths=paths, now=now, refresh=lambda: "READONLY_EXPORT_PASS",
                          receiver=lambda at: {r: report(at) for r in mon.ROBOTS},
                          policy=dict(cli.default_policy(), agent_enabled=True), activation={},
                          starter=forbidden, task_reader=forbidden)
    assert result["result"] == "MONITOR_PASS"
    assert result["agent"] == "NOT_REQUESTED"
    assert paths["monitor"].joinpath("state.json").exists()


# Operator-confirmed 11/12 Dec stop and duplicate Diagnostics incident. All times MSK.
BEFORE_STOP = datetime(2026, 12, 11, 22, 37, 7, tzinfo=mon.MSK)
STOP_TIME = BEFORE_STOP + timedelta(minutes=6)
FIRST_HALT = BEFORE_STOP + timedelta(minutes=30)
MORNING = FIRST_HALT + timedelta(hours=8)
STOP_LINES = "\r\n".join("v20_08_5_" + name + "=HALTED_NEW_ENTRIES_WORKER_UNTOUCHED"
                         for name in ("v20-shallow", "v20-obv", "v20-inside"))


def fleet(at, paused=mon.ROBOTS):
    return {r: dict(report(at, switch="HALTED", result="HALTED", code="HALTED_NO_NEW_ENTRIES")
                    if r in paused else report(at), robot_id=r) for r in mon.ROBOTS}


def offline_cycle(paths, at, reports, enabled=True):
    def forbidden(*args, **kwargs):
        raise AssertionError("no real task or model call")
    return cli.run_once(now=at, paths=paths, policy=dict(cli.default_policy(), agent_enabled=enabled),
                        refresh=None, receiver=lambda now: reports, activation=False,
                        starter=forbidden, task_reader=forbidden)


def after_armed(tmp_path):
    paths = disposable_paths(tmp_path)
    offline_cycle(paths, BEFORE_STOP, fleet(BEFORE_STOP, ()))
    return paths


def test_planned_stop_overnight_no_false_alert_or_diagnosis(tmp_path):
    paths = after_armed(tmp_path)
    cli.confirm_planned_stop(paths, "all", STOP_LINES, STOP_TIME)
    for at in (FIRST_HALT, MORNING, MORNING + timedelta(minutes=30), MORNING + timedelta(hours=1)):
        offline_cycle(paths, at, fleet(at))
    back = MORNING + timedelta(hours=2, minutes=30)
    offline_cycle(paths, back, fleet(back, ()))
    history = [e for p in paths["history"].glob("*.jsonl") for e in mon.read_history(p)]
    assert [e["robot"] for e in history if e["type"] == "PLANNED_STOP"] == list(mon.ROBOTS)
    assert not any(e["type"] in ("ALERT", "AGENT_REQUEST", "RECOVERY") for e in history)
    assert not list(paths["requests"].glob("*.json"))
    assert not mon.load_state(paths["monitor"] / "state.json")["incidents"]


def test_confirmed_stop_only_for_named_robot_and_one_observation(tmp_path):
    paths = after_armed(tmp_path)
    cli.confirm_planned_stop(paths, "obv", STOP_LINES.splitlines()[1], STOP_TIME)
    offline_cycle(paths, FIRST_HALT, fleet(FIRST_HALT))
    state = mon.load_state(paths["monitor"] / "state.json")
    assert state["robots"]["V20_OBV"]["assessment"]["healthy"] is True
    assert {v["robot"] for v in state["incidents"].values()} == {"V20_SHALLOW", "V20_INSIDE"}
    mon.process_cycle(state, fleet(MORNING, ()), MORNING)
    t = MORNING + timedelta(minutes=30)
    events = mon.process_cycle(state, fleet(t, ("V20_OBV",)), t)
    assert [e["type"] for e in events] == ["ALERT"]


def test_stop_confirmation_invalid_input_and_elapsed_window(tmp_path):
    paths = after_armed(tmp_path)
    file = paths["monitor"] / "state.json"
    initial = file.read_bytes()
    for bad in ("", "FAILED", STOP_LINES.splitlines()[0], STOP_LINES + "\nFAILED", STOP_LINES * 2):
        with pytest.raises(ValueError):
            cli.confirm_planned_stop(paths, "all", bad, STOP_TIME)
        assert file.read_bytes() == initial
    cli.confirm_planned_stop(paths, "all", STOP_LINES, STOP_TIME)
    with pytest.raises(ValueError):
        cli.confirm_planned_stop(paths, "all", STOP_LINES, STOP_TIME)
    result = offline_cycle(paths, MORNING, fleet(MORNING))
    assert sum(e.startswith("alert:") for e in result["events"]) == 3
    assert not list(paths["requests"].glob("*.json"))


def test_protective_halts_are_never_grouped_or_hidden_by_maintenance(tmp_path):
    paths = after_armed(tmp_path)
    cli.confirm_planned_stop(paths, "all", STOP_LINES, STOP_TIME)
    reports = {r: report(FIRST_HALT, switch="HALTED", result="FAULT", code="HALT_RISK")
               for r in mon.ROBOTS}
    result = offline_cycle(paths, FIRST_HALT, reports)
    assert sum(e.startswith("alert:") for e in result["events"]) == 3
    assert not list(paths["requests"].glob("*.json"))



def test_ready_armed_stale_pulse_then_verified_reset_and_start():
    state = mon.initial_state()
    sample = dict(report(NOW, task="READY"), heartbeat_at=NOW - timedelta(hours=2))
    events = mon.process_cycle(state, {"V20_SHALLOW": sample}, NOW)
    assert [(e["type"], e["code"]) for e in events] == [("ALERT", "TASK_READY")]
    control = {"schema": "cc.v20.audit.v1", "robot": "v20-shallow", "phase": "finished",
               "result": "verified_reset_ready_halted", "utc": (NOW + timedelta(minutes=1)).isoformat()}
    for offset in (30, 60):
        at = NOW + timedelta(minutes=offset)
        stopped = dict(report(at, task="READY", switch="HALTED"), heartbeat_at=NOW)
        events = mon.process_cycle(state, {"V20_SHALLOW": stopped}, at, control_events=(control,))
        assert not any(e["type"] == "ALERT" for e in events)
        assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "STOPPED"
        if offset == 30:
            closed, = events
            message = mon.notification(closed, at)
            assert message["subject"].startswith("CC HALTED ")
            for content in (message["body"], message["body_html"]):
                assert "НОВЫЕ ВХОДЫ ЗАПРЕЩЕНЫ" in content
                assert "ВОССТАНОВЛЕНИЕ" not in content
        else:
            assert not events
    at = NOW + timedelta(minutes=90)
    mon.process_cycle(state, {"V20_SHALLOW": report(at)}, at)
    assert state["robots"]["V20_SHALLOW"]["assessment"]["kind"] == "ARMED"

def test_only_alert_has_a_copyable_investigation_request():
    state = mon.initial_state()
    sample = report(NOW, task="READY")
    alert, = mon.process_cycle(state, {"V20_SHALLOW": sample}, NOW)
    for body in (mon.incident_mail(alert)[1], mon._incident_html(alert)):
        assert "Задание для профильного чата" in body
        assert "TASK_READY" in body and "READY / ARMED" in body
        assert "Причина не установлена" in body
    recovered, = mon.process_cycle(state, {"V20_SHALLOW": report(NOW)}, NOW)
    assert "Задание для профильного чата" not in mon.incident_mail(recovered)[1]


def test_planned_stop_survives_busy_export_but_does_not_extend_window(tmp_path):
    for delay, expected in ((38, 0), (41, 3)):
        (tmp_path / str(delay)).mkdir()
        paths = after_armed(tmp_path / str(delay))
        at = BEFORE_STOP + timedelta(minutes=22)
        cli.confirm_planned_stop(paths, "all", STOP_LINES, at)
        path = paths["monitor"] / "state.json"
        state = mon.load_state(path)
        mon.process_cycle(state, {}, FIRST_HALT, refresh_error="MANUAL_REFRESH_BUSY")
        mon.atomic_json(path, state)
        later = at + timedelta(minutes=delay)
        result = offline_cycle(paths, later, fleet(later))
        assert sum(x.startswith("alert:") for x in result["events"]) == expected
        assert not any("operator_stop_at" in row for row in mon.load_state(path)["robots"].values())
        assert not list(paths["requests"].glob("*.json"))


def test_verified_start_between_halted_polls_then_unexpected_halt():
    state = mon.initial_state()
    mon.process_cycle(state, fleet(BEFORE_STOP), BEFORE_STOP)
    controls = [{"robot": "v20-obv", "phase": "finished", "result": "verified_start",
                 "utc": STOP_TIME.isoformat()}]
    events = mon.process_cycle(state, fleet(FIRST_HALT), FIRST_HALT, control_events=controls)
    assert [(e["robot"], e["type"], e["code"]) for e in events] == [
        ("V20_OBV", "ALERT", "UNEXPECTED_HALTED")]
    assert not mon.process_cycle(state, fleet(MORNING), MORNING, control_events=controls)
    state = mon.initial_state()
    mon.process_cycle(state, fleet(BEFORE_STOP), BEFORE_STOP)
    controls.append(dict(controls[0], result="verified_pause",
                         utc=(STOP_TIME + timedelta(minutes=2)).isoformat()))
    assert not mon.process_cycle(state, fleet(FIRST_HALT), FIRST_HALT, control_events=controls)


def test_protective_halt_before_last_cycle_survives_verified_pause():
    for fault_at, expected in ((BEFORE_STOP - timedelta(seconds=1), []),
                               (FIRST_HALT - timedelta(seconds=30), ["HALT_RISK"])):
        state = mon.initial_state()
        mon.process_cycle(state, fleet(BEFORE_STOP, ()), BEFORE_STOP)
        reports = fleet(FIRST_HALT)
        controls = [{"robot": r.lower().replace("_", "-"), "phase": "finished",
                     "result": "verified_pause", "utc": STOP_TIME.isoformat()} for r in mon.ROBOTS]
        row = reports["V20_OBV"]
        row["events"] = ({"at": fault_at, "cycle": 9, "code": "HALT_RISK",
                          "result": "FAULT"}, *row["events"])
        events = mon.process_cycle(state, reports, FIRST_HALT, control_events=controls)
        assert [e["code"] for e in events if e["type"] == "ALERT"] == expected
        assert not mon.process_cycle(state, fleet(MORNING), MORNING, control_events=controls)


def _cc10_case(tmp_path, robot="V20_OBV"):
    paths = disposable_paths(tmp_path)
    paths.update(v20=tmp_path / "v20", audit=tmp_path / "control" / "v20-control.jsonl")
    name = robot.lower().replace("_", "-")
    logs = paths["v20"] / "robots" / name[4:] / "logs"
    logs.mkdir(parents=True)
    paths["audit"].parent.mkdir(parents=True)
    mon.append_jsonl(paths["audit"], {"schema": "cc.v20.audit.v1", "robot": name, "phase": "finished",
        "action": "start", "result": "verified_start", "actor_sid": "PRIVATE_SID",
        "utc": (NOW - timedelta(minutes=17)).isoformat()})
    mon.append_jsonl(logs / "live-m15.jsonl", {"robot": name, "state": "WAIT_NEXT_M15_OPEN",
        "utc": (NOW - timedelta(minutes=12)).isoformat(), "raw": "PRIVATE_RESPONSE"})
    mon.append_jsonl(logs / "worker-exit.jsonl", {"robot": name, "schema": "v20.worker_exit.v1",
        "exit_code": 23, "hold_code": "HOLD_PermissionError", "reason": "V20_LIVE_MODULE_RETURNED_FAIL",
        "utc": (NOW - timedelta(minutes=10)).isoformat(), "exception": "PRIVATE_PATH"})
    return paths, logs


def _cc10_alert(robot="V20_OBV"):
    state = mon.initial_state()
    mon.process_cycle(state, fleet(NOW - timedelta(minutes=30), ()), NOW - timedelta(minutes=30))
    reports = fleet(NOW, ())
    reports[robot].update(task_state="READY")
    alert, = mon.process_cycle(state, reports, NOW)
    return alert


def _cc10_archive(path, robot, state, at):
    raw = (json.dumps(dict(utc=at.isoformat(), robot=robot, state=state)) + "\n").encode()
    stamp = at.strftime("%Y%m%dT%H%M%S.%fZ")
    dst = path / "archive" / f"live-m15-{stamp}-{stamp}-1-{mon.sha256(raw).hexdigest()}.jsonl"
    dst.parent.mkdir(exist_ok=True)
    dst.write_bytes(raw)
    return dst


@pytest.mark.parametrize("robot", mon.ROBOTS)
def test_cc10_interval_archives_exit_commands_versions_and_privacy(tmp_path, robot):
    paths, logs = _cc10_case(tmp_path, robot)
    name = robot.lower().replace("_", "-")
    _cc10_archive(logs, name, "NO_FROZEN_SIGNAL", NOW - timedelta(minutes=35))
    _cc10_archive(logs, name, "HALT_RISK", NOW - timedelta(minutes=20))
    mon.append_jsonl(logs / "worker-exit.jsonl", {"robot": name, "utc": (NOW + timedelta(seconds=1)).isoformat()})
    launcher = paths["v20"] / "pretrade-08/live-08/v20-08-live-launch.ps1"
    launcher.parent.mkdir(parents=True)
    launcher.write_bytes(b"fixture")
    before = {p: p.read_bytes() for p in paths["v20"].rglob("*") if p.is_file()}
    alert = _cc10_alert(robot)
    cli._enrich_alerts([alert], paths)
    mail = mon.notification(alert, NOW)
    for field in ("body", "body_html"):
        brief = mail[field].split("Задание для профильного чата")[1]
        assert brief.index("HALT_RISK") < brief.index("verified_start") < brief.index("HOLD_PermissionError")
        assert "14:50:00 МСК" in brief and "15:00:00 МСК" in brief
        assert all(x in brief for x in ("Shallow", "OBV", "Inside", "WAIT_NEXT_M15_OPEN",
                                         "CC-10", mon.sha256(b"fixture").hexdigest()[:12]))
        assert "PRIVATE_" not in brief and "NO_FROZEN_SIGNAL" not in brief and "Пробелы" not in brief
    assert {p: p.read_bytes() for p in paths["v20"].rglob("*") if p.is_file()} == before


def test_cc10_missing_and_untrusted_inputs_do_not_hide_alert(tmp_path):
    paths, logs = _cc10_case(tmp_path)
    _cc10_archive(logs, "v20-obv", "FAULT_HIDDEN", NOW - timedelta(minutes=20)).write_bytes(b"invalid")
    (logs / "worker-exit.jsonl").write_bytes(b'{"token":"PRIVATE_RAW"}\n')
    paths["audit"].unlink()
    alert = _cc10_alert()
    cli._enrich_alerts([alert], paths)
    msg = mon.notification(alert, NOW)
    for key in ("body", "body_html"):
        assert "TASK_READY" in msg[key] and "Пробелы" in msg[key] and "архив" in msg[key]
        assert "Время выхода процесса не подтверждено" in msg[key]
        assert "PRIVATE_RAW" not in msg[key] and "FAULT_HIDDEN" not in msg[key]


def test_cc10_investigation_survives_smtp_outage_restart_no_requery(tmp_path):
    paths, logs = _cc10_case(tmp_path)
    def run(at, fail=False):
        reports = fleet(at, ())
        reports["V20_OBV"].update(task_state="READY")
        return cli.run_once(paths=paths, now=at, policy=dict(policy(), agent_enabled=True), refresh=None,
                            receiver=lambda _: reports, smtp_factory=lambda *a, **k: FakeSMTP(fail_mail=450 if fail else False),
                            starter=lambda *a: pytest.fail("diagnostics"))
    assert len(run(NOW, True)["delivery"]["retry"]) == 1
    queued, = paths["outbox"].glob("*.json")
    original = mon.read_json(queued)
    assert "HOLD_PermissionError" in original["body"]
    (logs / "worker-exit.jsonl").unlink()
    assert len(run(NOW + timedelta(minutes=30))["delivery"]["sent"]) == 1
    sent = mon.read_json(paths["outbox"].parent / "sent" / queued.name)
    assert (sent["body"], sent["message_id"]) == (original["body"], original["message_id"])
    assert not run(NOW + timedelta(minutes=60))["delivery"]["sent"]
    assert not paths["requests"].exists()


def test_cc10_failure_to_collect_does_not_change_detection_or_mail(tmp_path, monkeypatch):
    paths, _ = _cc10_case(tmp_path)
    def unavailable(*a):
        raise PermissionError("PRIVATE_DETAIL")
    monkeypatch.setattr(cli, "_diagnosis", unavailable)
    event = _cc10_alert()
    cli._enrich_alerts([event], paths)
    msg = mon.notification(event, NOW)
    assert "Расширенная история недоступна" in msg["body"]
    assert "PRIVATE_DETAIL" not in str(msg) and "TASK_READY" in msg["body_html"]


def test_cc10_window_starts_before_first_fault_even_after_restart(tmp_path):
    state = mon.initial_state()
    before = NOW - timedelta(minutes=30)
    assert not mon.process_cycle(state, fleet(before, ()), before)
    fault = {"V20_OBV": report(NOW, result="FAULT", code="FAULT_TEST")}
    assert not mon.process_cycle(state, fault, NOW)
    mon.atomic_json(tmp_path / "state.json", state)
    later = NOW + timedelta(minutes=30)
    alert, = mon.process_cycle(mon.load_state(tmp_path / "state.json"),
        {"V20_OBV": report(later, result="FAULT", code="FAULT_TEST")}, later)
    assert mon.parse_time(alert["window_start"]) == before
    assert mon.parse_time(alert["first_seen"]) == NOW
    text = mon.incident_mail(alert)[1]
    assert "15:00:00 МСК" in text and "15:30:00 МСК" in text
    assert text.count("нет свежего снимка") == 2


def test_cc10_mobile_summary_has_three_cards_without_delivery_internals():
    daily, _ = daily_html_fixture()
    html = daily["body_html"]
    assert html.count('class="card robot"') == 3 and "<table" not in html
    assert all(html.count(f"<h2>{robot}</h2>") == 1 for robot in ("Shallow", "OBV", "Inside"))
    assert "Задача и переключатель" in html and "Последняя активность" in html
    for field in ("body", "body_html"):
        assert "QUEUED" not in daily[field] and "daily notification" not in daily[field]
    assert daily["notification_status"] == "QUEUED"


def test_cc10_damaged_tail_keeps_valid_rows_and_archives(tmp_path):
    paths, logs = _cc10_case(tmp_path)
    _cc10_archive(logs, "v20-obv", "HALT_RISK", NOW - timedelta(minutes=20))
    with (logs / "live-m15.jsonl").open("ab") as stream:
        stream.write(b'{"broken":\n')
    for robot, code in (("v20-inside", "STOP_EXECUTED_FLAT"), ("v20-obv", "FAULT_PRIVATE_TOKEN"),
                        ("v20-obv", "PRIVATE_DATA"), ("v20-obv", "NO_FROZEN_SIGNAL")):
        mon.append_jsonl(logs / "live-m15.jsonl", dict(utc=NOW.isoformat(), robot=robot, state=code))
    event = _cc10_alert()
    cli._enrich_alerts([event], paths)
    msg = mon.notification(event, NOW)
    for field in ("body", "body_html"):
        text = msg[field]
        assert "HALT_RISK" in text and "NO_FROZEN_SIGNAL" in text and "Пробелы" in text
        assert "повреждённые записи" in text and "неверный робот" in text
        assert "PRIVATE" not in text and "STOP_EXECUTED_FLAT" not in text


def test_cc10_archived_pause_and_process_exit_are_separate_facts(tmp_path):
    paths, logs = _cc10_case(tmp_path)
    at = NOW - timedelta(minutes=15)
    stamp = at.strftime("%Y%m%dT%H%M%S.%fZ")
    raw = (json.dumps(dict(schema="cc.v20.audit.v1", robot="v20-obv", action="pause", phase="finished",
                           result="verified_pause", utc=at.isoformat())) + "\n").encode()
    archive = paths["audit"].parent / "archive"
    archive.mkdir()
    (archive / f"v20-control-{stamp}-{stamp}-1-{mon.sha256(raw).hexdigest()}.jsonl").write_bytes(raw)
    paths["audit"].write_bytes(b"")
    event = _cc10_alert()
    cli._enrich_alerts([event], paths)
    text = mon.incident_mail(event)[1]
    assert text.index("verified_pause") < text.index("HOLD_PermissionError")
    assert "Причина не установлена" in text


def test_cc10_stalled_collection_leaves_all_primary_alerts(tmp_path, monkeypatch):
    paths, _ = _cc10_case(tmp_path)
    waits = []

    class BlockedReader:
        def __init__(self, *, target, daemon):
            assert daemon

        def start(self):
            pass

        def join(self, timeout):
            waits.append(timeout)

    monkeypatch.setattr(cli.threading, "Thread", BlockedReader)
    events = [_cc10_alert(robot) for robot in mon.ROBOTS]
    cli._enrich_alerts(events, paths)
    assert len(waits) == 1 and 0 <= waits[0] <= 2
    for event in events:
        assert "Расширенная история недоступна" in mon.notification(event, NOW)["body"]


def test_cc10_full_daily_summary_fits_existing_outbox_reader(tmp_path):
    state = mon.initial_state()
    mon.process_cycle(state, fleet(NOW, ()), NOW)
    history = [dict(at=NOW.isoformat(), type="SUPERSEDED", robot="V20_SHALLOW",
                    kind="HALTED_UNEXPECTED", code="X" * 100, notification_status="DISABLED")] * 100
    daily = mon.daily_event(state, history, NOW, include_html=True, notification_status="QUEUED")
    path = tmp_path / "daily.json"
    mon.atomic_json(path, mon.notification(daily, NOW))
    assert mon.read_json(path, 131072)["body_html"].count("X" * 100) == 100
