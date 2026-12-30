"""Offline integration tests for profile-driven recovery before ordinary CC START."""
from contextlib import contextmanager
from hashlib import sha1
from pathlib import Path
import subprocess
import sys
import pytest
import v20_admin_control as admin
from cc import v20_flat_recovery as integrated


class FakeCore:
    ROOT = Path(".")
    BLOCKING_ATTEMPTS = {"PREPARED", "UNKNOWN"}
    RecoveryBlocked = type("RecoveryBlocked", (RuntimeError,), {})

    def __init__(self, marker="OPEN_POSITION_PROTECTION_UNVERIFIED", attempt=None,
                 error=None, after_attempt=None):
        self.marker = marker
        self.attempt = attempt
        self.error = error
        self.after_attempt = after_attempt
        self.calls = []

    def read_attempt(self, root, robot):
        return self.attempt

    def durable_marker(self, root, robot):
        return self.marker

    def profile(self, robot):
        return {"markers": ("OPEN_POSITION_PROTECTION_UNVERIFIED",)}

    def run(self, mode, *, robot):
        self.calls.append((mode, robot))
        self.attempt = self.after_attempt
        if self.after_attempt is not None and self.after_attempt.get("status") in {"PASS", "PREPARED"}:
            self.marker = None
        if self.error:
            raise self.RecoveryBlocked(self.error)


def test_integrated_source_identity_and_shared_profiles(monkeypatch, tmp_path):
    source = Path(__file__).resolve().parents[2] / (
        "V20_TradingSystem_M15/V20-08/v20-08-shallow-flat-recovery.py")
    data = source.read_bytes().replace(b"\r\n", b"\n")
    digest = sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    assert digest == integrated.RECOVERY_BLOB
    canonical = tmp_path / "v20-08-shallow-flat-recovery.py"
    canonical.write_bytes(data)
    monkeypatch.setattr(integrated, "RECOVERY", canonical)
    core = integrated._load()
    assert tuple(core.PROFILES) == admin.ROBOTS
    admin_data = (Path(__file__).resolve().parents[1] / "v20_admin_control.py").read_bytes().replace(b"\r\n", b"\n")
    admin_digest = sha1(b"blob " + str(len(admin_data)).encode() + b"\0" + admin_data).hexdigest()
    assert core.CC_ADMIN_BLOB == admin_digest


@pytest.mark.parametrize("robot", admin.ROBOTS)
def test_every_profile_runs_shared_recovery_once(monkeypatch, robot):
    core = FakeCore(after_attempt={"status": "PASS"})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "_pending", lambda selected: [])
    monkeypatch.setattr(admin, "_dispatch", lambda *args: {"decision": "EXECUTED"})
    import cc.v20_file_gate as file_gate_module
    @contextmanager
    def acquired():
        yield True
    monkeypatch.setattr(file_gate_module, "file_gate", lambda path: acquired())
    answer = admin.submit(robot, "start", admin.confirmation(robot, "start"))
    assert answer["decision"] == "EXECUTED"
    assert core.calls == [("recover", robot)]


@pytest.mark.parametrize("robot", admin.ROBOTS)
def test_every_healthy_profile_is_noop(monkeypatch, robot):
    core = FakeCore(marker=None, attempt={"status": "PASS"})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    assert integrated.recover_before_start(robot) is None
    assert core.calls == []


@pytest.mark.parametrize("robot", admin.ROBOTS)
def test_unsupported_marker_is_refused_without_recover(monkeypatch, robot):
    core = FakeCore(marker="PROTECT3_UNPROTECTED_OR_UNKNOWN")
    monkeypatch.setattr(integrated, "_load", lambda: core)
    answer = integrated.recover_before_start(robot)
    assert answer["decision"] == "REFUSED_PREFLIGHT"
    assert answer["code"] == "cc07_flat_recovery_unsupported_marker"
    assert core.calls == []


@pytest.mark.parametrize("status", ["PREPARED", "UNKNOWN"])
def test_blocking_attempt_is_never_repeated(monkeypatch, status):
    core = FakeCore(attempt={"status": status})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    for _ in range(2):
        answer = integrated.recover_before_start("v20-shallow")
        assert answer["decision"] == "RECOVERY_REQUIRED"
        assert answer["phase"] == "FLAT_RECOVERY_" + status
    assert core.calls == []


def test_unknown_after_run_blocks_repeat_without_reset(monkeypatch):
    core = FakeCore(error="V20_SHALLOW_FLAT_RECOVERY_READBACK_FAILED",
                    after_attempt={"status": "UNKNOWN"})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    answer = integrated.recover_before_start("v20-inside")
    assert answer["decision"] == "RECOVERY_REQUIRED"
    assert answer["phase"] == "FLAT_RECOVERY_UNKNOWN"
    assert integrated.recover_before_start("v20-inside")["decision"] == "RECOVERY_REQUIRED"
    assert core.calls == [("recover", "v20-inside")]


def test_postflight_stale_blocks_every_repeated_cc_action(monkeypatch):
    core = FakeCore(error="V20_SHALLOW_FLAT_RECOVERY_LOCAL_CYCLE_STALE",
                    after_attempt={"status": "PREPARED"})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    def forbidden(*args):
        raise AssertionError("CC_DISPATCH_AFTER_POSTFLIGHT_REFUSAL")
    monkeypatch.setattr(admin, "_dispatch", forbidden)
    for action in ("start", "start", "restart", "recover"):
        answer = admin.submit("v20-obv", action, admin.confirmation("v20-obv", action))
        assert answer["decision"] == "RECOVERY_REQUIRED"
        assert answer["phase"] == "FLAT_RECOVERY_PREPARED"
    assert core.marker is None
    assert core.calls == [("recover", "v20-obv")]


@pytest.mark.parametrize("code", [
    "V20_SHALLOW_FLAT_RECOVERY_FINAM_NOT_FLAT_OR_ZERO_ACTIVE",
    "V20_SHALLOW_FLAT_RECOVERY_HISTORY_CHANGED_DURING_BACKUP",
])
def test_not_flat_and_history_mismatch_prevent_cc_dispatch(monkeypatch, code):
    core = FakeCore(error=code)
    monkeypatch.setattr(integrated, "_load", lambda: core)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    def forbidden(*args):
        raise AssertionError("CC_DISPATCH_AFTER_RECOVERY_REFUSAL")
    monkeypatch.setattr(admin, "_dispatch", forbidden)
    answer = admin.submit("v20-shallow", "start", admin.confirmation("v20-shallow", "start"))
    assert answer == {"decision": "REFUSED_PREFLIGHT", "code": code}
    assert core.calls == [("recover", "v20-shallow")]


@pytest.mark.parametrize("action", ["restart", "recover"])
@pytest.mark.parametrize("status", ["PREPARED", "UNKNOWN"])
def test_legacy_actions_cannot_bypass_blocking_attempt(monkeypatch, action, status):
    core = FakeCore(marker=None, attempt={"status": status})
    monkeypatch.setattr(integrated, "_load", lambda: core)
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    def forbidden(*args):
        raise AssertionError("LEGACY_ACTION_AFTER_BLOCKING_ATTEMPT")
    monkeypatch.setattr(admin, "_dispatch", forbidden)
    answer = admin.submit("v20-shallow", action, admin.confirmation("v20-shallow", action))
    assert answer["decision"] == "RECOVERY_REQUIRED"
    assert answer["phase"] == "FLAT_RECOVERY_" + status
    assert core.calls == []


def test_admin_dynamic_import_does_not_require_panel_sys_path():
    source = Path(__file__).resolve().parents[1] / "v20_admin_control.py"
    code = ("import importlib.util,sys; spec=importlib.util.spec_from_file_location("
            "'isolated_admin',sys.argv[1]); module=importlib.util.module_from_spec(spec);"
            "spec.loader.exec_module(module); print('ISOLATED_ADMIN_IMPORT=PASS')")
    result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(source)],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ISOLATED_ADMIN_IMPORT=PASS"


@pytest.mark.parametrize("robot", admin.ROBOTS)
def test_ordinary_reset_then_start_keeps_single_existing_dispatch(monkeypatch, robot):
    events = []
    monkeypatch.setattr(admin, "admin_ready", lambda: True)
    monkeypatch.setattr(admin, "recover_before_start", lambda selected, allow_recovery=True:
                        events.append(("recover", selected)))
    monkeypatch.setattr(admin, "_pending", lambda selected: [])
    monkeypatch.setattr(admin, "_dispatch", lambda selected, action, typed, pending:
                        {"decision": "EXECUTED", "witness": events.append((action, selected))})
    import cc.v20_file_gate as file_gate_module
    @contextmanager
    def acquired():
        yield True
    monkeypatch.setattr(file_gate_module, "file_gate", lambda path: acquired())
    assert admin.submit(robot, "reset", admin.confirmation(robot, "reset"))["decision"] == "EXECUTED"
    assert events == [("reset", robot)]
    assert admin.submit(robot, "start", admin.confirmation(robot, "start"))["decision"] == "EXECUTED"
    assert events == [("reset", robot), ("recover", robot), ("start", robot)]
