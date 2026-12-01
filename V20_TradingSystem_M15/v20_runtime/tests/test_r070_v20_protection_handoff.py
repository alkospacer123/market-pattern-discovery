"""R070 read-only handoff: exact V20 journal and H1 FINAM fill proof, NO POST."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from unittest import TestCase, main, skipUnless
import os
from unittest.mock import Mock, patch
import json

from TradingSystemLab.stage8_robot.broker import compact_client_order_id
from TradingSystemLab.stage8_robot.production_broker_state import BrokerOrderView
from V20_TradingSystem_M15.v20_runtime.account_risk import RiskReservation
from V20_TradingSystem_M15.v20_runtime.finam_execution import (
    LiveAccountSnapshot, V20FinamReadAdapter, V20TradeJournal,
)
from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
    stage_r070_protection_from_v20, verify_r070_tp6_after_restart,
    verify_r070_protect3_effective_stop,
)
from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import TP6Protect3Unsafe


class R070V20HandoffTests(TestCase):
    def fixture(self, *, direction="LONG", partial=False, protected=False):
        account = "synthetic-account-01"
        account_hash = sha256(account.encode()).hexdigest()
        robot = "v20-shallow"
        key = f"v20:{robot}:{account_hash[:16]}:synthetic-entry"
        step = Decimal("0.1")
        desired_qty = 2
        qty = 1 if partial else 2
        signed = qty if direction == "LONG" else -qty
        stop = Decimal("98") if direction == "LONG" else Decimal("102")
        now = datetime(2026, 11, 16, 11, 0, tzinfo=timezone.utc)
        facts = [
            {"trade_id_sha256": sha256(f"trade-{i}".encode()).hexdigest(),
             "quantity": 1, "price": "100",
             "utc_seconds": 10000 + i, "nanoseconds": 0,
             "account_trade_currency": "RUB"}
            for i in range(qty)
        ]
        facts.sort(key=lambda f: f["trade_id_sha256"])
        history = {
            "authority_scope": "READONLY_DIAGNOSTIC_ONLY_NO_RUNTIME_HANDOFF",
            "quantity_observation": (
                "PARTIAL_REQUEST_MATCHED" if partial else "FULL_REQUEST_MATCHED"),
            "matched_quantity": qty,
            "matched_unique_fills": facts,
            "fill_set_sha256": sha256(
                json.dumps(facts, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "weighted_price_exact": {"numerator": "100", "denominator": "1"},
        }
        entry = BrokerOrderView(
            "finam-entry-123", "PARTIALLY_FILLED" if partial else "FILLED",
            partial, "REGULAR", "USDRUBF@FUT",
            compact_client_order_id(key), None,
            "SIDE_BUY" if direction == "LONG" else "SIDE_SELL",
            {"quantity": {"value": "2"}})
        orders = [entry]
        stop_intent = None
        protected_fill = None
        broker_stop = None
        if protected:
            stop_intent = {
                "status": "ACK", "broker_order_id": "finam-sltp-456",
            }
            protected_fill = {
                "account_sha256": account_hash,
                "broker_order_id": entry.order_id,
                "broker_stop_id": "finam-sltp-456",
                "broker_stop_percent": "100",
                "installed_stop": str(stop),
            }
            broker_stop = BrokerOrderView(
                "finam-sltp-456", "WATCHING", True, "SLTP", "USDRUBF@FUT",
                compact_client_order_id(key + ":stop"), key + ":stop",
                "SIDE_SELL" if direction == "LONG" else "SIDE_BUY",
                {"sl_price": {"value": str(stop)},
                 "quantity_sl": {"value": "100"},
                 "sl_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
                 "valid_before": "VALID_BEFORE_GOOD_TILL_CANCEL"})
            orders.append(broker_stop)
        reservation = RiskReservation(
            account, key, "USDRUBF", direction, desired_qty,
            Decimal("100"), stop, Decimal("1"), step,
            Decimal("1"), Decimal("1000"), Decimal("0"),
            Decimal("4"), Decimal("2000"), Decimal("45000"))
        payload = {
            "kind": "ENTRY", "symbol": "USDRUBF",
            "finam_symbol": "USDRUBF@FUT",
            "direction": direction, "quantity": desired_qty,
            "reference_entry": "100", "atr14": "1",
        }
        store = SimpleNamespace(
            intent=Mock(side_effect=lambda target: {
                key: {
                    "status": "ACK", "broker_order_id": entry.order_id,
                    "payload": payload},
                key + ":stop": stop_intent,
            }.get(target)),
            get=Mock(side_effect=lambda target, default=None: {
                "risk_reservations": {key: reservation.record()},
                "entry_submission:" + key: {
                    "account_sha256": account_hash,
                    "submitted_at": (now-timedelta(minutes=3)).isoformat()},
                "protected_fill:" + key: protected_fill,
            }.get(target, default)),
            put=Mock(side_effect=AssertionError("NO_SQLITE_WRITE_ALLOWED")),
            transaction=Mock(side_effect=AssertionError("NO_TRANSACTION_ALLOWED")),
        )
        journal = V20TradeJournal.__new__(V20TradeJournal)
        journal.robot_id = robot
        journal.account_hash = account_hash
        journal.store = store
        reader = V20FinamReadAdapter.__new__(V20FinamReadAdapter)
        reader.robot_id = robot
        reader.account_hash = account_hash
        reader.account_id = account
        reader._fresh = Mock()
        reader.inspect_entry_fills = Mock(return_value=history)
        reader.inspect_protective_stop = Mock(return_value=broker_stop)
        snapshot = LiveAccountSnapshot(
            robot, account_hash, now,
            Decimal("45000"), Decimal("35000"),
            {"USDRUBF@FUT": signed}, tuple(orders))
        registry = {"USDRUBF": {
            "finam_symbol": "USDRUBF@FUT", "price_step": "0.1"}}
        return SimpleNamespace(
            journal=journal, reader=reader, snapshot=snapshot, entry_key=key,
            now=now, store=store, registry=registry, history=history, entry=entry)

    def choose(self, data):
        with patch(
            "TradingSystemLab.stage8_robot.production_runtime._load_registry",
            return_value=data.registry,
        ):
            return stage_r070_protection_from_v20(
                journal=data.journal, reader=data.reader, snapshot=data.snapshot,
                entry_key=data.entry_key, now=data.now)

    def prepared_restart(self, *, direction="LONG"):
        d = self.fixture(direction=direction)
        choice = self.choose(d)
        wire = choice.wire
        old_intent = d.store.intent.side_effect
        old_get = d.store.get.side_effect
        broker_stop = BrokerOrderView(
            "finam-sltp-456", "WATCHING", True, "SLTP",
            "USDRUBF@FUT", wire["client_order_id"], wire["comment"],
            wire["side"], wire.copy())
        d.store.intent = Mock(side_effect=lambda key:
            {"status": "ACK", "broker_order_id": broker_stop.order_id,
             "payload": {
                 "kind": "STOP", "entry_key": d.entry_key,
                 "wire": wire,
                 "account_sha256": d.reader.account_hash,
                 "observed_position_quantity": (
                     2 if direction == "LONG" else -2),
             }}
            if key == d.entry_key + ":stop" else
            {"status": "RECONCILED",
             "broker_order_id": d.entry.order_id,
             "payload": old_intent(d.entry_key)["payload"]}
            if key == d.entry_key else None)
        proof = {
            "account_sha256": d.reader.account_hash,
            "broker_order_id": d.entry.order_id,
            "broker_stop_id": broker_stop.order_id,
            "broker_stop_percent": "100",
            "filled_quantity": 2,
            "average_exact": "100",
            "installed_stop": str(choice.levels.initial_stop),
            "risk_assessment": {"status": "PASS", "stop_conforms": True},
        }
        d.store.get = Mock(side_effect=lambda key, default=None:
            proof if key == "protected_fill:" + d.entry_key
            else old_get(key, default))
        d.store.fills_for_order = Mock(return_value=[
            {"fill_id": "finam:" + d.reader.account_hash + ":" +
             f["trade_id_sha256"],
             "broker_trade_id_sha256": f["trade_id_sha256"],
             "quantity": str(f["quantity"]), "price": f["price"],
             "trade_id": d.entry_key, "entry_key": d.entry_key,
             "broker_order_id": d.entry.order_id,
             "account_sha256": d.reader.account_hash}
            for f in d.history["matched_unique_fills"]])
        d.snapshot = replace(d.snapshot, orders=(d.entry, broker_stop))
        d.reader.inspect_entry_fills.reset_mock()
        return d, broker_stop, proof, wire

    def restart(self, d):
        with patch(
            "TradingSystemLab.stage8_robot.production_runtime._load_registry",
            return_value=d.registry):
            return verify_r070_tp6_after_restart(
                journal=d.journal, reader=d.reader, snapshot=d.snapshot,
                entry_key=d.entry_key, now=d.now)

    def test_protect3_effective_stop_resealed_after_reboot_readonly(self):
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import (
            levels_from_finam_fills,
        )
        for direction in ("LONG", "SHORT"):
            with self.subTest(direction=direction):
                d, old, proof, wire = self.prepared_restart(direction=direction)
                levels = levels_from_finam_fills(
                    direction=direction, fills=[(2, "100")],
                    initial_stop=proof["installed_stop"], tick="0.1")
                updated = {
                    **wire, "sl_price": {"value": str(levels.locked_stop_1r)},
                    "comment": d.entry_key + ":protect3:1r",
                    "client_order_id": compact_client_order_id(
                        d.entry_key + ":protect3:1r"),
                }
                rec = {
                    "schema": "r070.protect3.cancel_first.candidate.v1",
                    "state": "PROTECTED", "account_sha256": d.reader.account_hash,
                    "robot": d.reader.robot_id, "symbol": "USDRUBF@FUT",
                    "entry_key": d.entry_key, "old_broker_id": old.order_id,
                    "position_quantity": 2 if direction == "LONG" else -2,
                    "new_client_order_id": updated["client_order_id"],
                    "new_wire": updated, "new_broker_id": "new-sltp-789",
                }
                old_get = d.store.get.side_effect
                d.store.get = Mock(
                    side_effect=lambda key, default=None:
                    rec if key == "r070_protect3:" + d.entry_key
                    else old_get(key, default))
                successor = BrokerOrderView(
                    "new-sltp-789", "WATCHING", True, "SLTP",
                    "USDRUBF@FUT", updated["client_order_id"],
                    updated["comment"], updated["side"], updated.copy())
                cancelled = replace(old, status="CANCELLED", active=False)
                d.snapshot = replace(d.snapshot, orders=(d.entry, cancelled, successor))
                def prove():
                    with patch(
                        "TradingSystemLab.stage8_robot.production_runtime._load_registry",
                        return_value=d.registry):
                        return verify_r070_protect3_effective_stop(
                            journal=d.journal, reader=d.reader, snapshot=d.snapshot,
                            entry_key=d.entry_key, now=d.now)
                self.assertEqual(prove(), successor)
                d.store.put.assert_not_called()
                d.reader.inspect_entry_fills.assert_not_called()

                # An old stop still live => two close orders, NEVER protected.
                d.snapshot = replace(d.snapshot, orders=(d.entry, old, successor))
                with self.assertRaises(TP6Protect3Unsafe):
                    prove()
                d.snapshot = replace(d.snapshot, orders=(d.entry, cancelled, successor))

                # Unknown POST, changed stop, position, wrong broker ID =>
                # no claims of broker protection or new orders.
                for state in ("CANCEL_ACK_UNVERIFIED", "NEW_POST_OUTCOME_UNKNOWN"):
                    rec["state"] = state
                    with self.assertRaisesRegex(
                            TP6Protect3Unsafe, "R070_EFFECTIVE_STOP_DURABLE_PROOF_INVALID"):
                        prove()
                rec["state"] = "PROTECTED"
                rec["new_broker_id"] = "foreign-id"
                with self.assertRaises(TP6Protect3Unsafe):
                    prove()
                rec["new_broker_id"] = "new-sltp-789"
                d.snapshot = replace(
                    d.snapshot, positions={"USDRUBF@FUT": 1})
                with self.assertRaisesRegex(
                        TP6Protect3Unsafe, "R070_EFFECTIVE_STOP_POSITION_CHANGED"):
                    prove()
                d.snapshot = replace(
                    d.snapshot, positions={"USDRUBF@FUT": rec["position_quantity"]})
                rec["new_wire"] = {**updated, "tp_price": {"value": "200"}}
                with self.assertRaisesRegex(
                        TP6Protect3Unsafe, "R070_EFFECTIVE_STOP_LEVELS_OR_FILLS_UNVERIFIED"):
                    prove()
                d.store.put.assert_not_called()

    @skipUnless(os.environ.get("R070_PROTECT3_FLAT_PATCH_ACTIVE") == "1",
                "ephemeral flat-cleanup patch required; production SHA unchanged")
    def test_staged_broker_flat_cancels_only_successor_sltp(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20LiveJournal, _ownership
        from contextlib import nullcontext
        from V20_TradingSystem_M15.v20_runtime.finam_execution import (
            V20SingleTradeTransport, V20FinamBlocked,
        )
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import (
            levels_from_finam_fills,
        )
        for empty_client in (False, True):
            with self.subTest(empty_client=empty_client):
                d, old, proof, wire = self.prepared_restart()
                levels = levels_from_finam_fills(
                    direction="LONG", fills=[(2, "100")],
                    initial_stop=proof["installed_stop"], tick="0.1")
                comment = d.entry_key + ":protect3:1r"
                new_wire = {**wire,
                    "sl_price": {"value": str(levels.locked_stop_1r)},
                    "comment": comment,
                    "client_order_id": compact_client_order_id(comment)}
                replacement = {
                    "schema": "r070.protect3.cancel_first.candidate.v1",
                    "state": "PROTECTED", "account_sha256": d.reader.account_hash,
                    "robot": d.reader.robot_id, "symbol": "USDRUBF@FUT",
                    "entry_key": d.entry_key, "old_broker_id": old.order_id,
                    "position_quantity": 2,
                    "new_client_order_id": new_wire["client_order_id"],
                    "new_wire": new_wire, "new_broker_id": "successor-789"}
                original_get = d.store.get.side_effect
                d.store.get = Mock(side_effect=lambda k, default=None:
                    replacement if k == "r070_protect3:" + d.entry_key
                    else original_get(k, default))
                successor = BrokerOrderView(
                    "successor-789", "WATCHING", True, "SLTP",
                    "USDRUBF@FUT",
                    "" if empty_client else new_wire["client_order_id"],
                    comment, new_wire["side"], new_wire.copy())
                if empty_client:
                    # Exercise REAL FINAM response parser, not just a
                    # hand-built BrokerOrderView with missing client ID.
                    from V20_TradingSystem_M15.v20_runtime.finam_execution import (
                        _v20_order_views,
                    )
                    parsed, omitted = _v20_order_views({"orders": [{
                        "order_id": "successor-789",
                        "status": "ORDER_STATUS_WATCHING",
                        "sltp_order": {**new_wire, "client_order_id": ""},
                    }]})
                    self.assertEqual(omitted, 0)
                    self.assertEqual(len(parsed), 1)
                    self.assertEqual(parsed[0].client_order_id, "")
                    successor = parsed[0]
                d.snapshot = replace(
                    d.snapshot,
                    positions={"USDRUBF@FUT": 0},
                    orders=(d.entry, replace(old, active=False, status="CANCELLED"),
                            successor))
                d.reader.snapshot = Mock(return_value=d.snapshot)
                api = SimpleNamespace(cancel_order=Mock(return_value={}))
                d.reader.api = api
                # The LIVE ownership pass runs BEFORE flat cleanup.
                # It must recognize the replacement even at position=0.
                entry = d.store.intent(d.entry_key)
                row = {"idempotency_key": d.entry_key, "status": "RECONCILED",
                       "payload": {**entry["payload"],
                                   "mode": "PRETRADE_NOT_AUTHORIZED",
                                   "robot_id": d.reader.robot_id,
                                   "account_sha256": d.reader.account_hash}}
                d.store.all_intents = Mock(return_value=[row])
                live = V20LiveJournal.__new__(V20LiveJournal)
                live.store, live.robot_id, live.account_hash = (
                    d.store, d.reader.robot_id, d.reader.account_hash)
                with patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                    return_value=d.registry,
                ):
                    self.assertEqual(_ownership(
                        live, d.snapshot, reader=d.reader, now=d.now), [row])
                d.store.transaction = Mock(side_effect=lambda: nullcontext())
                durable = {}
                original_intent = d.store.intent.side_effect
                d.store.intent = Mock(
                    side_effect=lambda k: durable.get(k, original_intent(k)))
                def persist(k, payload):
                    durable[k] = {"status": "INTENT_PERSISTED",
                                  "payload": payload, "broker_order_id": None}
                    return True
                def transition(k, status, broker_order_id=None):
                    durable[k]["status"] = status
                    durable[k]["broker_order_id"] = broker_order_id
                d.store.persist_intent = Mock(side_effect=persist)
                d.store.transition_intent = Mock(side_effect=transition)
                sender = SimpleNamespace(
                    journal=d.journal, reader=d.reader, _live_mode=True,
                    _permit=Mock(return_value={}))
                def cancel():
                    return V20SingleTradeTransport.cancel_stop_after_flat_once(
                        sender, key=d.entry_key, snapshot=d.snapshot, now=d.now)
                self.assertEqual(cancel(),
                                 "CANCEL_ACK_REQUIRE_BROKER_NO_STOP_CONFIRMATION")
                api.cancel_order.assert_called_once_with(d.reader.account_id, "successor-789")
                intent = durable[d.entry_key + ":cancel-after-flat"]
                self.assertEqual(intent["payload"]["broker_order_id"], "successor-789")
                self.assertEqual(intent["status"], "ACK")
                with self.assertRaisesRegex(
                        V20FinamBlocked, "FLAT_CANCEL_ALREADY_ATTEMPTED_NO_RETRANSMIT"):
                    cancel()
                self.assertEqual(api.cancel_order.call_count, 1)

                # Reset only persisted cancel state; an UNKNOWN transition
                # or a foreign successor must never dispatch another CANCEL.
                durable.clear()
                replacement["state"] = "NEW_POST_OUTCOME_UNKNOWN"
                with self.assertRaisesRegex(
                        V20FinamBlocked, "R070_FLAT_CLEANUP_UNSETTLED_ORDERS"):
                    cancel()
                replacement["state"] = "PROTECTED"
                replacement["new_broker_id"] = "foreign-order"
                with self.assertRaisesRegex(
                        V20FinamBlocked, "R070_FLAT_CLEANUP_REPLACED_STOP_INVALID"):
                    cancel()
                self.assertEqual(api.cancel_order.call_count, 1)

    @skipUnless(os.environ.get("R070_PROTECT3_NIGHT_PATCH_ACTIVE") == "1",
                "ephemeral Protect3 night-monitor patch required")
    def test_staged_night_replacement_keeps_normal_protected_slow_poll(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import (
            _closed_night_protected,
        )
        key = "v20:v20-shallow:aaaaaaaaaaaaaaaa:synthetic"
        replacement = {
            "state": "PROTECTED", "new_broker_id": "new-sltp-123"}
        d = {
            "protected_fill:" + key: {
                "filled_quantity": 2, "broker_stop_percent": "100",
                "broker_stop_id": "old-sltp-123",
            },
            "r070_protect3:" + key: replacement,
        }
        store = SimpleNamespace(
            get=Mock(side_effect=lambda k: d.get(k)),
            intent=Mock(side_effect=lambda k:
                {"status": "RECONCILED"} if k == key + ":stop" else None))
        journal = SimpleNamespace(store=store)
        row = {"idempotency_key": key, "status": "RECONCILED",
               "payload": {"finam_symbol": "USDRUBF@FUT"}}
        stop = BrokerOrderView(
            "new-sltp-123", "WATCHING", True, "SLTP", "USDRUBF@FUT",
            "cid", key + ":protect3:1r", "SIDE_SELL", {})
        snap = SimpleNamespace(
            positions={"USDRUBF@FUT": 2}, orders=(stop,))
        with patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._entries",
            return_value=[row],
        ):
            self.assertTrue(_closed_night_protected(journal, snap))
            d["r070_protect3:" + key] = {
                "state": "NEW_POST_OUTCOME_UNKNOWN"}
            self.assertFalse(_closed_night_protected(journal, snap))
            d["r070_protect3:" + key] = replacement
            d.pop("r070_protect3:" + key)
            self.assertFalse(_closed_night_protected(journal, snap))
            d["r070_protect3:" + key] = replacement
            child = BrokerOrderView(
                "pending", "NEW", True, "REGULAR", "USDRUBF@FUT",
                "c", None, "SIDE_SELL", {})
            self.assertFalse(_closed_night_protected(
                journal, SimpleNamespace(
                    positions=snap.positions, orders=(stop, child))))

    @skipUnless(os.environ.get("R070_PROTECT3_LIVE_HOOK_PATCH_ACTIVE") == "1",
                "ephemeral authorized +3R LIVE hook patch required")
    def test_staged_live_cycle_calls_protect3_only_after_holding_and_tp6(self):
        from datetime import datetime, timezone
        from V20_TradingSystem_M15.v20_runtime.finam_live import (
            _follow_existing,
        )
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import TP6Protect3Unsafe
        now = datetime(2026, 11, 17, 7, 30, tzinfo=timezone.utc)
        k = "v20:v20-shallow:aaaaaaaaaaaaaaaa:synthetic"
        payload = {
            "finam_symbol": "USDRUBF@FUT", "symbol": "USDRUBF",
            "direction": "LONG", "entry_at": "2026-11-17T10:15:00"}
        row = {"idempotency_key": k, "payload": payload, "status": "RECONCILED"}
        wire = {
            "tp_qty_measure": "SLTP_QTY_MEASURE_PERCENT",
            "quantity_tp": {"value": "100"}}
        intents = {k + ":stop": {"status": "ACK", "payload": {"wire": wire}}}
        values = {}
        store = SimpleNamespace(
            intent=Mock(side_effect=lambda key: intents.get(key)),
            get=Mock(side_effect=lambda key: values.get(key)),
            put=Mock())
        journal = SimpleNamespace(store=store)
        reader = SimpleNamespace(api=Mock())
        sender = SimpleNamespace(
            journal=journal, reader=reader,
            submit_frozen_exit_once=Mock())
        snapshot = SimpleNamespace(positions={"USDRUBF@FUT": 2}, orders=())
        boundary = SimpleNamespace(at_msk=datetime(2026, 11, 17, 10, 30))
        review, plan = object(), object()
        with patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._ownership",
            return_value=[row],
        ), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._verify_sealed_protection",
        ), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.read_finam_m15_boundary",
            return_value=boundary,
        ), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.frozen_observed_session_exit",
            return_value="HOLD_UNTIL_THIRD_OBSERVED_SESSION",
        ) as due, patch(
            "V20_TradingSystem_M15.v20_runtime.r070_linked_sltp.prepare_r070_protect3_from_v20_readonly",
            return_value=(review, plan),
        ) as prepared, patch(
            "V20_TradingSystem_M15.v20_runtime.r070_linked_sltp.stage_r070_protect3_cancel_first_once",
            return_value="new-protect3-stop",
        ) as executed:
            self.assertEqual(_follow_existing(sender, now, snapshot),
                             "R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK")
            prepared.assert_called_once()
            executed.assert_called_once()
            self.assertIs(
                executed.call_args.kwargs["authorized_live_sender"], sender)
            self.assertIs(executed.call_args.kwargs["broker_api"], reader.api)
            self.assertEqual(executed.call_args.kwargs["entry_key"], k)
            prepared.reset_mock()
            executed.reset_mock()

            # The frozen third observed session exit takes priority.
            due.return_value = "EXIT_AT_THIRD_OBSERVED_SESSION_OPEN"
            self.assertEqual(_follow_existing(sender, now, snapshot),
                             "FROZEN_EXIT_ACK_KEEP_STOP_UNTIL_FLAT")
            executed.assert_not_called()
            prepared.assert_not_called()
            sender.submit_frozen_exit_once.assert_called_once()

            # Plain old V20 100%-SL without TP6 must remain unchanged.
            due.return_value = "HOLD_UNTIL_THIRD_OBSERVED_SESSION"
            intents[k + ":stop"]["payload"]["wire"] = {"quantity_sl": {"value": "100"}}
            self.assertEqual(_follow_existing(sender, now, snapshot),
                             "BROKER_RECONCILED_PROTECTION_PASS")
            prepared.assert_not_called()
            executed.assert_not_called()

            # Restore linked TP6, but an earlier Protect3 attempt cannot replay.
            intents[k + ":stop"]["payload"]["wire"] = wire
            values["r070_protect3:" + k] = {"state": "PROTECTED"}
            self.assertEqual(_follow_existing(sender, now, snapshot),
                             "BROKER_RECONCILED_PROTECTION_PASS")
            executed.assert_not_called()
            values.clear()

            prepared.side_effect = TP6Protect3Unsafe(
                "R070_PROTECT3_QUOTE_STALE_OR_FUTURE")
            self.assertEqual(_follow_existing(sender, now, snapshot),
                             "PROTECT3_QUOTE_UNVERIFIED_KEEP_OLD_STOP")
            executed.assert_not_called()
        store.put.assert_not_called()

    @skipUnless(os.environ.get("R070_PROTECT3_PATCH_ACTIVE") == "1",
                "ephemeral broker-ID patch required; LIVE source unchanged")
    def test_staged_protect3_new_broker_id_is_owned_and_sealed(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import (
            V20LiveJournal, _ownership, _verify_sealed_protection,
        )
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20FinamBlocked
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import (
            levels_from_finam_fills,
        )
        d, old, proof, wire = self.prepared_restart()
        levels = levels_from_finam_fills(
            direction="LONG", fills=[(2, "100")],
            initial_stop=proof["installed_stop"], tick="0.1")
        new_comment = d.entry_key + ":protect3:1r"
        new_wire = {
            **wire, "sl_price": {"value": str(levels.locked_stop_1r)},
            "comment": new_comment,
            "client_order_id": compact_client_order_id(new_comment),
        }
        record = {
            "schema": "r070.protect3.cancel_first.candidate.v1",
            "state": "PROTECTED", "account_sha256": d.reader.account_hash,
            "robot": d.reader.robot_id, "symbol": "USDRUBF@FUT",
            "entry_key": d.entry_key, "old_broker_id": old.order_id,
            "position_quantity": 2,
            "new_client_order_id": new_wire["client_order_id"],
            "new_wire": new_wire, "new_broker_id": "successor-sltp-01",
        }
        old_get = d.store.get.side_effect
        d.store.get = Mock(side_effect=lambda key, default=None:
            record if key == "r070_protect3:" + d.entry_key
            else old_get(key, default))
        successor = BrokerOrderView(
            "successor-sltp-01", "WATCHING", True, "SLTP",
            "USDRUBF@FUT", new_wire["client_order_id"],
            new_comment, new_wire["side"], new_wire.copy())
        cancelled = replace(old, active=False, status="CANCELLED")
        d.snapshot = replace(
            d.snapshot, orders=(d.entry, cancelled, successor))
        original = d.store.intent(d.entry_key)
        row = {
            "idempotency_key": d.entry_key,
            "status": "RECONCILED",
            "broker_order_id": d.entry.order_id,
            "payload": {
                **original["payload"], "mode": "PRETRADE_NOT_AUTHORIZED",
                "robot_id": d.reader.robot_id,
                "account_sha256": d.reader.account_hash,
            },
        }
        d.store.all_intents = Mock(return_value=[row])
        live = V20LiveJournal.__new__(V20LiveJournal)
        live.store = d.store
        live.robot_id = d.reader.robot_id
        live.account_hash = d.reader.account_hash

        def verify():
            with patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live._load_registry",
                return_value=d.registry,
            ), patch(
                "TradingSystemLab.stage8_robot.production_runtime._load_registry",
                return_value=d.registry,
            ):
                self.assertEqual(_ownership(
                    live, d.snapshot, reader=d.reader, now=d.now), [row])
                _verify_sealed_protection(
                    live, d.reader, d.snapshot, d.now, row)

        verify()
        self.assertEqual(d.reader.inspect_protective_stop.call_count, 0)
        # FINAM can omit a WATCHING SLTP's client_order_id.
        d.snapshot = replace(
            d.snapshot, orders=(d.entry, cancelled,
                                replace(successor, client_order_id="")))
        verify()
        d.snapshot = replace(
            d.snapshot, orders=(d.entry, cancelled, successor))
        record["state"] = "NEW_POST_OUTCOME_UNKNOWN"
        with self.assertRaises(V20FinamBlocked):
            verify()
        record["state"] = "PROTECTED"
        d.snapshot = replace(
            d.snapshot, orders=(d.entry, old, successor))
        with self.assertRaises(V20FinamBlocked):
            verify()
        d.store.put.assert_not_called()

    def test_protect3_lastquote_uses_only_existing_finam_readonly_transport(self):
        from datetime import datetime, timezone
        from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
            read_r070_protect3_quote_from_finam,
        )
        d = self.fixture()
        d.reader._require_bound = Mock()
        stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        result = {"symbol": "USDRUBF@FUT", "quote": {
            "symbol": "USDRUBF@FUT", "timestamp": stamp,
            "bid": {"value": "106.0"}, "ask": {"value": "106.1"},
        }}
        d.reader.api = SimpleNamespace(
            _request=Mock(return_value=SimpleNamespace(body=result)),
        )
        with patch(
            "TradingSystemLab.stage8_robot.production_runtime._load_registry",
            return_value=d.registry):
            self.assertEqual(read_r070_protect3_quote_from_finam(
                reader=d.reader, symbol="USDRUBF", direction="LONG"),
                Decimal("106.0"))
            d.reader.api._request.assert_called_once_with(
                "GET", "/v1/instruments/USDRUBF@FUT/quotes/latest")
            d.reader.api._request.reset_mock()
            self.assertEqual(read_r070_protect3_quote_from_finam(
                reader=d.reader, symbol="USDRUBF", direction="SHORT"),
                Decimal("106.1"))
            d.reader.api._request.assert_called_once_with(
                "GET", "/v1/instruments/USDRUBF@FUT/quotes/latest")
            d.reader.api._request.reset_mock()
            with self.assertRaises(TP6Protect3Unsafe):
                read_r070_protect3_quote_from_finam(
                    reader=d.reader, symbol="NOT_N4", direction="LONG")
            d.reader.api._request.assert_not_called()
            result["quote"]["timestamp"] = "2026-01-01T00:00:00Z"
            with self.assertRaises(TP6Protect3Unsafe):
                read_r070_protect3_quote_from_finam(
                    reader=d.reader, symbol="USDRUBF", direction="LONG")
        d.store.put.assert_not_called()

    def test_protect3_readonly_handoff_from_original_seal_to_m15_and_quote(self):
        import pandas as pd
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20M15Boundary
        from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
            prepare_r070_protect3_from_v20_readonly,
        )
        from datetime import datetime
        for direction in ("LONG", "SHORT"):
            with self.subTest(direction=direction):
                d, old, proof, wire = self.prepared_restart(direction=direction)
                old_intent = d.store.intent.side_effect
                d.store.intent = Mock(side_effect=lambda key:
                    {**old_intent(key), "payload": {
                        **old_intent(key)["payload"],
                        "entry_at": "2026-11-16T13:45:00",
                    }} if key == d.entry_key else old_intent(key))
                quote_price = "106.0" if direction == "LONG" else "94.0"
                quote = {"symbol": "USDRUBF@FUT", "quote": {
                    "symbol": "USDRUBF@FUT",
                    "timestamp": "2026-11-16T10:59:59Z",
                    "bid": {"value": quote_price},
                    "ask": {"value": str(Decimal(quote_price) + Decimal("0.1"))},
                }}
                bar = pd.DataFrame([{
                    "Datetime": datetime(2026, 11, 16, 13, 45),
                    "Open": Decimal("104"),
                    "High": Decimal("107") if direction == "LONG" else Decimal("97"),
                    "Low": Decimal("103") if direction == "LONG" else Decimal("93"),
                    "Close": Decimal("105"),
                    "Volume": 21,
                }])
                boundary = V20M15Boundary(
                    "USDRUBF", datetime(2026, 11, 16, 14, 0),
                    bar, Decimal("105"), d.now)
                args = dict(
                    journal=d.journal, reader=d.reader,
                    snapshot=d.snapshot, entry_key=d.entry_key,
                    now=d.now, boundary=boundary, quote_response=quote,
                )
                def decide(**changes):
                    with patch(
                        "TradingSystemLab.stage8_robot.production_runtime._load_registry",
                        return_value=d.registry):
                        return prepare_r070_protect3_from_v20_readonly(
                            **{**args, **changes})
                review, plan = decide()
                self.assertEqual(
                    review.status, "LOCK_1R_DUE_NEXT_M15_BROKER_REPLACE_BLOCKED")
                self.assertEqual(plan.old_order_id, old.order_id)
                self.assertEqual(
                    Decimal(plan.new_wire["sl_price"]["value"]),
                    Decimal("102") if direction == "LONG" else Decimal("98"))
                self.assertEqual(plan.new_wire["tp_price"], wire["tp_price"])
                self.assertEqual(plan.new_wire["quantity_tp"], {"value": "100"})
                d.store.put.assert_not_called()
                # No action if M15 high/low did not reach 3R.
                untriggered = bar.copy()
                untriggered.loc[0, "High" if direction == "LONG" else "Low"] = (
                    Decimal("105") if direction == "LONG" else Decimal("95"))
                rev, no_plan = decide(boundary=V20M15Boundary(
                    "USDRUBF", boundary.at_msk, untriggered,
                    boundary.witnessed_open, boundary.observed_at_utc))
                self.assertEqual(rev.status, "BELOW_3R_NO_CHANGE")
                self.assertIsNone(no_plan)
                # Stale quote cannot authorize cancellation.
                stale = {"symbol": "USDRUBF@FUT", "quote": {
                    **quote["quote"], "timestamp": "2026-11-16T10:59:30Z"}}
                with self.assertRaises(TP6Protect3Unsafe):
                    decide(quote_response=stale)
                # Pending/uncertain replacement never yields a second plan.
                previous_get = d.store.get.side_effect
                d.store.get = Mock(side_effect=lambda key, default=None:
                    {"state": "NEW_POST_OUTCOME_UNKNOWN"} if key ==
                    "r070_protect3:" + d.entry_key else previous_get(key, default))
                with self.assertRaisesRegex(
                        TP6Protect3Unsafe,
                        "R070_PROTECT3_HANDOFF_ALREADY_ATTEMPTED_OR_EXIT"):
                    decide()
                d.store.put.assert_not_called()

    def test_r070_finam_session_details_timeout_one_bounded_retry(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        source = (Path(__file__).resolve().parents[2] / "V20-08"
                  / "r070-cny-intel-readonly.py")
        spec = spec_from_file_location("r070_intel_session_retry_test", source)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)

        class SyntheticTimeout(Exception):
            pass

        api = Mock()
        api.session_details.side_effect = [
            SyntheticTimeout("network timeout"), {"readonly": False, "account_ids": ["a"]}]
        result = module.session_details_bounded_retry(api, SyntheticTimeout)
        self.assertEqual(result, {"readonly": False, "account_ids": ["a"]})
        self.assertEqual(api.session_details.call_count, 2)
        api.create_session.assert_not_called()

        api.session_details.reset_mock()
        api.session_details.side_effect = SyntheticTimeout("persistent network timeout")
        with self.assertRaisesRegex(
                module.Hold, "FINAM_SESSION_DETAILS_TIMEOUT_AFTER_ONE_RETRY"):
            module.session_details_bounded_retry(api, SyntheticTimeout)
        self.assertEqual(api.session_details.call_count, 2)
        api.create_session.assert_not_called()

        # A rejection or malformed broker response is NOT a transient
        # network timeout and must not get an automatic second call.
        api.session_details.reset_mock()
        api.session_details.side_effect = ValueError("non-timeout error")
        with self.assertRaises(ValueError):
            module.session_details_bounded_retry(api, SyntheticTimeout)
        api.session_details.assert_called_once()
        api.create_session.assert_not_called()

    def test_r070_physical_cny_three_daily_finam_gets_not_multiday(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        from urllib.parse import parse_qs, urlparse
        from datetime import datetime, timezone
        import pandas as pd
        from TradingSystemLab.stage8_robot.finam_api import FinamAPI, FinamTimeout
        path = (Path(__file__).resolve().parents[2] / "V20-08"
                / "r070-cny-intel-readonly.py")
        spec = spec_from_file_location("r070_intel_short_days_test", path)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        start = datetime(2026, 11, 15, 7, tzinfo=timezone.utc)
        until = datetime(2026, 11, 17, 12, 33, tzinfo=timezone.utc)
        spans = module.m15_regular_session_slices(start, until)
        self.assertEqual(len(spans), 3)
        self.assertEqual([a.date().isoformat() for a, _ in spans],
                         ["2026-11-15", "2026-11-16", "2026-11-17"])
        self.assertTrue(all((b-a).total_seconds() <= 8*3600
                            for a, b in spans))
        self.assertEqual(spans[-1][1], until)
        with self.assertRaisesRegex(module.Hold, "FINAM_M15_DAILY_WINDOW_INVALID"):
            module.m15_regular_session_slices(start, start.replace(day=16))

        calls = []
        def fake_request(api, method, path, payload=None, auth=True, retries=2):
            calls.append((method, path, retries))
            if path == "/v1/sessions":
                return SimpleNamespace(body={"token": "synthetic-jwt"})
            if path == "/v1/sessions/details":
                return SimpleNamespace(body={
                    "readonly": False, "account_ids": ["synthetic-a"]})
            if method == "GET":
                return SimpleNamespace(body={"bars": []})
            self.fail("unapproved method or endpoint")
        def fake_parse(body, first, last, parser):
            self.assertLessEqual(last-first, timedelta(hours=8))
            return pd.DataFrame({"Datetime": [
                first.astimezone(module.MOSCOW).replace(tzinfo=None)]})
        with patch.object(FinamAPI, "_request", autospec=True,
                          side_effect=fake_request), patch.object(
                              module, "parse_finam_bars", side_effect=fake_parse
                          ):
            frame = module.fetch_from_finam(
                token="synthetic-token", account="synthetic-a",
                start=start, until=until,
                source_dir=Path(__file__).resolve().parents[3])
        self.assertEqual(len(frame), 3)
        http_get = [(p, retries) for method, p, retries in calls if method == "GET"]
        self.assertEqual(len(http_get), 3)
        self.assertEqual([r for _, r in http_get], [1, 1, 1])
        for (uri, _), (first, last) in zip(http_get, spans):
            parsed = urlparse(uri)
            self.assertEqual(
                parsed.path, "/v1/instruments/CNYRUBF@RTSX/bars")
            params = parse_qs(parsed.query)
            self.assertEqual(params["timeframe"], ["TIME_FRAME_M15"])
            self.assertEqual(
                datetime.fromisoformat(params["interval.start_time"][0]), first)
            self.assertEqual(
                datetime.fromisoformat(params["interval.end_time"][0]), last)
        self.assertEqual([method for method, _, _ in calls],
                         ["POST", "POST", "GET", "GET", "GET"])

        def first_day_timeout(api, method, path, payload=None, auth=True, retries=2):
            if path == "/v1/sessions":
                return SimpleNamespace(body={"token": "synthetic-jwt"})
            if path == "/v1/sessions/details":
                return SimpleNamespace(body={
                    "readonly": False, "account_ids": ["synthetic-a"]})
            raise FinamTimeout("synthetic-bars-timeout")
        with patch.object(FinamAPI, "_request", autospec=True,
                          side_effect=first_day_timeout):
            with self.assertRaisesRegex(
                    module.Hold, "R070_CNY_FINAM_M15_DAY_TIMEOUT_20261115"):
                module.fetch_from_finam(
                    token="synthetic-token", account="synthetic-a",
                    start=start, until=until,
                    source_dir=Path(__file__).resolve().parents[3])

    def test_r070_cny_readonly_rejected_timestamp_is_specific_and_nonsecret(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        from datetime import datetime, timezone
        from decimal import Decimal
        path = (Path(__file__).resolve().parents[2] / "V20-08"
                / "r070-cny-intel-readonly.py")
        spec = spec_from_file_location("r070_intel_timestamp_diagnostic", path)
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        start = datetime(2026, 11, 18, 7, tzinfo=timezone.utc)
        until = datetime(2026, 11, 18, 15, tzinfo=timezone.utc)

        def bar(at):
            return {"timestamp": at, "open": "12.31", "high": "12.32",
                    "low": "12.30", "close": "12.31", "volume": "1"}

        for rows, reason, received in (
            ([bar("2026-11-18T06:45:00Z")], "BEFORE_WINDOW", "06:45:00"),
            ([bar("2026-11-18T15:00:00Z")], "AT_OR_AFTER_END", "15:00:00"),
            ([bar("2026-11-18T07:07:00Z")], "OFF_M15_GRID", "07:07:00"),
            ([bar("2026-11-18T07:15:00Z"),
              bar("2026-11-18T07:00:00Z")],
             "DUPLICATE_OR_UNSORTED", "07:00:00"),
        ):
            with self.subTest(reason=reason):
                with self.assertRaises(mod.Hold) as ctx:
                    mod.parse_finam_bars(
                        {"bars": rows}, start, until, Decimal)
                error = str(ctx.exception)
                self.assertIn("R070_CNY_FINAM_M15_SEQUENCE_OR_TIME", error)
                self.assertIn("reason=" + reason, error)
                self.assertIn(received, error)
                self.assertIn("window_end_exclusive_utc=", error)
                self.assertNotIn("synthetic-secret", error)
        self.assertEqual(
            len(mod.m15_regular_session_slices(
                datetime(2026, 11, 15, 7, tzinfo=timezone.utc),
                datetime(2026, 11, 18, 11, tzinfo=timezone.utc))), 4)
        with self.assertRaisesRegex(mod.Hold, "FINAM_M15_DAILY_WINDOW_INVALID"):
            mod.m15_regular_session_slices(
                datetime(2026, 11, 15, 7, tzinfo=timezone.utc),
                datetime(2026, 11, 21, 11, tzinfo=timezone.utc))

    def test_r070_cny_finam_inclusive_endpoint_exactly_one_final_bar_only(self):
        from datetime import datetime, timezone
        from decimal import Decimal
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        path = Path(__file__).resolve().parents[2] / "V20-08" / "r070-cny-intel-readonly.py"
        spec = spec_from_file_location("r070_finam_inclusive_endpoint", path)
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        start = datetime(2026, 11, 15, 7, tzinfo=timezone.utc)
        end = datetime(2026, 11, 15, 15, tzinfo=timezone.utc)
        def candle(timestamp):
            return dict(timestamp=timestamp, open="12.30", high="12.31",
                        low="12.29", close="12.30", volume="100")
        accepted = [candle("2026-11-15T07:00:00Z"),
                    candle("2026-11-15T14:45:00Z")]
        inclusive = accepted + [candle("2026-11-15T15:00:00Z")]
        parsed = mod.parse_finam_bars({"bars": inclusive}, start, end, Decimal)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed.Datetime.iloc[-1].isoformat(), "2026-11-15T17:45:00")
        # A second/out-of-order end candle is still rejected: no loose >= filtering.
        for invalid in (
            [*accepted, candle("2026-11-15T15:00:00Z"), candle("2026-11-15T15:00:00Z")],
            [*accepted, candle("2026-11-15T15:15:00Z")],
            [*accepted, candle("2026-11-15T15:00:01Z")],
            [*accepted, candle("2026-11-15T15:00:00Z"), candle("2026-11-15T14:45:00Z")],
        ):
            with self.subTest(timestamps=[v["timestamp"] for v in invalid]):
                with self.assertRaisesRegex(mod.Hold, "R070_CNY_FINAM_M15_SEQUENCE_OR_TIME"):
                    mod.parse_finam_bars({"bars": invalid}, start, end, Decimal)
        # Never consume OHLCV from a candle whose open equals request.end.
        unformed = dict(inclusive[-1]); unformed.pop("close")
        self.assertEqual(len(mod.parse_finam_bars(
            {"bars": accepted + [unformed]}, start, end, Decimal)), 2)

    def test_r070_cny_next_session_completed_grid_remains_strict(self):
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        from datetime import datetime, timezone, timedelta
        from decimal import Decimal
        import pandas as pd
        source = (Path(__file__).resolve().parents[2] / "V20-08"
                  / "r070-cny-intel-readonly.py")
        spec = spec_from_file_location("r070_intel_cny_next_day", source)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)

        def bars(day, count=32):
            return pd.DataFrame([{
                "Datetime": t, "Open": 12.313,
                "High": 12.314, "Low": 12.312, "Close": 12.313,
                "Volume": 100,
            } for t in pd.date_range(day + " 10:00", periods=count, freq="15min")])
        checkpoint = bars("2026-11-15")
        frame = pd.concat([
            checkpoint, bars("2026-11-16"), bars("2026-11-17"),
            bars("2026-11-18", 18)], ignore_index=True)
        observed = datetime(2026, 11, 18, 14, 46, tzinfo=timezone(timedelta(hours=3)))
        result = module.compare(checkpoint, frame, observed, Decimal("0.001"))
        self.assertEqual(result["last_completed_open_msk"], "2026-11-18T14:15:00")
        missing = frame[frame.Datetime != pd.Timestamp("2026-11-17 13:30")]
        with self.assertRaisesRegex(module.Hold, "FINAM_SESSION_M15_MISSING_20261117"):
            module.compare(checkpoint, missing, observed, Decimal("0.001"))

    def test_r070_physical_cny_get_only_logic_uses_real_checkpoint_format(self):
        from datetime import date, datetime, timedelta, timezone
        from decimal import Decimal
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path
        import pandas as pd

        source = (Path(__file__).resolve().parents[2] / "V20-08"
                  / "r070-cny-intel-readonly.py")
        spec = spec_from_file_location("r070_intel_cny_readonly_test", source)
        self.assertIsNotNone(spec)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(module.price_equals(
            "12.313000000000001", "12.313", Decimal("0.001")))
        self.assertFalse(module.price_equals(
            "12.313", "12.314", Decimal("0.001")))

        existing = pd.date_range("2026-11-15 10:00", periods=32, freq="15min")
        yesterday = pd.date_range("2026-11-16 10:00", periods=32, freq="15min")
        today = pd.date_range("2026-11-17 10:00", periods=18, freq="15min")
        def rows(times):
            return pd.DataFrame([{
                "Datetime": stamp, "Open": 12.313,
                "High": 12.314, "Low": 12.312,
                "Close": 12.313, "Volume": 100,
            } for stamp in times])
        checkpoint = rows(existing)
        broker = pd.concat(
            [rows(existing), rows(yesterday), rows(today)],
            ignore_index=True)
        observed = datetime(2026, 11, 17, 14, 46, tzinfo=timezone(timedelta(hours=3)))
        result = module.compare(
            checkpoint, broker, observed, Decimal("0.001"))
        self.assertEqual(result["status"], "PASS_CNYRUBF_FRESH_M15_READONLY_NO_LIVE")
        self.assertEqual(result["overlap_verified"], 32)
        self.assertEqual(result["last_completed_open_msk"], "2026-11-17T14:15:00")

        # Missing a single completed FINAM session bar is HOLD, not
        # a fabricated OHLCV candle or false approval.
        removed = broker[broker["Datetime"] != pd.Timestamp("2026-11-16 13:30")]
        with self.assertRaisesRegex(
                module.Hold, "FINAM_SESSION_M15_MISSING_20261116"):
            module.compare(checkpoint, removed, observed, Decimal("0.001"))
        altered = broker.copy()
        altered.loc[altered["Datetime"] == pd.Timestamp("2026-11-15 11:00"), "Close"] = 12.314
        with self.assertRaisesRegex(
                module.Hold, "FINAM_HISTORICAL_OHLCV_DISAGREEMENT"):
            module.compare(checkpoint, altered, observed, Decimal("0.001"))

    def test_sealed_tp6_survives_restart_without_trades_get_or_sqlite_write(self):
        for side in ("LONG", "SHORT"):
            with self.subTest(side=side):
                d, order, proof, wire = self.prepared_restart(direction=side)
                self.assertEqual(self.restart(d), order)
                d.store.fills_for_order.assert_called_once_with(d.entry.order_id)
                d.reader.inspect_entry_fills.assert_not_called()
                d.store.put.assert_not_called()

    def test_restart_rejects_plain_sl_missing_tp_or_wrong_broker_tp(self):
        d, order, proof, wire = self.prepared_restart()
        mutated = dict(wire)
        mutated.pop("quantity_tp")
        previous = d.store.intent.side_effect
        d.store.intent = Mock(side_effect=lambda key:
            {**previous(key), "payload": {
                **previous(key)["payload"], "wire": mutated}}
            if key == d.entry_key + ":stop" else previous(key))
        with self.assertRaisesRegex(
                TP6Protect3Unsafe, "R070_RESTART_STOP_INTENT_NOT_LINKED_TP6"):
            self.restart(d)
        d, order, proof, wire = self.prepared_restart()
        amended = {**wire, "tp_price": {"value": "111"}}
        d.snapshot = replace(d.snapshot, orders=(
            d.entry, replace(order, request=amended)))
        with self.assertRaises(TP6Protect3Unsafe):
            self.restart(d)
        d.store.put.assert_not_called()

    def test_restart_rejects_tampered_fills_partial_and_second_order(self):
        d, order, proof, wire = self.prepared_restart()
        modified = d.store.fills_for_order.return_value.copy()
        modified[0] = {**modified[0], "price": "101"}
        d.store.fills_for_order.return_value = modified
        with self.assertRaisesRegex(
                TP6Protect3Unsafe, "R070_RESTART_FILL_VWAP_OR_QUANTITY_CHANGED"):
            self.restart(d)
        d, order, proof, wire = self.prepared_restart()
        d.snapshot = replace(d.snapshot, positions={"USDRUBF@FUT": 1})
        with self.assertRaisesRegex(
                TP6Protect3Unsafe, "R070_RESTART_POSITION_NOT_FULL"):
            self.restart(d)
        d, order, proof, wire = self.prepared_restart()
        child = BrokerOrderView(
            "trigger-child", "NEW", True, "REGULAR", "USDRUBF@FUT",
            "child", "executing", "SIDE_SELL", {"quantity": {"value": "2"}})
        d.snapshot = replace(d.snapshot, orders=(
            *d.snapshot.orders, child))
        with self.assertRaisesRegex(
                TP6Protect3Unsafe, "R070_SLTP_ACTIVE_CHILD_OR_OTHER_ORDER_UNVERIFIED"):
            self.restart(d)
        d.store.put.assert_not_called()

    def test_full_fill_stages_tp6_from_real_v20_journal_and_finam_proof(self):
        for direction in ("LONG", "SHORT"):
            d = self.fixture(direction=direction)
            choice = self.choose(d)
            self.assertEqual(choice.status, "SINGLE_LINKED_SL_TP6_DRAFT_ONLY")
            self.assertEqual(choice.levels.initial_stop,
                             Decimal("98") if direction == "LONG" else Decimal("102"))
            self.assertEqual(choice.levels.take_profit,
                             Decimal("112") if direction == "LONG" else Decimal("88"))
            self.assertEqual(choice.wire["quantity_sl"], {"value": "100"})
            self.assertEqual(choice.wire["quantity_tp"], {"value": "100"})
            self.assertEqual(choice.wire["comment"], d.entry_key + ":stop")
            d.reader.inspect_entry_fills.assert_called_once()
            d.store.put.assert_not_called()

    def test_partial_fill_calls_existing_stop_first_decision_no_tp(self):
        d = self.fixture(partial=True)
        choice = self.choose(d)
        self.assertEqual(choice.status, "ORIGINAL_V20_SL_REQUIRED_PARTIAL_FILL")
        self.assertIsNone(choice.wire)
        self.assertIsNone(choice.levels)
        d.store.put.assert_not_called()

    def test_existing_stop_cannot_be_replaced_or_followed_by_second_tp(self):
        for partial in (False, True):
            d = self.fixture(partial=partial, protected=True)
            choice = self.choose(d)
            self.assertEqual(choice.status,
                             "KEEP_VERIFIED_ORIGINAL_STOP_NO_TP6_REPLACEMENT")
            self.assertIsNone(choice.wire)
            d.reader.inspect_protective_stop.assert_called_once()
            d.reader.inspect_entry_fills.assert_not_called()

    def test_existing_stop_with_competing_broker_child_cannot_be_certified(self):
        d = self.fixture(protected=True)
        child = BrokerOrderView(
            "triggered-child", "NEW", True, "REGULAR", "USDRUBF@FUT",
            "child-id", "triggered", "SIDE_SELL",
            {"quantity": {"value": "2"}})
        d.snapshot = replace(d.snapshot, orders=(*d.snapshot.orders, child))
        with self.assertRaisesRegex(
                TP6Protect3Unsafe, "R070_V20_EXISTING_STOP_OTHER_ACTIVE_ORDER"):
            self.choose(d)
        d.reader.inspect_entry_fills.assert_not_called()
        d.store.put.assert_not_called()

    def test_uncertain_stop_intent_unknown_active_stop_and_bad_account_block(self):
        d = self.fixture()
        d.store.intent = Mock(side_effect=lambda target: {
            d.entry_key: {"status": "ACK", "broker_order_id": d.entry.order_id,
                          "payload": {"kind": "ENTRY", "symbol": "USDRUBF",
                                      "finam_symbol": "USDRUBF@FUT",
                                      "direction": "LONG", "quantity": 2,
                                      "reference_entry": "100", "atr14": "1"}},
            d.entry_key + ":stop": {"status": "UNCERTAIN",
                                    "broker_order_id": None},
        }.get(target))
        with self.assertRaisesRegex(TP6Protect3Unsafe,
                                    "R070_V20_EXISTING_STOP_UNCERTAIN_NO_RETRY"):
            self.choose(d)
        d = self.fixture()
        d.snapshot = replace(d.snapshot, account_hash="0" * 64)
        with self.assertRaisesRegex(TP6Protect3Unsafe,
                                    "R070_V20_ACCOUNT_OR_ENTRY_SCOPE_INVALID"):
            self.choose(d)
        d = self.fixture()
        other = BrokerOrderView(
            "unknown-stop", "WATCHING", True, "SLTP", "USDRUBF@FUT",
            "no-client", "no-comment", "SIDE_SELL",
            {"sl_price": {"value": "98"}})
        d.snapshot = replace(d.snapshot, orders=(d.entry, other))
        with self.assertRaisesRegex(TP6Protect3Unsafe,
                                    "R070_V20_UNKNOWN_ACTIVE_STOP_NO_RETRY"):
            self.choose(d)

    def test_fills_or_price_drift_block_without_trading_command(self):
        for kind in ("qty", "atr", "history", "position"):
            d = self.fixture()
            if kind == "qty":
                d.snapshot = replace(d.snapshot, positions={"USDRUBF@FUT": 3})
            elif kind == "atr":
                old = d.store.intent
                def get_intent(k):
                    found = old(k)
                    if k == d.entry_key:
                        return {**found, "payload": {
                            **found["payload"], "atr14": "2"}}
                    return found
                d.store.intent = Mock(side_effect=get_intent)
            elif kind == "history":
                d.reader.inspect_entry_fills.return_value = {
                    **d.history, "matched_quantity": 1}
            else:
                d.reader.inspect_entry_fills.return_value = {
                    **d.history, "matched_unique_fills": [
                        {**d.history["matched_unique_fills"][0],
                         "price": "99"},
                        d.history["matched_unique_fills"][1]]}
            with self.subTest(kind=kind), self.assertRaises(TP6Protect3Unsafe):
                self.choose(d)
            d.store.put.assert_not_called()


class R070OperatorAdoptionTests(TestCase):
    def manual_case(self):
        from contextlib import nullcontext
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import levels_from_finam_fills
        helper = R070V20HandoffTests()
        d, old, proof, wire = helper.prepared_restart()
        levels = levels_from_finam_fills(
            direction="LONG", fills=[(2, "100")],
            initial_stop=proof["installed_stop"], tick="0.1")
        automatic = {
            **wire, "sl_price": {"value": str(levels.locked_stop_1r)},
            "comment": d.entry_key + ":protect3:1r",
            "client_order_id": compact_client_order_id(
                d.entry_key + ":protect3:1r"),
        }
        rec = {
            "schema": "r070.protect3.cancel_first.candidate.v1",
            "state": "CANCEL_ACK_UNVERIFIED", "account_sha256": d.reader.account_hash,
            "robot": d.reader.robot_id, "symbol": "USDRUBF@FUT",
            "entry_key": d.entry_key, "old_broker_id": old.order_id,
            "position_quantity": 2, "new_client_order_id": automatic["client_order_id"],
            "new_wire": automatic, "new_broker_id": None,
        }
        manual_wire = {
            **automatic, "client_order_id": "", "comment": "operator-restored",
            "quantity_sl": {"value": "2"}, "quantity_tp": {"value": "2"},
            "sl_qty_measure": "SLTP_QTY_MEASURE_VALUE",
            "tp_qty_measure": "SLTP_QTY_MEASURE_VALUE",
        }
        manual = BrokerOrderView(
            "operator-999", "WATCHING", True, "SLTP", "USDRUBF@FUT",
            "", "operator-restored", "SIDE_SELL", manual_wire)
        disabled = replace(old, active=False, status="DISABLED")
        d.snapshot = replace(d.snapshot, orders=(d.entry, disabled, manual))
        d.reader.snapshot = Mock(return_value=d.snapshot)
        data = {"rec": rec, "halt": "PROTECT3_UNPROTECTED_OR_UNKNOWN"}
        previous_get = d.store.get.side_effect
        d.store.get = Mock(side_effect=lambda key, default=None:
            data["rec"] if key == "r070_protect3:" + d.entry_key else
            data["halt"] if key == "execution_halt" else previous_get(key, default))
        d.store.put = Mock(side_effect=lambda key, value:
            data.__setitem__("rec", value)
            if key == "r070_protect3:" + d.entry_key else None)
        d.store.transaction = Mock(return_value=nullcontext())
        return d, data, disabled, manual

    def call(self, d, function):
        with patch("TradingSystemLab.stage8_robot.production_runtime._load_registry",
                   return_value=d.registry):
            return function()

    def test_exact_manual_sltp_adopts_without_broker_write_or_halt_clear(self):
        from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
            adopt_r070_protect3_operator_sltp,
            examine_r070_protect3_after_restart,
            verify_r070_protect3_effective_stop,
        )
        d, data, _, manual = self.manual_case()
        self.assertEqual(self.call(d, lambda: examine_r070_protect3_after_restart(
            journal=d.journal, reader=d.reader, entry_key=d.entry_key,
            observed_at=d.now)), "OPERATOR_SLTP_READY_FOR_ADOPT")
        self.assertEqual(self.call(d, lambda: adopt_r070_protect3_operator_sltp(
            journal=d.journal, reader=d.reader, snapshot=d.snapshot,
            entry_key=d.entry_key, now=d.now)), manual.order_id)
        self.assertEqual(data["rec"]["state"], "PROTECTED")
        self.assertTrue(data["rec"]["operator_adopted"])
        self.assertEqual(data["halt"], "PROTECT3_UNPROTECTED_OR_UNKNOWN")
        self.assertEqual(self.call(d, lambda: verify_r070_protect3_effective_stop(
            journal=d.journal, reader=d.reader, snapshot=d.snapshot,
            entry_key=d.entry_key, now=d.now)), manual)
        self.assertEqual(self.call(d, lambda: examine_r070_protect3_after_restart(
            journal=d.journal, reader=d.reader, entry_key=d.entry_key,
            observed_at=d.now)), "CANDIDATE_PROTECTED_BROKER_SNAPSHOT_ONLY")
        with self.assertRaises(TP6Protect3Unsafe):
            self.call(d, lambda: adopt_r070_protect3_operator_sltp(
                journal=d.journal, reader=d.reader, snapshot=d.snapshot,
                entry_key=d.entry_key, now=d.now))
        d.store.put.assert_called_once()

    def test_bad_manual_protection_never_adopts(self):
        from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
            adopt_r070_protect3_operator_sltp,
        )
        for kind in ("missing", "partial", "wrong_level", "inactive", "conflict", "old_live", "wrong_side"):
            with self.subTest(kind=kind):
                d, data, disabled, manual = self.manual_case()
                changed = manual
                orders = [d.entry, disabled, manual]
                if kind == "missing":
                    orders = [d.entry, disabled]
                elif kind == "partial":
                    request = {**manual.request, "quantity_sl": {"value": "1"}}
                    changed = replace(manual, request=request)
                elif kind == "wrong_level":
                    request = {**manual.request, "tp_price": {"value": "999"}}
                    changed = replace(manual, request=request)
                elif kind == "inactive":
                    changed = replace(manual, active=False, status="CANCELLED")
                elif kind == "conflict":
                    orders.append(replace(manual, order_id="conflict"))
                elif kind == "old_live":
                    orders[1] = replace(disabled, active=True, status="WATCHING")
                elif kind == "wrong_side":
                    changed = replace(manual, side="SIDE_BUY")
                if kind not in {"missing", "old_live"}:
                    orders[-2 if kind == "conflict" else -1] = changed
                d.snapshot = replace(d.snapshot, orders=tuple(orders))
                d.reader.snapshot = Mock(return_value=d.snapshot)
                with self.assertRaises(TP6Protect3Unsafe):
                    self.call(d, lambda: adopt_r070_protect3_operator_sltp(
                        journal=d.journal, reader=d.reader, snapshot=d.snapshot,
                        entry_key=d.entry_key, now=d.now))
                d.store.put.assert_not_called()
                self.assertEqual(data["rec"]["state"], "CANCEL_ACK_UNVERIFIED")


if __name__ == "__main__":
    main()
