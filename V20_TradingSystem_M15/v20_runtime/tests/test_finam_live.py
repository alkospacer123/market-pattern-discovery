"""08.4 new-only checks; never contact FINAM or enable Windows Tasks."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import json
import os
import unittest
from contextlib import ExitStack, nullcontext
from datetime import datetime, timezone

from TradingSystemLab.stage8_robot.finam_api import (
    FinamError, FinamNotFound, FinamServerError, FinamTimeout, FinamRateLimit, FinamUncertainSubmission,
)
from V20_TradingSystem_M15.v20_runtime.finam_live import (
    AUTH_SCHEMA, SYMBOLS, _safe_auth, _ownership, run_cycle, run, V20FinamBlocked,
    V20FinamSnapshotReadRetry, V20M15SignalReadRetry, _night_protected_sleep_seconds, _verify_sealed_protection,
)


class StubStore:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.intents = {}
        self.values = {}

    def all_intents(self):
        return self.rows

    def intent(self, key):
        return self.intents.get(key)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def put(self, key, value):
        self.values[key] = value


class LiveWatchingStopMissingClientIdTests(unittest.TestCase):
    """2026-11-03: FINAM returns WATCHING SLTP with empty client_order_id."""

    def example(self):
        from decimal import Decimal
        from V20_TradingSystem_M15.v20_runtime.finam_execution import (
            _v20_order_views, V20FinamReadAdapter, LiveAccountSnapshot,
        )
        account_hash = "a" * 64
        key = "v20:v20-inside:" + account_hash[:16] + ":20261102-entry"
        raw = {
            "order_id": "exact-stop-broker-id", "status": "ORDER_STATUS_WATCHING",
            "sltp_order": {
                "symbol": "USDRUBF@RTSX", "side": "SIDE_SELL",
                "client_order_id": "", "comment": key + ":stop",
                "quantity_sl": {"value": "100"},
                "sl_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
                "sl_price": {"value": "100"},
                "valid_before": "VALID_BEFORE_GOOD_TILL_CANCEL",
            },
        }
        order, omitted = _v20_order_views({"orders": [raw]})
        self.assertEqual(omitted, 0)
        self.assertEqual(order[0].client_order_id, "")
        self.assertEqual(order[0].request["client_order_id"], "")
        payload = {"kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
                   "robot_id": "v20-inside", "account_sha256": account_hash,
                   "symbol": "USDRUBF", "finam_symbol": "USDRUBF@RTSX",
                   "direction": "LONG", "quantity": 2}
        entry = {"idempotency_key": key, "status": "RECONCILED",
                 "broker_order_id": "entry-broker-id", "payload": payload}
        journal = SimpleNamespace(robot_id="v20-inside", account_hash=account_hash,
                                  store=StubStore(rows=[entry]))
        journal.store.intents[key + ":stop"] = {
            "status": "RECONCILED", "broker_order_id": "exact-stop-broker-id"}
        journal.store.values["protected_fill:" + key] = {
            "account_sha256": account_hash,
            "broker_order_id": "entry-broker-id",
            "broker_stop_id": "exact-stop-broker-id",
            "installed_stop": "100", "broker_stop_percent": "100",
            "filled_quantity": 2,
            "risk_assessment": {"status": "PASS", "stop_conforms": True}}
        snap = LiveAccountSnapshot("v20-inside", account_hash,
                                   datetime.now(timezone.utc),
                                   Decimal("45000"), Decimal("10000"),
                                   {"USDRUBF@RTSX": 2}, tuple(order))
        reader = object.__new__(V20FinamReadAdapter)
        reader.robot_id = "v20-inside"
        reader.account_hash = account_hash
        reader._bound = True
        return raw, journal, snap, reader, entry

    def test_confirmed_broker_stop_no_synthetic_client_id(self):
        from V20_TradingSystem_M15.v20_runtime.finam_execution import _v20_order_views
        raw, journal, snap, reader, entry = self.example()
        self.assertEqual(len(_ownership(journal, snap)), 1)
        now = snap.observed_at
        _verify_sealed_protection(journal, reader, snap, now, entry)
        self.assertEqual(snap.orders[0].client_order_id, "")
        self.assertEqual(raw["sltp_order"]["client_order_id"], "")
        # Broker-flat may precede FINAM stop deactivation. Its exact
        # known stop must remain visible for safe stop cleanup, not vanish.
        from dataclasses import replace as dc_replace
        self.assertEqual(len(_ownership(journal, dc_replace(snap, positions={}))), 1)

    def test_20261108_flat_cleanup_watching_stop_uses_exact_broker_id(self):
        # FINAM WATCHING may omit client_order_id even after an exact
        # protected-fill observation; cancellation must stay owner-scoped.
        from dataclasses import replace as dc_replace
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20SingleTradeTransport
        raw, journal, snap, reader, entry = self.example()
        key = entry["idempotency_key"]
        class CancelStore(StubStore):
            def transaction(self):
                return nullcontext()
            def persist_intent(self, name, payload):
                self.intents[name] = {"status": "INTENT_PERSISTED", "payload": payload}
            def transition_intent(self, name, status, broker_id=None):
                self.intents[name]["status"] = status
        store = CancelStore(rows=[entry])
        store.intents.update(journal.store.intents)
        store.intents[key] = entry
        store.intents[key + ":frozen-exit"] = {
            "status": "ACK", "payload": {"kind": "FROZEN_EXIT"}}
        store.values.update(journal.store.values)
        journal.store = store
        flat = dc_replace(snap, positions={})
        current = [flat]
        canceled = []
        api = SimpleNamespace(cancel_order=lambda account, oid: canceled.append((account, oid)))
        transport = SimpleNamespace(journal=journal,
            reader=SimpleNamespace(_fresh=lambda *args: None,
                snapshot=lambda **kw: current[0], api=api, account_id="test-account"),
            _permit=lambda **kw: {"instrument": "USDRUBF"})
        # Reject a different broker order or a non-WATCHING empty client ID.
        for altered in (dc_replace(flat.orders[0], order_id="wrong-id"),
                        dc_replace(flat.orders[0], status="NEW")):
            current[0] = dc_replace(flat, orders=(altered,))
            with self.assertRaisesRegex(V20FinamBlocked, "FLAT_CLEANUP_STOP_ID_MISMATCH"):
                V20SingleTradeTransport.cancel_stop_after_flat_once(
                    transport, key=key, snapshot=current[0], now=flat.observed_at)
        self.assertEqual(canceled, [])
        current[0] = flat
        self.assertEqual(V20SingleTradeTransport.cancel_stop_after_flat_once(
            transport, key=key, snapshot=flat, now=flat.observed_at),
            "CANCEL_ACK_REQUIRE_BROKER_NO_STOP_CONFIRMATION")
        self.assertEqual(canceled, [("test-account", "exact-stop-broker-id")])

    def test_20261107_maintenance_missing_stop_never_becomes_protected(self):
        # Real OBV event 07 Nov 06:10 MSK: a successful /orders GET
        # did not prove the previously sealed active stop.
        from dataclasses import replace as dc_replace
        from datetime import timedelta
        raw, journal, snap, reader, entry = self.example()
        at = datetime(2026, 11, 7, 3, 10, 13, tzinfo=timezone.utc)
        empty = dc_replace(snap, observed_at=at, orders=())
        with self.assertRaisesRegex(V20FinamSnapshotReadRetry,
                                    "FINAM_MAINTENANCE_STOP_VIEW_UNVERIFIED"):
            _verify_sealed_protection(journal, reader, empty, at, entry)
        # No durable HALT cleared, no fabricated stop, no risk-proof mutation.
        self.assertIsNone(journal.store.get("execution_halt"))
        self.assertEqual(journal.store.intent(entry["idempotency_key"] + ":stop")["status"],
                         "RECONCILED")
        # Even if FINAM stays inconsistent, at 06:15 MSK the normal
        # strict missing-stop HALT is mandatory.
        at = datetime(2026, 11, 7, 3, 15, tzinfo=timezone.utc)
        empty = dc_replace(empty, observed_at=at)
        with self.assertRaisesRegex(V20FinamBlocked, "STOP_NOT_EXACTLY_ACTIVE"):
            _verify_sealed_protection(journal, reader, empty, at, entry)
        # If current broker evidence returns, normal sealed proof succeeds.
        restored = dc_replace(snap, observed_at=at)
        _verify_sealed_protection(journal, reader, restored, at, entry)

    def test_20261107_maintenance_wrong_or_canceled_stop_still_halts(self):
        from dataclasses import replace as dc_replace
        raw, journal, snap, reader, entry = self.example()
        at = datetime(2026, 11, 7, 3, 10, 13, tzinfo=timezone.utc)
        # Different broker order ID, incorrect price, or terminal stop
        # cannot be silently treated as an intermittent empty /orders view.
        altered = dc_replace(snap.orders[0], order_id="foreign-stop-id")
        with self.assertRaisesRegex(V20FinamBlocked,
                                    "SEALED_ENTRY_BROKER_STOP_ID_CHANGED"):
            _verify_sealed_protection(
                journal, reader,
                dc_replace(snap, observed_at=at, orders=(altered,)), at, entry)
        price = dict(snap.orders[0].request)
        price["sl_price"] = {"value": "101"}
        altered = dc_replace(snap.orders[0], request=price)
        with self.assertRaisesRegex(V20FinamBlocked, "STOP_NOT_EXACTLY_ACTIVE"):
            _verify_sealed_protection(
                journal, reader,
                dc_replace(snap, observed_at=at, orders=(altered,)), at, entry)
        altered = dc_replace(snap.orders[0], active=False, status="CANCELED")
        with self.assertRaisesRegex(V20FinamBlocked, "STOP_NOT_EXACTLY_ACTIVE"):
            _verify_sealed_protection(
                journal, reader,
                dc_replace(snap, observed_at=at, orders=(altered,)), at, entry)
        journal.store.values["execution_halt"] = "STOP_ORDER_REJECTED"
        with self.assertRaisesRegex(V20FinamBlocked, "STOP_NOT_EXACTLY_ACTIVE"):
            _verify_sealed_protection(
                journal, reader,
                dc_replace(snap, observed_at=at, orders=()), at, entry)

    def test_missing_broker_identity_and_foreign_active_fail_closed(self):
        from V20_TradingSystem_M15.v20_runtime.finam_execution import _v20_order_views
        raw, journal, snap, reader, entry = self.example()
        journal.store.intents[entry["idempotency_key"] + ":stop"]["broker_order_id"] = "wrong-id"
        with self.assertRaisesRegex(V20FinamBlocked, "STOP_BROKER_IDENTITY_MISMATCH"):
            _ownership(journal, snap)
        journal.store.intents[entry["idempotency_key"] + ":stop"]["broker_order_id"] = "exact-stop-broker-id"
        damaged = dict(raw, sltp_order=dict(raw["sltp_order"], quantity_sl={"value": "50"}))
        from TradingSystemLab.stage8_robot.production_broker_state import ProductionBrokerStateError
        with self.assertRaisesRegex(ProductionBrokerStateError, "SLTP_CLOSE_ONLY_CONTRACT_INVALID"):
            _v20_order_views({"orders": [damaged]})
        damaged = dict(raw, sltp_order=dict(raw["sltp_order"], comment="foreign:stop"))
        with self.assertRaisesRegex(ProductionBrokerStateError, "STAGE8_12_4_ORDER_REQUEST_INVALID"):
            _v20_order_views({"orders": [damaged]})
        damaged = dict(raw, order={"symbol": "USDRUBF@RTSX", "side": "SIDE_BUY",
                                   "client_order_id": ""}, sltp_order={})
        with self.assertRaisesRegex(ProductionBrokerStateError, "STAGE8_12_4_ORDER_REQUEST_INVALID"):
            _v20_order_views({"orders": [damaged]})

class PostWeekendSafetyFixTests(unittest.TestCase):
    def test_sealed_entry_uses_current_broker_stop_without_historical_replay(self):
        journal = SimpleNamespace(account_hash="a" * 64, store=StubStore())
        key = "v20:v20-shallow:" + "a" * 16 + ":entry"
        row = {"idempotency_key": key, "broker_order_id": "entry-broker",
               "status": "RECONCILED", "payload": {
                   "symbol": "GLDRUBF", "direction": "LONG",
                   "finam_symbol": "FUTGLDRUBF"}}
        journal.store.values["protected_fill:" + key] = {
            "account_sha256": journal.account_hash,
            "broker_order_id": "entry-broker", "broker_stop_id": "broker-stop",
            "broker_stop_percent": "100", "filled_quantity": 2,
            "installed_stop": "101.5",
            "risk_assessment": {"status": "PASS", "stop_conforms": True}}
        journal.store.intents[key + ":stop"] = {
            "status": "ACK", "broker_order_id": "broker-stop"}
        calls = []
        reader = SimpleNamespace(inspect_protective_stop=lambda *a, **kw:
                                  (calls.append(kw) or SimpleNamespace(order_id="broker-stop")))
        snapshot = SimpleNamespace(positions={"FUTGLDRUBF": 2})
        now = datetime.now(timezone.utc)
        _verify_sealed_protection(journal, reader, snapshot, now, row)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["stop_price"], __import__("decimal").Decimal("101.5"))
        snapshot.positions["FUTGLDRUBF"] = 3
        with self.assertRaisesRegex(V20FinamBlocked, "SEALED_ENTRY_DURABLE_PROTECTION_INVALID"):
            _verify_sealed_protection(journal, reader, snapshot, now, row)
        snapshot.positions["FUTGLDRUBF"] = 2
        reader.inspect_protective_stop = lambda *a, **kw: SimpleNamespace(order_id="changed-stop")
        with self.assertRaisesRegex(V20FinamBlocked, "SEALED_ENTRY_BROKER_STOP_ID_CHANGED"):
            _verify_sealed_protection(journal, reader, snapshot, now, row)

    def test_terminal_metadata_tolerance_never_masks_active_stop_or_duplicate_id(self):
        from TradingSystemLab.stage8_robot.production_broker_state import ProductionBrokerStateError
        from V20_TradingSystem_M15.v20_runtime.finam_execution import _v20_order_views
        terminal = {"order_id": "old-entry", "status": "ORDER_STATUS_FILLED",
                    "order": {"symbol": "GLDRUBF", "side": "SIDE_UNSPECIFIED",
                              "client_order_id": ""}}
        active = {"order_id": "active-stop", "status": "ORDER_STATUS_NEW",
                  "sltp_order": {"symbol": "GLDRUBF", "side": "SIDE_SELL",
                                 "client_order_id": "stop-key", "comment": "owned"}}
        views, omitted = _v20_order_views({"orders": [terminal, active]})
        self.assertEqual(omitted, 1)
        self.assertEqual(len(views), 1)
        self.assertTrue(views[0].active)
        invalid_active = dict(active, sltp_order=dict(active["sltp_order"], side="SIDE_UNSPECIFIED"))
        with self.assertRaisesRegex(ProductionBrokerStateError, "STAGE8_12_4_ORDER_REQUEST_INVALID"):
            _v20_order_views({"orders": [terminal, invalid_active]})
        with self.assertRaisesRegex(ProductionBrokerStateError, "STAGE8_12_4_ORDER_ID_INVALID"):
            _v20_order_views({"orders": [terminal, dict(active, order_id="old-entry")]})

class LiveAdmissionTests(unittest.TestCase):
    def fake_journal(self, root: Path):
        return SimpleNamespace(
            instance_root=root, robot_id="v20-shallow",
            account_hash=hashlib.sha256(b"v20-test-account").hexdigest(),
            store=StubStore(),
        )

    def test_20261106_second_position_gets_stop_before_prior_protected_entry_halt(self):
        # CNY is already protected; GLD ACK has no stop and a durable
        # pre-POST checkpoint. Prioritise GLD's protection without clearing
        # the halt, bypassing risk checks or creating a duplicate entry.
        from decimal import Decimal
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            cny = {"idempotency_key": "cny-key", "status": "RECONCILED",
                   "broker_order_id": "cny-entry", "payload": {
                       "symbol": "CNYRUBF", "finam_symbol": "FUTCNYRUBF",
                       "direction": "LONG", "entry_at": "2026-11-06T10:45:00",
                       "atr14": "0.01", "quantity": 20}}
            gld = {"idempotency_key": "gld-key", "status": "ACK",
                   "broker_order_id": "gld-entry", "payload": {
                       "symbol": "GLDRUBF", "finam_symbol": "FUTGLDRUBF",
                       "direction": "LONG", "entry_at": "2026-11-06T12:00:00",
                       "atr14": "29", "quantity": 11}}
            journal.store.rows = [cny, gld]
            journal.store.intents["gld-key"] = gld
            journal.store.intents["cny-key:stop"] = {"status": "ACK"}
            journal.store.values["execution_halt"] = "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION"
            journal.store.values["entry_submission:gld-key"] = {
                "account_sha256": journal.account_hash,
                "submitted_at": "2026-11-06T09:00:14+00:00"}
            journal.reconcile_order = Mock()
            snap = SimpleNamespace(positions={"FUTCNYRUBF": 20, "FUTGLDRUBF": 11}, orders=[])
            reader = SimpleNamespace(inspect_entry_fills=Mock(return_value={
                "matched_quantity": 11,
                "matched_unique_fills": [{"quantity": 11, "price": "10788.6"}]}))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     submit_protection_once=Mock())
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._ownership",
                       return_value=[cny, gld]), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._verify_sealed_protection"
            ) as sealed, patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                return_value={"GLDRUBF": {"price_step": "0.1"}}
            ), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.project_stop",
                return_value=Decimal("10729.9")
            ):
                state = _follow_existing(sender, datetime(
                    2026, 11, 6, 9, 0, 22, tzinfo=timezone.utc), snap)
            self.assertEqual(state, "STOP_ACK_NEEDS_BROKER_PROOF")
            sender.submit_protection_once.assert_called_once()
            self.assertEqual(sender.submit_protection_once.call_args.kwargs["key"], "gld-key")
            sealed.assert_not_called()
            self.assertEqual(journal.store.get("execution_halt"),
                             "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION")

    def valid_auth(self, journal, source):
        return {
            "schema": AUTH_SCHEMA, "robot_id": journal.robot_id,
            "account_sha256": journal.account_hash, "source_commit": source,
            "owner_approved": True, "execution_mode": "V20_FROZEN_M15_LIVE",
            "risk_fraction": "0.015", "initial_stop_atr": "2",
            "signals": "FROZEN_COMPLETED_M15_NEXT_OPEN",
            "symbols": list(SYMBOLS),
            "roundtrip_cost_rub": {
                "USDRUBF": "8.34", "CNYRUBF": "2.02",
                "GLDRUBF": "3.64", "IMOEXF": "4.16",
            },
        }

    def test_20261103_insufficient_go_skips_entry_without_halt_or_post(self):
        # Incident: OBV already had a fully protected IMOEX position;
        # a later candidate with insufficient free GO must NOT HALT.
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.account_risk import RiskBlocked
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            journal.prepare_entry = Mock(side_effect=RiskBlocked(
                "NO_ACCOUNT_RISK_OR_MARGIN_CAPACITY"))
            snapshot = SimpleNamespace(positions={}, orders=[])
            reader = SimpleNamespace(snapshot=lambda now: snapshot)
            sender = SimpleNamespace(
                journal=journal, reader=reader, source="0" * 40,
                auth_path=Path(tmp)/"safety"/"v20-live-authorization.json",
                auth=self.valid_auth(journal, "0" * 40),
                submit_entry_once=Mock(side_effect=AssertionError("NO_ORDER_POST")),
            )
            candidate = (object(), object(), object(), snapshot)
            calls = []
            def propose(*args, **kwargs):
                calls.append(kwargs["symbol"])
                return candidate if len(calls) == 1 else None
            with ExitStack() as stack:
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth",
                    return_value=sender.auth))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._entries",
                    return_value=[]))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._ownership"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=propose))
                result = run_cycle(sender, datetime(2026, 11, 3, 13, 15, tzinfo=timezone.utc))
            self.assertEqual(result, "NO_FROZEN_SIGNAL")
            self.assertEqual(calls, list(SYMBOLS))
            journal.prepare_entry.assert_called_once()
            sender.submit_entry_once.assert_not_called()

    def test_20261103_unsafe_risk_block_still_fails_closed(self):
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.account_risk import RiskBlocked
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            journal.prepare_entry = Mock(side_effect=RiskBlocked(
                "CROSS_ACCOUNT_RESERVATION"))
            reader = SimpleNamespace(snapshot=lambda now: SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(
                journal=journal, reader=reader, source="0" * 40,
                auth_path=Path(tmp)/"auth.json",
                auth=self.valid_auth(journal, "0" * 40),
                submit_entry_once=Mock())
            with ExitStack() as stack:
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth",
                    return_value=sender.auth))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._entries",
                    return_value=[]))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._ownership"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    return_value=(object(), object(), object(), object())))
                with self.assertRaisesRegex(RiskBlocked, "CROSS_ACCOUNT_RESERVATION"):
                    run_cycle(sender, datetime(2026, 11, 3, 13, 15, tzinfo=timezone.utc))
            sender.submit_entry_once.assert_not_called()

    def test_exact_owner_account_source_and_costs_mandatory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            safe = root / "safety"
            safe.mkdir()
            journal = self.fake_journal(root)
            path = safe / "v20-live-authorization.json"
            source = "0" * 40
            record = self.valid_auth(journal, source)
            path.write_text(json.dumps(record), encoding="utf-8")
            self.assertEqual(_safe_auth(path, journal=journal, source=source), record)
            for key, value in (("owner_approved", False),
                               ("account_sha256", "0"*64),
                               ("risk_fraction", "0.02"),
                               ("source_commit", "1"*40)):
                invalid = dict(record, **{key: value})
                path.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(V20FinamBlocked):
                    _safe_auth(path, journal=journal, source=source)
            record["roundtrip_cost_rub"]["CNYRUBF"] = "0"
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(V20FinamBlocked, "V20_LIVE_COST_INVALID"):
                _safe_auth(path, journal=journal, source=source)

    def test_no_auth_file_means_no_live(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            with self.assertRaisesRegex(V20FinamBlocked, "V20_LIVE_AUTH_FILE_REQUIRED"):
                _safe_auth(journal.instance_root/"safety"/"v20-live-authorization.json",
                           journal=journal, source="0"*40)

    def test_foreign_position_fails_before_new_entry(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            snapshot = SimpleNamespace(positions={"FUTCNYRUBF": 1}, orders=[])
            with self.assertRaisesRegex(V20FinamBlocked, "UNOWNED_BROKER_POSITION"):
                _ownership(journal, snapshot)

    def test_account_intents_must_not_share_same_instrument(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            key0, key1 = "entry-one", "entry-two"
            payload = {"kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
                       "robot_id": "v20-shallow",
                       "account_sha256": journal.account_hash,
                       "symbol": "CNYRUBF", "finam_symbol": "FUTCNYRUBF",
                       "direction": "LONG", "quantity": 1}
            journal.store.rows = [
                {"idempotency_key": key, "payload": payload}
                for key in (key0, key1)
            ]
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                       return_value={"CNYRUBF": {"finam_symbol": "FUTCNYRUBF"}}):
                with self.assertRaisesRegex(V20FinamBlocked, "TWO_POSITIONS"):
                    _ownership(journal, SimpleNamespace(positions={}, orders=[]))

    def test_halt_means_no_entry_even_at_m15_open(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k: SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            now = datetime(2026, 10, 26, 7, 0, 10, tzinfo=timezone.utc)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "HALTED"}, None)))
                propose = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open"))
                self.assertEqual(run_cycle(sender, now), "HALTED_NO_NEW_ENTRIES")
                propose.assert_not_called()

    def test_no_signal_claimed_once_per_bar_in_original_symbol_order(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k: SimpleNamespace(positions={}, orders=[]))
            auth = {"roundtrip_cost_rub": {x: "2.02" for x in SYMBOLS}}
            sender = SimpleNamespace(journal=journal, reader=reader, auth=auth,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            now = datetime(2026, 10, 26, 7, 15, 10, tzinfo=timezone.utc)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                propose = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    return_value=None))
                self.assertEqual(run_cycle(sender, now), "NO_FROZEN_SIGNAL")
                self.assertEqual([c.kwargs["symbol"] for c in propose.call_args_list],
                                 sorted(SYMBOLS))
                self.assertEqual(run_cycle(sender, now), "NO_FROZEN_SIGNAL")
                self.assertEqual(propose.call_count, 4)

    def test_weekend_entry_block_but_existing_exits_and_protection_continue(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            calls = []
            reader = SimpleNamespace(snapshot=lambda **kw: calls.append(kw) or
                                     SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                follow = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                propose = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open"))
                # Saturday 31 Oct and Sunday 1 Nov, both inside normal entry window.
                for day, utc_hour in ((31, 8), (1, 11)):
                    month = 10 if day == 31 else 11
                    now = datetime(2026, month, day, utc_hour, 15, 10,
                                   tzinfo=timezone.utc)
                    self.assertEqual(run_cycle(sender, now), "WEEKEND_NO_NEW_ENTRIES")
                self.assertEqual(len(calls), 2)  # broker reconciliation remains
                self.assertEqual(follow.call_count, 2)
                propose.assert_not_called()
                # A weekday-open position due for its frozen third observed
                # session exit MUST still reach existing followup/exit logic.
                follow.return_value = "FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT"
                self.assertEqual(run_cycle(sender, datetime(
                    2026, 10, 31, 8, 15, 10, tzinfo=timezone.utc)),
                    "FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT")
                self.assertEqual(follow.call_count, 3)
                propose.assert_not_called()

    def test_afterhours_m15_poll_is_skipped_but_broker_reconcile_runs(self):
        # Frozen signals: bar Open 10:00..17:00, NEXT_OPEN 10:15..17:15.
        # No strategy M15 history fetch after hours; broker protection stays active.
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            read_calls = []
            reader = SimpleNamespace(snapshot=lambda **k: read_calls.append(k) or
                                     SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth={"roundtrip_cost_rub": {x: "2.02" for x in SYMBOLS}},
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                follow = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                proposer = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=V20FinamBlocked("M15_FINAM_TIMESTAMP_OUT_OF_RANGE")))
                # MSK: 09:45, 17:30, 19:15 — no frozen entry can be opened.
                for utc_hour, utc_minute in ((6, 45), (14, 30), (16, 15)):
                    now = datetime(2026, 10, 28, utc_hour, utc_minute, 7,
                                   tzinfo=timezone.utc)
                    self.assertEqual(run_cycle(sender, now), "WAIT_NEXT_M15_OPEN")
                self.assertEqual(follow.call_count, 3)
                self.assertEqual(len(read_calls), 3)
                proposer.assert_not_called()
                self.assertEqual(journal.store.values, {})
                # Inside the entry window the raw validation remains strict,
                # but LIVE must skip the whole unsafe entry attempt, not HALT.
                self.assertEqual(run_cycle(sender, datetime(2026, 10, 28, 14, 15, 5,
                                                           tzinfo=timezone.utc)),
                                 "M15_TIMESTAMP_UNTRUSTED_NO_ENTRY")
                self.assertEqual(proposer.call_count, 1)
                self.assertEqual(journal.store.values, {})

    def test_inside_20261029_141500_msk_timestamp_skip_retries_without_post(self):
        # Actual incident: Inside at 2026-10-29 11:15:00.263995 UTC.
        # The archive contains no individual candle timestamps; never
        # accept an invalid witness or silently consume the bar's decision.
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            snapshots = []
            reader = SimpleNamespace(snapshot=lambda **k: snapshots.append(k) or
                                     SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth={"roundtrip_cost_rub": {x: "2.02" for x in SYMBOLS}},
                                     auth_path=Path(tmp)/"none", source="0"*40)
            t0 = datetime(2026, 10, 29, 11, 15, 0, 263995, tzinfo=timezone.utc)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                follow = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                proposer = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=[V20FinamBlocked("M15_FINAM_TIMESTAMP_OUT_OF_RANGE"),
                                 None, None, None, None]))
                submit = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport.submit_entry_once"))
                self.assertEqual(run_cycle(sender, t0),
                                 "M15_TIMESTAMP_UNTRUSTED_NO_ENTRY")
                self.assertEqual(proposer.call_count, 1)
                self.assertEqual(journal.store.values, {})
                submit.assert_not_called()
                # At 14:15:30 MSK, the same boundary may recover, with
                # original order of all four symbols and no invented fill.
                retry = t0.replace(second=30)
                self.assertEqual(run_cycle(sender, retry), "NO_FROZEN_SIGNAL")
                self.assertEqual(proposer.call_count, 5)
                self.assertEqual(len(snapshots), 2)
                self.assertEqual(follow.call_count, 2)
                submit.assert_not_called()

    def test_protected_open_position_late_m15_witness_retries_without_halt(self):
        # 30 Oct 2026 Shallow/GLDRUBF: FINAM 14:15 MSK Open was late.
        # This occurs AFTER a verified broker position and protective stop;
        # it must not permanently HALT or create any new order.
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            symbol, key = "GLDRUBF", "friday-gld-entry"
            entry = {"idempotency_key": key, "status": "RECONCILED",
                     "payload": {"kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
                                 "robot_id": journal.robot_id,
                                 "account_sha256": journal.account_hash,
                                 "symbol": symbol, "finam_symbol": "FUTGLDRUBF",
                                 "entry_at": "2026-10-30T12:45:00", "direction": "LONG"},
                     "broker_order_id": "entry-broker"}
            journal.store.rows = [entry]
            journal.store.intents[key+":stop"] = {"status": "RECONCILED",
                                                  "broker_order_id": "stop-broker"}
            journal.store.values["protected_fill:" + key] = {
                "account_sha256": journal.account_hash,
                "broker_order_id": "entry-broker", "broker_stop_id": "stop-broker",
                "filled_quantity": 1, "installed_stop": "101.5",
                "broker_stop_percent": "100",
                "risk_assessment": {"status": "PASS", "stop_conforms": True}}
            journal.reconcile_order = lambda **kw: None
            proof_calls = []
            snapshot = SimpleNamespace(positions={"FUTGLDRUBF": 1}, orders=[])
            reader = SimpleNamespace(
                snapshot=lambda **kw: snapshot,
                inspect_protective_stop=lambda *a, **kw: (proof_calls.append(kw)
                    or SimpleNamespace(order_id="stop-broker")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._ownership",
                                          return_value=[entry]))
                read = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.read_finam_m15_boundary",
                    side_effect=V20FinamBlocked("M15_NEXT_OPEN_WITNESS_MISSING")))
                submit = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport.submit_frozen_exit_once"))
                enter = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "HALTED"}, None)))
                now = datetime(2026, 10, 30, 11, 15, 3, tzinfo=timezone.utc)
                self.assertEqual(run_cycle(sender, now), "M15_EXIT_WITNESS_PENDING_RETRY")
                self.assertEqual(len(proof_calls), 1)
                read.assert_called_once()
                submit.assert_not_called()
                enter.assert_not_called()
                # Other malformed M15 evidence still fails closed.
                read.side_effect = V20FinamBlocked("M15_FINAM_TIMESTAMP_OUT_OF_RANGE")
                with self.assertRaisesRegex(V20FinamBlocked, "M15_FINAM_TIMESTAMP_OUT_OF_RANGE"):
                    run_cycle(sender, now)
                # Without confirmed broker protection even the delayed-witness
                # exception cannot authorize a healthy/pending state.
                journal.store.values["protected_fill:" + key]["broker_stop_percent"] = "0"
                read.side_effect = V20FinamBlocked("M15_NEXT_OPEN_WITNESS_MISSING")
                with self.assertRaisesRegex(V20FinamBlocked,
                                            "SEALED_ENTRY_DURABLE_PROTECTION_INVALID"):
                    run_cycle(sender, now)

    def test_timestamp_failure_in_position_followup_still_halts(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k:
                                     SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                side_effect=V20FinamBlocked("M15_FINAM_TIMESTAMP_OUT_OF_RANGE")
            ):
                with self.assertRaisesRegex(V20FinamBlocked,
                                            "M15_FINAM_TIMESTAMP_OUT_OF_RANGE"):
                    run_cycle(sender, datetime(2026, 10, 29, 11, 15, 0,
                                               tzinfo=timezone.utc))

    def test_other_live_entry_timestamp_faults_remain_strict(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k:
                                     SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth={"roundtrip_cost_rub": {x: "2.02" for x in SYMBOLS}},
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                return_value="BROKER_RECONCILED_PROTECTION_PASS"
            ), patch("V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                     return_value=({"state": "ARMED"}, None)), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                side_effect=V20FinamBlocked("M15_FINAM_GRID_MISMATCH")
            ):
                with self.assertRaisesRegex(V20FinamBlocked, "M15_FINAM_GRID_MISMATCH"):
                    run_cycle(sender, datetime(2026, 10, 29, 11, 15, 0,
                                               tzinfo=timezone.utc))

    def test_transient_broker_get_failures_never_submit_and_do_not_halt(self):
        for error in (FinamServerError("HTTP_503:account"),
                      FinamTimeout("account"), FinamRateLimit("orders")):
            with self.subTest(type=type(error).__name__), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                sender = SimpleNamespace(
                    journal=journal, reader=SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(error)),
                    auth_path=Path(tmp)/"none", source="0"*40)
                now = datetime(2026, 10, 27, 7, 0, 10, tzinfo=timezone.utc)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing"
                ) as follow:
                    with self.assertRaises(type(error)):
                        run_cycle(sender, now)
                    follow.assert_not_called()
                    self.assertEqual(journal.store.values, {})

    def test_20261110_initial_finam_remote_disconnected_retries_without_halt(self):
        # Actual Inside 2026-11-10 09:39:55 MSK: urllib's
        # http.client.RemoteDisconnected escapes FinamAPI's URLError catch.
        # A disconnected initial broker GET must never trigger a kill switch.
        from http.client import RemoteDisconnected
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **kw: (_ for _ in ()).throw(
                RemoteDisconnected("Remote end closed connection without response")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing"
            ) as follow, patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport.submit_entry_once"
            ) as place:
                with self.assertRaisesRegex(V20FinamSnapshotReadRetry,
                                            "FINAM_SNAPSHOT_REMOTE_DISCONNECTED"):
                    run_cycle(sender, datetime(2026, 11, 10, 6, 39, 55,
                                               tzinfo=timezone.utc))
                follow.assert_not_called()
                place.assert_not_called()
                self.assertEqual(journal.store.values, {})

    def test_night_snapshot_generic_http_400_408_retries_without_entry(self):
        for status in (400, 408):
            with self.subTest(status=status), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                    FinamError(f"HTTP_{status}:/v1/accounts/private/orders")))
                sender = SimpleNamespace(journal=journal, reader=reader,
                                         auth_path=Path(tmp)/"none", source="0"*40)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing"
                ) as follow:
                    with self.assertRaisesRegex(V20FinamSnapshotReadRetry,
                                                f"FINAM_SNAPSHOT_HTTP_{status}"):
                        run_cycle(sender, datetime(2026, 10, 29, 7, 11, 48, tzinfo=timezone.utc))
                    follow.assert_not_called()
                    self.assertEqual(journal.store.values, {})

    def test_closed_moex_night_flat_skips_finam_get_until_0650_msk(self):
        # Exchange closed 23:50..06:50 MSK: no account/orders GET,
        # no new order, no switch mutation; start/finish are exact.
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                AssertionError("NO_FINAM_GET_DURING_CLOSED_FLAT")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                return_value=({"state": "ARMED"}, None)
            ), patch("V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing") as follow:
                for stamp in (
                    datetime(2026, 10, 29, 20, 50, tzinfo=timezone.utc),
                    datetime(2026, 10, 30, 2, 11, 2, tzinfo=timezone.utc),
                    datetime(2026, 10, 30, 3, 49, 59, tzinfo=timezone.utc),
                ):
                    self.assertEqual(run_cycle(sender, stamp), "WAIT_NEXT_M15_OPEN")
                    self.assertTrue(reader._closed_night_flat_no_get)
                follow.assert_not_called()
                self.assertEqual(journal.store.values, {})
                # At 06:50 market reopening, a fresh broker snapshot is
                # MANDATORY; never treat a prior flat ledger as live proof.
                with self.assertRaisesRegex(AssertionError, "NO_FINAM_GET_DURING_CLOSED_FLAT"):
                    run_cycle(sender, datetime(2026, 10, 30, 3, 50, tzinfo=timezone.utc))
                self.assertFalse(reader._closed_night_flat_no_get)
                # At 23:49:59 Moscow the exchange has not closed.
                with self.assertRaisesRegex(AssertionError, "NO_FINAM_GET_DURING_CLOSED_FLAT"):
                    run_cycle(sender, datetime(2026, 10, 29, 20, 49, 59, tzinfo=timezone.utc))

    def test_closed_night_protected_throttle_requires_broker_stop_and_settled_entry(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            key, symbol = "protected-entry", "FUTCNYRUBF"
            entry = {"idempotency_key": key, "status": "RECONCILED",
                     "payload": {"kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
                                 "robot_id": journal.robot_id,
                                 "account_sha256": journal.account_hash,
                                 "symbol": "CNYRUBF", "finam_symbol": symbol}}
            journal.store.rows = [entry]
            journal.store.intents[key + ":stop"] = {"status": "RECONCILED"}
            journal.store.values["protected_fill:" + key] = {
                "broker_stop_id": "stop-1", "filled_quantity": 1,
                "broker_stop_percent": "100"}
            stop = SimpleNamespace(active=True, kind="SLTP", symbol=symbol, order_id="stop-1")
            snap = SimpleNamespace(positions={symbol: 1}, orders=[stop])
            reader = SimpleNamespace(snapshot=lambda **kwargs: snap)
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                follow = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                night = datetime(2026, 10, 30, 2, 11, tzinfo=timezone.utc)
                self.assertEqual(run_cycle(sender, night), "MOEX_CLOSED_PROTECTED_MONITOR")
                self.assertEqual(_night_protected_sleep_seconds(night), 120)
                self.assertEqual(_night_protected_sleep_seconds(
                    datetime(2026, 10, 30, 3, 49, 59, tzinfo=timezone.utc)), 1)
                self.assertEqual(_night_protected_sleep_seconds(
                    datetime(2026, 10, 30, 3, 50, tzinfo=timezone.utc)), 0)
                self.assertEqual(run_cycle(sender, datetime(
                    2026, 10, 30, 3, 50, tzinfo=timezone.utc)), "WAIT_NEXT_M15_OPEN")
                entry["status"] = "PARTIAL_FILL"
                self.assertEqual(run_cycle(sender, night), "WAIT_NEXT_M15_OPEN")
                entry["status"] = "RECONCILED"
                snap.orders = []
                self.assertEqual(run_cycle(sender, night), "WAIT_NEXT_M15_OPEN")
                snap.orders = [stop, SimpleNamespace(active=True, kind="REGULAR")]
                self.assertEqual(run_cycle(sender, night), "WAIT_NEXT_M15_OPEN")
                snap.orders = [stop]
                journal.store.intents[key + ":cancel-after-flat"] = {"status": "ACK"}
                self.assertEqual(run_cycle(sender, night), "WAIT_NEXT_M15_OPEN")
                self.assertEqual(follow.call_count, 6)

    def test_closed_night_unsettled_entry_still_requires_broker_reconcile(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            journal.store.rows = [{"idempotency_key": "pending", "payload": {"kind": "ENTRY"}}]
            reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                FinamServerError("HTTP_503:account")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                with self.assertRaises(FinamServerError):
                    run_cycle(sender, datetime(2026, 10, 30, 2, 11, tzinfo=timezone.utc))
                self.assertFalse(reader._closed_night_flat_no_get)

    def test_closed_night_orphan_stop_never_skips_broker(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            journal.store.rows = [{"idempotency_key": "orphan", "payload": {"kind": "STOP"}}]
            reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                FinamTimeout("account")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                with self.assertRaises(FinamTimeout):
                    run_cycle(sender, datetime(2026, 10, 30, 2, 11, tzinfo=timezone.utc))
                self.assertFalse(reader._closed_night_flat_no_get)

    def test_closed_night_halted_flat_does_not_poll_or_rearm(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                AssertionError("HALTED_NO_GET")))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                return_value=({"state": "HALTED"}, None)
            ):
                self.assertEqual(run_cycle(sender, datetime(2026, 10, 30, 2, 11, tzinfo=timezone.utc)),
                                 "HALTED_NO_NEW_ENTRIES")
                self.assertFalse(reader._closed_night_flat_no_get)

    def test_20261030_night_flat_snapshot_http_fault_is_retry_not_halt(self):
        # 3 real robots experienced 5xx storm followed by an unclassified
        # FinamError at 05:11/05:41 Moscow. Synthetic individual HTTP
        # classes: actual status is NOT available in the exported journal.
        for error in (
            FinamError("HTTP_409:/v1/accounts/isolated-test/orders"),
            FinamError("HTTP_422:/v1/accounts/isolated-test"),
            FinamNotFound("/v1/accounts/isolated-test/orders"),
        ):
            with self.subTest(error=type(error).__name__ + str(error)), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                reader = SimpleNamespace(
                    account_id="isolated-test",
                    snapshot=lambda **kw: (_ for _ in ()).throw(error))
                sender = SimpleNamespace(
                    journal=journal, reader=reader,
                    auth_path=Path(tmp)/"none", source="0"*40)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing"
                ) as follow:
                    with self.assertRaisesRegex(V20FinamSnapshotReadRetry, "FINAM_NIGHT_SNAPSHOT_HTTP_"):
                        run_cycle(sender, datetime(2026, 10, 30, 7, 11, 2, tzinfo=timezone.utc))
                    follow.assert_not_called()
                    self.assertEqual(journal.store.values, {})
                    self.assertEqual(journal.store.all_intents(), [])

    def test_night_snapshot_fault_does_not_relax_broker_ownership_or_auth(self):
        account = "isolated-test"
        for error in (
            FinamError("HTTP_401:/v1/accounts/" + account),
            FinamError("HTTP_403:/v1/accounts/" + account),
            FinamError("HTTP_422:/v1/assets/example/params"),
            FinamError("HTTP_409:/v1/accounts/foreign/orders"),
        ):
            with self.subTest(error=str(error)), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                reader = SimpleNamespace(account_id=account, snapshot=lambda **kw: (_ for _ in ()).throw(error))
                sender = SimpleNamespace(journal=journal, reader=reader,
                                         auth_path=Path(tmp)/"none", source="0"*40)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                    with self.assertRaises(type(error)):
                        run_cycle(sender, datetime(2026, 10, 30, 7, 11, 2, tzinfo=timezone.utc))
                    self.assertEqual(journal.store.values, {})

        for state in ("unsettled", "in_session", "execution_halt"):
            with self.subTest(state=state), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                if state == "unsettled":
                    journal.store.rows = [{"idempotency_key": "entry-key", "payload": {"kind": "ENTRY"}}]
                if state == "execution_halt":
                    journal.store.put("execution_halt", "MANUAL_OR_BROKER_FAULT")
                error = FinamError("HTTP_422:/v1/accounts/" + account + "/orders")
                reader = SimpleNamespace(account_id=account, snapshot=lambda **kw: (_ for _ in ()).throw(error))
                sender = SimpleNamespace(journal=journal, reader=reader,
                                         auth_path=Path(tmp)/"none", source="0"*40)
                now = datetime(2026, 10, 30, 8 if state == "in_session" else 2, 11, 2,
                               tzinfo=timezone.utc)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                    with self.assertRaisesRegex(FinamError, "HTTP_422"):
                        run_cycle(sender, now)

    def test_other_snapshot_errors_and_follow_get_remain_strict_halt(self):
        for error in (FinamError("HTTP_401:/v1/accounts/private"),
                      FinamError("HTTP_403:/v1/accounts/private"),
                      FinamError("HTTP_422:/v1/accounts/private"),
                      FinamUncertainSubmission("RECONCILIATION_REQUIRED")):
            with self.subTest(error=str(error)), TemporaryDirectory() as tmp:
                journal = self.fake_journal(Path(tmp))
                reader = SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(error))
                sender = SimpleNamespace(journal=journal, reader=reader,
                                         auth_path=Path(tmp)/"none", source="0"*40)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                    with self.assertRaises(type(error)):
                        run_cycle(sender, datetime(2026, 10, 29, 7, 11, 48, tzinfo=timezone.utc))
                    self.assertEqual(journal.store.values, {})
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            sender = SimpleNamespace(journal=journal,
                                     reader=SimpleNamespace(snapshot=lambda **k: object()),
                                     auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                side_effect=FinamError("HTTP_400:/v1/accounts/private/trades")):
                with self.assertRaisesRegex(FinamError, "HTTP_400"):
                    run_cycle(sender, datetime(2026, 10, 29, 7, 11, 48, tzinfo=timezone.utc))

    def test_transient_m15_signal_get_failure_skips_boundary_without_entry(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            reader = SimpleNamespace(snapshot=lambda **k: SimpleNamespace(positions={}, orders=[]))
            sender = SimpleNamespace(journal=journal, reader=reader,
                                     auth={"roundtrip_cost_rub": {x: "2.02" for x in SYMBOLS}},
                                     auth_path=Path(tmp)/"none", source="0"*40)
            now = datetime(2026, 10, 27, 7, 15, 10, tzinfo=timezone.utc)
            with ExitStack() as stack:
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                proposer = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=FinamServerError("HTTP_503:bars")))
                with self.assertRaises(FinamServerError):
                    run_cycle(sender, now)
                self.assertEqual(proposer.call_count, 1)
                self.assertEqual(journal.store.values, {})

    def test_order_post_uncertainty_and_broker_invariants_are_not_swallowed(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            sender = SimpleNamespace(
                journal=journal,
                reader=SimpleNamespace(snapshot=lambda **k: (_ for _ in ()).throw(
                    FinamUncertainSubmission("RECONCILIATION_REQUIRED"))),
                auth_path=Path(tmp)/"none", source="0"*40)
            with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"):
                with self.assertRaises(FinamUncertainSubmission):
                    run_cycle(sender, datetime(2026, 10, 27, 7, 0, 10, tzinfo=timezone.utc))

    def test_live_timestamp_skip_writes_market_only_evidence_to_existing_jsonl(self):
        class EndCycle(BaseException):
            pass

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            instance = root / "robots" / "shallow"
            (instance / "logs").mkdir(parents=True)
            journal = self.fake_journal(instance)
            account = "v20-test-account"
            reader = SimpleNamespace(authenticate=lambda: None)
            details = {
                "symbol": "USDRUBF", "reason": "AFTER_NOW",
                "received_utc": "2026-10-29T11:30:00+00:00",
                "request_start_utc": "2026-10-09T11:15:00+00:00",
                "request_end_exclusive_utc": "2026-10-29T11:30:00+00:00",
                "observed_utc": "2026-10-29T11:15:00.264000+00:00",
            }
            def cycle(*_args):
                reader._m15_timestamp_diagnostic = details
                return "M15_TIMESTAMP_UNTRUSTED_NO_ENTRY"

            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", {
                    "V20_FINAM_ACCOUNT": account, "V20_FINAM_TOKEN": "synthetic",
                    "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest(),
                }))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.FinamAPI"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=reader))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                                          side_effect=cycle))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                                          side_effect=EndCycle()))
                with self.assertRaises(EndCycle):
                    run(root=root, robot="v20-shallow", source="0" * 40)
            rows = [json.loads(line) for line in
                    (instance / "logs" / "live-m15.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["state"], "M15_TIMESTAMP_UNTRUSTED_NO_ENTRY")
            self.assertEqual(rows[0]["m15_rejected_bar"], details)
            self.assertNotIn(account, json.dumps(rows))
            self.assertNotIn("synthetic", json.dumps(rows))

    def test_20261112_1500_m15_errors_retry_only_when_broker_flat(self):
        # Exact 12 Nov incident: OBV MemoryError, Inside pandas ParserError,
        # Shallow H1 registry OSError. All fail in disposable CSV / M15
        # signal preparation, before any durable intent or FINAM order POST.
        from pandas.errors import ParserError
        from TradingSystemLab.stage8_robot.production_runtime import ProductionRuntimeError
        from unittest.mock import Mock
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            flat = SimpleNamespace(positions={}, orders=())
            reader = SimpleNamespace(snapshot=lambda **kw: flat)
            sender = SimpleNamespace(
                journal=journal, reader=reader, auth_path=Path(tmp)/"auth.json",
                source="0" * 40, auth=self.valid_auth(journal, "0" * 40),
                submit_entry_once=Mock())
            at = datetime(2026, 11, 12, 12, 0, 10, tzinfo=timezone.utc)
            for problem, label in (
                (MemoryError(), "M15_READONLY_MEMORY"),
                (ParserError("broken temporary CSV"), "M15_READONLY_PARSER"),
                (ProductionRuntimeError("PRODUCTION_REGISTRY_UNREADABLE"),
                 "M15_READONLY_REGISTRY"),
            ):
                with ExitStack() as stack:
                    stack.enter_context(patch(
                        "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                    stack.enter_context(patch(
                        "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                        return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                    stack.enter_context(patch(
                        "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                        return_value=({"state": "ARMED"}, None)))
                    proposer = stack.enter_context(patch(
                        "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                        side_effect=problem))
                    with self.assertRaisesRegex(V20M15SignalReadRetry, label):
                        run_cycle(sender, at)
                    proposer.assert_called_once()
                sender.submit_entry_once.assert_not_called()
                self.assertEqual(journal.store.values, {})
            # A different registry error is NOT an environmental retry.
            with ExitStack() as stack:
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=ProductionRuntimeError("PRODUCTION_REGISTRY_AUTHORITY_INVALID")))
                with self.assertRaisesRegex(ProductionRuntimeError,
                                            "PRODUCTION_REGISTRY_AUTHORITY_INVALID"):
                    run_cycle(sender, at)
            # Never retry resource/CSV failures with an open broker position.
            reader.snapshot = lambda **kw: SimpleNamespace(
                positions={"FUTIMOEXF": 1}, orders=())
            with ExitStack() as stack:
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._follow_existing",
                    return_value="BROKER_RECONCILED_PROTECTION_PASS"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
                    return_value=({"state": "ARMED"}, None)))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.propose_finam_m15_next_open",
                    side_effect=MemoryError()))
                with self.assertRaises(MemoryError):
                    run_cycle(sender, at)
            sender.submit_entry_once.assert_not_called()

    def test_20261112_m15_read_only_failures_halt_after_three(self):
        class EndAfterThird(BaseException):
            pass
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            instance = root / "robots" / "obv"
            (instance / "logs").mkdir(parents=True)
            journal = self.fake_journal(instance)
            account = "m15-test-account"
            env = {"V20_FINAM_ACCOUNT": account,
                   "V20_FINAM_TOKEN": "synthetic-token",
                   "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest()}
            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", env))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=SimpleNamespace(authenticate=lambda: None)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                    side_effect=[V20M15SignalReadRetry("M15_READONLY_MEMORY")] * 3))
                halt = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.emergency_halt"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                    side_effect=[None, None, EndAfterThird()]))
                with self.assertRaises(EndAfterThird):
                    run(root=root, robot="v20-obv", source="0" * 40)
                halt.assert_called_once_with(instance)
            rows = [json.loads(line) for line in
                    (instance / "logs" / "live-m15.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["state"] for r in rows], [
                "FAULT_M15_READONLY_MEMORY", "FAULT_M15_READONLY_MEMORY",
                "HALT_M15_READONLY_FAILURE_PERSISTENT"])

    def test_20261110_finam_get_401_retries_only_read_not_trade(self):
        from TradingSystemLab.stage8_robot.finam_api import FinamAPI
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20FinamAPI
        api = V20FinamAPI("synthetic-token")
        account_path = "/v1/accounts/example/orders"
        with patch.object(FinamAPI, "_request",
                          side_effect=FinamError("HTTP_401:" + account_path)):
            with self.assertRaisesRegex(V20FinamSnapshotReadRetry,
                                        "FINAM_READ_AUTH_HTTP_401_UNVERIFIED"):
                api._request("GET", account_path)
            # A failed trading submission must never be reclassified as a
            # safe repeatable broker read or session authorization.
            with self.assertRaisesRegex(FinamError, "HTTP_401:"):
                api._request("POST", account_path, {"symbol": "USDRUBF"})
            with self.assertRaisesRegex(FinamError, "HTTP_401:"):
                api._request("DELETE", account_path)
        # Session creation is authentication-only POST and safe for the
        # same BOUNDED retry. A 401 from an unrelated endpoint stays strict.
        with patch.object(FinamAPI, "_request",
                          side_effect=FinamError("HTTP_401:/v1/sessions")):
            with self.assertRaisesRegex(V20FinamSnapshotReadRetry,
                                        "FINAM_READ_AUTH_HTTP_401_UNVERIFIED"):
                api._request("POST", "/v1/sessions", {"secret": "synthetic"}, auth=False)
            with self.assertRaisesRegex(FinamError, "HTTP_401:/v1/sessions"):
                api._request("GET", account_path)
        with patch.object(FinamAPI, "_request",
                          side_effect=FinamError("HTTP_401:/v1/sessions/details")):
            with self.assertRaisesRegex(FinamError, "HTTP_401:/v1/sessions/details"):
                api._request("POST", "/v1/sessions/details", {"token": "synthetic"},
                             auth=False)

    def test_20261110_obv_get_401_retries_twice_then_halts(self):
        class EndAfterThird(BaseException):
            pass
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            instance = root / "robots" / "obv"
            (instance / "logs").mkdir(parents=True)
            journal = self.fake_journal(instance)
            account = "test-401-account"
            env = {"V20_FINAM_ACCOUNT": account,
                   "V20_FINAM_TOKEN": "synthetic-token",
                   "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest()}
            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", env))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=SimpleNamespace(authenticate=lambda: None)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                cycles = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                    side_effect=[V20FinamSnapshotReadRetry("FINAM_READ_AUTH_HTTP_401_UNVERIFIED")] * 3))
                halt = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.emergency_halt"))
                sleep = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                    side_effect=[None, None, EndAfterThird()]))
                with self.assertRaises(EndAfterThird):
                    run(root=root, robot="v20-obv", source="0" * 40)
                self.assertEqual(cycles.call_count, 3)
                self.assertEqual([c.args[0] for c in sleep.call_args_list], [3, 3, 3])
                halt.assert_called_once_with(instance)
            rows = [json.loads(line) for line in
                    (instance / "logs" / "live-m15.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["state"] for r in rows], [
                "FAULT_FINAM_READ_AUTH_HTTP_401_UNVERIFIED",
                "FAULT_FINAM_READ_AUTH_HTTP_401_UNVERIFIED",
                "HALT_FINAM_READ_AUTH_HTTP_401_PERSISTENT"])

    def test_20261110_obv_get_401_counter_resets_on_recovery(self):
        class EndAfterSuccess(BaseException):
            pass
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            instance = root / "robots" / "obv"
            (instance / "logs").mkdir(parents=True)
            journal = self.fake_journal(instance)
            account = "test-401-account"
            env = {"V20_FINAM_ACCOUNT": account,
                   "V20_FINAM_TOKEN": "synthetic-token",
                   "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest()}
            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", env))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=SimpleNamespace(authenticate=lambda: None)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                    side_effect=[V20FinamSnapshotReadRetry("FINAM_READ_AUTH_HTTP_401_UNVERIFIED"),
                                 "WAIT_NEXT_M15_OPEN",
                                 V20FinamSnapshotReadRetry("FINAM_READ_AUTH_HTTP_401_UNVERIFIED"),
                                 V20FinamSnapshotReadRetry("FINAM_READ_AUTH_HTTP_401_UNVERIFIED"),
                                 "WAIT_NEXT_M15_OPEN"]))
                halt = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.emergency_halt"))
                stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                    side_effect=[None, None, None, None, EndAfterSuccess()]))
                with self.assertRaises(EndAfterSuccess):
                    run(root=root, robot="v20-obv", source="0" * 40)
                halt.assert_not_called()

    def test_h1_style_broker_fault_retry_keeps_process_and_existing_switch(self):
        class EndAfterRecoveredCycle(BaseException):
            pass

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            robot = "v20-shallow"
            instance = root / "robots" / "shallow"
            (instance / "logs").mkdir(parents=True)
            journal = self.fake_journal(instance)
            account = "v20-test-account"
            env = {
                "V20_FINAM_ACCOUNT": account,
                "V20_FINAM_TOKEN": "synthetic-token",
                "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest(),
            }
            reader = SimpleNamespace(authenticate=lambda: None)
            cycle = [FinamServerError("HTTP_503:GET"),
                     V20FinamSnapshotReadRetry("FINAM_SNAPSHOT_HTTP_400"),
                     "WAIT_NEXT_M15_OPEN"]
            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", env))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.FinamAPI"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=reader))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                run_mock = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                    side_effect=cycle))
                halt = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.emergency_halt"))
                sleep = stack.enter_context(patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                    side_effect=[None, None, EndAfterRecoveredCycle()]))
                with self.assertRaises(EndAfterRecoveredCycle):
                    run(root=root, robot=robot, source="0" * 40)
                self.assertEqual(run_mock.call_count, 3)
                self.assertEqual([x.args[0] for x in sleep.call_args_list], [3, 3, 30])
                halt.assert_not_called()
            rows = [json.loads(x) for x in
                    (instance/"logs"/"live-m15.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["state"] for row in rows],
                             ["FAULT_FINAM_HTTP_503", "FAULT_FINAM_SNAPSHOT_HTTP_400",
                              "WAIT_NEXT_M15_OPEN"])

    def test_h1_style_unsafe_fault_halts_entries_but_does_not_terminate_process(self):
        class EndAfterSecondCycle(BaseException):
            pass

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "V20Lab"
            instance = root / "robots" / "shallow"
            (instance / "logs").mkdir(parents=True)
            account = "v20-test-account"
            journal = self.fake_journal(instance)
            env = {
                "V20_FINAM_ACCOUNT": account, "V20_FINAM_TOKEN": "synthetic-token",
                "V20_FINAM_ACCOUNT_SHA256": hashlib.sha256(account.encode()).hexdigest(),
            }
            with ExitStack() as stack:
                stack.enter_context(patch.dict("os.environ", env))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal",
                                          return_value=nullcontext(journal)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.FinamAPI"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter",
                                          return_value=SimpleNamespace(authenticate=lambda: None)))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport"))
                cycles = stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.run_cycle",
                                                   side_effect=[V20FinamBlocked("V20_LIVE_UNOWNED_BROKER_POSITION"),
                                                                "HALTED_NO_NEW_ENTRIES"]))
                halted = stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.emergency_halt"))
                stack.enter_context(patch("V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                                          side_effect=[None, EndAfterSecondCycle()]))
                with self.assertRaises(EndAfterSecondCycle):
                    run(root=root, robot="v20-shallow", source="0" * 40)
                self.assertEqual(cycles.call_count, 2)
                halted.assert_called_once_with(instance)
            lines=(instance/"logs"/"live-m15.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(row)["state"] for row in lines],
                             ["HALT_V20_LIVE_UNOWNED_BROKER_POSITION","HALTED_NO_NEW_ENTRIES"])

    def test_foreign_active_order_is_refused(self):
        with TemporaryDirectory() as tmp:
            journal = self.fake_journal(Path(tmp))
            order = SimpleNamespace(active=True, client_order_id="unknown",
                                    symbol="FUTCNYRUBF", kind="REGULAR")
            with self.assertRaisesRegex(V20FinamBlocked, "FOREIGN_OR_DUPLICATE_ACTIVE"):
                _ownership(journal, SimpleNamespace(positions={}, orders=[order]))


@unittest.skipUnless(os.environ.get("V20_DERIVED_INCIDENT_TEST") == "1",
                     "built BASE+12 derived worker only")
class Incident20261201DerivedWorkerTests(unittest.TestCase):
    def incident(self):
        from contextlib import nullcontext
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.tests.test_r070_v20_protection_handoff import (
            R070OperatorAdoptionTests,
        )
        d, data, disabled, manual = R070OperatorAdoptionTests().manual_case()
        key = d.entry_key
        closed_key = key + ":closed-gld"
        imo_payload = {
            **d.store.intent(key)["payload"], "kind": "ENTRY",
            "mode": "PRETRADE_NOT_AUTHORIZED", "robot_id": d.reader.robot_id,
            "account_sha256": d.reader.account_hash,
        }
        closed_payload = {
            "kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
            "robot_id": d.reader.robot_id, "account_sha256": d.reader.account_hash,
            "symbol": "CNYRUBF", "finam_symbol": "CNYRUBF@FUT",
            "direction": "LONG", "quantity": 2,
        }
        rows = [
            {"idempotency_key": key, "status": "RECONCILED",
             "broker_order_id": d.entry.order_id, "payload": imo_payload},
            {"idempotency_key": closed_key, "status": "RECONCILED",
             "broker_order_id": "closed-entry-order", "payload": closed_payload},
        ]
        previous_intent = d.store.intent.side_effect
        closed_wire = {
            "symbol": "CNYRUBF@FUT", "side": "SIDE_SELL",
            "client_order_id": "closed-stop-client", "comment": closed_key + ":stop",
            "quantity_sl": {"value": "100"}, "quantity_tp": {"value": "100"},
            "sl_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
            "tp_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
            "sl_price": {"value": "12"}, "tp_price": {"value": "14"},
            "valid_before": "VALID_BEFORE_GOOD_TILL_CANCEL",
        }
        from TradingSystemLab.stage8_robot.production_broker_state import BrokerOrderView
        closed_stop = BrokerOrderView(
            "closed-stop", "SL_EXECUTED", False, "SLTP", "CNYRUBF@FUT",
            "closed-stop-client", closed_key + ":stop", "SIDE_SELL", closed_wire)
        d.store.intent = Mock(side_effect=lambda target:
            rows[0] if target == key else
            rows[1] if target == closed_key else
            {"status": "ACK", "broker_order_id": "closed-stop",
             "payload": {"kind": "STOP", "wire": closed_wire}}
            if target == closed_key + ":stop" else previous_intent(target))
        d.store.all_intents = Mock(return_value=rows)
        previous_get = d.store.get.side_effect
        values = {
            "r070_protect3:" + key: data["rec"],
            "execution_halt": data["halt"],
            "risk_reservations": {key: {"quantity": 2}, closed_key: {"quantity": 2}},
            "protected_fill:" + closed_key: {
                "account_sha256": d.reader.account_hash,
                "broker_order_id": "closed-entry-order", "broker_stop_id": "closed-stop",
                "broker_stop_percent": "100", "filled_quantity": 2,
                "installed_stop": "12", "average_exact": "13",
                "risk_assessment": {"status": "PASS", "stop_conforms": True},
            },
        }
        d.store.get = Mock(side_effect=lambda name, default=None:
            values.get(name, previous_get(name, default)))
        d.store.put = Mock(side_effect=lambda name, value: values.__setitem__(name, value))
        d.store.transaction = Mock(return_value=nullcontext())
        d.snapshot = replace(d.snapshot, orders=(*d.snapshot.orders, closed_stop))
        d.reader.api = Mock()
        d.registry = {**d.registry, "CNYRUBF": {
            "finam_symbol": "CNYRUBF@FUT", "price_step": "0.001"}}
        return d, values, closed_key

    def transport_sender(self, journal, reader):
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20SingleTradeTransport
        sender = SimpleNamespace(journal=journal, reader=reader, _live_mode=True,
                                 _permit=Mock(return_value={}))
        sender.cancel_stop_after_flat_once = Mock(
            side_effect=lambda **kwargs:
                V20SingleTradeTransport.cancel_stop_after_flat_once(sender, **kwargs))
        return sender

    def test_halt_cleans_closed_entry_and_adopts_manual_without_broker_writes(self):
        from dataclasses import replace
        from unittest.mock import Mock, patch
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        for client_id, measure in (("", "VALUE"),
                                   ("operator-defined-client", "VALUE"),
                                   ("operator-defined-client", "PERCENT")):
            with self.subTest(client_id=client_id, measure=measure):
                d, values, closed_key = self.incident()
                manual = next(order for order in d.snapshot.orders
                              if order.order_id == "operator-999")
                request = {**manual.request, "client_order_id": client_id}
                if measure == "PERCENT":
                    request.update(quantity_sl={"value": "100"}, quantity_tp={"value": "100"},
                                   sl_qty_measure="SLTP_QTY_MEASURE_PERCENT",
                                   tp_qty_measure="SLTP_QTY_MEASURE_PERCENT")
                manual = replace(manual, client_order_id=client_id, request=request)
                d.snapshot = replace(d.snapshot, orders=tuple(
                    manual if order.order_id == manual.order_id else order
                    for order in d.snapshot.orders))
                d.reader.snapshot = Mock(return_value=d.snapshot)
                sender = SimpleNamespace(journal=d.journal, reader=d.reader)
                with patch("V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                           return_value=d.registry), patch(
                           "TradingSystemLab.stage8_robot.production_runtime._load_registry",
                           return_value=d.registry):
                    with self.assertRaisesRegex(V20FinamBlocked, "POST_FILL_RISK_HALTED"):
                        _follow_existing(sender, d.now, d.snapshot)
                    self.assertEqual(values["flat_cleanup:" + closed_key]["status"],
                                     "STOP_EXECUTED_FINAM_FLAT")
                    self.assertNotIn(closed_key, values["risk_reservations"])
                    self.assertIsNone(values.get("flat_cleanup:" + d.entry_key))
                    rec = values["r070_protect3:" + d.entry_key]
                    self.assertEqual(rec["state"], "PROTECTED")
                    self.assertTrue(rec["operator_adopted"])
                    self.assertEqual(rec["operator_wire"], request)
                    self.assertEqual(values["execution_halt"], "PROTECT3_UNPROTECTED_OR_UNKNOWN")
                    count = d.store.put.call_count
                    with self.assertRaisesRegex(V20FinamBlocked, "POST_FILL_RISK_HALTED"):
                        _follow_existing(sender, d.now, d.snapshot)
                    self.assertEqual(d.store.put.call_count, count)
                d.reader.api.cancel_order.assert_not_called()
                d.reader.api.place_sltp_order.assert_not_called()

    def test_halt_allows_real_no_active_cleanup_once_without_broker_writes(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        raw, journal, snapshot, reader, entry = LiveWatchingStopMissingClientIdTests().example()
        key = entry["idempotency_key"]
        journal.store.intents[key] = entry
        journal.store.intents[key + ":frozen-exit"] = {
            "status": "ACK", "payload": {"kind": "FROZEN_EXIT"}}
        journal.store.values.update(execution_halt="PROTECT3_UNPROTECTED_OR_UNKNOWN",
                                    risk_reservations={key: {"quantity": 2}})
        journal.store.transaction = lambda: nullcontext()
        journal.store.put = Mock(side_effect=journal.store.values.__setitem__)
        disabled = replace(snapshot.orders[0], active=False, status="DISABLED")
        flat = replace(snapshot, positions={}, orders=(disabled,))
        reader = SimpleNamespace(_fresh=Mock(), snapshot=Mock(return_value=flat),
                                 api=Mock(), account_id="test-account")
        sender = self.transport_sender(journal, reader)
        self.assertEqual(_follow_existing(sender, flat.observed_at, flat),
                         "BROKER_FLAT_NO_ACTIVE_STOP")
        marker = journal.store.values["flat_cleanup:" + key]
        self.assertEqual(marker["status"], "BROKER_FLAT_NO_ACTIVE_STOP")
        self.assertNotIn(key, journal.store.values["risk_reservations"])
        self.assertEqual(journal.store.put.call_count, 2)
        self.assertEqual(_follow_existing(sender, flat.observed_at, flat),
                         "BROKER_RECONCILED_PROTECTION_PASS")
        self.assertEqual(journal.store.put.call_count, 2)
        self.assertIs(journal.store.values["flat_cleanup:" + key], marker)
        sender.cancel_stop_after_flat_once.assert_called_once()
        reader.api.cancel_order.assert_not_called()
        reader.api.place_sltp_order.assert_not_called()

    def test_refreshed_active_stop_never_cancelled_during_halt_cleanup(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        raw, journal, snapshot, reader, entry = LiveWatchingStopMissingClientIdTests().example()
        key = entry["idempotency_key"]
        journal.store.intents[key] = entry
        journal.store.intents[key + ":frozen-exit"] = {
            "status": "ACK", "payload": {"kind": "FROZEN_EXIT"}}
        journal.store.values.update(execution_halt="PROTECT3_UNPROTECTED_OR_UNKNOWN",
                                    risk_reservations={key: {"quantity": 2}})
        journal.store.transaction = lambda: nullcontext()
        journal.store.put = Mock(side_effect=journal.store.values.__setitem__)
        journal.store.persist_intent = lambda name, payload: journal.store.intents.__setitem__(
            name, {"status": "INTENT_PERSISTED", "payload": payload})
        journal.store.transition_intent = lambda name, status, broker_id=None: (
            journal.store.intents[name].update(status=status, broker_order_id=broker_id))
        disabled = replace(snapshot.orders[0], active=False, status="DISABLED")
        requested = replace(snapshot, positions={}, orders=(disabled,))
        refreshed = replace(requested, orders=(replace(
            disabled, active=True, status="WATCHING"),))
        reader = SimpleNamespace(_fresh=Mock(), snapshot=Mock(return_value=refreshed),
                                 api=Mock(), account_id="test-account")
        sender = self.transport_sender(journal, reader)
        self.assertEqual(_follow_existing(sender, requested.observed_at, requested),
                         "STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT")
        self.assertIsNone(journal.store.get("flat_cleanup:" + key))
        self.assertIn(key, journal.store.values["risk_reservations"])
        self.assertNotIn(key + ":cancel-after-flat", journal.store.intents)
        journal.store.put.assert_not_called()
        reader.api.cancel_order.assert_not_called()
        reader.api.place_sltp_order.assert_not_called()

    def test_existing_flat_marker_finishes_reservation_release_once(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import _close_executed_flat_entries
        d, values, closed_key = self.incident()
        marker = {"status": "STOP_EXECUTED_FINAM_FLAT",
                  "account_sha256": d.reader.account_hash}
        values["flat_cleanup:" + closed_key] = marker
        d.store.put.reset_mock()
        _close_executed_flat_entries(d.journal, d.snapshot)
        self.assertNotIn(closed_key, values["risk_reservations"])
        self.assertIn(d.entry_key, values["risk_reservations"])
        d.store.put.assert_called_once_with("risk_reservations", values["risk_reservations"])
        self.assertIs(values["flat_cleanup:" + closed_key], marker)
        d.store.put.reset_mock()
        _close_executed_flat_entries(d.journal, d.snapshot)
        d.store.put.assert_not_called()

    def test_unadopted_protect3_cleans_naturally_flat_position_without_replacement(self):
        from dataclasses import replace
        from unittest.mock import Mock, patch
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        d, values, closed_key = self.incident()
        orders = tuple(replace(order, active=False, status="FILLED")
                       if order.order_id == "operator-999" else order
                       for order in d.snapshot.orders)
        flat = replace(d.snapshot, positions={}, orders=orders)
        d.reader._fresh = Mock()
        d.reader.snapshot = Mock(return_value=flat)
        sender = self.transport_sender(d.journal, d.reader)
        with patch("V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                   return_value=d.registry):
            self.assertEqual(_follow_existing(sender, d.now, flat),
                             "BROKER_RECONCILED_PROTECTION_PASS")
            self.assertEqual(values["flat_cleanup:" + d.entry_key]["status"],
                             "BROKER_FLAT_NO_ACTIVE_STOP")
            self.assertEqual(values["flat_cleanup:" + closed_key]["status"],
                             "STOP_EXECUTED_FINAM_FLAT")
            self.assertEqual(values["risk_reservations"], {})
            self.assertEqual(values["r070_protect3:" + d.entry_key]["state"],
                             "CANCEL_ACK_UNVERIFIED")
            self.assertEqual(values["execution_halt"], "PROTECT3_UNPROTECTED_OR_UNKNOWN")
            count = d.store.put.call_count
            self.assertEqual(_follow_existing(sender, d.now, flat),
                             "BROKER_RECONCILED_PROTECTION_PASS")
            self.assertEqual(d.store.put.call_count, count)
        d.reader.api.cancel_order.assert_not_called()
        d.reader.api.place_sltp_order.assert_not_called()

    def test_halt_never_cancels_stop_after_flat(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        raw, journal, snapshot, reader, entry = LiveWatchingStopMissingClientIdTests().example()
        journal.store.values["execution_halt"] = "PROTECT3_UNPROTECTED_OR_UNKNOWN"
        flat = replace(snapshot, positions={})
        sender = SimpleNamespace(journal=journal, reader=reader,
                                 cancel_stop_after_flat_once=Mock())
        self.assertEqual(_follow_existing(sender, flat.observed_at, flat),
                         "STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT")
        sender.cancel_stop_after_flat_once.assert_not_called()
        self.assertIsNone(journal.store.get("flat_cleanup:" + entry["idempotency_key"]))

    def live_entry_reader(self):
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20FinamReadAdapter
        from V20_TradingSystem_M15.v20_runtime.tests import test_finam_trial_transport as fixture
        api = fixture.FakeFinam()
        reader = V20FinamReadAdapter(api=api, robot_id=fixture.ROBOT,
                                     account_id=fixture.ACCOUNT,
                                     expected_account_hash=fixture.HASH)
        reader.authenticate()
        return fixture, api, reader

    def live_entry_transport(self, journal, reader):
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20LiveTransport
        sender = object.__new__(V20LiveTransport)
        sender.journal = journal
        sender.reader = reader
        sender.accepted_commit = "a" * 40
        sender.source = "a" * 40

        def permit(*, key, kind):
            payload = journal.store.intent(key)["payload"]
            return {"instrument": payload["symbol"], "direction": payload["direction"],
                    "max_quantity": payload["quantity"], "max_risk_rub": "675"}

        sender._permit = Mock(side_effect=permit)
        return sender

    def post_live_entry(self, journal, reader, fixture):
        from copy import deepcopy
        from unittest.mock import patch
        with patch("V20_TradingSystem_M15.v20_runtime.finam_execution.datetime",
                   fixture.OfflineTestClock), patch(
                   "V20_TradingSystem_M15.v20_runtime.finam_live.datetime",
                   fixture.OfflineTestClock), patch(
                   "TradingSystemLab.stage8_robot.trading_safety_gate.load_kill_switch",
                   return_value=({"state": "ARMED"}, None)):
            key, snapshot = fixture.TrialBoundaryTests.entry(
                SimpleNamespace(reader=reader), journal)
            sender = self.live_entry_transport(journal, reader)
            before = {
                "payload": deepcopy(journal.store.intent(key)["payload"]),
                "reservation": deepcopy(journal.store.get("risk_reservations", {})[key]),
                "session": deepcopy(journal.store.get("session_entries", {})),
            }
            self.assertEqual(sender.submit_entry_once(
                key=key, snapshot=snapshot, now=fixture.OPEN_UTC), "entry-fake-1")
            with self.assertRaises(V20FinamBlocked):
                sender.submit_entry_once(key=key, snapshot=snapshot, now=fixture.OPEN_UTC)
        self.assertEqual(journal.store.intent(key)["status"], "ACK")
        self.assertEqual(journal.store.get("execution_halt"),
                         "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION")
        self.assertEqual(reader.api.order_posts, 1)
        self.assertEqual(reader.api.stop_posts, 0)
        return key, sender, before

    def exercise_derived_entry_cycle(self, *, restart, missing_stop_readback=False):
        from datetime import timedelta
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20LiveJournal, _follow_existing
        fixture, api, reader = self.live_entry_reader()
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "v20lab"
            root.mkdir()
            journal = V20LiveJournal(root, fixture.ROBOT, fixture.ACCOUNT)
            journal.__enter__()
            try:
                key, sender, before = self.post_live_entry(journal, reader, fixture)
                waiting = reader.snapshot(now=fixture.OPEN_UTC + timedelta(seconds=3))
                self.assertEqual(_follow_existing(sender, waiting.observed_at, waiting),
                                 "ENTRY_ACK_AWAIT_BROKER_FILL")
                self.assertEqual(journal.store.get("execution_halt"),
                                 "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION")
                self.assertEqual(api.stop_posts, 0)
                api.positions = [{"symbol": fixture.SYMBOL, "quantity": fixture.value("1")}]
                api.orders_book[0]["status"] = "FILLED"
                filled = reader.snapshot(now=fixture.OPEN_UTC + timedelta(seconds=4))
                if restart:
                    journal.__exit__(None, None, None)
                    journal = V20LiveJournal(root, fixture.ROBOT, fixture.ACCOUNT)
                    journal.__enter__()
                    sender = self.live_entry_transport(journal, reader)
                self.assertEqual(_follow_existing(sender, filled.observed_at, filled),
                                 "STOP_ACK_NEEDS_BROKER_PROOF")
                self.assertEqual(api.order_posts, 1)
                self.assertEqual(api.stop_posts, 1)
                self.assertEqual(journal.store.get("execution_halt"),
                                 "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION")
                confirmed_at = fixture.OPEN_UTC + timedelta(seconds=64)
                if missing_stop_readback:
                    api.orders_book.pop()
                    missing = reader.snapshot(now=confirmed_at)
                    for _ in range(2):
                        with self.assertRaisesRegex(V20FinamBlocked, "STOP_NOT_EXACTLY_ACTIVE"):
                            _follow_existing(sender, missing.observed_at, missing)
                    self.assertEqual(journal.store.get("execution_halt"),
                                     "OPEN_POSITION_PROTECTION_UNVERIFIED")
                    self.assertIsNone(journal.store.get("protected_fill:" + key))
                    self.assertEqual(journal.store.get("risk_reservations", {})[key],
                                     before["reservation"])
                    self.assertEqual(api.order_posts, 1)
                    self.assertEqual(api.stop_posts, 1)
                    return
                confirmed = reader.snapshot(now=confirmed_at)
                self.assertEqual(_follow_existing(sender, confirmed.observed_at, confirmed),
                                 "BROKER_RECONCILED_PROTECTION_PASS")
                self.assertIsNone(journal.store.get("execution_halt"))
                self.assertEqual(journal.store.intent(key)["status"], "RECONCILED")
                proof = journal.store.get("protected_fill:" + key)
                self.assertEqual(proof["broker_stop_percent"], "100")
                self.assertTrue(proof["h1_stop_coverage_contractual_100pct"])
                self.assertEqual(proof["installed_stop"], "84.80")
                self.assertEqual(journal.store.intent(key)["payload"], before["payload"])
                self.assertEqual(journal.store.get("risk_reservations", {})[key],
                                 before["reservation"])
                self.assertEqual(journal.store.get("session_entries", {}), before["session"])
                self.assertIsNone(journal.store.get("r070_protect3:" + key))
                self.assertIsNone(journal.store.intent(key + ":frozen-exit"))
                self.assertEqual(len(journal.store.all_fills()), 1)
                repeated = reader.snapshot(now=confirmed_at + timedelta(seconds=1))
                self.assertEqual(_follow_existing(sender, repeated.observed_at, repeated),
                                 "BROKER_RECONCILED_PROTECTION_PASS")
                self.assertEqual(journal.store.get("protected_fill:" + key), proof)
                self.assertEqual(journal.store.get("risk_reservations", {})[key],
                                 before["reservation"])
                self.assertEqual(len(journal.store.all_fills()), 1)
                self.assertEqual(api.order_posts, 1)
                self.assertEqual(api.stop_posts, 1)
            finally:
                journal.__exit__(None, None, None)

    def test_derived_entry_fill_initial_sltp_readback_clears_checkpoint(self):
        self.exercise_derived_entry_cycle(restart=False)

    def test_derived_restart_after_ack_fill_completes_protection_without_entry_retry(self):
        self.exercise_derived_entry_cycle(restart=True)

    def test_derived_checkpoint_survives_unconfirmed_stop_readback_without_retry(self):
        self.exercise_derived_entry_cycle(restart=False, missing_stop_readback=True)

    def test_genuine_halt_still_blocks_initial_protection_post(self):
        from datetime import timedelta
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20LiveJournal, _follow_existing
        fixture, api, reader = self.live_entry_reader()
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "v20lab"
            root.mkdir()
            with V20LiveJournal(root, fixture.ROBOT, fixture.ACCOUNT) as journal:
                key, sender, before = self.post_live_entry(journal, reader, fixture)
                api.positions = [{"symbol": fixture.SYMBOL, "quantity": fixture.value("1")}]
                api.orders_book[0]["status"] = "FILLED"
                filled = reader.snapshot(now=fixture.OPEN_UTC + timedelta(seconds=4))
                journal.store.put("execution_halt", "PROTECT3_UNPROTECTED_OR_UNKNOWN")
                with self.assertRaisesRegex(V20FinamBlocked, "POST_FILL_RISK_HALTED"):
                    _follow_existing(sender, filled.observed_at, filled)
                self.assertIsNone(journal.store.intent(key + ":stop"))
                self.assertEqual(journal.store.get("execution_halt"),
                                 "PROTECT3_UNPROTECTED_OR_UNKNOWN")
                self.assertEqual(journal.store.intent(key)["payload"], before["payload"])
                self.assertEqual(journal.store.get("risk_reservations", {})[key],
                                 before["reservation"])
                self.assertEqual(api.order_posts, 1)
                self.assertEqual(api.stop_posts, 0)

    def frozen_exit_race(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from TradingSystemLab.stage8_robot.broker import compact_client_order_id
        from TradingSystemLab.stage8_robot.production_broker_state import BrokerOrderView
        raw, journal, snapshot, reader, entry = LiveWatchingStopMissingClientIdTests().example()
        key = entry["idempotency_key"]
        journal.store.intents[key] = entry
        journal.store.intents[key + ":frozen-exit"] = {
            "status": "ACK", "payload": {"kind": "FROZEN_EXIT"}}
        journal.store.values["risk_reservations"] = {key: {"quantity": 2}}
        journal.store.transaction = lambda: nullcontext()
        journal.store.put = Mock(side_effect=journal.store.values.__setitem__)
        disabled = replace(snapshot.orders[0], active=False, status="DISABLED")
        requested = replace(snapshot, positions={}, orders=(disabled,))
        client = compact_client_order_id(key + ":frozen-exit")
        wire = {"symbol": requested.orders[0].symbol, "side": "SIDE_SELL",
                "client_order_id": client, "comment": key + ":frozen-exit",
                "quantity": {"value": "2"}}
        regular = BrokerOrderView(
            "regular-race", "NEW", True, "REGULAR", requested.orders[0].symbol,
            client, key + ":frozen-exit", "SIDE_SELL", wire)
        return key, journal, requested, disabled, regular

    def test_refreshed_regular_waits_then_cancelled_flat_cleans_once(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        key, journal, requested, disabled, regular = self.frozen_exit_race()
        refreshed = replace(requested, orders=(disabled, regular))
        reader = SimpleNamespace(_fresh=Mock(), snapshot=Mock(return_value=refreshed),
                                 api=Mock(), account_id="test-account")
        sender = self.transport_sender(journal, reader)
        self.assertEqual(_follow_existing(sender, requested.observed_at, requested),
                         "STOP_CANCEL_WAIT_BROKER_NO_RETRANSMIT")
        self.assertIsNone(journal.store.get("flat_cleanup:" + key))
        self.assertIn(key, journal.store.values["risk_reservations"])
        journal.store.put.assert_not_called()
        cancelled = replace(requested, orders=(disabled, replace(
            regular, active=False, status="CANCELLED")))
        reader.snapshot = Mock(return_value=cancelled)
        self.assertEqual(_follow_existing(sender, cancelled.observed_at, cancelled),
                         "BROKER_FLAT_NO_ACTIVE_STOP")
        marker = journal.store.values["flat_cleanup:" + key]
        self.assertNotIn(key, journal.store.values["risk_reservations"])
        count = journal.store.put.call_count
        self.assertEqual(_follow_existing(sender, cancelled.observed_at, cancelled),
                         "BROKER_RECONCILED_PROTECTION_PASS")
        self.assertEqual(journal.store.put.call_count, count)
        self.assertIs(journal.store.values["flat_cleanup:" + key], marker)
        reader.api.cancel_order.assert_not_called()
        reader.api.place_sltp_order.assert_not_called()

    def test_refreshed_regular_fill_or_get_failure_blocks_cleanup(self):
        from dataclasses import replace
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _follow_existing
        for kind in ("filled_position", "get_failure"):
            with self.subTest(kind=kind):
                key, journal, requested, disabled, regular = self.frozen_exit_race()
                refreshed = replace(
                    requested, positions={requested.orders[0].symbol: -2},
                    orders=(disabled, replace(regular, active=False, status="FILLED")))
                reader = SimpleNamespace(
                    _fresh=Mock(),
                    snapshot=Mock(side_effect=FinamTimeout("orders")) if kind == "get_failure"
                    else Mock(return_value=refreshed),
                    api=Mock(), account_id="test-account")
                sender = self.transport_sender(journal, reader)
                if kind == "get_failure":
                    with self.assertRaises(FinamTimeout):
                        _follow_existing(sender, requested.observed_at, requested)
                else:
                    with self.assertRaisesRegex(V20FinamBlocked, "SNAPSHOT_CHANGED"):
                        _follow_existing(sender, requested.observed_at, requested)
                self.assertIsNone(journal.store.get("flat_cleanup:" + key))
                self.assertIn(key, journal.store.values["risk_reservations"])
                journal.store.put.assert_not_called()
                reader.api.cancel_order.assert_not_called()
                reader.api.place_sltp_order.assert_not_called()

    def test_manual_empty_client_id_is_parsed_but_not_owned_without_adopt(self):
        from V20_TradingSystem_M15.v20_runtime.finam_execution import _v20_order_views
        raw = {
            "order_id": "operator-999", "status": "ORDER_STATUS_WATCHING",
            "sltp_order": {
                "symbol": "USDRUBF@FUT", "side": "SIDE_SELL",
                "client_order_id": "", "comment": "operator-restored",
                "quantity_sl": {"value": "2"}, "quantity_tp": {"value": "2"},
                "sl_qty_measure": "SLTP_QTY_MEASURE_VALUE",
                "tp_qty_measure": "SLTP_QTY_MEASURE_VALUE",
                "sl_price": {"value": "102"}, "tp_price": {"value": "112"},
                "valid_before": "VALID_BEFORE_GOOD_TILL_CANCEL",
            },
        }
        orders, omitted = _v20_order_views({"orders": [raw]})
        self.assertEqual(omitted, 0)
        self.assertEqual(orders[0].client_order_id, "")
        journal = SimpleNamespace(robot_id="v20-shallow", account_hash="a" * 64,
                                  store=StubStore())
        with self.assertRaisesRegex(V20FinamBlocked, "UNIDENTIFIED_ACTIVE_STOP"):
            _ownership(journal, SimpleNamespace(positions={}, orders=tuple(orders)))


@unittest.skipUnless(os.environ.get("V20_DERIVED_INCIDENT_TEST") == "1",
                     "built BASE+15 derived worker only")
class Base15NegativeCashAndProtectedArmTests(unittest.TestCase):
    account = "base15-isolated-account"
    account_hash = hashlib.sha256(account.encode()).hexdigest()
    source = "1" * 40

    def protected_case(self, *, cash="-1"):
        from decimal import Decimal
        from TradingSystemLab.stage8_robot.broker import compact_client_order_id
        from TradingSystemLab.stage8_robot.production_runtime import _load_registry
        from TradingSystemLab.stage8_robot.trading_safety_gate import emergency_halt
        from V20_TradingSystem_M15.v20_runtime.finam_execution import (
            LiveAccountSnapshot, V20FinamReadAdapter, V20TradeJournal,
        )
        from V20_TradingSystem_M15.v20_runtime.tests.test_finam_execution import FakeFinam

        class MCFake(FakeFinam):
            def __init__(inner, *args, **kwargs):
                super().__init__(*args, **kwargs)
                inner.cash = cash

            def account(inner, account_id):
                inner.calls.append(("account", account_id))
                return {
                    "account_id": inner.account_id, "status": "ACCOUNT_ACTIVE",
                    "type": "UNION",
                    "portfolio_mc": {
                        "available_cash": {"value": inner.cash},
                        "initial_margin": {"value": "1000"},
                        "maintenance_margin": {"value": "500"},
                    },
                    "equity": {"value": "45000"},
                    "unrealized_profit": {"value": "0"},
                    "positions": inner.positions,
                }

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "v20lab"
        root.mkdir()
        journal = V20TradeJournal(root, "v20-shallow", self.account)
        self.addCleanup(journal.close)
        key = "v20:v20-shallow:" + self.account_hash[:16] + ":base15-entry"
        finam_symbol = _load_registry()["USDRUBF"]["finam_symbol"]
        payload = {
            "kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
            "robot_id": "v20-shallow", "account_sha256": self.account_hash,
            "symbol": "USDRUBF", "finam_symbol": finam_symbol,
            "direction": "LONG", "quantity": 2,
        }
        journal.store.persist_intent(key, payload)
        journal.store.transition_intent(key, "RECONCILED", "base15-entry-broker")
        stop_wire = {
            "symbol": finam_symbol, "side": "SIDE_SELL",
            "client_order_id": compact_client_order_id(key + ":stop"),
            "comment": key + ":stop", "sl_price": {"value": "85.000"},
            "quantity_sl": {"value": "100"},
            "sl_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
            "valid_before": "VALID_BEFORE_GOOD_TILL_CANCEL",
        }
        journal.store.persist_intent(key + ":stop", {
            "kind": "STOP", "account_sha256": self.account_hash,
            "entry_key": key, "observed_position_quantity": 2, "wire": stop_wire,
        })
        journal.store.transition_intent(key + ":stop", "ACK", "base15-stop-broker")
        journal.store.put("protected_fill:" + key, {
            "account_sha256": self.account_hash,
            "broker_order_id": "base15-entry-broker",
            "broker_stop_id": "base15-stop-broker", "broker_stop_percent": "100",
            "filled_quantity": 2, "installed_stop": "85.000",
            "risk_assessment": {"status": "PASS", "stop_conforms": True},
        })
        emergency_halt(journal.instance_root)
        auth = {
            "schema": AUTH_SCHEMA, "robot_id": "v20-shallow",
            "account_sha256": self.account_hash, "source_commit": self.source,
            "owner_approved": True, "execution_mode": "V20_FROZEN_M15_LIVE",
            "risk_fraction": "0.015", "initial_stop_atr": "2",
            "signals": "FROZEN_COMPLETED_M15_NEXT_OPEN", "symbols": list(SYMBOLS),
            "roundtrip_cost_rub": {
                "USDRUBF": "8.34", "CNYRUBF": "2.02",
                "GLDRUBF": "3.64", "IMOEXF": "4.16",
            },
        }
        (journal.instance_root / "safety" / "v20-live-authorization.json").write_text(
            json.dumps(auth), encoding="utf-8")
        api = MCFake(account_id=self.account)
        api.positions = [{"symbol": finam_symbol, "quantity": {"value": "2"}}]
        api.order_rows = [
            {"order_id": "base15-entry-broker", "status": "FILLED", "order": {
                "symbol": finam_symbol, "side": "SIDE_BUY", "quantity": {"value": "2"},
                "client_order_id": compact_client_order_id(key),
                "type": "ORDER_TYPE_MARKET", "time_in_force": "TIME_IN_FORCE_DAY"}},
            {"order_id": "base15-stop-broker", "status": "WATCHING", "sltp_order": stop_wire},
        ]
        reader = V20FinamReadAdapter(
            api=api, robot_id="v20-shallow", account_id=self.account,
            expected_account_hash=self.account_hash)
        reader.authenticate()
        now = datetime(2026, 12, 8, 8, 31, tzinfo=timezone.utc)
        snapshot = reader.snapshot(now=now)
        self.assertEqual(snapshot.available_cash, Decimal(cash))
        return root, journal, reader, api, snapshot, now, key

    def add_flat_entry(self, journal, status):
        from TradingSystemLab.stage8_robot.production_runtime import _load_registry
        key = "v20:v20-shallow:" + self.account_hash[:16] + ":old-flat-entry"
        journal.store.persist_intent(key, {
            "kind": "ENTRY", "mode": "PRETRADE_NOT_AUTHORIZED",
            "robot_id": "v20-shallow", "account_sha256": self.account_hash,
            "symbol": "CNYRUBF",
            "finam_symbol": _load_registry()["CNYRUBF"]["finam_symbol"],
            "direction": "SHORT", "quantity": 1,
        })
        journal.store.transition_intent(key, status, "old-flat-broker")
        journal.store.put("flat_cleanup:" + key, {
            "status": "BROKER_FLAT_NO_ACTIVE_STOP",
            "account_sha256": self.account_hash,
        })
        return key

    def test_negative_available_cash_keeps_armed_and_blocks_only_new_capacity(self):
        from decimal import Decimal
        from V20_TradingSystem_M15.v20_runtime.account_risk import RiskBlocked, reserve_entry
        from V20_TradingSystem_M15.v20_runtime.finam_live import _verify_protected_arm
        root, journal, reader, api, snapshot, now, key = self.protected_case()
        self.assertEqual(_verify_protected_arm(journal, reader, snapshot, now),
                         "BROKER_PROTECTED")
        authority = reader.authority(
            snapshot, symbol="USDRUBF", direction="LONG",
            roundtrip_cost_per_contract=Decimal("8.34"), now=now)
        self.assertEqual(authority.available_cash, Decimal("0"))
        with self.assertRaisesRegex(RiskBlocked, "NO_ACCOUNT_RISK_OR_MARGIN_CAPACITY"):
            reserve_entry(
                authority=authority, entry_key="negative-cash", symbol="USDRUBF",
                direction="LONG", entry=Decimal("100"), atr14=Decimal("1"),
                planned_max_quantity=2)
        with patch("V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth", return_value={}), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
            return_value=({"state": "ARMED"}, None)):
            sender = SimpleNamespace(journal=journal, reader=reader, source=self.source,
                                     auth_path=journal.instance_root / "safety/auth.json")
            self.assertEqual(run_cycle(sender, now), "WAIT_NEXT_M15_OPEN")
        api.cash = "10000"
        restored = reader.snapshot(now=now)
        restored_authority = reader.authority(
            restored, symbol="USDRUBF", direction="LONG",
            roundtrip_cost_per_contract=Decimal("8.34"), now=now)
        reservation = reserve_entry(
            authority=restored_authority, entry_key="restored-cash", symbol="USDRUBF",
            direction="LONG", entry=Decimal("100"), atr14=Decimal("0.01"),
            planned_max_quantity=2)
        self.assertGreater(reservation.quantity, 0)

    def test_invalid_financials_and_negative_go_remain_fail_closed(self):
        from decimal import Decimal
        for field in ("initial_margin", "maintenance_margin"):
            with self.subTest(field=field):
                root, journal, reader, api, snapshot, now, key = self.protected_case(cash="10000")
                original = api.account
                def damaged(account_id, original=original, field=field):
                    raw = original(account_id)
                    raw["portfolio_mc"][field] = {"value": "-1"}
                    return raw
                api.account = damaged
                with self.assertRaisesRegex(ValueError, "NEGATIVE_MC_FINANCIAL"):
                    reader.snapshot(now=now)
        root, journal, reader, api, snapshot, now, key = self.protected_case(cash="10000")
        original = api.account
        api.account = lambda account_id: dict(
            original(account_id), portfolio_mc={"available_cash": {"value": "NaN"}})
        with self.assertRaisesRegex(ValueError, "REST_DECIMAL_VALUE_RANGE_INVALID"):
            reader.snapshot(now=now)
        root, journal, reader, api, snapshot, now, key = self.protected_case(cash="10000")
        api.asset_params = lambda *args: {
            "long_initial_margin": {"currency_code": "RUB", "units": "-1", "nanos": 0},
            "short_initial_margin": {"currency_code": "RUB", "units": "1", "nanos": 0},
        }
        with self.assertRaisesRegex(ValueError, "NON_POSITIVE_MARGIN"):
            reader.authority(snapshot, symbol="USDRUBF", direction="LONG",
                             roundtrip_cost_per_contract=Decimal("8.34"), now=now)

    def test_full_operator_switch_arms_open_protected_without_flat(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from TradingSystemLab.stage8_robot.trading_safety_gate import load_kill_switch
        from V20_TradingSystem_M15.v20_runtime.finam_live import operator_switch
        root, journal, reader, api, snapshot, now, key = self.protected_case()
        self.add_flat_entry(journal, "ACK")
        before = journal.store.all_intents()
        env = {"V20_FINAM_ACCOUNT": self.account, "V20_FINAM_TOKEN": "fake",
               "V20_FINAM_ACCOUNT_SHA256": self.account_hash}
        output = StringIO()
        with patch.dict(os.environ, env), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.FinamAPI", return_value=api), redirect_stdout(output):
            self.assertEqual(operator_switch(
                root=root, robot="v20-shallow", source=self.source, arm=True), 0)
        switch, error = load_kill_switch(root / "robots" / "shallow")
        self.assertIsNone(error)
        self.assertEqual(switch["state"], "ARMED")
        self.assertIn("BROKER_PROTECTED", output.getvalue())
        self.assertEqual(journal.store.all_intents(), before)
        self.assertIsNone(journal.store.get("execution_halt"))

    def test_arm_refuses_durable_halt_unfinished_or_bad_protection(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import _verify_protected_arm
        for mutation in ("durable", "unfinished", "exit", "wrong_stop", "risk",
                         "unknown", "unknown_status", "orphan_uncertain", "flat_uncertain"):
            with self.subTest(mutation=mutation):
                root, journal, reader, api, snapshot, now, key = self.protected_case(cash="10000")
                if mutation == "durable":
                    journal.store.put("execution_halt", "UNKNOWN_POST_REQUIRE_BROKER_RECONCILIATION")
                elif mutation == "unfinished":
                    journal.store.transition_intent(key, "ACK")
                elif mutation == "exit":
                    journal.store.persist_intent(key + ":frozen-exit", {
                        "kind": "FROZEN_EXIT", "account_sha256": self.account_hash})
                elif mutation == "wrong_stop":
                    api.order_rows[1]["sltp_order"]["sl_price"] = {"value": "85.001"}
                    snapshot = reader.snapshot(now=now)
                elif mutation == "risk":
                    proof = journal.store.get("protected_fill:" + key)
                    proof["risk_assessment"]["status"] = "HALT_NEW_ENTRIES"
                    journal.store.put("protected_fill:" + key, proof)
                elif mutation == "unknown_status":
                    with journal.store.db:
                        journal.store.db.execute(
                            "UPDATE intents SET status='BOGUS' WHERE idempotency_key=?",
                            (key + ":stop",))
                elif mutation == "orphan_uncertain":
                    orphan = "orphan-stop-cancel"
                    journal.store.persist_intent(orphan, {
                        "kind": "STOP_CANCEL", "account_sha256": self.account_hash,
                        "entry_key": "missing-entry"})
                    journal.store.transition_intent(orphan, "UNCERTAIN")
                elif mutation == "flat_uncertain":
                    self.add_flat_entry(journal, "UNCERTAIN")
                else:
                    journal.store.persist_intent("unknown-intent", {
                        "kind": "UNKNOWN", "account_sha256": self.account_hash})
                with self.assertRaises(V20FinamBlocked):
                    _verify_protected_arm(journal, reader, snapshot, now)

    def test_arm_rechecks_durable_halt_and_switch_generation(self):
        import sqlite3
        from TradingSystemLab.stage8_robot.trading_safety_gate import (
            load_kill_switch, write_kill_switch,
        )
        from V20_TradingSystem_M15.v20_runtime.finam_live import (
            _verify_protected_arm, operator_switch,
        )
        for mutation, expected in (("durable", "DURABLE_HALT_REQUIRES_RECOVERY"),
                                   ("switch", "SWITCH_CHANGED")):
            with self.subTest(mutation=mutation):
                root, journal, reader, api, snapshot, now, key = self.protected_case(cash="10000")
                original = _verify_protected_arm
                def concurrent(*args):
                    outcome = original(*args)
                    if mutation == "durable":
                        dbpath = root / "robots" / "shallow" / "state" / "v20-real-intents.sqlite3"
                        from contextlib import closing
                        with closing(sqlite3.connect(dbpath)) as separate:
                            with separate:
                                separate.execute(
                                    "INSERT INTO state(key,value) VALUES('execution_halt','\"RACE_HALT\"') "
                                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
                    else:
                        write_kill_switch(root / "robots" / "shallow", "HALTED")
                    return outcome
                env = {"V20_FINAM_ACCOUNT": self.account, "V20_FINAM_TOKEN": "fake",
                       "V20_FINAM_ACCOUNT_SHA256": self.account_hash}
                with patch.dict(os.environ, env), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.FinamAPI", return_value=api), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._verify_protected_arm",
                    side_effect=concurrent):
                    with self.assertRaisesRegex(V20FinamBlocked, expected):
                        operator_switch(root=root, robot="v20-shallow",
                                        source=self.source, arm=True)
                switch, error = load_kill_switch(root / "robots" / "shallow")
                self.assertIsNone(error)
                self.assertEqual(switch["state"], "HALTED")

    def test_protect3_successor_is_accepted_by_existing_reconciliation(self):
        from unittest.mock import Mock
        from V20_TradingSystem_M15.v20_runtime.finam_live import _verify_protected_arm
        from V20_TradingSystem_M15.v20_runtime.tests.test_pg10_2_margin_after_protect3 import (
            Protect3MarginReflectionTests,
        )
        fixture = Protect3MarginReflectionTests(
            methodName="test_verified_successor_releases_only_broker_reflected_margin").fixture()
        journal, reader, snapshot, now, key = (
            fixture.journal, fixture.reader, fixture.snapshot, fixture.now, fixture.entry_key)
        entry = journal.store.intent(key)
        entry["payload"].update({
            "mode": "PRETRADE_NOT_AUTHORIZED", "robot_id": "v20-shallow",
            "account_sha256": journal.account_hash,
        })
        stop = journal.store.intent(key + ":stop")
        journal.store.all_intents = Mock(return_value=[
            dict(entry, idempotency_key=key, updated_at="2026-12-08 00:00:00"),
            dict(stop, idempotency_key=key + ":stop", updated_at="2026-12-08 00:00:00"),
        ])
        with patch("V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                   return_value=fixture.registry), patch(
            "TradingSystemLab.stage8_robot.production_runtime._load_registry",
            return_value=fixture.registry):
            self.assertEqual(_verify_protected_arm(journal, reader, snapshot, now),
                             "BROKER_PROTECTED")
        journal.store.put.assert_not_called()
        reader.inspect_entry_fills.assert_not_called()


    def test_stock_start_accepts_only_clean_or_protected_arm_proof(self):
        import subprocess
        stock = Path(__file__).resolve().parents[2] / "V20-08/v20-08-live-operator.ps1"
        payload = r'''
$ErrorActionPreference='Stop'
$source=Get-Content -LiteralPath $env:STOCK_OPERATOR_FILE -Raw -Encoding UTF8
$needle='    $up=@(call-launcher $name ''arm'')'
$start=$source.IndexOf($needle,[StringComparison]::Ordinal)
if($start -lt 0){throw 'STOCK_START_BLOCK_NOT_FOUND'}
$end=$source.IndexOf("`n",$start)
$next=$source.IndexOf('    Write-Output',$end+1,[StringComparison]::Ordinal)
$end=$source.IndexOf("`n",$next)
$block=$source.Substring($start,$end-$start)
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$name='v20-shallow'
function call-launcher {
 return @('v20_08_4_switch=ARMED_'+$name+'_'+$script:marker)
}
foreach($marker in @('BROKER_CLEAN','BROKER_PROTECTED')){
 $script:marker=$marker
 $result=Invoke-Expression $block
 if($result -cne 'v20_08_5_v20-shallow=PASS_RUNNING_ARMED'){throw 'STOCK_VALID_MARKER_REFUSED'}
}
$script:marker='UNRECOGNIZED'
$refused=$false
try{Invoke-Expression $block}catch{$refused=$_.Exception.Message -ceq 'V20_08_5_START_ARM_FAIL'}
if(-not $refused){throw 'STOCK_UNKNOWN_MARKER_ACCEPTED'}
Write-Output 'V20_BASE15_STOCK_START_PROTECTED=PASS_NO_FINAM'
'''
        with TemporaryDirectory() as tmp:
            script = Path(tmp) / "v20-base15-stock-start.ps1"
            script.write_text(payload, encoding="utf-8-sig")
            environment = dict(os.environ, STOCK_OPERATOR_FILE=str(stock))
            completed = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=tmp, env=environment, capture_output=True, text=True,
                timeout=15, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("V20_BASE15_STOCK_START_PROTECTED=PASS_NO_FINAM", completed.stdout)


    def test_stopped_stock_start_requires_flat_before_task_start(self):
        import subprocess
        stock = Path(__file__).resolve().parents[2] / "V20-08/v20-08-live-operator.ps1"
        payload = r'''
$ErrorActionPreference='Stop'
$source=Get-Content -LiteralPath $env:STOCK_OPERATOR_FILE -Raw -Encoding UTF8
$needle='    $task=exact-task $name'
$start=$source.IndexOf($needle,[StringComparison]::Ordinal)
if($start -lt 0){throw 'STOCK_TASK_START_BLOCK_NOT_FOUND'}
$write=$source.IndexOf('    Write-Output',$start,[StringComparison]::Ordinal)
$end=$source.IndexOf("`n",$write)
$block=$source.Substring($start,$end-$start)
function need([bool]$ok,[string]$code){if(-not $ok){throw $code}}
$name='v20-shallow'
function exact-task {return [pscustomobject]@{State=$script:state}}
function Enable-ScheduledTask {$script:calls.Add('enable')}
function Start-ScheduledTask {$script:calls.Add('start');$script:state='Running'}
function await-cycle {$script:calls.Add('await')}
function call-launcher {
 param($name,$mode)
 $script:calls.Add($mode)
 if($mode -eq 'readonly'){
  if($script:flat){
   return @('v20_08_4_positions=0','v20_08_4_active_orders=0')
  }
  return @('v20_08_4_positions=1','v20_08_4_active_orders=1')
 }
 return @('v20_08_4_switch=ARMED_'+$name+'_BROKER_PROTECTED')
}
function reset-case([string]$state,[bool]$flat){
 $script:state=$state
 $script:flat=$flat
 $script:calls=[Collections.Generic.List[string]]::new()
}
reset-case 'Ready' $true
$result=Invoke-Expression $block
if(@($result).Count -ne 1 -or @($result)[0] -cne 'v20_08_5_v20-shallow=PASS_RUNNING_ARMED'){throw ('STOPPED_FLAT_START_FAILED_'+(@($result)-join '|'))}
if(($script:calls -join ',') -cne 'readonly,start,await,arm'){throw ('STOPPED_FLAT_ORDER_WRONG_'+($script:calls -join ','))}
reset-case 'Ready' $false
$refused=$false
try{Invoke-Expression $block}catch{$refused=$_.Exception.Message -ceq 'V20_08_5_START_REQUIRES_FINAM_FLAT'}
if(-not $refused){throw 'STOPPED_NONFLAT_START_ACCEPTED'}
if($script:calls -contains 'start' -or $script:calls -contains 'arm'){throw 'STOPPED_NONFLAT_REACHED_START_OR_ARM'}
reset-case 'Running' $false
$result=Invoke-Expression $block
if(($script:calls -join ',') -cne 'arm'){throw 'RUNNING_PROTECTED_START_ADDED_READONLY'}
Write-Output 'V20_BASE15_STOPPED_START_FLAT_GATE=PASS_NO_FINAM'
'''
        with TemporaryDirectory() as tmp:
            script = Path(tmp) / "v20-base15-stopped-start.ps1"
            script.write_text(payload, encoding="utf-8-sig")
            environment = dict(os.environ, STOCK_OPERATOR_FILE=str(stock))
            completed = subprocess.run(
                ["powershell.exe", "-noprofile", "-noninteractive",
                 "-executionpolicy", "bypass", "-file", str(script)],
                cwd=tmp, env=environment, capture_output=True, text=True,
                timeout=15, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("V20_BASE15_STOPPED_START_FLAT_GATE=PASS_NO_FINAM", completed.stdout)


if __name__ == "__main__":
    unittest.main()
