"""Offline-only Shallow flat recovery tests; no FINAM, Tasks or production CC."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha1, sha256
import base64
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import call, patch
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "V20-08" / "v20-08-shallow-flat-recovery.py"
SPEC = importlib.util.spec_from_file_location("v20_shallow_flat_recovery_candidate", SCRIPT)
recovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recovery)


class FakeHost:
    def __init__(self, root, hashes, robot=recovery.ROBOT):
        self.root = root
        self.hashes = hashes
        self.robot = robot
        self.now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        self.events = []
        self.readonly_calls = self.backup_calls = self.cc_calls = 0
        self.flat_positions = self.flat_active = 0
        self.workers, self.operators = 1, 0
        self.launchers = 1
        self.cc_clear = True
        self.fail_readonly = self.fail_second_readonly = self.fail_backup = False
        self.age_seconds = 0
        self.check_calls = 0
        self.backup_path = None
        self.mutate_history_after_backup = False
        self.not_flat_after_backup = False
        self.backup_history_mismatch = False
        self.backup_marker_mismatch = False
        self.armed_after_backup = False
        self.cc_active_after_backup = False
        self.unsafe_processes_after_backup = False
        self.stale_after_backup = False
        self.backup_path_kind = None
        self.include_partial = True
        self.gate_available = True
        self.gate_active = False
        self.gate_entries = 0

    def result(self, stdout="", code=0, stderr=""):
        return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)

    def marker(self):
        with closing(sqlite3.connect(recovery.paths(self.root, self.robot)["db"])) as db:
            row = db.execute("SELECT value FROM state WHERE key='execution_halt'").fetchone()
            return json.loads(row[0])

    def check_cc(self):
        self.cc_calls += 1
        if not self.gate_active:
            raise AssertionError("CC_CHECK_OUTSIDE_OPERATION_GATE")
        if not self.cc_clear:
            raise recovery.RecoveryBlocked("V20_SHALLOW_FLAT_RECOVERY_CC_COMMAND_ACTIVE_OR_UNKNOWN")

    @contextmanager
    def operation_gate(self, root):
        self.gate_entries += 1
        if not self.gate_available:
            raise recovery.RecoveryBlocked("V20_SHALLOW_FLAT_RECOVERY_CC_COMMAND_ACTIVE_OR_UNKNOWN")
        if self.gate_active:
            raise AssertionError("NESTED_OPERATION_GATE")
        self.gate_active = True
        try:
            yield
        finally:
            self.gate_active = False

    def __call__(self, args, **kwargs):
        if not self.gate_active:
            raise AssertionError("STOCK_COMMAND_OUTSIDE_CC_GATE")
        if args[:3] == ["git.exe", "hash-object", "--no-filters"]:
            return self.result(self.hashes[Path(args[-1])])
        if any("Stop-ScheduledTask" in str(value) or "Start-ScheduledTask" in str(value)
               or "write_kill_switch" in str(value) for value in args):
            raise AssertionError("TASK_OR_ARM_MUTATION_FORBIDDEN")
        if args[0] == "powershell.exe" and "-Command" in args:
            return self.result(json.dumps({"launchers": self.launchers,
                                           "workers": self.workers, "operators": self.operators}))
        if args[0] == "powershell.exe" and "-mode" in args:
            mode = args[args.index("-mode") + 1]
            if mode == "verify":
                return self.result("v20_08_4_" + self.robot + "=PASS_VERIFY_NO_FINAM\n")
            if mode == "readonly":
                self.readonly_calls += 1
                if self.fail_readonly or (self.fail_second_readonly and self.readonly_calls == 2):
                    return self.result(code=1)
                return self.result(
                    "v20_08_4_readonly=" + self.robot + " ACCOUNT_BOUND\n"
                    f"v20_08_4_positions={self.flat_positions}\n"
                    f"v20_08_4_active_orders={self.flat_active}\n"
                    "v20_08_4_order_posts=zero\n")
            if mode == "backup":
                self.backup_calls += 1
                self.events.append("backup")
                if self.fail_backup:
                    return self.result(code=1)
                source = recovery.paths(self.root, self.robot)["db"]
                directory = self.root / "backup-08" / "v20-live-synthetic"
                if self.backup_path_kind == "outside":
                    directory = self.root / "backup-outside" / "v20-live-synthetic"
                elif self.backup_path_kind == "wrong_name":
                    directory = self.root / "backup-08" / "other-synthetic"
                directory.mkdir(parents=True)
                self.backup_path = directory / (self.robot + ".sqlite3")
                if self.backup_path_kind != "missing":
                    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
                        with closing(sqlite3.connect(self.backup_path)) as dst:
                            src.backup(dst)
                if self.mutate_history_after_backup:
                    with closing(sqlite3.connect(source)) as db:
                        db.execute("INSERT INTO state VALUES('synthetic-backup-window-change','1')")
                        db.commit()
                if self.backup_history_mismatch:
                    with closing(sqlite3.connect(self.backup_path)) as db:
                        db.execute("INSERT INTO state VALUES('synthetic-backup-mismatch','1')")
                        db.commit()
                if self.backup_marker_mismatch:
                    with closing(sqlite3.connect(self.backup_path)) as db:
                        db.execute("UPDATE state SET value='\"OTHER\"' WHERE key='execution_halt'")
                        db.commit()
                if self.not_flat_after_backup:
                    self.flat_positions = 1
                if self.armed_after_backup:
                    recovery.paths(self.root)["switch"].write_text('{"state":"ARMED"}')
                if self.cc_active_after_backup:
                    self.cc_clear = False
                if self.unsafe_processes_after_backup:
                    self.operators = 1
                if self.stale_after_backup:
                    self.age_seconds = 61
                marker = "v20_08_5_backup=PASS path=" + str(directory) + "\n"
                output = "v20_08_5_" + self.robot + "_backup=PASS\n" + marker
                if self.backup_path_kind == "duplicate":
                    output += marker
                elif self.backup_path_kind == "malformed":
                    output = ("v20_08_5_" + self.robot + "_backup=PASS\n"
                              "v20_08_5_backup=PASS path-without-separator\n")
                return self.result(output)
            if mode == "check":
                self.check_calls += 1
                prefix = "v20_08_5_" + self.robot + "_"
                code = "HALTED_NO_NEW_ENTRIES"
                stdout = (prefix + "task=Running\n" + prefix + "switch=HALTED\n"
                          + prefix + "cycle=HALTED\n" + prefix + "cycle_code=" + code + "\n"
                          + prefix + "healthy=False\n" + prefix + "age_seconds=" + str(self.age_seconds) + "\n"
                          + "NO_ORDER_NO_CANCEL_NO_FINAM_API_NO_SQLITE_OPEN_NO_TASK_MUTATION_NO_REARM=YES\n")
                return self.result(stdout, code=1,
                                   stderr="V20_08_5_HEALTH_PARTIAL\n" if self.include_partial else "")
        raise AssertionError("UNEXPECTED_COMMAND")


class ShallowFlatRecoveryTests(unittest.TestCase):
    def case(self, robot=recovery.ROBOT):
        temporary = TemporaryDirectory(prefix="v20-flat-recovery-test-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / "v20lab"
        p = recovery.paths(root, robot)
        hashes = {}
        for path, content in (
            (p["runtime"] / "finam_live.py", b"live"),
            (p["runtime"] / "finam_execution.py", b"execution"),
            (p["runtime"] / "r070_linked_sltp.py", b"r070"),
            (p["launcher"], b"launcher"), (p["operator"], b"operator"),
            (p["cc_admin"], b"cc-admin"), (p["cc_controller"], b"cc-controller"),
            (p["cc_file_gate"], b"cc-file-gate"), (p["h1_state"], b"h1-state"),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            hashes[path] = sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        for key in ("log", "switch", "lock", "prepared"):
            p[key].parent.mkdir(parents=True, exist_ok=True)
            p[key].write_bytes(b"")
        p["switch"].write_text(json.dumps({"state": "HALTED"}), encoding="utf-8")
        p["lock"].write_bytes(b"0")
        account = "a" * 64
        p["prepared"].write_text(json.dumps({
            "schema": "v20.08.4.live_prepared.v1", "source_commit": recovery.EXPECTED_SOURCE,
            "status": "PASS_3_OF_3_OFFLINE_PREPARED",
            "robots": [{"robot": robot, "account_sha256": account}],
        }), encoding="utf-8")
        p["log"].write_text(json.dumps({"robot": robot, "state": "HALTED_NO_NEW_ENTRIES",
                                        "utc": FakeHost(root, hashes, robot).now.isoformat()}) + "\n",
                            encoding="utf-8")
        p["db"].parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(p["db"])) as db:
            db.executescript("""
CREATE TABLE state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE intents(idempotency_key TEXT PRIMARY KEY,payload TEXT NOT NULL,status TEXT NOT NULL,broker_order_id TEXT,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE fills(fill_id TEXT PRIMARY KEY,broker_order_id TEXT NOT NULL,trade_id TEXT NOT NULL,quantity TEXT NOT NULL,price TEXT NOT NULL,fee TEXT,timestamp TEXT NOT NULL,payload TEXT NOT NULL);
""")
            def state(key, value):
                db.execute("INSERT INTO state VALUES(?,?)", (key, json.dumps(value)))
            state("database_identity", {"schema_id": recovery.SCHEMA, "robot_id": robot,
                                        "strategy": recovery.profile(robot)["strategy"], "account_sha256": account,
                                        "mode": recovery.MODE})
            state("execution_halt", recovery.MARKER)
            state("risk_reservations", {})
            state("session_entries", {"2026-12-29": ["synthetic-old", "synthetic-latest"]})
            for key, updated, cleanup in (
                ("synthetic-old", "2026-12-01 08:00:00", "BROKER_FLAT_NO_ACTIVE_STOP"),
                ("synthetic-latest", "2026-12-29 07:31:23", "STOP_EXECUTED_FINAM_FLAT"),
            ):
                payload = {"kind": "ENTRY", "robot_id": robot, "account_sha256": account,
                           "mode": recovery.ENTRY_MODE, "symbol": "IMOEXF", "finam_symbol": "IMOEXF@RTSX",
                           "direction": "SHORT", "quantity": 2, "entry_at": "2026-12-29T10:30:00"}
                db.execute("INSERT INTO intents VALUES(?,?,?,?,?)",
                           (key, json.dumps(payload), "RECONCILED", "entry-" + key, updated))
                state("flat_cleanup:" + key, {"status": cleanup, "account_sha256": account})
                stop = {"kind": "STOP", "entry_key": key, "account_sha256": account,
                        "wire": {"symbol": "IMOEXF@RTSX"}}
                db.execute("INSERT INTO intents VALUES(?,?,?,?,?)",
                           (key + ":stop", json.dumps(stop), "ACK", "stop-" + key, updated))
            state("r070_protect3:synthetic-old", None)
            state("entry_submission:synthetic-latest", {"account_sha256": account,
                                                         "submitted_at": "2026-12-29T07:30:20+00:00"})
            state("live_post:synthetic-latest", {"status": "ACK"})
            state("protected_fill:synthetic-latest", {
                "account_sha256": account, "broker_order_id": "entry-synthetic-latest",
                "broker_stop_id": "stop-synthetic-latest", "broker_stop_percent": "100",
                "filled_quantity": 2, "observed_at_utc": "2026-12-29T07:31:22.959667+00:00",
                "risk_assessment": {"status": "PASS", "stop_conforms": True},
            })
            fill = {"fill_id": "fill-latest", "broker_order_id": "entry-synthetic-latest",
                    "trade_id": "trade-latest", "entry_key": "synthetic-latest",
                    "account_sha256": account, "quantity": "2", "price": "2333.5",
                    "timestamp": "2026-12-29T07:30:11Z"}
            db.execute("INSERT INTO fills VALUES(?,?,?,?,?,?,?,?)",
                       ("fill-latest", "entry-synthetic-latest", "trade-latest", "2", "2333.5", "",
                        fill["timestamp"], json.dumps(fill)))
            db.commit()
        host = FakeHost(root, hashes, robot)
        host.runtime_blobs = {name: hashes[p["runtime"] / name] for name in recovery.RUNTIME_BLOBS}
        host.launcher_blob = hashes[p["launcher"]]
        host.operator_blob = hashes[p["operator"]]
        host.cc_admin_blob = hashes[p["cc_admin"]]
        host.cc_controller_blob = hashes[p["cc_controller"]]
        host.cc_file_gate_blob = hashes[p["cc_file_gate"]]
        host.h1_state_blob = hashes[p["h1_state"]]
        return root, host

    def run_case(self, host, mode="recover"):
        with patch.object(recovery, "HOST", "SYNTHETIC-HOST"), patch.dict(
                os.environ, {"COMPUTERNAME": "SYNTHETIC-HOST"}), patch.multiple(
                recovery, RUNTIME_BLOBS=host.runtime_blobs,
                LAUNCHER_BLOB=host.launcher_blob, OPERATOR_BLOB=host.operator_blob,
                CC_ADMIN_BLOB=host.cc_admin_blob, CC_CONTROLLER_BLOB=host.cc_controller_blob,
                CC_FILE_GATE_BLOB=host.cc_file_gate_blob, H1_STATE_BLOB=host.h1_state_blob):
            return recovery.run(mode, robot=host.robot, root=host.root, runner=host, now=lambda: host.now,
                                cc_check=host.check_cc, cc_gate=host.operation_gate)

    def test_verify_has_no_writes_and_recover_preserves_history(self):
        root, host = self.case()
        path = recovery.paths(root)["db"]
        before = recovery.verify_database(path, "a" * 64)[0]
        raw_before = sha256(path.read_bytes()).hexdigest()
        self.run_case(host, "verify")
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), raw_before)
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.readonly_calls, 1)
        self.assertEqual(host.backup_calls, 0)
        self.assertFalse(recovery.paths(root)["attempt"].exists())
        with patch.object(recovery, "full_preflight", wraps=recovery.full_preflight) as preflight:
            self.run_case(host)
        self.assertEqual(preflight.call_count, 1)
        self.assertIsNone(host.marker())
        self.assertEqual(host.events, ["backup"])
        self.assertEqual(host.readonly_calls, 3)
        self.assertEqual(host.backup_calls, 1)
        self.assertEqual(recovery.verify_database(path, "a" * 64, (None,))[0], before)
        attempt = recovery.read_attempt(root)
        self.assertEqual(attempt["status"], "PASS")
        with closing(sqlite3.connect(host.backup_path)) as db:
            self.assertEqual(json.loads(db.execute(
                "SELECT value FROM state WHERE key='execution_halt'").fetchone()[0]), recovery.MARKER)
        raw_after = sha256(path.read_bytes()).hexdigest()
        self.run_case(host, "verify")
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), raw_after)
        self.run_case(host)
        self.assertEqual(host.backup_calls, 1)
        self.assertIsNone(host.marker())

    def test_stale_after_backup_waits_for_fresh_cycle_without_repeating_recover(self):
        root, host = self.case()
        host.stale_after_backup = True
        def fresh_cycle(_):
            host.age_seconds = 0
        with patch.object(recovery, "full_preflight", wraps=recovery.full_preflight) as preflight, \
                patch.object(recovery, "recover_database", wraps=recovery.recover_database) as recover, \
                patch.object(recovery.time, "sleep", side_effect=fresh_cycle) as sleep:
            self.run_case(host)
        self.assertEqual(preflight.call_count, 1)
        self.assertEqual(recover.call_count, 1)
        sleep.assert_called_once_with(5)
        self.assertEqual(host.check_calls, 3)
        self.assertEqual(host.readonly_calls, 2)
        self.assertEqual(host.backup_calls, 1)
        self.assertIsNone(host.marker())
        self.assertEqual(recovery.read_attempt(root)["status"], "PASS")

    def test_persistent_stale_after_recover_is_not_success_or_retry(self):
        root, host = self.case()
        host.stale_after_backup = True
        with patch.object(recovery, "full_preflight", wraps=recovery.full_preflight) as preflight, \
                patch.object(recovery, "recover_database", wraps=recovery.recover_database) as recover, \
                patch.object(recovery.time, "sleep") as sleep, patch("builtins.print") as output:
            with self.assertRaisesRegex(recovery.RecoveryBlocked, "LOCAL_CYCLE_STALE"):
                self.run_case(host)
        self.assertEqual(preflight.call_count, 1)
        self.assertEqual(recover.call_count, 1)
        self.assertEqual(sleep.call_count, 19)
        self.assertEqual(sleep.call_args_list, [call(5)] * 19)
        self.assertEqual(sum(item.args[0] for item in sleep.call_args_list), 95)
        self.assertEqual(host.check_calls, 21)
        self.assertFalse(output.called)
        self.assertIsNone(host.marker())
        self.assertEqual(recovery.read_attempt(root)["status"], "PREPARED")
        calls = host.readonly_calls, host.backup_calls, host.cc_calls, host.gate_entries
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "PREVIOUS_RECOVERY_OUTCOME_UNKNOWN"):
            self.run_case(host)
        self.assertEqual(calls, (host.readonly_calls, host.backup_calls, host.cc_calls, host.gate_entries))
        self.assertEqual(recover.call_count, 1)
        self.assertIsNone(host.marker())
        self.assertEqual(recovery.read_attempt(root)["status"], "PREPARED")

    def test_backup_path_and_output_validation_blocks_recovery_write(self):
        cases = {
            "outside": "BACKUP_PATH_INVALID",
            "wrong_name": "BACKUP_PATH_INVALID",
            "missing": "BACKUP_PATH_INVALID",
            "duplicate": "BACKUP_FAILED",
            "malformed": "BACKUP_FAILED",
        }
        for kind, code in cases.items():
            with self.subTest(kind=kind):
                root, host = self.case()
                host.backup_path_kind = kind
                with patch.object(recovery, "recover_database", wraps=recovery.recover_database) as recover:
                    with self.assertRaisesRegex(recovery.RecoveryBlocked, code):
                        self.run_case(host)
                self.assertEqual(recover.call_count, 0)
                self.assertEqual(host.marker(), recovery.MARKER)
                self.assertEqual(host.backup_calls, 1)
                self.assertFalse(recovery.paths(root)["attempt"].exists())
                self.assertEqual(host.check_calls, 1)
                self.assertEqual(host.readonly_calls, 1)

    def test_after_backup_guards_reject_changes_without_recovery_write(self):
        cases = {
            "armed_after_backup": "SWITCH_NOT_HALTED",
            "cc_active_after_backup": "CC_COMMAND_ACTIVE_OR_UNKNOWN",
            "unsafe_processes_after_backup": "WORKER_OR_OPERATOR_PROCESS_UNSAFE",
            "not_flat_after_backup": "FINAM_NOT_FLAT_OR_ZERO_ACTIVE",
            "mutate_history_after_backup": "HISTORY_CHANGED_DURING_BACKUP",
            "backup_history_mismatch": "BACKUP_HISTORY_MISMATCH",
            "backup_marker_mismatch": "DURABLE_HALT_NOT_EXPECTED",
        }
        for kind, code in cases.items():
            with self.subTest(kind=kind):
                root, host = self.case()
                setattr(host, kind, True)
                with self.assertRaisesRegex(recovery.RecoveryBlocked, code):
                    self.run_case(host)
                self.assertEqual(host.marker(), recovery.MARKER)
                self.assertEqual(host.backup_calls, 1)
                self.assertFalse(recovery.paths(root)["attempt"].exists())
                self.assertEqual(host.check_calls, 1)
                expected_readonly = 1 if kind in {
                    "armed_after_backup", "cc_active_after_backup", "unsafe_processes_after_backup",
                } else 2
                self.assertEqual(host.readonly_calls, expected_readonly)

    def test_all_profiles_share_full_backup_recover_readback(self):
        for robot in recovery.PROFILES:
            with self.subTest(robot=robot):
                root, host = self.case(robot)
                path = recovery.paths(root, robot)["db"]
                before = recovery.verify_database(path, "a" * 64, robot=robot)[0]
                with patch.object(recovery, "full_preflight", wraps=recovery.full_preflight) as preflight:
                    self.run_case(host)
                self.assertEqual(preflight.call_count, 1)
                self.assertIsNone(host.marker())
                self.assertEqual(host.backup_calls, 1)
                self.assertEqual(host.backup_path.name, robot + ".sqlite3")
                self.assertEqual(recovery.read_attempt(root, robot)["status"], "PASS")
                self.assertEqual(recovery.verify_database(path, "a" * 64, (None,), robot)[0], before)

    def test_already_clear_without_attempt_is_noop(self):
        root, host = self.case()
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            db.execute("UPDATE state SET value='null' WHERE key='execution_halt'")
            db.commit()
        self.run_case(host, "verify")
        self.run_case(host)
        self.assertEqual(host.backup_calls, 0)
        self.assertFalse(recovery.paths(root)["attempt"].exists())
        self.assertIsNone(host.marker())

    def add_resolved_protect3(self, db):
        db.execute("UPDATE state SET value=? WHERE key='flat_cleanup:synthetic-old'",
                   (json.dumps({"status": "STOP_EXECUTED_FINAM_FLAT", "account_sha256": "a" * 64}),))
        proof = {"account_sha256": "a" * 64, "broker_order_id": "entry-synthetic-old",
                 "broker_stop_id": "stop-synthetic-old", "broker_stop_percent": "100",
                 "filled_quantity": 2, "risk_assessment": {"status": "PASS", "stop_conforms": True}}
        db.execute("INSERT INTO state VALUES(?,?)", ("protected_fill:synthetic-old", json.dumps(proof)))
        record = {"entry_key": "synthetic-old", "symbol": "IMOEXF@RTSX",
                  "account_sha256": "a" * 64, "state": "CANCEL_OUTCOME_UNKNOWN"}
        db.execute("UPDATE state SET value=? WHERE key='r070_protect3:synthetic-old'",
                   (json.dumps(record),))

    def test_actual_ack_entry_and_cancel_ack_terminal_profile(self):
        root, host = self.case()
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            db.execute("UPDATE intents SET status='ACK' WHERE idempotency_key='synthetic-old'")
            db.execute("DELETE FROM intents WHERE idempotency_key='synthetic-old:stop'")
            db.execute("UPDATE state SET value=? WHERE key='flat_cleanup:synthetic-old'",
                       (json.dumps({"status": "STOP_EXECUTED_FINAM_FLAT", "account_sha256": "a" * 64}),))
            cancel = {"kind": "STOP_CANCEL", "entry_key": "synthetic-old", "account_sha256": "a" * 64}
            db.execute("INSERT INTO intents VALUES(?,?,?,?,?)",
                       ("synthetic-old:cancel-after-flat", json.dumps(cancel), "ACK", "cancel-old",
                        "2026-12-02 10:00:00"))
            db.commit()
        before = recovery.verify_database(recovery.paths(root)["db"], "a" * 64)[0]
        self.run_case(host, "verify")
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.backup_calls, 0)
        self.run_case(host)
        self.assertIsNone(host.marker())
        self.assertEqual(host.backup_calls, 1)
        self.assertEqual(recovery.verify_database(recovery.paths(root)["db"], "a" * 64, (None,))[0], before)

    def test_actual_ack_broker_flat_no_active_stop_profile(self):
        root, host = self.case()
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            db.execute("UPDATE intents SET status='ACK' WHERE idempotency_key='synthetic-old'")
            db.execute("DELETE FROM intents WHERE idempotency_key='synthetic-old:stop'")
            db.commit()
        before = recovery.verify_database(recovery.paths(root)["db"], "a" * 64)[0]
        self.run_case(host, "verify")
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.backup_calls, 0)
        self.run_case(host)
        self.assertIsNone(host.marker())
        self.assertEqual(host.backup_calls, 1)
        self.assertEqual(recovery.verify_database(recovery.paths(root)["db"], "a" * 64, (None,))[0], before)

    def test_actual_resolved_protect3_unknown_history_profile(self):
        root, host = self.case()
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            self.add_resolved_protect3(db)
            db.commit()
        before = recovery.verify_database(recovery.paths(root)["db"], "a" * 64)[0]
        self.run_case(host, "verify")
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.backup_calls, 0)
        self.run_case(host)
        self.assertIsNone(host.marker())
        self.assertEqual(host.backup_calls, 1)
        self.assertEqual(recovery.verify_database(recovery.paths(root)["db"], "a" * 64, (None,))[0], before)

    def test_missing_partial_in_stdout_and_stderr_is_rejected_without_write(self):
        root, host = self.case()
        host.include_partial = False
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "LOCAL_EXPECTED_PARTIAL_MISSING"):
            self.run_case(host)
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.backup_calls, 0)
        self.assertFalse(recovery.paths(root)["attempt"].exists())

    def test_every_preflight_mismatch_fails_without_recovery_write(self):
        cases = ("wrong_marker", "position", "active_order", "latest_outcome", "latest_entry_status",
                 "ack_empty_broker", "ack_scope", "ack_nonflat_cleanup",
                 "unsettled", "child_fill", "child_unknown", "risk", "latest_protect3",
                 "historical_protect3", "p3_entry_id", "p3_stop_id", "p3_quantity", "p3_missing_stop",
                 "wrong_scope", "installed", "cc_active", "gate_busy",
                 "operator_process", "worker_missing", "multiple_launchers", "armed", "stale", "backup_failure",
                 "broker_failure", "second_broker_failure", "proof")
        for kind in cases:
            with self.subTest(kind=kind):
                root, host = self.case()
                path = recovery.paths(root)["db"]
                with closing(sqlite3.connect(path)) as db:
                    if kind == "wrong_marker":
                        db.execute("UPDATE state SET value='\"OTHER\"' WHERE key='execution_halt'")
                    elif kind == "latest_outcome":
                        db.execute("UPDATE state SET value=? WHERE key='flat_cleanup:synthetic-latest'",
                                   (json.dumps({"status": "BROKER_FLAT_NO_ACTIVE_STOP",
                                                "account_sha256": "a" * 64}),))
                    elif kind == "latest_entry_status":
                        db.execute("UPDATE intents SET status='ACK' WHERE idempotency_key='synthetic-latest'")
                    elif kind in {"ack_empty_broker", "ack_scope", "ack_nonflat_cleanup"}:
                        db.execute("UPDATE intents SET status='ACK' WHERE idempotency_key='synthetic-old'")
                        if kind == "ack_empty_broker":
                            db.execute("UPDATE intents SET broker_order_id=NULL WHERE idempotency_key='synthetic-old'")
                        elif kind == "ack_scope":
                            db.execute("UPDATE state SET value=? WHERE key='flat_cleanup:synthetic-old'",
                                       (json.dumps({"status": "BROKER_FLAT_NO_ACTIVE_STOP",
                                                    "account_sha256": "b" * 64}),))
                        else:
                            db.execute("UPDATE state SET value=? WHERE key='flat_cleanup:synthetic-old'",
                                       (json.dumps({"status": "PREPOST_ABORT_NO_FINAM_ORDER",
                                                    "account_sha256": "a" * 64}),))
                    elif kind == "unsettled":
                        db.execute("UPDATE intents SET status='UNCERTAIN' WHERE idempotency_key='synthetic-latest:stop'")
                    elif kind == "child_fill":
                        db.execute("UPDATE intents SET status='FILL' WHERE idempotency_key='synthetic-old:stop'")
                    elif kind == "child_unknown":
                        db.execute("UPDATE intents SET status='STRANGE' WHERE idempotency_key='synthetic-old:stop'")
                    elif kind == "risk":
                        db.execute("UPDATE state SET value=? WHERE key='risk_reservations'",
                                   (json.dumps({"synthetic-latest": {"quantity": 2}}),))
                    elif kind == "latest_protect3":
                        db.execute("INSERT INTO state VALUES(?,?)", ("r070_protect3:synthetic-latest",
                                   json.dumps({"entry_key": "synthetic-latest", "symbol": "IMOEXF@RTSX",
                                               "account_sha256": "a" * 64, "state": "CANCEL_OUTCOME_UNKNOWN"})))
                    elif kind == "historical_protect3":
                        db.execute("UPDATE state SET value=? WHERE key='r070_protect3:synthetic-old'",
                                   (json.dumps({"entry_key": "synthetic-old", "symbol": "IMOEXF@RTSX",
                                                "account_sha256": "a" * 64,
                                                "state": "CANCEL_OUTCOME_UNKNOWN"}),))
                    elif kind in {"p3_entry_id", "p3_stop_id", "p3_quantity", "p3_missing_stop"}:
                        self.add_resolved_protect3(db)
                        if kind == "p3_missing_stop":
                            db.execute("DELETE FROM intents WHERE idempotency_key='synthetic-old:stop'")
                        else:
                            current = json.loads(db.execute(
                                "SELECT value FROM state WHERE key='protected_fill:synthetic-old'").fetchone()[0])
                            field = {"p3_entry_id": "broker_order_id", "p3_stop_id": "broker_stop_id",
                                     "p3_quantity": "filled_quantity"}[kind]
                            current[field] = 3 if field == "filled_quantity" else "wrong"
                            db.execute("UPDATE state SET value=? WHERE key='protected_fill:synthetic-old'",
                                       (json.dumps(current),))
                    elif kind == "proof":
                        proof = db.execute("SELECT value FROM state WHERE key='protected_fill:synthetic-latest'").fetchone()[0]
                        value = json.loads(proof)
                        value["risk_assessment"]["stop_conforms"] = False
                        db.execute("UPDATE state SET value=? WHERE key='protected_fill:synthetic-latest'",
                                   (json.dumps(value),))
                    db.commit()
                if kind == "position": host.flat_positions = 1
                elif kind == "active_order": host.flat_active = 1
                elif kind == "wrong_scope":
                    prepared = recovery.paths(root)["prepared"]
                    value = json.loads(prepared.read_text())
                    value["robots"][0]["account_sha256"] = "b" * 64
                    prepared.write_text(json.dumps(value))
                elif kind == "installed":
                    host.hashes[recovery.paths(root)["runtime"] / "finam_live.py"] = "0" * 40
                elif kind == "cc_active": host.cc_clear = False
                elif kind == "gate_busy": host.gate_available = False
                elif kind == "operator_process": host.operators = 1
                elif kind == "worker_missing": host.workers = 0
                elif kind == "multiple_launchers": host.launchers = 2
                elif kind == "armed":
                    recovery.paths(root)["switch"].write_text('{"state":"ARMED"}')
                elif kind == "stale":
                    host.age_seconds = 61
                elif kind == "backup_failure": host.fail_backup = True
                elif kind == "broker_failure": host.fail_readonly = True
                elif kind == "second_broker_failure": host.fail_second_readonly = True
                marker_before = host.marker()
                with self.assertRaises(recovery.RecoveryBlocked):
                    self.run_case(host)
                self.assertEqual(host.marker(), marker_before)
                self.assertFalse(recovery.paths(root)["attempt"].exists())
                self.assertEqual(host.backup_calls, 1 if kind in {"backup_failure", "second_broker_failure"} else 0)
                self.assertLessEqual(host.readonly_calls, 2)
                if kind in {"cc_active", "gate_busy", "operator_process", "worker_missing", "multiple_launchers", "installed", "armed", "stale"}:
                    self.assertEqual(host.readonly_calls, 0)
                if kind == "broker_failure":
                    self.assertEqual(host.readonly_calls, 1)

    def test_historical_terminal_entry_states_remain_compatible(self):
        for status in ("CLOSED", "REJECTED"):
            with self.subTest(status=status):
                root, host = self.case()
                with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
                    db.execute("UPDATE intents SET status=? WHERE idempotency_key='synthetic-old'", (status,))
                    db.commit()
                self.run_case(host, "verify")
                self.assertEqual(host.marker(), recovery.MARKER)
                self.assertEqual(host.backup_calls, 0)

    def test_cc_file_gate_matches_production_import_path(self):
        p = recovery.paths(recovery.ROOT)
        expected = Path(r"C:\Control Center\v20-preview-d80f2446\cc\v20_file_gate.py")
        self.assertEqual(p["cc_file_gate"], expected)
        self.assertEqual(p["cc_file_gate"], p["cc_admin"].parent / "cc" / "v20_file_gate.py")

    def test_cc_readonly_status_never_creates_missing_journal_directory(self):
        root, host = self.case()
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "CC_JOURNAL_PATH_INVALID"):
            recovery.cc_recovery_clear(root)
        self.assertFalse((root / "control-center" / "data" / "private" / "cc07-requests").exists())

    def test_import_disables_bytecode_writes(self):
        spec = importlib.util.spec_from_file_location("v20_shallow_flat_recovery_bytecode_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, "dont_write_bytecode", False):
            spec.loader.exec_module(module)
            self.assertTrue(sys.dont_write_bytecode)

    def test_native_windows_mutex_acquire_contend_release(self):
        if os.name != "nt":
            self.skipTest("native Windows mutex only")
        name = "Local\\V20ShallowFlatRecoveryTest_" + str(os.getpid())
        errors = []
        def contend():
            try:
                with recovery.windows_mutex(name):
                    pass
            except recovery.RecoveryBlocked as exc:
                errors.append(str(exc))
        with recovery.windows_mutex(name):
            thread = threading.Thread(target=contend)
            thread.start()
            thread.join(10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(len(errors), 1)
            self.assertIn("CC_MUTEX_BUSY_OR_ABANDONED", errors[0])
        with recovery.windows_mutex(name):
            pass

    def test_process_guard_powershell_syntax(self):
        captured = []
        def runner(args, **kwargs):
            captured.append(args[-1])
            return SimpleNamespace(returncode=0, stdout='{"launchers":1,"workers":1,"operators":0}')
        recovery.processes_safe(runner)
        if os.name != "nt":
            self.skipTest("PowerShell parser is native Windows only")
        encoded = base64.b64encode(captured[0].encode("utf-16le")).decode("ascii")
        check = ("$source=[Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('" + encoded + "'));"
                 "$tokens=$null;$errors=$null;[void][Management.Automation.Language.Parser]::ParseInput($source,[ref]$tokens,[ref]$errors);"
                 "if(@($errors).Count){exit 1}")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", check],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0)

    def test_successful_attempt_is_never_reapplied_if_marker_returns(self):
        root, host = self.case()
        self.run_case(host)
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            db.execute("UPDATE state SET value=? WHERE key='execution_halt'", (json.dumps(recovery.MARKER),))
            db.commit()
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "RECOVERY_ALREADY_APPLIED_MARKER_RETURNED"):
            self.run_case(host)
        self.assertEqual(host.backup_calls, 1)
        self.assertEqual(host.marker(), recovery.MARKER)

    def test_integrity_mismatch_is_rejected_before_state_read(self):
        class BadIntegrity:
            def execute(self, sql):
                return SimpleNamespace(fetchall=lambda: [("not-ok",)])
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "DATABASE_INTEGRITY_INVALID"):
            recovery.inspect_state(BadIntegrity(), "a" * 64)

    def test_extra_table_trigger_cannot_hide_a_persistent_write(self):
        root, host = self.case()
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            db.executescript("""
CREATE TABLE extra_history(value TEXT);
CREATE TRIGGER hidden_history_change AFTER UPDATE ON state
WHEN OLD.key='execution_halt'
BEGIN
    INSERT INTO extra_history VALUES('forbidden');
END;
""")
            db.commit()
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "DATABASE_SCHEMA_INVALID"):
            self.run_case(host)
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(host.backup_calls, 0)
        self.assertFalse(recovery.paths(root)["attempt"].exists())
        with closing(sqlite3.connect(recovery.paths(root)["db"])) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM extra_history").fetchone()[0], 0)

    def test_history_trigger_rolls_back_and_unknown_attempt_blocks_repeat(self):
        root, host = self.case()
        path = recovery.paths(root)["db"]
        with closing(sqlite3.connect(path)) as db:
            db.execute("""
CREATE TRIGGER forbidden_history_change AFTER UPDATE ON state
WHEN OLD.key='execution_halt'
BEGIN
    INSERT INTO state VALUES('unexpected-history-write','1');
END;
""")
            db.commit()
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "HISTORY_CHANGED_BY_RECOVERY"):
            self.run_case(host)
        self.assertEqual(host.marker(), recovery.MARKER)
        self.assertEqual(recovery.read_attempt(root)["status"], "UNKNOWN")
        with closing(sqlite3.connect(path)) as db:
            self.assertIsNone(db.execute("SELECT value FROM state WHERE key='unexpected-history-write'").fetchone())
        calls = host.readonly_calls, host.backup_calls, host.cc_calls
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "PREVIOUS_RECOVERY_OUTCOME_UNKNOWN"):
            self.run_case(host)
        self.assertEqual(calls, (host.readonly_calls, host.backup_calls, host.cc_calls))

    def test_commit_then_readback_failure_blocks_repeat(self):
        root, host = self.case()
        history = recovery.verify_database(recovery.paths(root)["db"], "a" * 64)[0]
        with patch.object(recovery, "verify_database", side_effect=recovery.RecoveryBlocked("READBACK_FAILED")):
            with self.assertRaises(recovery.RecoveryBlocked):
                recovery.recover_database(root, "a" * 64, history, lambda: host.now)
        self.assertIsNone(host.marker())
        self.assertEqual(recovery.read_attempt(root)["status"], "UNKNOWN")
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "PREVIOUS_RECOVERY_OUTCOME_UNKNOWN"):
            self.run_case(host)
        self.assertEqual(host.readonly_calls, 0)
        self.assertEqual(host.backup_calls, 0)


if __name__ == "__main__":
    unittest.main()
