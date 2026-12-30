"""Verify or recover one closed OPEN_POSITION_PROTECTION_UNVERIFIED case.

One profile-driven tool serves Shallow, OBV and Inside without changing LIVE
runtime, Tasks, switches, orders or another robot. The worker remains
Running/HALTED. SQLite EXCLUSIVE serializes the one-marker write without
stopping that worker. A separate attempt receipt blocks every repeat after an
unknown recovery outcome without adding recovery history to the trading database.
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

sys.dont_write_bytecode = True

ROOT = Path(r"C:\V20Lab")
HOST = "URIU-PC"
ROBOT = "v20-shallow"
STRATEGY = "SHALLOW_PULLBACK"
SCHEMA = "v20.h1_state_store.real_intents.v1"
MODE = "V20_PRETRADE_UNAUTHORIZED"
ENTRY_MODE = "PRETRADE_NOT_AUTHORIZED"
MARKER = "OPEN_POSITION_PROTECTION_UNVERIFIED"
PROFILES = {
    "v20-shallow": {"instance": "shallow", "strategy": "SHALLOW_PULLBACK", "markers": (MARKER,),
                    "attempt_schema": "v20.shallow.flat_recovery_attempt.v1"},
    "v20-obv": {"instance": "obv", "strategy": "OBV_PRESSURE", "markers": (MARKER,),
                "attempt_schema": "v20.flat_recovery_attempt.v1"},
    "v20-inside": {"instance": "inside", "strategy": "INSIDE_DAY_RELEASE", "markers": (MARKER,),
                   "attempt_schema": "v20.flat_recovery_attempt.v1"},
}
EXPECTED_SOURCE = "dd55f201b3e9a92ce5fa3f927289f5a5ef89366d"
TERMINAL = {"CANCELLED", "REJECTED", "CLOSED", "RECONCILED"}
RUNTIME_BLOBS = {
    "finam_live.py": "d922ed590c0e018d1d4e3f6ac8c1d5ef6c62bcfa",
    "finam_execution.py": "6e6443369f90686d98ebedb8d36d49022e0f100c",
    "r070_linked_sltp.py": "1dd1c06c603b9b644f22f8699ffe2e3160b5f4fb",
}
LAUNCHER_BLOB = "5918df5b256313c2a312d38fb389ff665fff9668"
OPERATOR_BLOB = "06a855a449420a23c9017528e58acfa4aaaf8282"
CC_ADMIN_BLOB = "6fdd2c62f629c7ead2915958e394e47711f5caf1"
CC_CONTROLLER_BLOB = "42d0ec6407d1b5aca4d66a65972cdc493acba5d3"
CC_FILE_GATE_BLOB = "2be17b045b24294f79c8c9d293568a46a36d2c1f"
H1_STATE_BLOB = "4f12e1cb61eccb0b14c1efb9ff0cdf2532a7b22b"
CLEANUPS = {"STOP_EXECUTED_FINAM_FLAT", "BROKER_FLAT_NO_ACTIVE_STOP",
            "PREPOST_ABORT_NO_FINAM_ORDER"}
ATTEMPT_STATUSES = {"PREPARED", "PASS", "REFUSED_NO_WRITE", "UNKNOWN"}
BLOCKING_ATTEMPTS = {"PREPARED", "UNKNOWN"}


class RecoveryBlocked(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise RecoveryBlocked("V20_SHALLOW_FLAT_RECOVERY_" + reason)


def profile(robot):
    require(type(robot) is str and robot in PROFILES, "PROFILE_UNSUPPORTED")
    return PROFILES[robot]


def paths(root, robot=ROBOT):
    root = Path(root)
    config = profile(robot)
    instance = root / "robots" / config["instance"]
    stage = root / "pretrade-08" / "live-08"
    cc = Path(r"C:\Control Center") if root == ROOT else root / "control-center"
    cc_admin = cc / "v20-preview-d80f2446" / "v20_admin_control.py"
    return {
        "db": instance / "state" / "v20-real-intents.sqlite3",
        "log": instance / "logs" / "live-m15.jsonl",
        "switch": instance / "safety" / "stage8-trading-kill-switch.json",
        "lock": instance / "v20-instance.lock",
        "attempt": instance / "state" / (config["instance"] + "-flat-recovery-attempt.json"),
        "prepared": stage / "LIVE_PREPARED.json",
        "launcher": stage / "v20-08-live-launch.ps1",
        "operator": stage / "v20-08-live-operator.ps1",
        "runtime": root / "pretrade-08" / "live-runtime-08" / "V20_TradingSystem_M15" / "v20_runtime",
        "cc_admin": cc_admin,
        "cc_controller": cc / "cc07-operator" / "cc07-v20-operator.ps1",
        "cc_private": cc / "data" / "private",
        "cc_requests": cc / "data" / "private" / "cc07-requests",
        "cc_submit_lock": cc / "data" / "private" / "cc09-submit.lock",
        "cc_file_gate": cc_admin.parent / "cc" / "v20_file_gate.py",
        "h1_state": root / "source-raw" / "TradingSystemLab" / "stage8_robot" / "state.py",
    }


def command(runner, args, *, timeout=30, allowed_exit=0, include_stderr=False):
    try:
        result = runner(list(args), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RecoveryBlocked("V20_SHALLOW_FLAT_RECOVERY_COMMAND_UNAVAILABLE") from exc
    require(result.returncode == allowed_exit, "COMMAND_FAILED")
    output = result.stdout or ""
    if include_stderr:
        output += result.stderr or ""
    return output


def installed_identity(root, runner, robot=ROBOT):
    p = paths(root, robot)
    files = [(p["runtime"] / name, blob) for name, blob in RUNTIME_BLOBS.items()]
    files.extend(((p["launcher"], LAUNCHER_BLOB), (p["operator"], OPERATOR_BLOB),
                  (p["cc_admin"], CC_ADMIN_BLOB), (p["cc_controller"], CC_CONTROLLER_BLOB),
                  (p["cc_file_gate"], CC_FILE_GATE_BLOB), (p["h1_state"], H1_STATE_BLOB)))
    for path, blob in files:
        require(path.is_file() and not path.is_symlink(), "INSTALLED_PATH_INVALID")
        actual = command(runner, ["git.exe", "hash-object", "--no-filters", "--", str(path)],
                         timeout=15).strip().lower()
        require(actual == blob, "INSTALLED_IDENTITY_MISMATCH")
    for key in ("db", "log", "switch", "lock", "prepared"):
        path = p[key]
        require(path.is_file() and not path.is_symlink(), "REQUIRED_PATH_INVALID")


def prepared_scope(root, robot=ROBOT):
    path = paths(root, robot)["prepared"]
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and value.get("schema") == "v20.08.4.live_prepared.v1"
            and value.get("source_commit") == EXPECTED_SOURCE
            and value.get("status") == "PASS_3_OF_3_OFFLINE_PREPARED", "PREPARED_SOURCE_INVALID")
    rows = [row for row in value.get("robots", []) if row.get("robot") == robot]
    require(len(rows) == 1 and re.fullmatch(r"[0-9a-f]{64}", rows[0].get("account_sha256", "")),
            "ACCOUNT_SCOPE_INVALID")
    return rows[0]["account_sha256"]


def switch_halted(root, robot=ROBOT):
    value = json.loads(paths(root, robot)["switch"].read_text(encoding="utf-8-sig"))
    require(isinstance(value, dict) and value.get("state") == "HALTED", "SWITCH_NOT_HALTED")


def launcher_verify(root, runner, robot=ROBOT):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root, robot)["launcher"]),
                             "-mode", "verify", "-robot", robot])
    require("v20_08_4_" + robot + "=PASS_VERIFY_NO_FINAM" in output, "LAUNCHER_VERIFY_FAILED")


def local_halted_proof(root, runner, robot=ROBOT):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root, robot)["operator"]),
                             "-mode", "check", "-robot", robot], allowed_exit=1,
                            include_stderr=True)
    lines = output.splitlines()
    prefix = "v20_08_5_" + robot + "_"
    expected = {
        "task": "Running", "switch": "HALTED", "cycle": "HALTED",
        "cycle_code": "HALTED_NO_NEW_ENTRIES", "healthy": "False",
    }
    for key, value in expected.items():
        require(lines.count(prefix + key + "=" + value) == 1, "LOCAL_" + key.upper() + "_UNTRUSTED")
    age = [line for line in lines if line.startswith(prefix + "age_seconds=")]
    require(len(age) == 1 and re.fullmatch(r".*=-?[0-9]+", age[0]) is not None,
            "LOCAL_CYCLE_AGE_UNKNOWN")
    seconds = int(age[0].rsplit("=", 1)[1])
    require(-5 <= seconds <= 60, "LOCAL_CYCLE_STALE")
    require(lines.count("NO_ORDER_NO_CANCEL_NO_FINAM_API_NO_SQLITE_OPEN_NO_TASK_MUTATION_NO_REARM=YES") == 1,
            "LOCAL_READONLY_BANNER_MISSING")
    require("V20_08_5_HEALTH_PARTIAL" in output, "LOCAL_EXPECTED_PARTIAL_MISSING")


def broker_flat(root, runner, robot=ROBOT):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root, robot)["launcher"]),
                             "-mode", "readonly", "-robot", robot], timeout=90)
    lines = set(output.splitlines())
    for exact in ("v20_08_4_readonly=" + robot + " ACCOUNT_BOUND",
                  "v20_08_4_positions=0", "v20_08_4_active_orders=0",
                  "v20_08_4_order_posts=zero"):
        require(exact in lines, "FINAM_NOT_FLAT_OR_ZERO_ACTIVE")


def cc_recovery_clear(root=ROOT, robot=ROBOT):
    p = paths(root, robot)
    for key in ("cc_private", "cc_requests"):
        require(p[key].is_dir() and not p[key].is_symlink(), "CC_JOURNAL_PATH_INVALID")
    path = p["cc_admin"]
    spec = importlib.util.spec_from_file_location("v20_cc07_readonly_status", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    status = module.recovery_status(robot)
    require(isinstance(status, dict) and status.get("decision") == "RECOVERY_CLEAR",
            "CC_COMMAND_ACTIVE_OR_UNKNOWN")


@contextmanager
def windows_mutex(name):
    import ctypes
    require(os.name == "nt" and isinstance(name, str) and name, "CC_MUTEX_UNAVAILABLE")
    kernel = ctypes.windll.kernel32
    create = kernel.CreateMutexW
    create.restype = ctypes.c_void_p
    create.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    wait = kernel.WaitForSingleObject
    wait.restype = ctypes.c_uint32
    wait.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    release = kernel.ReleaseMutex
    release.restype = ctypes.c_int
    release.argtypes = [ctypes.c_void_p]
    close = kernel.CloseHandle
    close.restype = ctypes.c_int
    close.argtypes = [ctypes.c_void_p]
    handle = create(None, False, name)
    require(bool(handle), "CC_MUTEX_UNAVAILABLE")
    locked = False
    try:
        result = wait(handle, 0)
        require(result == 0, "CC_MUTEX_BUSY_OR_ABANDONED")
        locked = True
        yield
    finally:
        if locked:
            require(release(handle) != 0, "CC_MUTEX_RELEASE_FAILED")
        close(handle)


@contextmanager
def cc_operation_gates(root=ROOT):
    p = paths(root)
    lock = p["cc_submit_lock"]
    require(lock.is_file() and not lock.is_symlink() and lock.stat().st_size > 0,
            "CC_SUBMISSION_LOCK_INVALID")
    spec = importlib.util.spec_from_file_location("v20_cc_submission_file_gate", p["cc_file_gate"])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with module.file_gate(lock) as acquired:
        require(acquired, "CC_COMMAND_ACTIVE_OR_UNKNOWN")
        with windows_mutex("Global\\ControlCenter_CC07_V20"):
            yield


def processes_safe(runner, robot=ROBOT):
    python = str(ROOT / ".venv-raw" / "scripts" / "python.exe")
    launcher = str(paths(ROOT, robot)["launcher"])
    worker_args = ('-noprofile -noninteractive -executionpolicy bypass -file "' + launcher
                   + '" -mode run -robot ' + robot)
    python_args = ("-B -m V20_TradingSystem_M15.v20_runtime.finam_live --root "
                   + str(ROOT) + " --robot " + robot
                   + " --source-commit " + EXPECTED_SOURCE)
    worker_pattern = "^(?:(?:\"(?:[^\"]*\\\\)?powershell\\.exe\")|(?:[^\\s\"]*\\\\)?powershell\\.exe)\\s+" + re.escape(worker_args) + "$"
    script = (
        "$parents=@(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe' OR Name='python.exe'\" |"
        "Where-Object {$_.Name -eq 'powershell.exe' -and $_.CommandLine -match '" + worker_pattern.replace("'", "''") + "'});"
        "$pythonWorker=0;if($parents.Count -eq 1){"
        "foreach($parent in $parents){$children=@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" |"
        "Where-Object {$_.ParentProcessId -eq $parent.ProcessId -and $_.ExecutablePath -ieq '" + python.replace("'", "''") + "'"
        " -and $_.CommandLine -in @('" + python_args.replace("'", "''") + "','\"" + python + "\" " + python_args.replace("'", "''") + "')});"
        "$pythonWorker+=$children.Count}};"
        "$workerIds=@($parents.ProcessId);"
        "$others=@(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" |Where-Object {"
        "$_.ProcessId -ne $PID -and $workerIds -notcontains $_.ProcessId -and $_.CommandLine -and"
        "$_.CommandLine -match '(?i)(cc07-v20-operator|v20-08-live-operator|v20-08-live-launch)\\.ps1' -and"
        "$_.CommandLine -match '(?i)-robot\\s+[\"'']?(" + robot + "|all)\\b'});"
        "[pscustomobject]@{launchers=$parents.Count;workers=$pythonWorker;operators=$others.Count}|ConvertTo-Json -Compress"
    )
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
    value = json.loads(output)
    require(isinstance(value, dict) and value.get("launchers") == 1
            and value.get("workers") == 1 and value.get("operators") == 0,
            "WORKER_OR_OPERATOR_PROCESS_UNSAFE")


def history_digest(conn):
    payload = {
        "state": {key: json.loads(value) for key, value in conn.execute(
            "SELECT key,value FROM state ORDER BY key") if key != "execution_halt"},
        "intents": conn.execute(
            "SELECT idempotency_key,payload,status,broker_order_id,updated_at FROM intents ORDER BY idempotency_key").fetchall(),
        "fills": conn.execute("SELECT * FROM fills ORDER BY fill_id").fetchall(),
        "schema": conn.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def validate_schema(conn):
    try:
        from TradingSystemLab.stage8_robot.state import _validate_acceptance_schema
    except ModuleNotFoundError:
        sys.path.insert(0, str(ROOT / "source-raw"))
        from TradingSystemLab.stage8_robot.state import _validate_acceptance_schema
    try:
        _validate_acceptance_schema(conn)
    except sqlite3.DatabaseError as exc:
        raise RecoveryBlocked("V20_SHALLOW_FLAT_RECOVERY_DATABASE_SCHEMA_INVALID") from exc


def inspect_state(conn, prepared_hash, expected_markers=(MARKER,), robot=ROBOT):
    require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
            "DATABASE_INTEGRITY_INVALID")
    validate_schema(conn)
    state = {key: json.loads(value) for key, value in conn.execute("SELECT key,value FROM state")}
    identity = state.get("database_identity")
    require(identity == {"schema_id": SCHEMA, "robot_id": robot, "strategy": profile(robot)["strategy"],
                         "account_sha256": prepared_hash, "mode": MODE}, "IDENTITY_OR_SCOPE_INVALID")
    marker = state.get("execution_halt")
    require(marker in expected_markers, "DURABLE_HALT_NOT_EXPECTED")
    require(state.get("risk_reservations") in ({}, None), "RISK_RESERVATIONS_NOT_RELEASED")
    rows = conn.execute(
        "SELECT idempotency_key,payload,status,broker_order_id,updated_at FROM intents "
        "ORDER BY updated_at,idempotency_key").fetchall()
    require(bool(rows), "INTENTS_MISSING")
    entries = {}
    entry_status = {}
    entry_broker = {}
    ordered_entries = []
    for key, raw, status, broker_id, updated in rows:
        require(isinstance(key, str) and key, "INTENT_KEY_INVALID")
        payload = json.loads(raw)
        require(isinstance(payload, dict) and payload.get("kind") in
                {"ENTRY", "STOP", "FROZEN_EXIT", "STOP_CANCEL"}, "INTENT_KIND_INVALID")
        if payload["kind"] != "ENTRY":
            if payload["kind"] in {"STOP", "STOP_CANCEL"}:
                require(status in TERMINAL | {"ACK"}, "CHILD_INTENT_STATUS_UNRESOLVED")
            else:
                require(status in TERMINAL, "CHILD_INTENT_STATUS_UNRESOLVED")
            continue
        require(payload.get("account_sha256") == prepared_hash
                and payload.get("robot_id") == robot and payload.get("mode") == ENTRY_MODE
                and status in {"RECONCILED", "CANCELLED", "REJECTED", "CLOSED", "ACK"}, "ENTRY_STATE_INVALID")
        cleanup = state.get("flat_cleanup:" + key)
        require(isinstance(cleanup, dict) and cleanup.get("account_sha256") == prepared_hash
                and cleanup.get("status") in CLEANUPS, "ENTRY_CLEANUP_MISSING")
        if status == "RECONCILED":
            require(isinstance(broker_id, str) and bool(broker_id)
                    and cleanup["status"] != "PREPOST_ABORT_NO_FINAM_ORDER", "ENTRY_BROKER_PROOF_INVALID")
        elif status == "CANCELLED":
            require(broker_id is None and cleanup["status"] == "PREPOST_ABORT_NO_FINAM_ORDER",
                    "CANCELLED_ENTRY_NOT_NEVER_POSTED")
        elif status == "ACK":
            require(isinstance(broker_id, str) and bool(broker_id)
                    and cleanup["status"] in {"STOP_EXECUTED_FINAM_FLAT", "BROKER_FLAT_NO_ACTIVE_STOP"},
                    "ACK_ENTRY_TERMINAL_PROOF_INVALID")
        entries[key] = payload
        entry_status[key] = status
        entry_broker[key] = broker_id
        ordered_entries.append((key, payload, status, broker_id, cleanup))
    require(bool(ordered_entries), "ENTRY_MISSING")
    latest_key, latest, latest_status, latest_broker, latest_cleanup = ordered_entries[-1]
    require(latest_status == "RECONCILED"
            and latest_cleanup.get("status") == "STOP_EXECUTED_FINAM_FLAT",
            "LATEST_ENTRY_OUTCOME_INVALID")
    stop = next((row for row in rows if row[0] == latest_key + ":stop"), None)
    require(stop is not None and stop[2] in {"ACK", "RECONCILED"}
            and isinstance(stop[3], str) and bool(stop[3]), "LATEST_STOP_INVALID")
    proof = state.get("protected_fill:" + latest_key)
    risk = proof.get("risk_assessment") if isinstance(proof, dict) else None
    require(isinstance(proof, dict) and proof.get("account_sha256") == prepared_hash
            and proof.get("broker_order_id") == latest_broker
            and proof.get("broker_stop_id") == stop[3]
            and proof.get("broker_stop_percent") == "100"
            and type(proof.get("filled_quantity")) is int
            and proof["filled_quantity"] == latest.get("quantity")
            and isinstance(risk, dict) and risk.get("status") == "PASS"
            and risk.get("stop_conforms") is True, "LATEST_PROTECTION_PROOF_INVALID")
    require(state.get("r070_protect3:" + latest_key) is None, "LATEST_PROTECT3_UNRESOLVED")
    for key, raw, status, broker_id, updated in rows:
        payload = json.loads(raw)
        if payload["kind"] == "ENTRY":
            continue
        suffix = {"STOP": ":stop", "FROZEN_EXIT": ":frozen-exit",
                  "STOP_CANCEL": ":cancel-after-flat"}[payload["kind"]]
        require(key.endswith(suffix), "CHILD_KEY_INVALID")
        entry_key = key[:-len(suffix)]
        require(entry_key in entries and payload.get("entry_key") == entry_key
                and payload.get("account_sha256") == prepared_hash, "CHILD_ENTRY_OR_SCOPE_INVALID")
        if payload["kind"] == "STOP_CANCEL" and status == "ACK":
            cleanup = state.get("flat_cleanup:" + entry_key)
            require(isinstance(cleanup, dict) and cleanup.get("account_sha256") == prepared_hash
                    and cleanup.get("status") in {"STOP_EXECUTED_FINAM_FLAT", "BROKER_FLAT_NO_ACTIVE_STOP"},
                    "STOP_CANCEL_ACK_TERMINAL_PROOF_INVALID")
    for key, value in state.items():
        if not key.startswith("r070_protect3:") or value is None:
            continue
        entry_key = key.split(":", 1)[1]
        cleanup = state.get("flat_cleanup:" + entry_key)
        proof = state.get("protected_fill:" + entry_key)
        risk = proof.get("risk_assessment") if isinstance(proof, dict) else None
        parent_stop = next((row for row in rows if row[0] == entry_key + ":stop"), None)
        resolved_unknown = (
            isinstance(value, dict)
            and value.get("state") == "CANCEL_OUTCOME_UNKNOWN"
            and entry_status.get(entry_key) == "RECONCILED"
            and isinstance(cleanup, dict) and cleanup.get("status") == "STOP_EXECUTED_FINAM_FLAT"
            and isinstance(proof, dict) and proof.get("account_sha256") == prepared_hash
            and proof.get("broker_order_id") == entry_broker.get(entry_key)
            and parent_stop is not None and parent_stop[2] in {"ACK", "RECONCILED"}
            and isinstance(parent_stop[3], str) and bool(parent_stop[3])
            and proof.get("broker_stop_id") == parent_stop[3]
            and type(proof.get("filled_quantity")) is int
            and proof.get("filled_quantity") == entries[entry_key].get("quantity")
            and proof.get("broker_stop_percent") == "100"
            and isinstance(risk, dict) and risk.get("status") == "PASS"
            and risk.get("stop_conforms") is True
        )
        require(entry_key in entries and isinstance(value, dict)
                and value.get("entry_key") == entry_key
                and value.get("account_sha256") == prepared_hash
                and value.get("symbol") == entries[entry_key].get("finam_symbol")
                and (value.get("state") == "PROTECTED" or resolved_unknown), "R070_UNRESOLVED_OR_INVALID")
    for (raw,) in conn.execute("SELECT payload FROM fills"):
        fill = json.loads(raw)
        require(fill.get("account_sha256") == prepared_hash
                and fill.get("entry_key") in entries, "FILL_SCOPE_INVALID")
    return history_digest(conn), marker


def verify_database(path, prepared_hash, expected_markers=(MARKER,), robot=ROBOT):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        return inspect_state(conn, prepared_hash, expected_markers, robot)


def durable_marker(root, robot=ROBOT):
    with closing(sqlite3.connect(paths(root, robot)["db"].as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        row = conn.execute("SELECT value FROM state WHERE key='execution_halt'").fetchone()
    require(row is not None, "DURABLE_HALT_NOT_EXPECTED")
    marker = json.loads(row[0])
    require(marker is None or type(marker) is str, "DURABLE_HALT_NOT_EXPECTED")
    return marker


def read_attempt(root, robot=ROBOT):
    path = paths(root, robot)["attempt"]
    if not path.exists():
        return None
    require(path.is_file() and not path.is_symlink(), "ATTEMPT_PATH_INVALID")
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and value.get("schema") == profile(robot)["attempt_schema"]
            and value.get("robot") == robot and value.get("status") in ATTEMPT_STATUSES
            and re.fullmatch(r"[0-9a-f]{64}", value.get("history_digest", "")) is not None,
            "ATTEMPT_INVALID")
    return value


def write_attempt(root, status, history, now, robot=ROBOT):
    require(status in ATTEMPT_STATUSES and re.fullmatch(r"[0-9a-f]{64}", history) is not None,
            "ATTEMPT_WRITE_INVALID")
    path = paths(root, robot)["attempt"]
    temporary = path.with_suffix(".tmp")
    require(not temporary.exists(), "ATTEMPT_TEMP_EXISTS")
    value = {"schema": profile(robot)["attempt_schema"], "robot": robot,
             "status": status, "history_digest": history, "updated_at": now().isoformat()}
    with temporary.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def recover_database(root, prepared_hash, expected_history, now, robot=ROBOT):
    write_attempt(root, "PREPARED", expected_history, now, robot)
    try:
        with closing(sqlite3.connect(paths(root, robot)["db"].as_uri() + "?mode=rw", uri=True, timeout=12)) as conn:
            try:
                conn.execute("BEGIN EXCLUSIVE")
                before, marker = inspect_state(conn, prepared_hash, profile(robot)["markers"], robot)
                require(marker in profile(robot)["markers"] and before == expected_history,
                        "HISTORY_CHANGED_BEFORE_WRITE")
                changed = conn.execute(
                    "UPDATE state SET value=? WHERE key='execution_halt' AND value=?",
                    (json.dumps(None), json.dumps(marker)))
                require(changed.rowcount == 1, "MARKER_CHANGED_DURING_RECOVERY")
                after, marker = inspect_state(conn, prepared_hash, (None,), robot)
                require(marker is None and after == before, "HISTORY_CHANGED_BY_RECOVERY")
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        after, marker = verify_database(paths(root, robot)["db"], prepared_hash, (None,), robot)
        require(marker is None and after == expected_history, "READBACK_HISTORY_MISMATCH")
    except BaseException:
        write_attempt(root, "UNKNOWN", expected_history, now, robot)
        raise
    write_attempt(root, "PASS", expected_history, now, robot)


def standard_backup(root, runner, robot=ROBOT):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root, robot)["operator"]),
                             "-mode", "backup", "-robot", robot], timeout=90)
    lines = output.splitlines()
    markers = [line for line in lines if line.startswith("v20_08_5_backup=PASS path=")]
    require(lines.count("v20_08_5_" + robot + "_backup=PASS") == 1 and len(markers) == 1,
            "BACKUP_FAILED")
    directory = Path(markers[0].split("=", 2)[2].removeprefix("path="))
    require(directory.is_absolute() and directory.is_dir() and not directory.is_symlink(),
            "BACKUP_PATH_INVALID")
    resolved = directory.resolve()
    require(resolved.parent == (Path(root) / "backup-08").resolve()
            and resolved.name.startswith("v20-live-"), "BACKUP_PATH_INVALID")
    backup = resolved / (robot + ".sqlite3")
    require(backup.is_file() and not backup.is_symlink(), "BACKUP_PATH_INVALID")
    return backup


def prewrite_guard(root, runner, cc_check, prepared_hash, expected_history, backup, robot=ROBOT):
    switch_halted(root, robot)
    cc_check()
    processes_safe(runner, robot)
    broker_flat(root, runner, robot)
    current_history, _ = verify_database(paths(root, robot)["db"], prepared_hash,
                                        profile(robot)["markers"], robot)
    require(current_history == expected_history, "HISTORY_CHANGED_DURING_BACKUP")
    backup_history, _ = verify_database(backup, prepared_hash, profile(robot)["markers"], robot)
    require(backup_history == expected_history, "BACKUP_HISTORY_MISMATCH")


def wait_local_halted(root, runner, robot=ROBOT):
    for attempt in range(20):
        try:
            local_halted_proof(root, runner, robot)
            return
        except RecoveryBlocked as exc:
            if str(exc) != "V20_SHALLOW_FLAT_RECOVERY_LOCAL_CYCLE_STALE" or attempt == 19:
                raise
            time.sleep(5)


def full_preflight(root, runner, cc_check, expected_markers, robot=ROBOT):
    installed_identity(root, runner, robot)
    scope = prepared_scope(root, robot)
    switch_halted(root, robot)
    cc_check()
    processes_safe(runner, robot)
    launcher_verify(root, runner, robot)
    local_halted_proof(root, runner, robot)
    broker_flat(root, runner, robot)
    return verify_database(paths(root, robot)["db"], scope, expected_markers, robot)


def run(mode, *, robot=ROBOT, root=ROOT, runner=subprocess.run, now=lambda: datetime.now(timezone.utc),
        cc_check=None, cc_gate=cc_operation_gates):
    require(mode in {"verify", "recover"}, "MODE_INVALID")
    config = profile(robot)
    if cc_check is None:
        cc_check = lambda: cc_recovery_clear(root, robot)
    require(os.name == "nt" and os.environ.get("COMPUTERNAME", "").upper() == HOST,
            "WRONG_HOST")
    require(Path(root).name.casefold() == "v20lab" and Path(root).is_absolute(), "ROOT_INVALID")
    attempt = read_attempt(root, robot)
    require(attempt is None or attempt.get("status") not in BLOCKING_ATTEMPTS,
            "PREVIOUS_RECOVERY_OUTCOME_UNKNOWN")
    event = "v20_" + config["instance"] + "_flat_recovery"
    with cc_gate(root):
        history, marker = full_preflight(root, runner, cc_check, config["markers"] + (None,), robot)
        if mode == "verify":
            print(event + "_verify=PASS_READONLY_NO_STATE_CHANGES", flush=True)
            print(event + "_marker_present=" + str(marker is not None), flush=True)
            return
        if marker is None:
            require(attempt is None or attempt.get("status") == "PASS", "CLEARED_WITHOUT_KNOWN_RECOVERY")
            print(event + "=PASS_ALREADY_CLEAR_NO_OP_NO_ARM", flush=True)
            return
        require(attempt is None or attempt.get("status") != "PASS",
                "RECOVERY_ALREADY_APPLIED_MARKER_RETURNED")
        scope = prepared_scope(root, robot)
        backup = standard_backup(root, runner, robot)
        prewrite_guard(root, runner, cc_check, scope, history, backup, robot)
        recover_database(root, scope, history, now, robot)
        installed_identity(root, runner, robot)
        switch_halted(root, robot)
        cc_check()
        processes_safe(runner, robot)
        launcher_verify(root, runner, robot)
        wait_local_halted(root, runner, robot)
        print(event + "=PASS_ONE_MARKER_ONLY_RUNNING_HALTED_NO_ARM_NO_RESTART", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("verify", "recover"), default="verify")
    parser.add_argument("--robot", choices=tuple(PROFILES), default=ROBOT)
    args = parser.parse_args()
    try:
        run(args.mode, robot=args.robot)
    except (RecoveryBlocked, OSError, sqlite3.Error, ValueError, TypeError) as exc:
        if isinstance(exc, RecoveryBlocked):
            print(str(exc), flush=True)
        else:
            print("V20_SHALLOW_FLAT_RECOVERY_FAILED_SANITIZED", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
