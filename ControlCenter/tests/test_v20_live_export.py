"""CC-02 V20 LIVE snapshot: real HALTED is valid, never broker-health proof."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys

import pytest
from cc.v20_contract import parse, heartbeat_health
from deployment.v20_live_export import ROBOTS, BANNER, parse_check, collect, digest

NOW = datetime(2026, 10, 27, 12, 30, tzinfo=timezone.utc)


def official_check():
    lines = [BANNER]
    for robot in ROBOTS:
        prefix = "v20_08_5_" + robot + "_"
        fields = dict(task="Running", switch="HALTED", cycle_attempts_logged="2",
                      cycle="HALTED", last_cycle_utc="2026-10-27T12:29:58+00:00",
                      healthy="False")
        lines.extend(prefix + key + "=" + value for key, value in fields.items())
    return "\n".join(lines)


def prepare(tmp_path):
    for robot in ROBOTS:
        folder = tmp_path / "robots" / robot[4:]
        (folder / "logs").mkdir(parents=True)
        (folder / "safety").mkdir()
        (folder / "safety" / "stage8-trading-kill-switch.json").write_text(
            '{"state":"HALTED"}', encoding="utf-8")
        (folder / "logs" / "live-m15.jsonl").write_text(
            "\n".join(json.dumps({"robot":robot, "utc":when, "state":state}) for when,state in [
                ("2026-10-27T12:29:55+00:00", "NO_FROZEN_SIGNAL"),
                ("2026-10-27T12:29:58+00:00", "HALTED_NO_NEW_ENTRIES")
            ]) + "\n", encoding="utf-8")


def test_isolated_script_invocation_loads_real_sibling_history(tmp_path):
    source = Path(__file__).resolve().parents[1] / "deployment"
    deployment = tmp_path / "deployment"
    deployment.mkdir()
    for name in ("v20_live_export.py", "v20_jsonl_history.py"):
        (deployment / name).write_bytes((source / name).read_bytes())
    child = subprocess.run(
        [sys.executable, "-I", "-B", str(deployment / "v20_live_export.py"), "--help"],
        cwd=tmp_path, capture_output=True, text=True, timeout=20, check=False)
    assert child.returncode == 0, child.stdout + child.stderr
    assert "readonly one-shot exporter" in child.stdout


def test_all_three_real_halted_keep_green_heartbeat(tmp_path):
    prepare(tmp_path)
    proof = parse_check(official_check())
    snapshots = collect(tmp_path, proof, NOW)
    assert len(snapshots) == 3
    for robot, data in snapshots.items():
        assert data["engine_state"] == "HALTED"
        assert data["task_state"] == "RUNNING" and data["kill_switch"] == "HALTED"
        assert data["cycle"] == 2
        assert [e["result"] for e in data["events"]] == ["PASS", "HALTED"]
        assert data["positions_local"] is None and data["stops_local"] is None
        assert data["payload_sha256"] == digest(data)
        parsed = parse(json.dumps(data).encode(), data["robot_id"], NOW, data["account_alias"])
        assert parsed["status"] == "HALTED"
        assert heartbeat_health(parsed, NOW) == "HEALTHY"


def test_new_cycle_append_during_check_is_allowed(tmp_path):
    prepare(tmp_path)
    robot = "v20-inside"
    log = tmp_path / "robots" / "inside" / "logs" / "live-m15.jsonl"
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps({"robot":robot, "utc":"2026-10-27T12:29:59+00:00",
                              "state":"HALTED_NO_NEW_ENTRIES"}) + "\n")
    reports = collect(tmp_path, parse_check(official_check()), NOW)
    assert reports[robot]["cycle"] == 3


def test_source_switch_changed_fail_closed(tmp_path):
    prepare(tmp_path)
    p = tmp_path / "robots" / "obv" / "safety" / "stage8-trading-kill-switch.json"
    p.write_text('{"state":"ARMED"}', encoding="utf-8")
    with pytest.raises(ValueError, match="SWITCH_CHANGED"):
        collect(tmp_path, parse_check(official_check()), NOW)


def test_source_robot_changed_fail_closed(tmp_path):
    prepare(tmp_path)
    p = tmp_path / "robots" / "inside" / "logs" / "live-m15.jsonl"
    p.write_text(p.read_text().replace("v20-inside", "v20-obv"), encoding="utf-8")
    with pytest.raises(ValueError, match="IDENTITY"):
        collect(tmp_path, parse_check(official_check()), NOW)


def test_halted_not_misclassified_as_healthy():
    with pytest.raises(ValueError, match="HALTED_NOT_CONSISTENT"):
        parse_check(official_check().replace(
            "v20_08_5_v20-inside_healthy=False",
            "v20_08_5_v20-inside_healthy=True"))


def test_readonly_exports_do_not_arm_or_touch_tasks():
    source = (Path(__file__).resolve().parents[1] /
              "deployment" / "v20_live_export.py").read_text(encoding="utf-8")
    assert '["powershell.exe", "-noprofile", "-noninteractive", "-executionpolicy",' in source
    assert '"-mode", "check", "-robot", "all"' in source
    assert "Start-ScheduledTask" not in source
    assert "Stop-ScheduledTask" not in source
    assert "FinamAPI" not in source

def test_halted_worker_can_continue_protecting_position_with_pass_cycle():
    # Intentional HALTED stops only new entries, not reconciliation/SLTP care.
    check = official_check().replace(
        "v20_08_5_v20-obv_cycle=HALTED", "v20_08_5_v20-obv_cycle=PASS"
    )
    parsed = parse_check(check)
    assert parsed["v20-obv"]["switch"] == "HALTED"
    assert parsed["v20-obv"]["healthy"] is False



def test_weekend_and_closed_market_cycles_are_valid_local_pass():
    # Genuine V20 operator states introduced by the approved no-night-polling fix.
    from deployment.v20_live_export import classification
    assert classification('WEEKEND_NO_NEW_ENTRIES') == 'PASS'
    assert classification('MOEX_CLOSED_PROTECTED_MONITOR') == 'PASS'
    assert classification('UNKNOWN_STATE') == 'UNKNOWN'


def test_exit_witness_retry_is_pending_and_not_falsely_fault_or_pass():
    from deployment.v20_live_export import classification
    assert classification('M15_EXIT_WITNESS_PENDING_RETRY') == 'PENDING'
    assert classification('M15_EXIT_WITNESS_MISSING') == 'UNKNOWN'


def test_protect3_retained_or_replaced_stop_is_pending_not_pass():
    from deployment.v20_live_export import classification
    for code in ('R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK',
                 'PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP',
                 'PROTECT3_QUOTE_GET_FAILED_KEEP_OLD_STOP'):
        assert classification(code) == 'PENDING'


def test_halted_unknown_or_fault_cannot_be_hidden_by_switch(tmp_path):
    prepare(tmp_path)
    robot = 'v20-shallow'
    log = tmp_path / 'robots' / 'shallow' / 'logs' / 'live-m15.jsonl'
    proof = parse_check(official_check())
    for state, engine in (('UNRECOGNIZED_STATE', 'UNKNOWN'),
                          ('FAULT_SYNTHETIC', 'FAULT')):
        log.write_text('\n'.join((
            json.dumps({'robot': robot, 'utc': '2026-10-27T12:29:55+00:00',
                        'state': 'NO_FROZEN_SIGNAL'}),
            json.dumps({'robot': robot, 'utc': '2026-10-27T12:29:58+00:00',
                        'state': state}))) + '\n', encoding='utf-8')
        report = collect(tmp_path, proof, NOW)[robot]
        assert report['engine_state'] == engine


def test_incident_49_code_publishes_all_three_fault_and_freshness(tmp_path):
    prepare(tmp_path)
    incident = "HALT_R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR"
    log = tmp_path / "robots" / "inside" / "logs" / "live-m15.jsonl"
    log.write_text("\n".join((
        json.dumps({"robot": "v20-inside", "utc": "2026-10-27T12:29:55+00:00",
                    "state": "NO_FROZEN_SIGNAL"}),
        json.dumps({"robot": "v20-inside", "utc": "2026-10-27T12:29:58+00:00",
                    "state": incident}),
    )) + "\n", encoding="utf-8")
    reports = collect(tmp_path, parse_check(official_check()), NOW)
    assert set(reports) == set(ROBOTS)
    assert reports["v20-inside"]["engine_state"] == "FAULT"
    assert reports["v20-inside"]["last_error_code"] == incident
    for robot in ("v20-shallow", "v20-obv"):
        assert reports[robot]["engine_state"] == "HALTED"
        assert reports[robot]["cycle"] == 2
    parsed = parse(json.dumps(reports["v20-inside"]).encode(),
                   "V20_INSIDE", NOW, "V20-INSIDE")
    assert parsed["status"] == "FAULT"
    assert heartbeat_health(parsed, NOW) == "HEALTHY"
    later = NOW + timedelta(minutes=6)
    assert heartbeat_health(parsed, later) == "STALE"
    fresh = parse(json.dumps(reports["v20-inside"]).encode(),
                  "V20_INSIDE", later, "V20-INSIDE")
    assert fresh["status"] == "STALE"
    assert heartbeat_health(fresh, later) == "STALE"
    log.write_text("\n".join((
        json.dumps({"robot": "v20-inside", "utc": "2026-10-27T12:35:55+00:00",
                    "state": "NO_FROZEN_SIGNAL"}),
        json.dumps({"robot": "v20-inside", "utc": "2026-10-27T12:35:58+00:00",
                    "state": incident}),
    )) + "\n", encoding="utf-8")
    refreshed = collect(tmp_path, parse_check(official_check()), later)["v20-inside"]
    current = parse(json.dumps(refreshed).encode(), "V20_INSIDE", later, "V20-INSIDE")
    assert current["status"] == "FAULT"
    assert heartbeat_health(current, later) == "HEALTHY"


def test_receiver_uses_same_100_character_cycle_code_boundary():
    from cc.v20_contract import CODE
    for code in ("A" * 48, "A" * 49, "A" * 100):
        assert CODE.fullmatch(code)
    assert not CODE.fullmatch("A" * 101)
