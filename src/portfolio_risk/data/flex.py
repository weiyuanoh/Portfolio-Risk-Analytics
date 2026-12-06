"""Read-only IBKR Flex retrieval and date-verified raw report archive.

Raw statement data stays outside Git. A report is not a CP1 portfolio snapshot:
its report date does not supply an exact account observation timestamp.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

BASE_URL = "https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService"
MAX_BYTES = 20 * 1024 * 1024
RETRYABLE_CODES = {"1001", "1003", "1004", "1005", "1006", "1007", "1008", "1009", "1018", "1019", "1021"}
TOKEN_CODES = {"1012", "1015"}


class FlexError(Exception):
    """Safe-to-print failure with no request URL, token or account data."""

    def __init__(self, status: str, code: str | None = None):
        self.status = status
        self.code = code
        super().__init__(f"{status}" + (f" (IBKR code {code})" if code else ""))


@dataclass(frozen=True)
class FlexReport:
    raw: bytes
    report_date: date
    account_id: str


Transport = Callable[[str, dict[str, str], float], bytes]


def https_transport(endpoint: str, params: dict[str, str], timeout: float) -> bytes:
    """Use IBKR's fixed HTTPS host; never propagate URL-bearing exceptions."""
    if endpoint not in {"SendRequest", "GetStatement"}:
        raise FlexError("invalid_endpoint")
    request = Request(
        f"{BASE_URL}/{endpoint}?{urlencode(params)}",
        headers={"User-Agent": "PortfolioRiskAnalytics/1.0", "Accept": "application/xml"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        raise FlexError("http_error", str(exc.code)) from None
    except (URLError, TimeoutError, OSError):
        raise FlexError("network_error") from None
    if len(raw) > MAX_BYTES:
        raise FlexError("oversized_response")
    return raw


def _xml(raw: bytes) -> ET.Element:
    if len(raw) > MAX_BYTES or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise FlexError("invalid_payload")
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        raise FlexError("invalid_payload") from None


def _error_response(root: ET.Element) -> None:
    if root.tag != "FlexStatementResponse":
        return
    code = (root.findtext("ErrorCode") or "").strip()
    status = (root.findtext("Status") or "").strip()
    if status == "Success":
        return
    if code and not re.fullmatch(r"[0-9]{4}", code):
        raise FlexError("service_error")
    if code in TOKEN_CODES:
        raise FlexError("expired_or_invalid_token", code)
    if code == "1014":
        raise FlexError("invalid_query", code)
    if code in RETRYABLE_CODES:
        raise FlexError("pending", code)
    raise FlexError("service_error", code or None)


def _report_date(value: str) -> date:
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise FlexError("invalid_payload")


def parse_report(raw: bytes, *, expected_date: date, expected_account: str | None = None) -> FlexReport:
    """Check only the documented report envelope; do not guess section fields."""
    root = _xml(raw)
    _error_response(root)
    if root.tag != "FlexQueryResponse":
        raise FlexError("invalid_payload")
    statements = root.findall("./FlexStatements/FlexStatement")
    if len(statements) != 1:
        raise FlexError("invalid_payload")
    statement = statements[0]
    start = _report_date(statement.get("fromDate", ""))
    end = _report_date(statement.get("toDate", ""))
    if start != end or end != expected_date:
        raise FlexError("wrong_date")
    account_id = statement.get("accountId", "").strip()
    if not account_id or (expected_account and account_id != expected_account):
        raise FlexError("account_mismatch")
    return FlexReport(raw, end, account_id)


def fetch_report(
    token: str,
    query_id: str,
    *,
    expected_date: date,
    expected_account: str,
    transport: Transport = https_transport,
    attempts: int = 6,
    poll_seconds: float = 5,
    timeout: float = 20,
    sleep: Callable[[float], None] = time.sleep,
) -> FlexReport:
    """Request once, then poll the reference code without submitting duplicates."""
    if not token or not query_id or not expected_account or attempts < 1 or poll_seconds < 0 or timeout <= 0:
        raise FlexError("invalid_configuration")
    base_params = {"t": token, "v": "3"}
    send = _xml(transport("SendRequest", {**base_params, "q": query_id}, timeout))
    _error_response(send)
    if send.tag != "FlexStatementResponse" or send.findtext("Status") != "Success":
        raise FlexError("invalid_payload")
    reference = (send.findtext("ReferenceCode") or "").strip()
    if not reference.isdigit():
        raise FlexError("invalid_payload")
    for index in range(attempts):
        if index:
            sleep(poll_seconds)
        raw = transport("GetStatement", {**base_params, "q": reference}, timeout)
        try:
            return parse_report(raw, expected_date=expected_date, expected_account=expected_account)
        except FlexError as exc:
            if exc.status == "pending" and index + 1 < attempts:
                continue
            raise
    raise FlexError("pending")


def archive_report(
    report: FlexReport, store: str | Path, *, query_id: str, retrieved_at: datetime | None = None
) -> dict[str, str]:
    """Publish raw bytes and a checksum atomically, never overwriting a report."""
    if not query_id:
        raise FlexError("invalid_configuration")
    parse_report(report.raw, expected_date=report.report_date, expected_account=report.account_id)
    retrieved_at = retrieved_at or datetime.now(timezone.utc)
    if retrieved_at.tzinfo is None or retrieved_at.utcoffset() != timedelta(0):
        raise FlexError("invalid_configuration")
    digest = hashlib.sha256(report.raw).hexdigest()
    query_fingerprint = hashlib.sha256(query_id.encode("utf-8")).hexdigest()[:16]
    parent = Path(store) / "flex_reports" / report.report_date.isoformat()
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / f"{digest}-{query_fingerprint}"
    if target.exists():
        return inspect_archive(target)
    stage = parent / f".staging-{uuid.uuid4().hex}"
    stage.mkdir()
    try:
        (stage / "report.xml").write_bytes(report.raw)
        manifest = {
            "source": "ibkr-flex",
            "report_date": report.report_date.isoformat(),
            "retrieved_at_utc": retrieved_at.isoformat().replace("+00:00", "Z"),
            "account_id": report.account_id,
            "sha256": digest,
            "query_fingerprint": query_fingerprint,
            "state": "raw_unmapped",
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if target.exists():
            return inspect_archive(target)
        os.rename(stage, target)
        return manifest
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def inspect_archive(path: str | Path) -> dict[str, str]:
    root = Path(path)
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        raw = (root / "report.xml").read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest["sha256"] or root.name != f"{manifest['sha256']}-{manifest['query_fingerprint']}":
            raise FlexError("archive_corrupt")
        if root.parent.name != manifest["report_date"] or manifest["state"] != "raw_unmapped":
            raise FlexError("archive_corrupt")
        parse_report(raw, expected_date=date.fromisoformat(manifest["report_date"]), expected_account=manifest["account_id"])
    except (OSError, ValueError, KeyError, TypeError):
        raise FlexError("archive_corrupt") from None
    return manifest


def archive_shape(path: str | Path) -> dict[str, object]:
    """Expose tag/attribute names for mapping a real report, never values."""
    inspect_archive(path)
    root = _xml((Path(path) / "report.xml").read_bytes())
    statement = root.find("./FlexStatements/FlexStatement")
    if statement is None:
        raise FlexError("archive_corrupt")
    sections = {}
    for section in statement:
        sections[section.tag] = {
            "row_tags": sorted({child.tag for child in section}),
            "field_names": sorted({key for child in section for key in child.attrib}),
            "row_count": len(section),
        }
    return {"sections": sections}


def singapore_target(now: datetime | None = None) -> date | None:
    """Previous calendar day in SGT; weekends skip. Holidays remain fail-closed."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise FlexError("invalid_configuration")
    target = (now.astimezone(timezone(timedelta(hours=8))).date() - timedelta(days=1))
    return target if target.weekday() < 5 else None
