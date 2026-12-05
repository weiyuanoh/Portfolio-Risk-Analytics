"""CP1: validate, publish, and replay local portfolio snapshots.

All quantities stay as source strings. This module does not value positions or
make trading decisions. A broker or cloud adapter can use the same contract.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
CSV_COLUMNS = {
    "positions.csv": ("account_id", "conid", "sec_type", "symbol", "currency", "quantity", "multiplier"),
    "balances.csv": ("account_id", "currency", "balance_type", "value"),
    "contracts.csv": ("conid", "sec_type", "symbol", "currency", "multiplier"),
    "prices.csv": ("conid", "price", "currency", "price_type", "market_date", "observed_at_utc", "is_final_bar"),
    "fx_rates.csv": ("base_ccy", "quote_ccy", "rate", "observed_at_utc"),
}
SUPPORTED_SEC_TYPES = {"STK", "ETF"}
SNAPSHOT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


class SnapshotError(ValueError):
    """Invalid schema, unsafe ID, missing snapshot, or corrupted stored data."""


class SnapshotValidationError(SnapshotError):
    """A structurally readable snapshot failed a blocking quality check."""

    def __init__(self, report: dict[str, Any]):
        self.report = report
        super().__init__(f"snapshot failed validation: {report['snapshot_id']}")


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # error blocks publication; warning publishes as degraded
    entity: str
    details: str


def _decimal(value: str, label: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError):
        raise SnapshotError(f"{label}: invalid decimal {value!r}") from None
    if not number.is_finite() or (positive and number <= 0):
        raise SnapshotError(f"{label}: expected finite{' positive' if positive else ''} decimal")
    return number


def _utc(value: str, label: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        raise SnapshotError(f"{label}: invalid ISO timestamp {value!r}") from None
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        raise SnapshotError(f"{label}: timestamp must be UTC with an offset")
    return parsed


def _rows(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise SnapshotError(f"missing {path.name}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise SnapshotError(f"{path.name}: absent or duplicate CSV headers")
        absent = set(required) - set(reader.fieldnames)
        if absent:
            raise SnapshotError(f"{path.name}: missing columns {sorted(absent)}")
        data = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in data):
        raise SnapshotError(f"{path.name}: malformed CSV row")
    if any(any(not row[column].strip() for column in required) for row in data):
        raise SnapshotError(f"{path.name}: empty required field")
    return data


def _metadata(directory: Path) -> dict[str, Any]:
    try:
        metadata = json.loads((directory / "snapshot.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotError("snapshot.json: missing or invalid JSON") from exc
    if not isinstance(metadata, dict):
        raise SnapshotError("snapshot.json: expected an object")
    for key in ("snapshot_id", "account_id", "base_currency", "as_of_utc", "source"):
        if not isinstance(metadata.get(key), str) or not metadata[key].strip():
            raise SnapshotError(f"snapshot.json: missing {key}")
    if not SNAPSHOT_ID.fullmatch(metadata["snapshot_id"]):
        raise SnapshotError("snapshot.json: unsafe snapshot_id")
    if not re.fullmatch(r"[A-Z]{3}", metadata["base_currency"]):
        raise SnapshotError("snapshot.json: base_currency must be a three-letter code")
    _utc(metadata["as_of_utc"], "snapshot as_of_utc")
    return {key: metadata[key] for key in ("snapshot_id", "account_id", "base_currency", "as_of_utc", "source")}


def validate_source(directory: str | Path, *, max_age_days: int = 5) -> dict[str, Any]:
    """Return a quality report; malformed schemas raise SnapshotError.

    Calendar-day staleness is a configurable CP1 warning, not an exchange
    calendar. CP2 will refine this rule by instrument and market.
    """
    if max_age_days < 0:
        raise ValueError("max_age_days must be nonnegative")
    root = Path(directory)
    meta = _metadata(root)
    data = {name: _rows(root / name, columns) for name, columns in CSV_COLUMNS.items()}
    issues: list[Issue] = []
    as_of = _utc(meta["as_of_utc"], "as_of_utc")

    def add(code: str, severity: str, entity: str, details: str) -> None:
        issues.append(Issue(code, severity, entity, details))

    contracts: dict[str, dict[str, str]] = {}
    for row in data["contracts.csv"]:
        conid = row["conid"].strip()
        if not conid or conid in contracts:
            add("CONTRACT_ID", "error", conid, "empty or repeated contract ID")
        else:
            contracts[conid] = row
        _decimal(row["multiplier"], f"contract {conid} multiplier", positive=True)

    positions: set[tuple[str, str]] = set()
    held: set[str] = set()
    held_currencies: set[str] = set()
    for row in data["positions.csv"]:
        conid = row["conid"].strip()
        key = (row["account_id"], conid)
        if not conid or key in positions:
            add("POSITION_ID", "error", conid, "empty or repeated account/contract position")
        positions.add(key)
        if row["account_id"] != meta["account_id"]:
            add("ACCOUNT_MISMATCH", "error", conid, "position account differs from snapshot")
        _decimal(row["quantity"], f"position {conid} quantity")
        _decimal(row["multiplier"], f"position {conid} multiplier", positive=True)
        contract = contracts.get(conid)
        if contract is None:
            add("CONTRACT_MISSING", "error", conid, "position has no contract metadata")
        elif any(row[field] != contract[field] for field in ("sec_type", "symbol", "currency", "multiplier")):
            add("CONTRACT_MISMATCH", "error", conid, "position and contract metadata differ")
        if row["sec_type"] not in SUPPORTED_SEC_TYPES:
            add("UNSUPPORTED_INSTRUMENT", "warning", conid, row["sec_type"])
        held.add(conid)
        held_currencies.add(row["currency"])

    prices: dict[str, dict[str, str]] = {}
    for row in data["prices.csv"]:
        conid = row["conid"].strip()
        if not conid or conid in prices:
            add("PRICE_ID", "error", conid, "empty or repeated price contract ID")
        prices[conid] = row
        _decimal(row["price"], f"price {conid}", positive=True)
        if row["price_type"] not in {"CLOSE", "QUOTE"} or row["is_final_bar"].lower() not in {"true", "false"}:
            raise SnapshotError(f"price {conid}: invalid price_type or is_final_bar")
        observed = _utc(row["observed_at_utc"], f"price {conid} observed_at_utc")
        try:
            market_date = datetime.strptime(row["market_date"], "%Y-%m-%d").date()
        except ValueError:
            raise SnapshotError(f"price {conid}: invalid market_date") from None
        # The exchange's local date may be one calendar day ahead of UTC.
        # Older bars can also be retrieved recently; check both dates and times.
        if market_date > (observed + timedelta(days=1)).date():
            add("FUTURE_MARKET_DATE", "error", conid, "market date is more than one day after observation UTC date")
        elif (as_of.date() - market_date).days > max_age_days:
            add("STALE_MARKET_DATE", "warning", conid, "completed bar's market date exceeds age threshold")
        if observed > as_of:
            add("FUTURE_PRICE", "error", conid, "price observed after account snapshot")
        elif (as_of - observed).total_seconds() > max_age_days * 86400:
            add("STALE_PRICE", "warning", conid, "price exceeds configured age threshold")
        if row["price_type"] == "CLOSE" and row["is_final_bar"].lower() != "true":
            add("UNFINISHED_BAR", "warning", conid, "close bar is not final")

    for conid in held:
        price = prices.get(conid)
        if price is None:
            add("PRICE_MISSING", "warning", conid, "held instrument has no price")
        elif price["currency"] != next(row["currency"] for row in data["positions.csv"] if row["conid"] == conid):
            add("PRICE_CURRENCY", "error", conid, "price currency differs from position")

    balance_keys: set[tuple[str, str, str]] = set()
    net_liquidation_count = 0
    for row in data["balances.csv"]:
        balance_key = (row["account_id"], row["currency"], row["balance_type"])
        if balance_key in balance_keys:
            add("BALANCE_ID", "error", row["balance_type"], "repeated account/currency/balance type")
        balance_keys.add(balance_key)
        if row["account_id"] != meta["account_id"]:
            add("ACCOUNT_MISMATCH", "error", row["balance_type"], "balance account differs from snapshot")
        _decimal(row["value"], f"balance {row['balance_type']}")
        if row["balance_type"] == "NetLiquidation" and row["currency"] == meta["base_currency"]:
            net_liquidation_count += 1
        if row["balance_type"] == "CashBalance":
            held_currencies.add(row["currency"])
    if net_liquidation_count != 1:
        add("ACCOUNT_VALUE", "error", meta["account_id"], "expected one base-currency NetLiquidation balance")

    direct_fx: set[tuple[str, str]] = set()
    for row in data["fx_rates.csv"]:
        pair = (row["base_ccy"], row["quote_ccy"])
        if pair in direct_fx:
            add("FX_ID", "error", "/".join(pair), "repeated FX pair")
        direct_fx.add(pair)
        _decimal(row["rate"], f"FX {'/'.join(pair)}", positive=True)
        observed = _utc(row["observed_at_utc"], f"FX {'/'.join(pair)} observed_at_utc")
        if observed > as_of:
            add("FUTURE_FX", "error", "/".join(pair), "FX observed after account snapshot")
        elif (as_of - observed).total_seconds() > max_age_days * 86400:
            add("STALE_FX", "warning", "/".join(pair), "FX exceeds configured age threshold")
    for currency in held_currencies - {meta["base_currency"]}:
        direct = (meta["base_currency"], currency)
        reverse = (currency, meta["base_currency"])
        if direct not in direct_fx:
            if reverse in direct_fx:
                add("FX_REVERSED", "error", currency, "expected 1 base_currency = rate quote_ccy")
            else:
                add("FX_MISSING", "warning", currency, "no direct rate from base currency")

    status = "failed" if any(i.severity == "error" for i in issues) else "degraded" if issues else "complete"
    return {
        "snapshot_id": meta["snapshot_id"],
        "status": status,
        "issues": [asdict(issue) for issue in issues],
        "row_counts": {name: len(rows) for name, rows in data.items()},
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def publish_snapshot(source: str | Path, store: str | Path, *, max_age_days: int = 5) -> dict[str, Any]:
    """Validate and atomically publish complete/degraded data in local storage."""
    report = validate_source(source, max_age_days=max_age_days)
    if report["status"] == "failed":
        raise SnapshotValidationError(report)
    meta = _metadata(Path(source))
    target_root = Path(store) / "snapshots"
    target = target_root / meta["snapshot_id"]
    target_root.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SnapshotError(f"snapshot already exists: {meta['snapshot_id']}")
    staging = target_root / f".staging-{uuid.uuid4().hex}"
    staging.mkdir()
    try:
        shutil.copyfile(Path(source) / "snapshot.json", staging / "snapshot.json")
        for name in CSV_COLUMNS:
            shutil.copyfile(Path(source) / name, staging / name)
        copied_report = validate_source(staging, max_age_days=max_age_days)
        if copied_report != report:
            raise SnapshotError("source changed during publication")
        with (staging / "quality.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=("code", "severity", "entity", "details"))
            writer.writeheader()
            writer.writerows(report["issues"])
        files = {
            name: {"sha256": _sha256(staging / name), "rows": report["row_counts"].get(name, len(report["issues"]))}
            for name in (*CSV_COLUMNS, "quality.csv")
        }
        files["snapshot.json"] = {"sha256": _sha256(staging / "snapshot.json")}
        manifest = {
            "schema_version": SCHEMA_VERSION,
            **meta,
            "status": report["status"],
            "max_age_days": max_age_days,
            "files": files,
        }
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if target.exists():
            raise SnapshotError(f"snapshot already exists: {meta['snapshot_id']}")
        os.replace(staging, target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return manifest


def inspect_snapshot(store: str | Path, snapshot_id: str) -> dict[str, Any]:
    """Read one published snapshot, verifying every stored file hash."""
    if not SNAPSHOT_ID.fullmatch(snapshot_id):
        raise SnapshotError("unsafe snapshot_id")
    root = Path(store) / "snapshots" / snapshot_id
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotError(f"missing or invalid manifest for {snapshot_id}") from exc
    if manifest.get("schema_version") != SCHEMA_VERSION or manifest.get("snapshot_id") != snapshot_id:
        raise SnapshotError("unsupported or mismatched manifest")
    if set(manifest.get("files", {})) != {*CSV_COLUMNS, "quality.csv", "snapshot.json"}:
        raise SnapshotError("manifest file set differs from contract")
    if not (root / "snapshot.json").is_file() or _sha256(root / "snapshot.json") != manifest["files"]["snapshot.json"]["sha256"]:
        raise SnapshotError("stored file is missing or changed: snapshot.json")
    data = {}
    for name, fields in (*CSV_COLUMNS.items(), ("quality.csv", ("code", "severity", "entity", "details"))):
        path = root / name
        if not path.is_file() or _sha256(path) != manifest["files"][name]["sha256"]:
            raise SnapshotError(f"stored file is missing or changed: {name}")
        data[name.removesuffix(".csv")] = _rows(path, fields)
        if len(data[name.removesuffix(".csv")]) != manifest["files"][name]["rows"]:
            raise SnapshotError(f"stored row count changed: {name}")
    return {"manifest": manifest, "data": data}


def list_snapshots(store: str | Path) -> list[dict[str, str]]:
    """List published snapshots; staging directories are never exposed."""
    root = Path(store) / "snapshots"
    if not root.exists():
        return []
    result = []
    for directory in sorted(root.iterdir()):
        if directory.is_dir() and not directory.name.startswith(".staging-"):
            manifest = inspect_snapshot(store, directory.name)["manifest"]
            result.append({key: manifest[key] for key in ("snapshot_id", "as_of_utc", "status", "source")})
    result.sort(key=lambda item: (_utc(item["as_of_utc"], "as_of_utc"), item["snapshot_id"]), reverse=True)
    return result
