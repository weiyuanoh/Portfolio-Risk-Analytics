"""Independent quality outcomes and replay for the CP1 data boundary."""

from __future__ import annotations

import csv
import json
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from portfolio_risk.data import SnapshotError, SnapshotValidationError, inspect_snapshot, list_snapshots, publish_snapshot, validate_source

FIXTURE = Path(__file__).parent / "fixtures" / "valid"


class SnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        # Python 3.12's mode-0700 temp directories can be inaccessible in
        # managed Windows sessions; a normal test directory works.
        temp_root = Path(tempfile.gettempdir()) / f"portfolio-risk-test-{uuid.uuid4().hex}"
        temp_root.mkdir()
        self.addCleanup(shutil.rmtree, temp_root)
        self.source = temp_root / "incoming"
        self.store = temp_root / "store"
        shutil.copytree(FIXTURE, self.source)

    def edit_rows(self, filename: str, change) -> None:
        path = self.source / filename
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames
            rows = list(reader)
        change(rows)
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)

    def test_valid_snapshot_replays_signed_positions_and_is_immutable(self) -> None:
        report = validate_source(self.source)
        self.assertEqual(report["status"], "complete")
        manifest = publish_snapshot(self.source, self.store)
        self.assertEqual(manifest["status"], "complete")
        saved = inspect_snapshot(self.store, "demo-2026-12-04")
        self.assertEqual([row["quantity"] for row in saved["data"]["positions"]], ["10", "-2", "50"])
        self.assertEqual([item["status"] for item in list_snapshots(self.store)], ["complete"])
        self.edit_rows("positions.csv", lambda rows: rows[0].update(quantity="999"))
        self.assertEqual(inspect_snapshot(self.store, "demo-2026-12-04")["data"]["positions"][0]["quantity"], "10")
        with self.assertRaises(SnapshotError):
            publish_snapshot(self.source, self.store)

    def test_duplicate_position_blocks_publication(self) -> None:
        self.edit_rows("positions.csv", lambda rows: rows.append(rows[0].copy()))
        self.assertIn("POSITION_ID", [issue["code"] for issue in validate_source(self.source)["issues"]])
        with self.assertRaises(SnapshotValidationError):
            publish_snapshot(self.source, self.store)
        self.assertEqual(list_snapshots(self.store), [])

    def test_missing_price_and_fx_are_distinct_degraded_warnings(self) -> None:
        self.edit_rows("prices.csv", lambda rows: rows.pop())
        self.edit_rows("fx_rates.csv", lambda rows: rows.clear())
        report = validate_source(self.source)
        self.assertEqual(report["status"], "degraded")
        self.assertEqual({issue["code"] for issue in report["issues"]}, {"PRICE_MISSING", "FX_MISSING"})
        self.assertEqual(publish_snapshot(self.source, self.store)["status"], "degraded")

    def test_reversed_fx_is_error_not_silent_inversion(self) -> None:
        self.edit_rows("fx_rates.csv", lambda rows: rows[0].update(base_ccy="HKD", quote_ccy="USD", rate="0.128"))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "failed")
        self.assertIn("FX_REVERSED", [issue["code"] for issue in report["issues"]])

    def test_stale_price_is_degraded(self) -> None:
        self.edit_rows("prices.csv", lambda rows: rows[0].update(market_date="2026-11-01", observed_at_utc="2026-11-01T21:00:00Z"))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "degraded")
        self.assertIn("STALE_PRICE", [issue["code"] for issue in report["issues"]])

    def test_recent_retrieval_does_not_make_old_bar_current(self) -> None:
        self.edit_rows("prices.csv", lambda rows: rows[0].update(market_date="2026-09-01"))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "degraded")
        self.assertIn("STALE_MARKET_DATE", [issue["code"] for issue in report["issues"]])

    def test_impossible_future_market_date_blocks_publication(self) -> None:
        self.edit_rows("prices.csv", lambda rows: rows[0].update(market_date="2031-01-01"))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "failed")
        self.assertIn("FUTURE_MARKET_DATE", [issue["code"] for issue in report["issues"]])
        with self.assertRaises(SnapshotValidationError):
            publish_snapshot(self.source, self.store)

    def test_exchange_date_one_day_ahead_of_utc_is_allowed(self) -> None:
        self.edit_rows("prices.csv", lambda rows: rows[0].update(market_date="2026-12-05", observed_at_utc="2026-12-04T23:30:00Z"))
        path = self.source / "snapshot.json"
        metadata = json.loads(path.read_text(encoding="utf-8"))
        metadata["as_of_utc"] = "2026-12-05T00:00:00Z"
        path.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertEqual(validate_source(self.source)["status"], "complete")

    def test_unsupported_instrument_stays_visible(self) -> None:
        self.edit_rows("positions.csv", lambda rows: rows[0].update(sec_type="OPT"))
        self.edit_rows("contracts.csv", lambda rows: rows[0].update(sec_type="OPT"))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "degraded")
        self.assertIn("UNSUPPORTED_INSTRUMENT", [issue["code"] for issue in report["issues"]])
        publish_snapshot(self.source, self.store)
        self.assertEqual(len(inspect_snapshot(self.store, "demo-2026-12-04")["data"]["positions"]), 3)

    def test_corruption_is_detected_on_read(self) -> None:
        publish_snapshot(self.source, self.store)
        path = self.store / "snapshots" / "demo-2026-12-04" / "positions.csv"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(SnapshotError, "changed"):
            inspect_snapshot(self.store, "demo-2026-12-04")

    def test_unsafe_snapshot_id_rejected(self) -> None:
        path = self.source / "snapshot.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["snapshot_id"] = "../escape"
        path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaisesRegex(SnapshotError, "unsafe"):
            validate_source(self.source)

    def test_missing_account_value_blocks_publication(self) -> None:
        self.edit_rows("balances.csv", lambda rows: rows.pop(0))
        report = validate_source(self.source)
        self.assertEqual(report["status"], "failed")
        self.assertIn("ACCOUNT_VALUE", [issue["code"] for issue in report["issues"]])

    def test_empty_required_field_is_invalid_schema(self) -> None:
        self.edit_rows("positions.csv", lambda rows: rows[0].update(currency=""))
        with self.assertRaisesRegex(SnapshotError, "empty required field"):
            validate_source(self.source)

    def test_list_orders_by_observation_time_not_id(self) -> None:
        publish_snapshot(self.source, self.store)
        path = self.source / "snapshot.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["snapshot_id"] = "aaa-newer"
        value["as_of_utc"] = "2026-12-05T22:30:00Z"
        path.write_text(json.dumps(value), encoding="utf-8")
        publish_snapshot(self.source, self.store)
        self.assertEqual([item["snapshot_id"] for item in list_snapshots(self.store)], ["aaa-newer", "demo-2026-12-04"])


if __name__ == "__main__":
    unittest.main()
