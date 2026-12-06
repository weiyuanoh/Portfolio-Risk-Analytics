"""Date-level Flex mapping: numerical reconciliation and fail-closed inputs."""

from __future__ import annotations

import shutil
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path

from portfolio_risk.data.flex import FlexError, archive_report, parse_report
from portfolio_risk.data.flex_daily import inspect_daily, normalize_archive, publish_daily


DAY = date(2026, 12, 4)
REPORT = b'''<FlexQueryResponse><FlexStatements><FlexStatement accountId="SIM-1" fromDate="20261204" toDate="20261204">
<AccountInformation accountId="SIM-1" currency="SGD"/>
<EquitySummaryInBase>
 <EquitySummaryByReportDateInBase accountId="SIM-1" currency="SGD" reportDate="20261203" cash="1" stock="1" options="0" total="2"/>
 <EquitySummaryByReportDateInBase accountId="SIM-1" currency="SGD" reportDate="20261204" cash="20" stock="130" options="0" dividendAccruals="2" interestAccruals="0" total="152"/>
</EquitySummaryInBase>
<CashReport>
 <CashReportCurrency accountId="SIM-1" currency="BASE_SUMMARY" fromDate="20261204" toDate="20261204" endingCash="20" endingSettledCash="18"/>
 <CashReportCurrency accountId="SIM-1" currency="SGD" fromDate="20261204" toDate="20261204" endingCash="7" endingSettledCash="7"/>
 <CashReportCurrency accountId="SIM-1" currency="USD" fromDate="20261204" toDate="20261204" endingCash="10" endingSettledCash="9"/>
</CashReport>
<OpenPositions><OpenPosition accountId="SIM-1" assetCategory="STK" conid="101" currency="USD" symbol="EXAMPLE" reportDate="20261204" position="2" multiplier="1" markPrice="50" positionValue="100" fxRateToBase="1.3"/></OpenPositions>
<Trades><Trade accountId="SIM-1" ibExecID="EXEC-1" conid="101" symbol="EXAMPLE" currency="USD" reportDate="20261204" dateTime="20261204;093100" buySell="BUY" quantity="2" tradePrice="49" netCash="-98"/></Trades>
<ConversionRates><ConversionRate reportDate="20261204" fromCurrency="USD" toCurrency="SGD" rate="1.3"/></ConversionRates>
</FlexStatement></FlexStatements></FlexQueryResponse>'''


class DailyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.gettempdir()) / f"flex-daily-test-{uuid.uuid4().hex}"
        self.temp.mkdir()
        self.addCleanup(shutil.rmtree, self.temp)

    def archive(self, raw: bytes = REPORT) -> Path:
        parsed = parse_report(raw, expected_date=DAY, expected_account="SIM-1")
        manifest = archive_report(parsed, self.temp, query_id="42")
        return self.temp / "flex_reports" / "2026-12-04" / f"{manifest['sha256']}-{manifest['query_fingerprint']}"

    def test_multicurrency_reconciliation_and_replay(self) -> None:
        archive = self.archive()
        daily = publish_daily(archive, self.temp)
        self.assertEqual(daily["quality"], {
            "state": "internally_reconciled", "issues": [], "nav_component_residual_base": "0",
            "cash_difference_base": "0.0", "stock_difference_base": "0.0",
        })
        self.assertEqual(daily["time_semantics"], "date_level_statement; execution_time_zone_unverified")
        self.assertEqual(daily["positions"][0]["base_value"], "130.0")
        self.assertEqual(len(daily["cash"]), 2)  # BASE_SUMMARY must not become a third cash balance.
        self.assertEqual(daily["trades"][0]["statement_date_time"], "20261204;093100")
        published = self.temp / "daily_reports" / "2026-12-04" / (archive.name + "-m2")
        self.assertEqual(inspect_daily(published), daily)
        self.assertEqual(publish_daily(archive, self.temp), daily)
        (published / "portfolio.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(FlexError, "daily_archive_corrupt"):
            inspect_daily(published)

    def test_replay_rejects_changed_source_report(self) -> None:
        archive = self.archive()
        publish_daily(archive, self.temp)
        (archive / "report.xml").write_bytes(b"changed")
        published = self.temp / "daily_reports" / "2026-12-04" / (archive.name + "-m2")
        with self.assertRaises(FlexError):
            inspect_daily(published)

    def test_missing_accrual_is_visible_as_nav_gap(self) -> None:
        archive = self.archive(REPORT.replace(b' dividendAccruals="2"', b''))
        daily = normalize_archive(archive)
        self.assertEqual(daily["quality"]["state"], "review_required")
        self.assertEqual(daily["quality"]["issues"], ["NAV_COMPONENT_GAP"])
        self.assertEqual(daily["quality"]["nav_component_residual_base"], "2")

    def test_nonzero_option_nav_is_not_claimed_as_reconciled(self) -> None:
        raw = REPORT.replace(b'options="0" dividendAccruals="2" interestAccruals="0" total="152"',
                             b'options="5" dividendAccruals="2" interestAccruals="0" total="157"')
        daily = normalize_archive(self.archive(raw))
        self.assertEqual(daily["quality"]["state"], "review_required")
        self.assertIn("UNSUPPORTED_NAV_COMPONENT", daily["quality"]["issues"])

    def test_fx_direction_and_position_arithmetic_fail_closed(self) -> None:
        for raw in (
            REPORT.replace(b'fromCurrency="USD" toCurrency="SGD"', b'fromCurrency="SGD" toCurrency="USD"'),
            REPORT.replace(b'positionValue="100"', b'positionValue="99"'),
            REPORT.replace(b'fxRateToBase="1.3"', b'fxRateToBase="1.2"'),
        ):
            with self.subTest(raw=raw[-160:]), self.assertRaises(FlexError):
                normalize_archive(self.archive(raw))

    def test_date_account_and_identity_guards(self) -> None:
        position = b'<OpenPosition' + REPORT.split(b'<OpenPosition', 1)[1].split(b'/>', 1)[0] + b'/>'
        for raw in (
            REPORT.replace(b'currency="USD" fromDate="20261204"', b'currency="USD" fromDate="20261203"'),
            REPORT.replace(b'dateTime="20261204;093100"', b'dateTime="20261203;093100"'),
            REPORT.replace(b'<Trade accountId="SIM-1"', b'<Trade accountId="OTHER"'),
            REPORT.replace(b'</OpenPositions>', position + b'</OpenPositions>'),
        ):
            with self.subTest(raw=raw[-160:]), self.assertRaises(FlexError):
                normalize_archive(self.archive(raw))


if __name__ == "__main__":
    unittest.main()
