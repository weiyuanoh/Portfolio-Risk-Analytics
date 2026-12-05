"""Local CP1 data commands: python -m portfolio_risk.data ..."""

from __future__ import annotations

import argparse
import json
import sys

from .snapshots import SnapshotError, SnapshotValidationError, inspect_snapshot, list_snapshots, publish_snapshot, validate_source


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate, publish and query local portfolio snapshots")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate")
    validate.add_argument("source")
    validate.add_argument("--max-age-days", type=int, default=5)
    publish = commands.add_parser("publish")
    publish.add_argument("source")
    publish.add_argument("--store", required=True)
    publish.add_argument("--max-age-days", type=int, default=5)
    listing = commands.add_parser("list")
    listing.add_argument("--store", required=True)
    show = commands.add_parser("show")
    show.add_argument("snapshot_id")
    show.add_argument("--store", required=True)
    show.add_argument("--positions-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            result = validate_source(args.source, max_age_days=args.max_age_days)
        elif args.command == "publish":
            result = publish_snapshot(args.source, args.store, max_age_days=args.max_age_days)
        elif args.command == "list":
            result = list_snapshots(args.store)
        else:
            snapshot = inspect_snapshot(args.store, args.snapshot_id)
            result = snapshot["data"]["positions"] if args.positions_only else snapshot
        print(json.dumps(result, indent=2))
        return 2 if args.command == "validate" and result["status"] == "failed" else 0
    except SnapshotValidationError as exc:
        print(json.dumps(exc.report, indent=2))
        return 2
    except (SnapshotError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
