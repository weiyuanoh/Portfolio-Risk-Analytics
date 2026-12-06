"""CP2 transport and archival failure-path checks with synthetic XML only."""

from __future__ import annotations

import shutil
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from portfolio_risk.data.flex import FlexError, archive_report, archive_shape, fetch_report, https_transport, inspect_archive, parse_report, singapore_target
from portfolio_risk.data.flex_cli import _existing, main


EXPECTED = date(2026, 12, 4)
SUCCESS = b"<FlexStatementResponse><Status>Success</Status><ReferenceCode>12345</ReferenceCode></FlexStatementResponse>"
REPORT = b'<FlexQueryResponse><FlexStatements><FlexStatement accountId="SIM-001" fromDate="20261204" toDate="20261204"><OpenPositions><OpenPosition conid="1001" position="10"/></OpenPositions></FlexStatement></FlexStatements></FlexQueryResponse>'


def failure(code: str) -> bytes:
    return f"<FlexStatementResponse><Status>Fail</Status><ErrorCode>{code}</ErrorCode></FlexStatementResponse>".encode()


class FlexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.gettempdir()) / f"portfolio-risk-flex-test-{uuid.uuid4().hex}"
        self.temp.mkdir()
        self.addCleanup(shutil.rmtree, self.temp)

    def test_two_step_fetch_pending_then_archive_and_replay(self) -> None:
        calls = []

        def transport(endpoint, params, timeout):
            calls.append((endpoint, params["q"]))
            return SUCCESS if endpoint == "SendRequest" else failure("1019") if len(calls) == 2 else REPORT

        report = fetch_report(
            "sensitive-token", "42", expected_date=EXPECTED, expected_account="SIM-001",
            transport=transport, attempts=3, poll_seconds=0, sleep=lambda _: None,
        )
        self.assertEqual(calls, [("SendRequest", "42"), ("GetStatement", "12345"), ("GetStatement", "12345")])
        manifest = archive_report(report, self.temp, query_id="42", retrieved_at=datetime(2026, 12, 5, tzinfo=timezone.utc))
        stored = self.temp / "flex_reports" / "2026-12-04" / f"{manifest['sha256']}-{manifest['query_fingerprint']}"
        self.assertEqual(manifest["state"], "raw_unmapped")
        self.assertEqual((stored / "report.xml").read_bytes(), REPORT)
        self.assertEqual(inspect_archive(stored), archive_report(report, self.temp, query_id="42"))
        self.assertEqual(len(list(stored.parent.iterdir())), 1)
        self.assertNotIn("sensitive-token", (stored / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(archive_shape(stored)["sections"]["OpenPositions"]["field_names"], ["conid", "position"])

    def test_wrong_date_cannot_be_archived_as_expected(self) -> None:
        stale = REPORT.replace(b"20261204", b"20261203")
        with self.assertRaisesRegex(FlexError, "wrong_date"):
            fetch_report("secret", "42", expected_date=EXPECTED, expected_account="SIM-001",
                         transport=lambda endpoint, *_: SUCCESS if endpoint == "SendRequest" else stale)
        self.assertFalse((self.temp / "flex_reports").exists())

    def test_token_and_query_failures_are_safe_to_print(self) -> None:
        for code, status in (("1012", "expired_or_invalid_token"), ("1014", "invalid_query"), ("1015", "expired_or_invalid_token")):
            with self.subTest(code=code):
                with self.assertRaises(FlexError) as ctx:
                    fetch_report("top-secret", "42", expected_date=EXPECTED, expected_account="SIM-001",
                                 transport=lambda *_: failure(code))
                self.assertEqual(ctx.exception.status, status)
                self.assertNotIn("top-secret", str(ctx.exception))
        with self.assertRaises(FlexError) as ctx:
            fetch_report("top-secret", "42", expected_date=EXPECTED, expected_account="SIM-001",
                         transport=lambda *_: failure("top-secret"))
        self.assertEqual(ctx.exception.status, "service_error")
        self.assertNotIn("top-secret", str(ctx.exception))

    def test_incomplete_generation_stays_pending(self) -> None:
        with self.assertRaises(FlexError) as ctx:
            fetch_report("secret", "42", expected_date=EXPECTED, expected_account="SIM-001",
                         transport=lambda endpoint, *_: SUCCESS if endpoint == "SendRequest" else failure("1019"),
                         attempts=2, poll_seconds=0, sleep=lambda _: None)
        self.assertEqual(ctx.exception.status, "pending")

    def test_bad_report_shapes_fail_closed(self) -> None:
        for payload in (
            b"<FlexQueryResponse/>",
            b'<!DOCTYPE x [<!ENTITY x "unsafe">]><FlexQueryResponse/>',
            REPORT.replace(b"SIM-001", b"SIM-002"),
            REPORT.replace(b"20261204", b"20261203", 1),
        ):
            with self.subTest(payload=payload[:50]), self.assertRaises(FlexError):
                parse_report(payload, expected_date=EXPECTED, expected_account="SIM-001")

    def test_archive_detects_corruption(self) -> None:
        report = parse_report(REPORT, expected_date=EXPECTED)
        manifest = archive_report(report, self.temp, query_id="42")
        stored = self.temp / "flex_reports" / "2026-12-04" / f"{manifest['sha256']}-{manifest['query_fingerprint']}"
        (stored / "report.xml").write_bytes(b"changed")
        with self.assertRaisesRegex(FlexError, "archive_corrupt"):
            inspect_archive(stored)
        with self.assertRaisesRegex(FlexError, "archive_corrupt"):
            archive_report(report, self.temp, query_id="42")

    def test_existing_archive_is_bound_to_account_and_query(self) -> None:
        report = parse_report(REPORT, expected_date=EXPECTED)
        archive_report(report, self.temp, query_id="42")
        self.assertTrue(_existing(self.temp, EXPECTED, "SIM-001", "42"))
        self.assertFalse(_existing(self.temp, EXPECTED, "SIM-002", "42"))
        self.assertFalse(_existing(self.temp, EXPECTED, "SIM-001", "43"))
        archive_report(report, self.temp, query_id="43")
        self.assertEqual(len(list((self.temp / "flex_reports" / "2026-12-04").iterdir())), 2)

    def test_http_error_never_prints_token_bearing_url(self) -> None:
        with patch("portfolio_risk.data.flex.urlopen",
                   side_effect=HTTPError("https://example.test/?t=top-secret", 403, "Forbidden", {}, None)):
            with self.assertRaises(FlexError) as ctx:
                https_transport("SendRequest", {"t": "top-secret", "q": "42", "v": "3"}, 1)
        self.assertNotIn("top-secret", str(ctx.exception))

    def test_singapore_target_weekend_and_missing_credentials(self) -> None:
        self.assertEqual(singapore_target(datetime(2026, 12, 5, 2, tzinfo=timezone.utc)), EXPECTED)
        self.assertIsNone(singapore_target(datetime(2026, 12, 6, 2, tzinfo=timezone.utc)))
        self.assertEqual(main(["--expected-date", "2026-12-04", "--store", str(self.temp),
                               "--secrets-file", str(self.temp / "missing.env")]), 2)

    def test_cli_reads_ignored_secrets_and_reports_only_archive_state(self) -> None:
        secret_file = self.temp / ".env"
        secret_file.write_text("IBKR_FLEX_TOKEN=top-secret\nIBKR_FLEX_QUERY_ID=42\nIBKR_ACCOUNT_ID=SIM-001\n", encoding="utf-8")
        output = StringIO()
        args = ["--expected-date", "2026-12-04", "--store", str(self.temp), "--secrets-file", str(secret_file)]
        with patch("portfolio_risk.data.flex_cli.fetch_report",
                   return_value=parse_report(REPORT, expected_date=EXPECTED)), redirect_stdout(output):
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 0)
            self.assertEqual(main([*args, "--shape"]), 0)
        shown = output.getvalue()
        self.assertIn('"state": "raw_unmapped"', shown)
        self.assertIn('"state": "already_archived_raw"', shown)
        self.assertIn('"OpenPositions"', shown)
        self.assertNotIn("top-secret", shown)
        self.assertNotIn("SIM-001", shown)
        self.assertNotIn('"position": "10"', shown)

    def test_query_edit_keeps_old_raw_and_shape_uses_latest(self) -> None:
        secret_file = self.temp / ".env"
        secret_file.write_text("IBKR_FLEX_TOKEN=top-secret\nIBKR_FLEX_QUERY_ID=42\nIBKR_ACCOUNT_ID=SIM-001\n", encoding="utf-8")
        first = parse_report(REPORT, expected_date=EXPECTED)
        second_raw = REPORT.replace(b"</OpenPositions>", b"</OpenPositions><CashReport/>")
        second = parse_report(second_raw, expected_date=EXPECTED)
        archive_report(first, self.temp, query_id="42", retrieved_at=datetime(2026, 12, 5, 1, tzinfo=timezone.utc))
        archive_report(second, self.temp, query_id="42", retrieved_at=datetime(2026, 12, 5, 2, tzinfo=timezone.utc))
        output = StringIO()
        args = ["--expected-date", "2026-12-04", "--store", str(self.temp), "--secrets-file", str(secret_file)]
        with redirect_stdout(output):
            self.assertEqual(main([*args, "--shape"]), 0)
        self.assertIn('"CashReport"', output.getvalue())
        self.assertEqual(len(list((self.temp / "flex_reports" / "2026-12-04").iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
