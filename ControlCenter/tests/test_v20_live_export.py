"""CC-02 V20 LIVE snapshot: real HALTED is valid, never broker-health proof."""
import json
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest
from cc import v20_receiver as receiver
from cc.providers.windows_file import WinAPI
from cc.v20_contract import parse, heartbeat_health
from deployment import v20_live_export as exporter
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


def test_main_observes_after_all_log_reads_and_rejects_future_events(tmp_path, monkeypatch):
    prepare(tmp_path)
    robot = "v20-obv"
    log = tmp_path / "robots" / robot[4:] / "logs" / "live-m15.jsonl"
    with log.open("a", encoding="utf-8") as out:
        out.write(json.dumps({"robot": robot, "utc": "2026-10-27T12:30:01+00:00",
                              "state": "NO_FROZEN_SIGNAL"}) + "\n")
    proof = parse_check(official_check())
    with pytest.raises(ValueError, match="CC02_INVALID_OBSERVATION"):
        collect(tmp_path, proof, NOW)

    later = NOW + timedelta(seconds=2)

    class LaterDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return later

    reports = {}
    original_collect = exporter.collect

    def checked_collect(root, proofs, now=None):
        assert now is None
        reports.update(original_collect(root, proofs, now))
        return reports

    monkeypatch.setattr(exporter, "datetime", LaterDateTime)
    monkeypatch.setattr(exporter, "collect", checked_collect)
    monkeypatch.setattr(exporter, "ROOT", tmp_path)
    monkeypatch.setattr(exporter, "check_operator", lambda: official_check())
    assert exporter.main([]) == 0
    assert set(reports) == set(ROBOTS)
    for data in reports.values():
        assert data["observed_at"] == later.isoformat()
    assert reports[robot]["heartbeat_at"] == "2026-10-27T12:30:01+00:00"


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


def test_operator_exporter_history_pin_chain_matches_current_sources():
    from hashlib import sha1
    from cc import v20_manual_export as manual

    root = Path(__file__).resolve().parents[2]
    def blob(relative):
        data = (root / relative).read_bytes()
        return sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

    assert exporter.PIN == blob("V20_TradingSystem_M15/V20-08/v20-08-live-operator.ps1")
    assert manual.BLOB == blob("ControlCenter/deployment/v20_live_export.py")
    assert manual.HISTORY_BLOB == blob("ControlCenter/deployment/v20_jsonl_history.py")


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


def test_windows_snapshot_owner_dacl_receiver_repeat_fail_closed_and_code_normalization(tmp_path, monkeypatch):
    if os.name != "nt":
        pytest.skip("native Windows snapshot ownership")
    import ctypes
    from ctypes import wintypes
    if not ctypes.windll.shell32.IsUserAnAdmin():
        pytest.skip("elevated Windows snapshot ownership")

    def token_privileges():
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.HANDLE)]
        advapi.GetTokenInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                               wintypes.LPVOID, wintypes.DWORD,
                                               ctypes.POINTER(wintypes.DWORD)]
        token = wintypes.HANDLE()
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            size = wintypes.DWORD()
            advapi.GetTokenInformation(token, 3, None, 0, ctypes.byref(size))
            data = ctypes.create_string_buffer(size.value)
            if not advapi.GetTokenInformation(token, 3, data, len(data), ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            return data.raw
        finally:
            kernel.CloseHandle(token)

    environment = dict(os.environ)
    environment["PSModulePath"] = r"C:\Windows\System32\WindowsPowerShell\v1.0\Modules"

    def security(path, section):
        command = ("Import-Module Microsoft.PowerShell.Security -ErrorAction Stop; "
                   "(Get-Acl -LiteralPath $env:CC_TEST_PATH)."
                   "GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::"
                   + section + ")")
        return subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", command],
            env=dict(environment, CC_TEST_PATH=str(path)), text=True).strip()

    prepare(tmp_path)
    reports = collect(tmp_path, parse_check(official_check()), NOW)
    root = Path(tempfile.mkdtemp(prefix=".cc02-owner-",
                                 dir=os.environ.get("SYSTEMDRIVE", "C:") + "\\"))
    try:
        secure = r'''
        Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
        $acl=New-Object Security.AccessControl.DirectorySecurity
        $acl.SetAccessRuleProtection($true,$false)
        foreach($sid in @('S-1-5-18','S-1-5-32-544')){
         $id=[Security.Principal.SecurityIdentifier]::new($sid)
         $rule=[Security.AccessControl.FileSystemAccessRule]::new($id,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
         $acl.AddAccessRule($rule)
        }
        Set-Acl -LiteralPath $env:CC_TEST_ROOT -AclObject $acl
        '''
        secured = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", secure],
            env=dict(environment, CC_TEST_ROOT=str(root)),
            capture_output=True, text=True, check=False)
        assert secured.returncode == 0, secured.stderr
        deployment = root / "deployment"
        snapshots = root / "snapshots"
        deployment.mkdir()
        snapshots.mkdir()
        for directory in (root, deployment, snapshots):
            exporter._set_snapshot_owner(str(directory))

        api = WinAPI()
        handle = api.open(str(snapshots), True)
        try:
            root_id = list(api.info(handle, str(snapshots), True)[:3])
        finally:
            api.close(handle)
        policy = {
            "schema_id": "cc.v20.source-policy.v1",
            "approved": True,
            "root_id": root_id,
            "account_aliases": {robot: robot.replace("_", "-") for robot in receiver.ROBOTS},
        }
        policy_path = deployment / receiver.POLICY_NAME
        policy_path.write_text(json.dumps(policy), encoding="utf-8")
        exporter._set_snapshot_owner(str(policy_path))
        monkeypatch.setattr(receiver, "POLICY_ROOT", deployment)
        monkeypatch.setattr(receiver, "SNAPSHOT_ROOT", snapshots)

        real_owner = exporter._set_snapshot_owner
        owner_calls = []

        def checked_owner(path):
            before_dacl = security(path, "Access")
            before_privileges = token_privileges()
            real_owner(path)
            assert security(path, "Access") == before_dacl
            assert token_privileges() == before_privileges
            owner_calls.append(Path(path).name)

        def identity(path):
            handle = api.open(str(path), False)
            try:
                return api.info(handle, str(path), False)[:3]
            finally:
                api.close(handle)

        def publish_and_receive():
            exporter.publish(reports, snapshots)
            accepted = receiver.acquire(NOW)
            assert set(accepted) == set(receiver.ROBOTS)
            identities = {}
            for robot in receiver.ROBOTS:
                assert accepted[robot]["status"] == "HALTED"
                assert accepted[robot]["reason"] == "LOCAL_REPORT"
                assert heartbeat_health(accepted[robot], NOW) == "HEALTHY"
                path = snapshots / receiver.NAMES[robot]
                assert security(path, "Owner") == "O:BA"
                identities[robot] = identity(path)
            return identities

        monkeypatch.setattr(exporter, "_set_snapshot_owner", checked_owner)
        publish_and_receive()
        assert len(owner_calls) == 3
        publish_and_receive()
        assert len(owner_calls) == 6

        before = {robot: (snapshots / receiver.NAMES[robot]).read_bytes()
                  for robot in receiver.ROBOTS}
        identities = {robot: identity(snapshots / receiver.NAMES[robot])
                      for robot in receiver.ROBOTS}

        def deny_owner(path):
            raise OSError("synthetic owner assignment failure")

        monkeypatch.setattr(exporter, "_set_snapshot_owner", deny_owner)
        with pytest.raises(ValueError, match="^CC02_SNAPSHOT_OWNER_NOT_ASSIGNED$"):
            exporter.publish(reports, snapshots)
        assert not list(snapshots.glob(".cc02-*.tmp"))
        for robot in receiver.ROBOTS:
            path = snapshots / receiver.NAMES[robot]
            assert path.read_bytes() == before[robot]
            assert identity(path) == identities[robot]

        states = {
            "v20-shallow": ("NO_FROZEN_SIGNAL", "HALT_V20FinamBlocked"),
            "v20-obv": ("FAULT_FinamTimeout", "NO_FROZEN_SIGNAL"),
            "v20-inside": ("NO_FROZEN_SIGNAL", "HALTED_NO_NEW_ENTRIES"),
        }
        for robot, robot_states in states.items():
            log = tmp_path / "robots" / robot[4:] / "logs" / "live-m15.jsonl"
            rows = []
            for index, state in enumerate(robot_states):
                rows.append(json.dumps({
                    "robot": robot, "state": state,
                    "utc": f"2026-10-27T12:29:{55 + index * 3:02d}+00:00",
                }, sort_keys=True))
            log.write_text("\n".join(rows) + "\n", encoding="utf-8")
        normalized_reports = collect(tmp_path, parse_check(official_check()), NOW)
        assert normalized_reports["v20-obv"]["events"][0]["code"] == "FAULT_FINAMTIMEOUT"
        assert normalized_reports["v20-obv"]["events"][0]["result"] == "FAULT"
        assert normalized_reports["v20-obv"]["events"][1]["result"] == "PASS"
        assert normalized_reports["v20-obv"]["last_error_code"] == "NONE"
        assert normalized_reports["v20-shallow"]["events"][-1]["code"] == "HALT_V20FINAMBLOCKED"
        assert normalized_reports["v20-shallow"]["last_error_code"] == "HALT_V20FINAMBLOCKED"
        monkeypatch.setattr(exporter, "_set_snapshot_owner", checked_owner)
        exporter.publish(normalized_reports, snapshots)
        accepted = receiver.acquire(NOW)
        expected = {"V20_SHALLOW": "FAULT", "V20_OBV": "HALTED", "V20_INSIDE": "HALTED"}
        for robot in receiver.ROBOTS:
            report = accepted[robot]
            assert report["status"] == expected[robot]
            assert report["reason"] == "LOCAL_REPORT"
            assert heartbeat_health(report, NOW) == "HEALTHY"
            assert security(snapshots / receiver.NAMES[robot], "Owner") == "O:BA"
        assert accepted["V20_OBV"]["events"][0]["code"] == "FAULT_FINAMTIMEOUT"
        assert accepted["V20_OBV"]["events"][1]["result"] == "PASS"
        assert accepted["V20_SHALLOW"]["last_error_code"] == "HALT_V20FINAMBLOCKED"
    finally:
        shutil.rmtree(root)
