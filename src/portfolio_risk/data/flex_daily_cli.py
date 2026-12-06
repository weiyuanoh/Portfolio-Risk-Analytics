"""Normalize a verified Flex archive; print quality metadata, not holdings."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

from .flex import FlexError, inspect_archive, singapore_target
from .flex_cli import _credentials
from .flex_daily import publish_daily


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Map a dated Flex report into a date-level portfolio view")
    parser.add_argument("--expected-date", default="auto")
    parser.add_argument("--store", type=Path, default=Path("local_data"))
    parser.add_argument("--secrets-file", type=Path, default=Path(".env"))
    args = parser.parse_args(argv)
    try:
        day = singapore_target() if args.expected_date == "auto" else date.fromisoformat(args.expected_date)
        if day is None:
            print(json.dumps({"state": "no_us_weekday_target"}))
            return 0
        secrets = _credentials(args.secrets_file)
        if not secrets["IBKR_ACCOUNT_ID"] or not secrets["IBKR_FLEX_QUERY_ID"]:
            raise FlexError("missing_configuration")
        fingerprint = hashlib.sha256(secrets["IBKR_FLEX_QUERY_ID"].encode("utf-8")).hexdigest()[:16]
        root = args.store / "flex_reports" / day.isoformat()
        candidates = []
        if root.exists():
            for path in root.iterdir():
                if path.is_dir() and not path.name.startswith(".staging-"):
                    manifest = inspect_archive(path)
                    if manifest["account_id"] == secrets["IBKR_ACCOUNT_ID"] and manifest["query_fingerprint"] == fingerprint:
                        candidates.append((manifest["retrieved_at_utc"], path))
        if not candidates:
            raise FlexError("archive_missing")
        daily = publish_daily(max(candidates)[1], args.store)
        print(json.dumps({
            "state": daily["quality"]["state"], "report_date": daily["report_date"],
            "issues": daily["quality"]["issues"],
            "counts": {name: len(daily[name]) for name in ("cash", "positions", "trades", "fx_rates")},
        }))
        return 0 if daily["quality"]["state"] == "internally_reconciled" else 3
    except (FlexError, ValueError) as exc:
        print(json.dumps({"state": exc.status if isinstance(exc, FlexError) else "invalid_date"}))
        return 2
    except OSError:
        print(json.dumps({"state": "storage_error"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
