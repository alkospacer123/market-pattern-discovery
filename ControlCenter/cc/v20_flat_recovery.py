"""CC START integration for the single profile-driven V20 flat recovery core."""
from hashlib import sha1
import importlib.util
from pathlib import Path
import re

RECOVERY = Path(r"C:\V20Lab\pretrade-08\live-08\v20-08-shallow-flat-recovery.py")
RECOVERY_BLOB = "e4934a4b502b757d1b57e8f29d86febf012d2d5c"


def _load():
    if not RECOVERY.is_file() or RECOVERY.is_symlink():
        raise ValueError("CC_FLAT_RECOVERY_PATH_INVALID")
    data = RECOVERY.read_bytes()
    digest = sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
    if digest != RECOVERY_BLOB:
        raise ValueError("CC_FLAT_RECOVERY_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("v20_integrated_flat_recovery", RECOVERY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _blocked(phase, code):
    return {"decision": "RECOVERY_REQUIRED", "phase": phase, "code": code}


def recover_before_start(robot, allow_recovery=True):
    try:
        core = _load()
        attempt = core.read_attempt(core.ROOT, robot)
    except Exception:
        return _blocked("FLAT_RECOVERY_ATTEMPT_UNKNOWN", "cc07_flat_recovery_attempt_untrusted")
    if attempt is not None and attempt.get("status") in core.BLOCKING_ATTEMPTS:
        return _blocked("FLAT_RECOVERY_" + attempt["status"], "cc07_flat_recovery_outcome_unknown")
    if not allow_recovery:
        return None
    try:
        marker = core.durable_marker(core.ROOT, robot)
    except Exception:
        return {"decision": "REFUSED_PREFLIGHT", "code": "cc07_flat_recovery_probe_failed"}
    if marker is None:
        return None
    if marker not in core.profile(robot)["markers"]:
        return {"decision": "REFUSED_PREFLIGHT", "code": "cc07_flat_recovery_unsupported_marker"}
    try:
        core.run("recover", robot=robot)
        return None
    except BaseException as exc:
        code = str(exc) if isinstance(exc, core.RecoveryBlocked) and re.fullmatch(
            r"V20_SHALLOW_FLAT_RECOVERY_[A-Z0-9_]+", str(exc)) else "cc07_flat_recovery_failed"
        try:
            attempt = core.read_attempt(core.ROOT, robot)
        except Exception:
            return _blocked("FLAT_RECOVERY_ATTEMPT_UNKNOWN", "cc07_flat_recovery_attempt_untrusted")
        if attempt is not None and attempt.get("status") in core.BLOCKING_ATTEMPTS:
            return _blocked("FLAT_RECOVERY_" + attempt["status"], "cc07_flat_recovery_outcome_unknown")
        return {"decision": "REFUSED_PREFLIGHT", "code": code}
