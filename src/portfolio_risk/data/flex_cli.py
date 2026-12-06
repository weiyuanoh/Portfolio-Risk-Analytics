"""CP2 Flex raw collection CLI. Never prints tokens or position values."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

from .flex import FlexError, archive_report, archive_shape, fetch_report, inspect_archive, singapore_target


def _credentials(path: Path) -> dict[str, str]:
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() in {"IBKR_FLEX_TOKEN", "IBKR_FLEX_QUERY_ID", "IBKR_ACCOUNT_ID"}:
                values[key.strip()] = value.strip().strip('"').strip("'")
    return {key: os.environ.get(key) or values.get(key, "") for key in ("IBKR_FLEX_TOKEN", "IBKR_FLEX_QUERY_ID", "IBKR_ACCOUNT_ID")}


def _existing(store: Path, target_date: date, account_id: str, query_id: str) -> bool:
    root = store / "flex_reports" / target_date.isoformat()
    if not root.exists():
        return False
    fingerprint = hashlib.sha256(query_id.encode("utf-8")).hexdigest()[:16]
    for candidate in root.iterdir():
        if candidate.is_dir() and not candidate.name.startswith(".staging-"):
            manifest = inspect_archive(candidate)
            if manifest["account_id"] == account_id and manifest["query_fingerprint"] == fingerprint:
                return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archive a date-checked IBKR Flex report without account data in output")
    parser.add_argument("--expected-date", default="auto", help="US report date (YYYY-MM-DD), or auto for yesterday in SGT")
    parser.add_argument("--store", type=Path, default=Path("local_data"))
    parser.add_argument("--secrets-file", type=Path, default=Path(".env"))
    parser.add_argument("--attempts", type=int, default=6, help="GetStatement attempts per run")
    parser.add_argument("--poll-seconds", type=float, default=5)
    parser.add_argument("--shape", action="store_true", help="show XML tag and attribute names from an archived date")
    parser.add_argument("--refresh", action="store_true", help="fetch again after changing a saved query; preserve prior raw versions")
    args = parser.parse_args(argv)
    try:
        if args.expected_date == "auto":
            target = singapore_target()
            if target is None:
                print(json.dumps({"state": "no_us_weekday_target"}))
                return 0
        else:
            target = date.fromisoformat(args.expected_date)
        if args.shape:
            root = args.store / "flex_reports" / target.isoformat()
            candidates = sorted(path for path in root.iterdir() if path.is_dir() and not path.name.startswith(".staging-")) if root.exists() else []
            if not candidates:
                raise FlexError("archive_missing_or_ambiguous")
            if len(candidates) > 1:
                configured = _credentials(args.secrets_file)
                if not configured["IBKR_ACCOUNT_ID"] or not configured["IBKR_FLEX_QUERY_ID"]:
                    raise FlexError("archive_missing_or_ambiguous")
                fingerprint = hashlib.sha256(configured["IBKR_FLEX_QUERY_ID"].encode("utf-8")).hexdigest()[:16]
                candidates = [path for path in candidates if (m := inspect_archive(path))["account_id"] == configured["IBKR_ACCOUNT_ID"] and m["query_fingerprint"] == fingerprint]
                if not candidates:
                    raise FlexError("archive_missing_or_ambiguous")
            latest = max(candidates, key=lambda path: inspect_archive(path)["retrieved_at_utc"])
            print(json.dumps({"report_date": target.isoformat(), **archive_shape(latest)}, indent=2))
            return 0
        secrets = _credentials(args.secrets_file)
        if not all(secrets.values()):
            raise FlexError("missing_credentials")
        if not args.refresh and _existing(args.store, target, secrets["IBKR_ACCOUNT_ID"], secrets["IBKR_FLEX_QUERY_ID"]):
            print(json.dumps({"state": "already_archived_raw", "report_date": target.isoformat()}))
            return 0
        report = fetch_report(
            secrets["IBKR_FLEX_TOKEN"],
            secrets["IBKR_FLEX_QUERY_ID"],
            expected_date=target,
            expected_account=secrets["IBKR_ACCOUNT_ID"],
            attempts=args.attempts,
            poll_seconds=args.poll_seconds,
        )
        manifest = archive_report(report, args.store, query_id=secrets["IBKR_FLEX_QUERY_ID"])
        print(json.dumps({"state": manifest["state"], "report_date": manifest["report_date"], "sha256": manifest["sha256"]}))
        return 0
    except (FlexError, ValueError) as exc:
        status = exc.status if isinstance(exc, FlexError) else "invalid_date"
        code = exc.code if isinstance(exc, FlexError) else None
        print(json.dumps({"state": status, "ibkr_code": code}))
        return 3 if status in {"pending", "wrong_date", "network_error", "http_error"} else 2
    except OSError:
        print(json.dumps({"state": "storage_error"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
