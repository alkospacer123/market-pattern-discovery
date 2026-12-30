"""CC-07 admin-only GUI controls: no bypass of stock proof/release/audit."""
from pathlib import Path
from types import SimpleNamespace
import json
import os
import subprocess
import pytest
import v20_admin_control as admin

REAL_SET_RELEASE_OWNER = admin._set_release_owner


@pytest.fixture(autouse=True)
def unit_release_owner(monkeypatch):
    monkeypatch.setattr(admin, "_set_release_owner", lambda path: None)
    monkeypatch.setattr(admin, "recover_before_start", lambda robot, allow_recovery=True: None)


def test_intel_only_and_stock_operator_pin():
    source = Path(__file__).resolve().parents[1] / "v20_admin_control.py"
    text = source.read_text(encoding="utf-8")
    for marker in ("URIU-PC", "IsUserAnAdmin", "cc07-v20-operator.ps1",
                   "42d0ec6407d1b5aca4d66a65972cdc493acba5d3",
                   "cc07-gateway-policy.json", "powershell.exe",
                   "cc.v20.release.v1", "O_EXCL", "CC07_RELEASE_SIZE",
                   "cc.v20.command-journal.v1", "RECOVERY_REQUIRED", "resolve_recovery",
                   "FAILED_UNKNOWN", "cc07_result=verified_"):
        assert marker in text
    assert "-noninteractive" not in text.lower().split("args = [", 1)[-1]
    for prohibited in ("start-scheduledtask", "stop-scheduledtask",
                       "finam_token", "open_order", "c:\\v20lab"):
        assert prohibited not in text.lower()


@pytest.mark.parametrize("robot,action,typed,decision", [
    ("unknown", "pause", "cc07 pause unknown", "REFUSED_INVALID_ROBOT"),
    ("v20-shallow", "arm", "cc07 arm v20-shallow", "REFUSED_INVALID_ACTION"),
    ("v20-shallow", "start", "cc07 stop v20-shallow", "REFUSED_CONFIRMATION"),
    ("v20-shallow", "start", "CC07 start v20-shallow", "REFUSED_CONFIRMATION"),
])
def test_invalid_inputs_never_dispatched(monkeypatch, robot, action, typed, decision):
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    def refuse(*args, **kw):
        raise AssertionError("UNAUTHORIZED_EXECUTION")
    monkeypatch.setattr(admin.subprocess, "run", refuse)
    assert admin.submit(robot, action, typed)["decision"] == decision


def test_offline_environment_fails_closed(monkeypatch):
    monkeypatch.setattr(admin, "admin_ready", lambda: False)
    assert admin.submit("v20-shallow", "pause", "cc07 pause v20-shallow") == {
        "decision": "REFUSED_ADMIN_OPERATOR_NOT_READY"
    }


def test_pause_calls_pinned_operator_without_release(tmp_path, monkeypatch):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin.secrets, "token_hex", lambda n: "a" * 32)
    calls = []
    def fake_run(args, **kw):
        calls.append((args, kw))
        assert not release.exists()
        return SimpleNamespace(returncode=0, stdout="cc07_result=already_halted_no_change\n")
    monkeypatch.setattr(admin.subprocess, "run", fake_run)
    result = admin.submit("v20-obv", "pause", "cc07 pause v20-obv")
    assert result["decision"] == "ALREADY_HALTED"
    assert len(calls) == 1
    assert calls[0][1]["input"] == "cc07 pause v20-obv " + "a" * 32 + "\n"
    assert calls[0][0][-6:] == ["-robot", "v20-obv", "-action", "pause",
                                "-requestid", "a" * 32]


def test_start_release_matches_exact_action_and_is_removed(tmp_path, monkeypatch):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")
    monkeypatch.setattr(admin.secrets, "token_hex", lambda n: "b" * 32)
    saved = []
    def fake_run(args, **kwargs):
        saved.append(json.loads(admin._approval_path(args[-1]).read_text(encoding="utf-8")))
        return SimpleNamespace(returncode=0, stdout="cc07_result=verified_start\n")
    monkeypatch.setattr(admin.subprocess, "run", fake_run)
    result = admin.submit("v20-shallow", "start", "cc07 start v20-shallow")
    assert result["decision"] == "EXECUTED"
    assert not admin._approval_path(result["request_id"]).exists()
    archived = release.parent / "cc07-release-history" / ("b" * 32 + ".json")
    assert json.loads(archived.read_text(encoding="ascii"))["action"] == "start"
    assert saved[0]["actor_sid"] == "S-1-5-21-1-2-3-4"
    assert saved[0]["approved"] is True
    assert saved[0]["request_id"] == "b" * 32
    assert saved[0]["robot"] == "v20-shallow"
    assert saved[0]["action"] == "start"


def test_existing_release_cannot_be_overwritten(tmp_path, monkeypatch):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    release.write_text('{"request_id":"' + "a" * 32 + '"}', encoding="utf-8")
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")
    result = admin.submit("v20-inside", "restart", "cc07 restart v20-inside")
    assert result["decision"] == "RECOVERY_REQUIRED"
    assert result["request_id"] == "a" * 32
    assert release.read_text(encoding="utf-8") == '{"request_id":"' + "a" * 32 + '"}'


def test_no_success_on_ambiguous_exit(tmp_path, monkeypatch):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")
    monkeypatch.setattr(admin.subprocess, "run", lambda *a, **k:
                        SimpleNamespace(returncode=1, stdout="cc07_result=verified_stop\n"))
    result = admin.submit("v20-shallow", "stop", "cc07 stop v20-shallow")
    assert result["decision"] == "FAILED_UNKNOWN"
    assert admin._approval_path(result["request_id"]).exists()
    assert not (release.parent / "cc07-release-history" / (result["request_id"] + ".json")).exists()
    assert admin.recovery_status()["decision"] == "RECOVERY_REQUIRED"


def test_recover_exact_release_single_dispatch_and_no_retry(tmp_path, monkeypatch):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")
    monkeypatch.setattr(admin.secrets, "token_hex", lambda n: "c" * 32)
    calls = []
    def fake_run(args, **kwargs):
        calls.append((args, kwargs, json.loads(admin._approval_path(args[-1]).read_text(encoding="utf-8"))))
        return SimpleNamespace(returncode=0, stdout="cc07_result=verified_recover\n")
    monkeypatch.setattr(admin.subprocess, "run", fake_run)
    outcome = admin.submit("v20-shallow", "recover", "cc07 recover v20-shallow")
    assert outcome["decision"] == "EXECUTED"
    assert len(calls) == 1
    assert calls[0][2]["action"] == "recover"
    assert calls[0][0][-4:] == ["-action", "recover", "-requestid", "c" * 32]
    assert calls[0][1]["input"] == "cc07 recover v20-shallow " + "c" * 32 + "\n"
    assert not admin._approval_path(outcome["request_id"]).exists()


@pytest.mark.parametrize("stderr,expected", [
    ("cc07_recovery_requires_halted_or_failed_cycle", "REFUSED_PREFLIGHT"),
    ("cc07_recovery_cycle_stale", "REFUSED_PREFLIGHT"),
    ("cc07_stock_operator_failed", "FAILED_UNKNOWN"),
])
def test_recover_reports_only_proven_preflight_codes(tmp_path, monkeypatch, stderr, expected):
    release = tmp_path / "private" / "cc07-v20-release.json"
    release.parent.mkdir()
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1, stdout="", stderr=stderr)
    monkeypatch.setattr(admin.subprocess, "run", fake_run)
    result = admin.submit("v20-inside", "recover", "cc07 recover v20-inside")
    assert result["decision"] == expected
    if expected == "REFUSED_PREFLIGHT":
        assert result["code"] == stderr
    else:
        assert "code" not in result
    assert len(calls) == 1
    if expected == "REFUSED_PREFLIGHT":
        assert not admin._approval_path(result["request_id"]).exists()
    else:
        assert admin._approval_path(result["request_id"]).exists()
        assert admin.recovery_status()["decision"] == "RECOVERY_REQUIRED"


@pytest.mark.parametrize("action", ["start", "stop", "restart", "recover", "reset"])
def test_every_release_action_assigns_trusted_owner(tmp_path, monkeypatch, action):
    release = tmp_path / (action + ".json")
    calls = []
    monkeypatch.setattr(admin, "RELEASE", release)
    monkeypatch.setattr(admin, "_set_release_owner", lambda path: calls.append(path))
    admin._release("v20-shallow", action, "a" * 32, "S-1-5-21-1-2-3-4")
    release = admin._approval_path("a" * 32)
    assert calls == [str(release)]
    assert json.loads(release.read_text(encoding="ascii"))["action"] == action


def test_real_windows_release_owner_acl_and_controller_trust(tmp_path, monkeypatch):
    if os.name != "nt":
        pytest.skip("native Windows release ownership")
    import ctypes
    if not ctypes.windll.shell32.IsUserAnAdmin():
        pytest.skip("elevated Windows release ownership")
    monkeypatch.setattr(admin, "_set_release_owner", REAL_SET_RELEASE_OWNER)
    controller = Path(__file__).resolve().parents[1] / "controller/cc07-v20-operator.ps1"
    trust = tmp_path / "trust-check.ps1"
    trust.write_text(r'''
param([string]$Path)
Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
$source=Get-Content -LiteralPath $env:CC_CONTROLLER -Raw
foreach($name in @('need','trusted')){
 $match=[regex]::Match($source,'(?ms)^function '+$name+'.*?(?=^function\s+|\z)')
 if(-not $match.Success){throw 'TRUST_FUNCTION_MISSING'}
 Invoke-Expression $match.Value
}
trusted $Path
Write-Output 'CONTROLLER_TRUST=PASS'
''', encoding="utf-8-sig")
    secure = r'''
Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true,$false)
foreach($sid in @('S-1-5-18','S-1-5-32-544')){
 $id=[Security.Principal.SecurityIdentifier]::new($sid)
 $rule=[Security.AccessControl.FileSystemAccessRule]::new($id,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
 $acl.AddAccessRule($rule)
}
Set-Acl -LiteralPath $env:PG_TEST_ROOT -AclObject $acl
'''
    environment = dict(os.environ, PG_TEST_ROOT=str(tmp_path), CC_CONTROLLER=str(controller))
    environment["PSModulePath"] = r"C:\Windows\System32\WindowsPowerShell\v1.0\Modules"
    secured = subprocess.run(["powershell.exe", "-NoProfile", "-Command", secure],
                             env=environment, capture_output=True, text=True, check=False)
    assert secured.returncode == 0, secured.stderr
    dacl_path = tmp_path / "dacl.json"
    dacl_path.write_bytes(b"{}")
    dacl_command = "Import-Module Microsoft.PowerShell.Security -ErrorAction Stop; (Get-Acl -LiteralPath '{}').GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::Access)".format(dacl_path)
    before = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", dacl_command], text=True, env=environment)
    admin._set_release_owner(str(dacl_path))
    after = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", dacl_command], text=True, env=environment)
    assert before == after
    for index, action in enumerate(("start", "stop", "restart", "recover", "reset"), 1):
        release = tmp_path / (action + ".json")
        monkeypatch.setattr(admin, "RELEASE", release)
        admin._release("v20-shallow", action, f"{index:032x}", "S-1-5-21-1-2-3-4")
        release = admin._approval_path(f"{index:032x}")
        checked = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                  "-File", str(trust), "-Path", str(release)],
                                 env=environment, capture_output=True, text=True, check=False)
        assert checked.returncode == 0, checked.stdout + checked.stderr
        assert "CONTROLLER_TRUST=PASS" in checked.stdout

def test_cc09_controller_matches_adapter():
    from hashlib import sha1
    data = (Path(__file__).parents[1] / "controller/cc07-v20-operator.ps1").read_bytes()
    assert sha1(b"blob " + str(len(data)).encode() + bytes([0]) + data).hexdigest() == admin.OPERATOR_BLOB


@pytest.mark.parametrize("wrong_id,expected", [(True, "FAILED_UNKNOWN"), (False, "REFUSED_PREFLIGHT")])
def test_preflight_marker_is_bound_to_attempt(tmp_path, monkeypatch, wrong_id, expected):
    monkeypatch.setattr(admin, "RELEASE", tmp_path / "legacy.json")
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "S-1-5-21-1-2-3-4")

    def preflight(args, **kw):
        key = "0"*32 if wrong_id else args[-1]
        return SimpleNamespace(returncode=3, stdout="cc09_refused=" + key + ":cc07_cycle_stale")

    monkeypatch.setattr(admin.subprocess, "run", preflight)
    answer = admin.submit("v20-obv", "start", "cc07 start v20-obv")
    assert answer["decision"] == expected
    assert (admin.recovery_status("v20-obv")["decision"] == "RECOVERY_REQUIRED") == wrong_id


@pytest.mark.parametrize("variant", [
    "restored", "no_binding", "wrong_id", "missing", "extra", "altered_verdict",
    "stopped", "contradiction", "case_changed", "partial", "no_protection", "timeout",
])
def test_p3_receipt_requires_same_release_and_exact_response(tmp_path, monkeypatch, variant):
    monkeypatch.setattr(admin, "RELEASE", tmp_path / "synthetic.json")
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_actor_sid", lambda: "synthetic")
    calls = []
    robot = "v20-shallow"
    codes = {"case_changed": "cc07_p3_case_changed", "partial": "cc07_p3_exit_volume_or_time",
             "no_protection": "cc07_p3_account_unverified"}

    def controller(args, **kw):
        ident = args[-1]
        calls.append(ident)
        path = admin._approval_path(ident)
        permit = json.loads(path.read_bytes())
        assert permit["action"] == "reset" and permit["robot"] == robot
        assert not any(key.startswith("p3_") for key in permit)
        if variant != "no_binding":
            permit.update(p3_case="b"*64, p3_verdict="other" if variant == "altered_verdict" else "CHECK_TERMINAL")
            path.write_text(json.dumps(permit), encoding="ascii")
        if variant == "timeout":
            raise subprocess.TimeoutExpired(cmd="offline", timeout=180)
        if variant in codes:
            return SimpleNamespace(returncode=1, stdout="cc09_p3=unknown_"+ident+":"+codes[variant])
        marker = "cc09_p3=restored_" + ("wrong" if variant == "wrong_id" else ident)
        state = "READY_HALTED" if variant == "stopped" else "RUNNING_HALTED"
        rows = ["cc07_result=verified_reset", "cc09_state="+state]
        if variant != "missing":
            rows.append(marker)
        if variant == "extra":
            rows.append(marker)
        if variant == "contradiction":
            rows.append("cc09_refused="+ident+":cc07_p3_failed")
        return SimpleNamespace(returncode=0, stdout="\n".join(rows))

    monkeypatch.setattr(admin.subprocess, "run", controller)
    submit = lambda: admin.submit(robot, "reset", admin.confirmation(robot, "reset"))
    result = submit()
    assert calls == [result["request_id"]]
    if variant == "restored":
        assert result["decision"] == "EXECUTED" and result["protect3"] is True
        assert result["state"] == "RUNNING_HALTED"
        assert admin.recovery_status(robot)["decision"] == "RECOVERY_CLEAR"
    else:
        assert result["decision"] == "FAILED_UNKNOWN"
        if variant in codes:
            assert result["code"] == codes[variant]
        if variant != "no_binding":
            assert submit()["phase"] == "P3_REVIEW"
            assert admin.submit(robot, "start", admin.confirmation(robot, "start"))["phase"] == "P3_REVIEW"
            assert admin.recovery_status("v20-obv")["decision"] == "RECOVERY_CLEAR"
            assert len(calls) == 1
