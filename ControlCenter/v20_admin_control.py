"""CC-07 admin-only V20 GUI adapter; stock operator retains trading authority.

Explicitly chosen single-account Intel deployment. The Streamlit process must
already be an elevated, locally bound administrator; no Windows identity,
FINAM token, V20 source or Task is edited by this module. Never auto-run.
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha1
import json
import os
from pathlib import Path
import re
import secrets
import subprocess

ROBOTS = ("v20-shallow", "v20-obv", "v20-inside")
ACTIONS = ("start", "pause", "reset", "stop", "restart", "recover")
OPERATOR = Path(r"C:\Control Center\cc07-operator\cc07-v20-operator.ps1")
OPERATOR_BLOB = "42d0ec6407d1b5aca4d66a65972cdc493acba5d3"
RELEASE = Path(r"C:\Control Center\data\private\cc07-v20-release.json")
GATEWAY_POLICY = Path(r"C:\Control Center\data\private\cc07-gateway-policy.json")
HEX = re.compile(r"[a-f0-9]{32}\Z")
SID = re.compile(r"S-[0-9]+(?:-[0-9]+)+\Z")

# These exact CC-07 codes are emitted only before any stock V20 action.
# Never label an unknown child failure as a safe preflight refusal.
RECOVER_PREFLIGHT_CODES = (
    "cc07_recovery_switch_not_halted",
    "cc07_recovery_stock_check_untrusted",
    "cc07_recovery_requires_halted_or_failed_cycle",
    "cc07_recovery_age_unknown",
    "cc07_recovery_code_missing",
    "cc07_recovery_halt_code_untrusted",
    "cc07_recovery_cycle_stale",
    "cc07_recovery_error_code_untrusted",
    "cc07_recovery_not_required",
)


def recover_before_start(robot, allow_recovery=True):
    from cc.v20_flat_recovery import recover_before_start as integrated
    return integrated(robot, allow_recovery=allow_recovery)


def confirmation(robot, action):
    if robot not in ROBOTS or action not in ACTIONS:
        raise ValueError("CC07_ACTION_INVALID")
    return "cc07 " + action + " " + robot


def _private_folder(name):
    parent = RELEASE.parent
    if not parent.is_dir() or parent.is_symlink():
        raise ValueError("CC07_PRIVATE_UNAVAILABLE")
    folder = parent / name
    folder.mkdir(exist_ok=True)
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("CC07_PRIVATE_FOLDER_INVALID")
    return folder


def _request_file(request_id):
    if type(request_id) is not str or not HEX.fullmatch(request_id):
        raise ValueError("CC07_REQUEST_ID_INVALID")
    return _private_folder("cc07-requests") / (request_id + ".jsonl")


def _request_event(request_id, phase, **fields):
    path = _request_file(request_id)
    row = dict(schema="cc.v20.command-journal.v1", request_id=request_id,
               utc=datetime.now(timezone.utc).isoformat(), phase=phase, **fields)
    data = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(data) > 2048:
        raise ValueError("CC07_REQUEST_JOURNAL_EVENT_SIZE")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    try:
        if os.write(fd, data) != len(data):
            raise OSError("CC07_REQUEST_JOURNAL_SHORT_WRITE")
        os.fsync(fd)
    finally:
        os.close(fd)


def _request_events(request_id):
    path = _request_file(request_id)
    if not path.exists():
        return []
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("CC07_REQUEST_JOURNAL_INVALID")
    events = []
    with path.open("r", encoding="ascii") as stream:
        for raw in stream:
            row = json.loads(raw)
            if (type(row) is not dict
                    or row.get("schema") != "cc.v20.command-journal.v1"
                    or row.get("request_id") != request_id
                    or type(row.get("phase")) is not str):
                raise ValueError("CC07_REQUEST_JOURNAL_RECORD_INVALID")
            events.append(row)
    if len(events) > 24:
        raise ValueError("CC07_REQUEST_JOURNAL_TOO_LARGE")
    return events


def _approval_path(request_id):
    return _request_file(request_id).with_suffix(".release.json")


def _release_request(path=None):
    path = path or RELEASE
    if path.is_symlink():
        raise ValueError("CC07_RELEASE_RECOVERY_INVALID")
    if not path.exists():
        return None
    if path.stat().st_size > 1024:
        raise ValueError("CC07_RELEASE_RECOVERY_INVALID")
    row = json.loads(path.read_text(encoding="ascii"))
    request_id = row.get("request_id") if type(row) is dict else None
    if type(request_id) is not str or not HEX.fullmatch(request_id):
        raise ValueError("CC07_RELEASE_RECOVERY_INVALID")
    return row


def _pending(robot=None):
    """Old CC-07 approvals and new individual approvals share the existing journal."""
    folder = _private_folder("cc07-requests")
    approvals = {}
    for path in [RELEASE, *folder.glob("*.release.json")]:
        row = _release_request(path)
        if row is None:
            continue
        key = row["request_id"]
        if key in approvals or path not in (RELEASE, _approval_path(key)):
            raise ValueError("CC07_RELEASE_RECOVERY_INVALID")
        approvals[key] = row
    ids = {p.stem for p in folder.glob("*.jsonl")} | approvals.keys()
    for key in sorted(ids):
        events = _request_events(key)
        approval = approvals.get(key)
        finished = next((e.get("decision") for e in reversed(events) if e["phase"] == "finished"), None)
        if not approval and (any(e["phase"] == "resolved" for e in events)
                             or finished in {"EXECUTED", "ALREADY_HALTED", "REFUSED_PREFLIGHT"}):
            continue
        prepared = next((e for e in events if e["phase"] == "prepared"), None) or approval or {}
        owner, action = prepared.get("robot"), prepared.get("action")
        if approval and (approval.get("robot"), approval.get("action")) != (owner, action):
            raise ValueError("CC07_RELEASE_RECOVERY_MISMATCH")
        # Never route a damaged or unidentified release to an arbitrary robot.
        if owner in ROBOTS and robot is not None and owner != robot:
            continue
        phase = finished or ("INTERRUPTED" if events else "RELEASE_RECOVERY_REQUIRED")
        # A lost P3 acknowledgement may follow a committed V20 transaction.
        # Require explicit reconciliation even if a later local cycle is clean.
        if ((approval and ("p3_case" in approval or "p3_verdict" in approval))
                or any(str(e.get("code", "")).startswith("cc07_p3_") for e in events)):
            phase = "P3_REVIEW"
        yield {"request_id": key, "phase": phase, "robot": owner, "action": action,
               "uncertain": (not events or any(e["phase"] == "dispatched" for e in events))
                            and finished not in ("EXECUTED", "ALREADY_HALTED", "REFUSED_PREFLIGHT")}


def recovery_status(robot=None):
    """Without a robot the installer still checks the entire fleet."""
    first = next(_pending(robot), None)
    if first is None:
        return {"decision": "RECOVERY_CLEAR"}
    return {"decision": "RECOVERY_REQUIRED", "request_id": first["request_id"], "phase": first["phase"]}


def _archive_release(request_id):
    source = _approval_path(request_id)
    if not source.exists():
        source = RELEASE
        legacy = _release_request()
        if not legacy or legacy["request_id"] != request_id:
            return
    if _release_request(source)["request_id"] != request_id:
        raise ValueError("CC07_RELEASE_RECOVERY_ID_MISMATCH")
    destination = _private_folder("cc07-release-history") / (request_id + ".json")
    if destination.exists() or destination.is_symlink():
        raise ValueError("CC07_RELEASE_HISTORY_EXISTS")
    os.rename(source, destination)


def resolve_recovery(request_id, typed):
    """Archive evidence only after explicit independent operator reconciliation.

    This never dispatches the old action or creates ARM/Task/broker authority.
    """
    if not admin_ready():
        return {"decision": "REFUSED_ADMIN_OPERATOR_NOT_READY"}
    status = recovery_status()
    if status["decision"] == "RECOVERY_CLEAR":
        return {"decision": "ALREADY_RESOLVED", "request_id": request_id}
    if status.get("request_id") != request_id:
        return {"decision": "REFUSED_RECOVERY_ORDER", "request_id": request_id}
    release = _release_request(_approval_path(request_id)) or _release_request()
    events = _request_events(request_id)
    prepared = next((row for row in events if row["phase"] == "prepared"), None)
    if prepared is None and type(release) is dict and release.get("request_id") == request_id:
        prepared = release
    if type(prepared) is not dict:
        return {"decision": "REFUSED_RECOVERY_IDENTITY"}
    robot, action = prepared.get("robot"), prepared.get("action")
    if robot not in ROBOTS or action not in ACTIONS:
        return {"decision": "REFUSED_RECOVERY_IDENTITY"}
    expected = "cc07 resolve " + robot + " " + action + " " + request_id
    if typed != expected:
        return {"decision": "REFUSED_CONFIRMATION", "request_id": request_id}
    _archive_release(request_id)
    _request_event(request_id, "resolved", robot=robot, action=action,
                   resolution="OPERATOR_TASK_SWITCH_AUDIT_AND_BROKER_RECONCILED_NO_RETRY")
    return {"decision": "RECONCILED_NO_RETRY", "request_id": request_id}


def _environment():
    if os.name != "nt" or os.environ.get("COMPUTERNAME", "").upper() != "URIU-PC":
        return False
    try:
        import ctypes
        if not ctypes.windll.shell32.IsUserAnAdmin():
            return False
        if not OPERATOR.is_file() or OPERATOR.is_symlink():
            return False
        b = OPERATOR.read_bytes()
        if not 1000 < len(b) < 32768:
            return False
        if sha1(b"blob " + str(len(b)).encode("ascii") + b"\0" + b).hexdigest() != OPERATOR_BLOB:
            return False
        # Do not run two control channels simultaneously.
        policy = json.loads(GATEWAY_POLICY.read_text(encoding="utf-8"))
        return policy.get("approved") is False
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return False


def admin_ready():
    """Read-only, fail-closed readiness of the installed stock authority."""
    return _environment()


def _actor_sid():
    result = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                            capture_output=True, text=True, timeout=10,
                            check=False)
    if result.returncode != 0:
        raise ValueError("CC07_ACTOR_UNAVAILABLE")
    rows = list(csv.reader(result.stdout.splitlines()))
    if len(rows) != 1 or len(rows[0]) != 2 or SID.fullmatch(rows[0][1]) is None:
        raise ValueError("CC07_ACTOR_SID_INVALID")
    return rows[0][1]


def _set_release_owner(path):
    import ctypes
    from ctypes import wintypes
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    class LUID(ctypes.Structure):
        _fields_ = (("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG))
    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = (("Luid", LUID), ("Attributes", wintypes.DWORD))
    class TOKEN_PRIVILEGES(ctypes.Structure):
        _fields_ = (("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1))
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [wintypes.LPVOID]
    kernel.LocalFree.restype = wintypes.LPVOID
    advapi.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.LPVOID)]
    advapi.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.OpenProcessToken.restype = wintypes.BOOL
    advapi.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
    advapi.LookupPrivilegeValueW.restype = wintypes.BOOL
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(TOKEN_PRIVILEGES), wintypes.DWORD, ctypes.POINTER(TOKEN_PRIVILEGES), ctypes.POINTER(wintypes.DWORD)]
    advapi.AdjustTokenPrivileges.restype = wintypes.BOOL
    advapi.SetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID]
    advapi.SetNamedSecurityInfoW.restype = wintypes.DWORD
    token = wintypes.HANDLE()
    sid = wintypes.LPVOID()
    opened = False
    try:
        if not advapi.ConvertStringSidToSidW("S-1-5-32-544", ctypes.byref(sid)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0028, ctypes.byref(token)):
            raise ctypes.WinError(ctypes.get_last_error())
        opened = True
        luid = LUID()
        if not advapi.LookupPrivilegeValueW(None, "SeRestorePrivilege", ctypes.byref(luid)):
            raise ctypes.WinError(ctypes.get_last_error())
        enabled = TOKEN_PRIVILEGES(1, (LUID_AND_ATTRIBUTES * 1)((luid, 0x2)))
        previous = TOKEN_PRIVILEGES()
        returned = wintypes.DWORD()
        ctypes.set_last_error(0)
        if not advapi.AdjustTokenPrivileges(token, False, ctypes.byref(enabled), ctypes.sizeof(previous), ctypes.byref(previous), ctypes.byref(returned)):
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error() == 1300:
            raise OSError("CC07_RESTORE_PRIVILEGE_UNAVAILABLE")
        try:
            result = advapi.SetNamedSecurityInfoW(str(path), 1, 0x1, sid, None, None, None)
            if result != 0:
                raise ctypes.WinError(result)
        finally:
            if not advapi.AdjustTokenPrivileges(token, False, ctypes.byref(previous), 0, None, None):
                raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if opened:
            kernel.CloseHandle(token)
        if sid:
            kernel.LocalFree(sid)


def _release(robot, action, request_id, actor_sid, *, reconcile=False):
    path = _approval_path(request_id)
    if not RELEASE.parent.is_dir() or RELEASE.parent.is_symlink():
        raise ValueError("CC07_PRIVATE_UNAVAILABLE")
    now = datetime.now(timezone.utc)
    row = {
        "schema": "cc.v20.release.v1", "approved": True,
        "robot": robot, "action": action, "request_id": request_id,
        "actor_sid": actor_sid, "issued_utc": now.isoformat(),
        "expires_utc": (now + timedelta(seconds=90)).isoformat(),
    }
    if reconcile:
        row["reconcile"] = True
    data = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(data) > 1024:
        raise ValueError("CC07_RELEASE_SIZE")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        _set_release_owner(str(path))
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def submit(robot, action, typed):
    """One confirmed request; ambiguous outcomes remain durable across restart."""
    if type(robot) is not str or robot not in ROBOTS:
        return {"decision": "REFUSED_INVALID_ROBOT"}
    if type(action) is not str or action not in ACTIONS:
        return {"decision": "REFUSED_INVALID_ACTION"}
    if type(typed) is not str or typed != confirmation(robot, action):
        return {"decision": "REFUSED_CONFIRMATION"}
    if not admin_ready():
        return {"decision": "REFUSED_ADMIN_OPERATOR_NOT_READY"}
    if action in {"start", "restart", "recover"}:
        recovery = recover_before_start(robot, allow_recovery=action == "start")
        if recovery is not None:
            return recovery
    from cc.v20_file_gate import file_gate
    try:
        # Cover the interval before the child takes the controller mutex as well.
        with file_gate(RELEASE.parent / "cc09-submit.lock") as acquired:
            if not acquired:
                return {"decision": "BUSY"}
            pending = list(_pending(robot))
            for row in pending:
                if row["phase"] == "P3_REVIEW":
                    return {"decision": "RECOVERY_REQUIRED", "phase": row["phase"],
                            "request_id": row["request_id"]}
            if pending and (action != "reset" or any(
                    r["robot"] != robot or r["action"] not in ACTIONS for r in pending)):
                return {"decision": "RECOVERY_REQUIRED", "phase": pending[0]["phase"],
                        "request_id": pending[0]["request_id"]}
            return _dispatch(robot, action, typed, pending)
    except (OSError, ValueError, TypeError, KeyError):
        return {"decision": "RECOVERY_REQUIRED", "phase": "DURABLE_STATE_UNTRUSTED"}


def _dispatch(robot, action, typed, pending):
    request_id = secrets.token_hex(16)
    if not HEX.fullmatch(request_id) or _request_file(request_id).exists() or _approval_path(request_id).exists():
        return {"decision": "REFUSED_REQUEST_ID"}
    release_created = False
    dispatched = False
    outcome = {"decision": "FAILED_UNKNOWN", "request_id": request_id}
    try:
        _request_event(request_id, "prepared", robot=robot, action=action)
        if action != "pause":
            _release(robot, action, request_id, _actor_sid(),
                     reconcile=any(r["uncertain"] for r in pending))
            release_created = True
            _request_event(request_id, "release_created", robot=robot, action=action)
        args = ["powershell.exe", "-noprofile", "-executionpolicy", "bypass",
                "-file", str(OPERATOR), "-mode", "execute",
                "-robot", robot, "-action", action, "-requestid", request_id]
        _request_event(request_id, "dispatched", robot=robot, action=action)
        dispatched = True
        result = subprocess.run(
            args, input=typed + " " + request_id + "\n",
            text=True, capture_output=True, timeout=180, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        lines = result.stdout.splitlines()
        markers = [line for line in lines if line.startswith("cc07_result=")]
        p3 = [line for line in lines if line.startswith("cc09_p3=")]
        permit = _release_request(_approval_path(request_id)) if action == "reset" else None
        if p3 or (permit and ("p3_case" in permit or "p3_verdict" in permit)):
            # An incomplete or contradictory P3 receipt cannot become an ordinary reset.
            outcome.update(protect3=True, code="cc07_p3_result")
            if (action == "reset" and permit and permit.get("robot") == robot
                    and permit.get("approved") is True and permit.get("schema") == "cc.v20.release.v1"
                    and permit.get("action") == "reset" and permit["request_id"] == request_id
                    and permit.get("p3_verdict") == "CHECK_TERMINAL" and not permit.get("reconcile")
                    and re.fullmatch("[0-9a-f]{64}", permit.get("p3_case", ""))
                    and result.returncode == 0 and p3 == ["cc09_p3=restored_" + request_id]
                    and markers == ["cc07_result=verified_reset"]
                    and [s for s in lines if s.startswith("cc09_state=")] == ["cc09_state=RUNNING_HALTED"]
                    and not any(s.startswith("cc09_refused=") for s in lines)):
                outcome.pop("code")
                outcome.update(decision="EXECUTED", state="RUNNING_HALTED")
            elif len(p3) == 1 and result.returncode != 0:
                reason = re.fullmatch("cc09_p3=unknown_" + request_id + ":(cc07_p3_[a-z0-9_]{1,60})", p3[0])
                if reason:
                    outcome["code"] = reason[1]
        elif result.returncode == 0 and markers == ["cc07_result=verified_" + action]:
            if action == "reset":
                states = [line for line in lines if line.startswith("cc09_state=")]
                if permit and states in (["cc09_state=READY_HALTED"], ["cc09_state=RUNNING_HALTED"]):
                    outcome.update(decision="EXECUTED", state=states[0].split("=")[1])
            else:
                outcome["decision"] = "EXECUTED"
        elif (result.returncode == 0 and action == "pause"
              and markers == ["cc07_result=already_halted_no_change"]):
            outcome["decision"] = "ALREADY_HALTED"
        elif result.returncode == 3 and not markers:
            # Only the pinned controller emits this nonce-bound marker BEFORE its first write.
            prefix = "cc09_refused=" + request_id + ":"
            refusals = [line[len(prefix):] for line in lines if line.startswith(prefix)]
            if len(refusals) == 1 and re.fullmatch("cc07_[a-z0-9_]+", refusals[0]):
                outcome.update(decision="REFUSED_PREFLIGHT", code=refusals[0])
        elif action == "recover" and result.returncode != 0 and not markers:
            code = (getattr(result, "stderr", "") or "").strip()
            if code in RECOVER_PREFLIGHT_CODES:
                outcome.update(decision="REFUSED_PREFLIGHT", code=code)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        outcome = {"decision": "FAILED_UNKNOWN" if dispatched else "REFUSED_PREFLIGHT",
                   "request_id": request_id}
    try:
        if action == "reset" and outcome["decision"] == "EXECUTED":
            for previous in pending:
                old_id = previous["request_id"]
                _archive_release(old_id)
                _request_event(old_id, "resolved", robot=robot, action=previous["action"],
                               resolution="VERIFIED_HALTED_NO_RETRY", reset_id=request_id)
        _request_event(request_id, "finished", robot=robot, action=action,
                       decision=outcome["decision"],
                       **({"code": outcome["code"]} if outcome.get("protect3") and "code" in outcome else {}))
        if release_created and outcome["decision"] != "FAILED_UNKNOWN":
            _archive_release(request_id)
    except (OSError, ValueError, TypeError, KeyError):
        outcome = {"decision": "FAILED_UNKNOWN", "request_id": request_id}
    return outcome
