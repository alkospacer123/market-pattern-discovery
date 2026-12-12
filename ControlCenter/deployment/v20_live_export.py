"""CC-02 V20 LIVE readonly one-shot exporter. Run as operator, never Streamlit.

Uses the immutable V20 check-only operator and reads only public cycle/kill
observations. Never reads DPAPI, FINAM, SQLite or sends trading commands.
--publish writes exclusively into an existing CC-owned folder.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

try:
    from deployment.v20_jsonl_history import read_events, valid_cycle_code
except ModuleNotFoundError as error:
    if error.name != "deployment":
        raise
    import runpy
    history = runpy.run_path(str(Path(__file__).with_name("v20_jsonl_history.py")))
    read_events = history["read_events"]
    valid_cycle_code = history["valid_cycle_code"]

ROBOTS = ("v20-shallow", "v20-obv", "v20-inside")
IDS = {name: name.replace("v20-", "V20_").upper() for name in ROBOTS}
ALIASES = {name: name.replace("v20-", "V20-").upper() for name in ROBOTS}
ROOT = Path("C:/V20Lab")
DEST = Path("C:/Control Center/data/v20-readonly")
OPERATOR = ROOT / "pretrade-08/live-08/v20-08-live-operator.ps1"
PIN = "06a855a449420a23c9017528e58acfa4aaaf8282"
BANNER = "NO_ORDER_NO_CANCEL_NO_FINAM_API_NO_SQLITE_OPEN_NO_TASK_MUTATION_NO_REARM=YES"
PASS = {"WAIT_NEXT_M15_OPEN", "NO_FROZEN_SIGNAL", "SESSION_ENTRY_LIMIT_REACHED",
        "BROKER_RECONCILED_PROTECTION_PASS", "BROKER_FLAT_NO_ACTIVE_STOP",
        "STOP_EXECUTED_FLAT", "WEEKEND_NO_NEW_ENTRIES",
        "MOEX_CLOSED_PROTECTED_MONITOR"}
PENDING = {"ENTRY_ACK_NEEDS_FILL_AND_STOP", "ENTRY_ACK_AWAIT_BROKER_FILL",
           "M15_EXIT_WITNESS_PENDING_RETRY",
           "STOP_ACK_NEEDS_BROKER_PROOF", "EXIT_POSTED_AWAIT_BROKER_FLAT",
           "FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT", "STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT",
           "CANCEL_ACK_REQUIRE_BROKER_NO_STOP_CONFIRMATION",
           "R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK",
           "PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP",
           "PROTECT3_QUOTE_GET_FAILED_KEEP_OLD_STOP"}


def safe(path, is_dir=False):
    try:
        info = path.lstat()
        return (stat.S_ISDIR(info.st_mode) if is_dir else stat.S_ISREG(info.st_mode)) and (
            not path.is_symlink() and not (getattr(info, "st_file_attributes", 0) & 0x400))
    except OSError:
        return False


def utc(value):
    if not isinstance(value, str) or len(value) > 48:
        raise ValueError("CC02_BAD_TIMESTAMP")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("CC02_BAD_TIMESTAMP") from error
    if stamp.utcoffset() is None:
        raise ValueError("CC02_NAIVE_TIMESTAMP")
    return stamp.astimezone(timezone.utc)


def check_operator(path=OPERATOR):
    if not safe(path) or path.stat().st_size > 32768:
        raise ValueError("CC02_OPERATOR_UNAVAILABLE")
    raw = path.read_bytes()
    blob = sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    if blob != PIN:
        raise ValueError("CC02_OPERATOR_NOT_PINNED")
    result = subprocess.run(
        ["powershell.exe", "-noprofile", "-noninteractive", "-executionpolicy",
         "bypass", "-file", str(path), "-mode", "check", "-robot", "all"],
        capture_output=True, text=True, errors="replace", timeout=100, check=False)
    # Intentional HALTED gives HEALTH_PARTIAL and exit 1. Fields still contain real facts.
    if result.returncode not in (0, 1) or len(result.stdout) > 32768 or BANNER not in result.stdout:
        raise ValueError("CC02_READONLY_OPERATOR_FAILED")
    return result.stdout


def parse_check(output):
    if not isinstance(output, str) or len(output) > 32768 or BANNER not in output:
        raise ValueError("CC02_BAD_CHECK")
    result = {}
    for robot in ROBOTS:
        prefix = "v20_08_5_" + robot + "_"
        fields = {}
        for line in output.splitlines():
            if line.startswith(prefix) and "=" in line and len(line) < 300:
                key, value = line[len(prefix):].split("=", 1)
                if key in fields:
                    raise ValueError("CC02_DUPLICATE_FIELD")
                fields[key] = value.strip()
        keys = ("task", "switch", "cycle_attempts_logged", "cycle",
                "last_cycle_utc", "healthy")
        if any(key not in fields for key in keys):
            raise ValueError("CC02_MISSING_CHECK_FIELDS")
        task = fields["task"].upper()
        switch = fields["switch"]
        if task not in ("RUNNING", "DISABLED", "READY", "UNKNOWN") or switch not in ("HALTED", "ARMED"):
            raise ValueError("CC02_BAD_TASK_OR_SWITCH")
        if fields["healthy"] not in ("True", "False"):
            raise ValueError("CC02_BAD_HEALTH_FLAG")
        # HALTED stops new entries but still permits PASS/PENDING protection cycles.
        if switch == "HALTED" and fields["healthy"] != "False":
            raise ValueError("CC02_HALTED_NOT_CONSISTENT")
        count = fields["cycle_attempts_logged"]
        if not count.isdecimal() or len(count) > 12 or int(count) < 1:
            raise ValueError("CC02_BAD_CYCLE_COUNT")
        result[robot] = dict(task=task, switch=switch, count=int(count),
                             last=utc(fields["last_cycle_utc"]),
                             healthy=(fields["healthy"] == "True"))
    return result


def classification(state):
    if state in PASS:
        return "PASS"
    if state in PENDING:
        return "PENDING"
    if state == "HALTED_NO_NEW_ENTRIES":
        return "HALTED"
    if state.startswith(("HALT_", "FAULT_", "FINAM_")):
        return "FAULT"
    return "UNKNOWN"


def digest(payload):
    document = {key: value for key, value in payload.items() if key != "payload_sha256"}
    return sha256(json.dumps(document, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("utf-8")).hexdigest()


def events_from_log(path, robot, count_at_check, last_at_check):
    try:
        events = read_events(path, "live-m15", robot, count_at_check, last_at_check)
    except (OSError, ValueError) as error:
        reason = str(error)
        legacy = {
            "JSONL_IDENTITY_INVALID": "CC02_LOG_IDENTITY_MISMATCH",
            "JSONL_LOG_ROLLBACK": "CC02_LOG_ROLLBACK",
            "JSONL_LOG_TIME_ROLLBACK": "CC02_LOG_TIME_ROLLBACK",
            "JSONL_RECORD_INVALID": "CC02_BAD_CYCLE_JSON",
            "JSONL_CYCLE_CODE_INVALID": "CC02_CYCLE_CODE_INVALID",
            "JSONL_TIME_ORDER": "CC02_CYCLE_TIME_ORDER",
        }.get(reason, "CC02_LOG_HISTORY_UNTRUSTED")
        raise ValueError(legacy) from error
    for event in events:
        event["result"] = classification(event["code"])
    return events


def payload(robot, proof, events, observed):
    observed = observed.astimezone(timezone.utc)
    if not events or utc(events[-1]["at"]) > observed:
        raise ValueError("CC02_INVALID_OBSERVATION")
    # Permission, worker health and broker truth remain separate observations.
    latest = events[-1]["result"]
    known_halted = latest in ("PASS", "PENDING", "HALTED")
    engine = ("FAULT" if latest == "FAULT" else
              "HALTED" if proof["switch"] == "HALTED" and known_halted else
              "UNKNOWN")
    result = dict(
        schema_id="cc.v20.readonly.v1", robot_id=IDS[robot],
        account_alias=ALIASES[robot], observed_at=observed.isoformat(),
        heartbeat_at=events[-1]["at"], engine_state=engine,
        task_state=proof["task"], kill_switch=proof["switch"],
        cycle=events[-1]["cycle"], positions_local=None, stops_local=None,
        unresolved_local=None,
        last_error_code=(events[-1]["code"] if events[-1]["result"] == "FAULT" else "NONE"),
        events=events)
    result["payload_sha256"] = digest(result)
    return result


def collect(root, proofs, now=None):
    result = {}
    for robot in ROBOTS:
        home = root / "robots" / robot[4:]
        logs, safety = home / "logs", home / "safety"
        if any(not safe(path, True) for path in (root, root / "robots", home, logs, safety)):
            raise ValueError("CC02_V20_PATH_NOT_TRUSTED")
        switch_file = safety / "stage8-trading-kill-switch.json"
        if not safe(switch_file) or switch_file.stat().st_size > 4096:
            raise ValueError("CC02_SWITCH_NOT_TRUSTED")
        switch = json.loads(switch_file.read_text(encoding="utf-8"))
        if type(switch) is not dict or switch.get("state") != proofs[robot]["switch"]:
            raise ValueError("CC02_SWITCH_CHANGED")
        events = events_from_log(logs / "live-m15.jsonl", robot,
                                 proofs[robot]["count"], proofs[robot]["last"])
        result[robot] = (proofs[robot], events)
    observed = now or datetime.now(timezone.utc)
    return {robot: payload(robot, proof, events, observed)
            for robot, (proof, events) in result.items()}


def _set_snapshot_owner(path):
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
            raise OSError("CC02_RESTORE_PRIVILEGE_UNAVAILABLE")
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


def _assign_snapshot_owner(path):
    try:
        _set_snapshot_owner(path)
    except OSError as error:
        raise ValueError("CC02_SNAPSHOT_OWNER_NOT_ASSIGNED") from error


def publish(reports, root):
    if not safe(root, True):
        raise ValueError("CC02_CC_FOLDER_NOT_PROVISIONED")
    for robot, report in reports.items():
        destination = root / (robot + ".json")
        if destination.is_symlink():
            raise ValueError("CC02_CC_SYMLINK")
        data = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("utf-8")
        if len(data) > 32768:
            raise ValueError("CC02_CC_PAYLOAD_OVERSIZE")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=root, delete=False,
                                             prefix=".cc02-", suffix=".tmp") as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            _assign_snapshot_owner(temporary)
            os.replace(temporary, destination)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args(argv)
    if os.name != "nt":
        raise SystemExit("CC02_INTEL_WINDOWS_ONLY")
    proof = parse_check(check_operator())
    reports = collect(ROOT, proof)
    if args.publish:
        publish(reports, DEST)
    for robot, report in reports.items():
        print("cc02_" + robot + "=" + report["engine_state"] +
              " task=" + report["task_state"] + " switch=" + report["kill_switch"] +
              " cycles=" + str(report["cycle"]) + " events=" + str(len(report["events"])))
    print("cc02_export=" + ("PUBLISHED_CC_OWNED" if args.publish else "PREVIEW_NO_WRITE"))
    print("cc02_no_finam_no_task_mutation_no_arm=YES")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as error:
        reason = str(error)
        if re.fullmatch(r"CC02_[A-Z0-9_]{2,80}", reason):
            print("cc02_error=" + reason, flush=True)
            raise SystemExit(1) from None
        raise
