"""Versioned, date-level portfolio view derived from a verified Flex archive.

The statement does not provide exact observation timestamps for marks or FX.
This model deliberately does not implement the CP1 timestamped snapshot schema.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

from .flex import FlexError, _xml, inspect_archive

NAV_COMPONENTS = (
    "cash", "stock", "options", "slbCashCollateral", "slbDirectSecuritiesBorrowed",
    "slbDirectSecuritiesLent", "commodities", "bonds", "notes", "interestAccruals",
    "softDollars", "dividendAccruals",
)
MAPPER_VERSION = 2  # Increment when mapping semantics or output fields change.
CCY = re.compile(r"[A-Z]{3}")
DATE = re.compile(r"[0-9]{8}")
TOLERANCE = Decimal("0.01")


def _decimal(value: str | None, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(value)  # type: ignore[arg-type]
    except (InvalidOperation, TypeError):
        raise FlexError("invalid_daily_field") from None
    if not number.is_finite() or (positive and number <= 0):
        raise FlexError("invalid_daily_field")
    return number


def _value(row: ET.Element, name: str) -> str:
    value = row.get(name)
    if value is None or not value.strip():
        raise FlexError("missing_daily_field")
    return value.strip()


def _section(statement: ET.Element, name: str) -> ET.Element:
    section = statement.find(name)
    if section is None:
        raise FlexError("missing_daily_section")
    return section


def _currency(value: str) -> str:
    if not CCY.fullmatch(value):
        raise FlexError("invalid_daily_field")
    return value


def _near(left: Decimal, right: Decimal) -> bool:
    # IBKR reports rounded currencies and position marks; use a small absolute
    # plus relative allowance, without declaring a large NAV residual matched.
    return abs(left - right) <= TOLERANCE + abs(right) * Decimal("0.000001")


def normalize_archive(archive: str | Path) -> dict[str, object]:
    """Reject wrong account/date/identity; preserve decimals as strings."""
    root = Path(archive)
    manifest = inspect_archive(root)
    statement = _xml((root / "report.xml").read_bytes()).find("./FlexStatements/FlexStatement")
    if statement is None:
        raise FlexError("invalid_daily_report")
    day = date.fromisoformat(manifest["report_date"])
    day_text = day.strftime("%Y%m%d")
    account = manifest["account_id"]
    info = _section(statement, "AccountInformation")
    if _value(info, "accountId") != account:
        raise FlexError("account_mismatch")
    base = _currency(_value(info, "currency"))

    def check_row(row: ET.Element, date_field: str = "reportDate") -> None:
        if row.get("accountId", account) != account:
            raise FlexError("account_mismatch")
        if _value(row, date_field) != day_text:
            raise FlexError("wrong_date")

    nav_rows = [row for row in _section(statement, "EquitySummaryInBase") if row.tag == "EquitySummaryByReportDateInBase" and row.get("reportDate") == day_text]
    if len(nav_rows) != 1:
        raise FlexError("invalid_daily_report")
    nav_row = nav_rows[0]
    check_row(nav_row)
    if _currency(_value(nav_row, "currency")) != base:
        raise FlexError("invalid_daily_report")
    nav_total = _decimal(_value(nav_row, "total"), positive=True)
    nav_components = {field: str(_decimal(nav_row.get(field))) for field in NAV_COMPONENTS if field in nav_row.attrib}
    for field in ("cash", "stock", "options"):
        if field not in nav_components:
            raise FlexError("missing_daily_field")

    rate_rows = _section(statement, "ConversionRates")
    rates: dict[tuple[str, str], Decimal] = {}
    for row in rate_rows:
        if row.tag != "ConversionRate":
            raise FlexError("invalid_daily_report")
        check_row(row)
        pair = (_currency(_value(row, "fromCurrency")), _currency(_value(row, "toCurrency")))
        if pair in rates:
            raise FlexError("duplicate_daily_field")
        rates[pair] = _decimal(_value(row, "rate"), positive=True)

    def to_base(amount: Decimal, currency: str) -> Decimal:
        if currency == base:
            return amount
        rate = rates.get((currency, base))
        if rate is None:
            raise FlexError("missing_fx_rate")
        return amount * rate

    cash: list[dict[str, str]] = []
    cash_currencies: set[str] = set()
    base_summary: Decimal | None = None
    for row in _section(statement, "CashReport"):
        if row.tag != "CashReportCurrency":
            raise FlexError("invalid_daily_report")
        check_row(row, "toDate")
        if _value(row, "fromDate") != day_text:
            raise FlexError("wrong_date")
        currency = _value(row, "currency")
        ending = _decimal(_value(row, "endingCash"))
        settled = _decimal(_value(row, "endingSettledCash"))
        if currency == "BASE_SUMMARY":
            if base_summary is not None:
                raise FlexError("duplicate_daily_field")
            base_summary = ending
            continue
        _currency(currency)
        if currency in cash_currencies:
            raise FlexError("duplicate_daily_field")
        cash_currencies.add(currency)
        cash.append({"currency": currency, "ending_cash": str(ending), "ending_settled_cash": str(settled)})
    if not cash or base_summary is None:
        raise FlexError("missing_daily_field")
    cash_base = sum((to_base(_decimal(row["ending_cash"]), row["currency"]) for row in cash), Decimal(0))

    positions: list[dict[str, str]] = []
    position_ids: set[str] = set()
    stock_base = Decimal(0)
    unsupported: set[str] = set()
    for row in _section(statement, "OpenPositions"):
        if row.tag != "OpenPosition":
            raise FlexError("invalid_daily_report")
        check_row(row)
        conid = _value(row, "conid")
        if conid in position_ids:
            raise FlexError("duplicate_daily_field")
        position_ids.add(conid)
        currency = _currency(_value(row, "currency"))
        asset = _value(row, "assetCategory")
        quantity = _decimal(_value(row, "position"))
        multiplier = _decimal(_value(row, "multiplier"), positive=True)
        mark = _decimal(_value(row, "markPrice"), positive=True)
        value = _decimal(_value(row, "positionValue"))
        fx = _decimal(_value(row, "fxRateToBase"), positive=True)
        if not _near(quantity * mark * multiplier, value) or not _near(to_base(Decimal(1), currency), fx):
            raise FlexError("position_reconciliation_failed")
        if asset != "STK":
            unsupported.add(asset)
        else:
            stock_base += to_base(value, currency)
        positions.append({
            "conid": conid, "asset_category": asset, "symbol": _value(row, "symbol"),
            "currency": currency, "quantity": str(quantity), "multiplier": str(multiplier),
            "mark_price": str(mark), "position_value": str(value),
            "fx_rate_to_base": str(fx), "base_value": str(to_base(value, currency)),
        })

    trades: list[dict[str, str]] = []
    exec_ids: set[str] = set()
    for row in _section(statement, "Trades"):
        if row.tag != "Trade":
            raise FlexError("invalid_daily_report")
        check_row(row)
        executed = _value(row, "dateTime")
        if not re.fullmatch(r"[0-9]{8};[0-9]{6}", executed) or not executed.startswith(day_text):
            raise FlexError("wrong_date")
        execution_id = _value(row, "ibExecID")
        if execution_id in exec_ids:
            raise FlexError("duplicate_daily_field")
        exec_ids.add(execution_id)
        trades.append({
            "ib_exec_id": execution_id, "conid": _value(row, "conid"),
            "symbol": _value(row, "symbol"), "currency": _currency(_value(row, "currency")),
            "statement_date_time": executed, "buy_sell": _value(row, "buySell"),
            "quantity": str(_decimal(_value(row, "quantity"))),
            "trade_price": str(_decimal(_value(row, "tradePrice"), positive=True)),
            "net_cash": str(_decimal(_value(row, "netCash"))),
        })

    issues: list[str] = []
    if not _near(cash_base, _decimal(nav_components["cash"])) or not _near(base_summary, _decimal(nav_components["cash"])):
        issues.append("CASH_NAV_MISMATCH")
    if unsupported:
        issues.append("UNSUPPORTED_ASSET_CATEGORY")
    elif not _near(stock_base, _decimal(nav_components["stock"])):
        issues.append("STOCK_NAV_MISMATCH")
    # The current mapper checks stock positions, cash and their FX. Other
    # nonzero asset classes require their own position-level reconciliation.
    if any(_decimal(nav_components[field]) != 0 for field in nav_components
           if field not in {"cash", "stock", "dividendAccruals", "interestAccruals"}):
        issues.append("UNSUPPORTED_NAV_COMPONENT")
    accounted = sum((_decimal(value) for value in nav_components.values()), Decimal(0))
    residual = nav_total - accounted
    if not _near(accounted, nav_total):
        issues.append("NAV_COMPONENT_GAP")
    if not positions:
        # The report may legitimately be all cash; a zero stock component is required.
        if not _near(_decimal(nav_components["stock"]), Decimal(0)):
            issues.append("POSITIONS_MISSING")
    return {
        "schema_version": 1, "mapper_version": MAPPER_VERSION, "source": "ibkr-flex", "account_id": account,
        "report_date": day.isoformat(), "retrieved_at_utc": manifest["retrieved_at_utc"],
        "raw_sha256": manifest["sha256"], "query_fingerprint": manifest["query_fingerprint"],
        "time_semantics": "date_level_statement; execution_time_zone_unverified",
        "base_currency": base,
        "quality": {"state": "review_required" if issues else "internally_reconciled", "issues": issues,
                    "nav_component_residual_base": str(residual),
                    "cash_difference_base": str(cash_base - _decimal(nav_components["cash"])),
                    "stock_difference_base": str(stock_base - _decimal(nav_components["stock"]))},
        "nav": {"total": str(nav_total), "components": nav_components},
        "cash": cash, "positions": positions, "trades": trades,
        "fx_rates": [{"from_currency": pair[0], "to_currency": pair[1], "rate": str(value)} for pair, value in sorted(rates.items())],
    }


def publish_daily(archive: str | Path, store: str | Path) -> dict[str, object]:
    """Store an immutable normalized view tied to one raw checksum."""
    daily = normalize_archive(archive)
    day = str(daily["report_date"])
    digest = str(daily["raw_sha256"])
    fingerprint = str(daily["query_fingerprint"])
    store_root = Path(store).resolve()
    source = store_root / "flex_reports" / day / f"{digest}-{fingerprint}"
    if Path(archive).resolve() != source:
        raise FlexError("invalid_configuration")
    parent = store_root / "daily_reports" / day
    target = parent / f"{digest}-{fingerprint}-m{MAPPER_VERSION}"
    parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return inspect_daily(target)
    stage = parent / f".staging-{uuid.uuid4().hex}"
    stage.mkdir()
    try:
        raw = (json.dumps(daily, sort_keys=True, indent=2) + "\n").encode("utf-8")
        (stage / "portfolio.json").write_bytes(raw)
        (stage / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "mapper_version": MAPPER_VERSION,
            "source": "ibkr-flex", "report_date": day,
            "raw_sha256": digest, "query_fingerprint": fingerprint,
            "portfolio_sha256": hashlib.sha256(raw).hexdigest(),
            "state": daily["quality"]["state"],  # type: ignore[index]
        }, indent=2) + "\n", encoding="utf-8")
        if target.exists():
            return inspect_daily(target)
        os.rename(stage, target)
        return daily
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def inspect_daily(path: str | Path) -> dict[str, object]:
    root = Path(path)
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        raw = (root / "portfolio.json").read_bytes()
        daily = json.loads(raw)
        if manifest["schema_version"] != 1 or daily["schema_version"] != 1 or manifest["mapper_version"] != daily["mapper_version"]:
            raise FlexError("daily_archive_corrupt")
        if hashlib.sha256(raw).hexdigest() != manifest["portfolio_sha256"]:
            raise FlexError("daily_archive_corrupt")
        raw_name = f"{manifest['raw_sha256']}-{manifest['query_fingerprint']}"
        if root.parent.name != manifest["report_date"] or root.name != f"{raw_name}-m{manifest['mapper_version']}":
            raise FlexError("daily_archive_corrupt")
        for key in ("report_date", "raw_sha256", "query_fingerprint"):
            if manifest[key] != daily[key]:
                raise FlexError("daily_archive_corrupt")
        if manifest["state"] != daily["quality"]["state"]:
            raise FlexError("daily_archive_corrupt")
        source = root.parents[2] / "flex_reports" / root.parent.name / raw_name
        source_manifest = inspect_archive(source)
        if source_manifest["sha256"] != manifest["raw_sha256"] or source_manifest["account_id"] != daily["account_id"]:
            raise FlexError("daily_archive_corrupt")
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        raise FlexError("daily_archive_corrupt") from None
    return daily
