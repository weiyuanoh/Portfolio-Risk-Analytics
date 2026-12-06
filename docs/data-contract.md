# CP1 snapshot contract

An incoming directory contains `snapshot.json` and five CSVs. `publish` validates
them, copies them to `local_data/snapshots/<snapshot_id>/`, and adds `quality.csv`
and `manifest.json`. The destination is immutable: rerunning the same ID fails.
The manifest stores schema version 1, source metadata, status, validation age
threshold, file SHA-256 hashes and row counts. Consumers verify hashes and row
counts on every read. Staging directories do not appear in `list`.

| File | Required fields | Meaning |
| --- | --- | --- |
| `snapshot.json` | `snapshot_id`, `account_id`, `base_currency`, `as_of_utc`, `source` | Account observation time in UTC; safe immutable run identity. |
| `positions.csv` | `account_id`, `conid`, `sec_type`, `symbol`, `currency`, `quantity`, `multiplier` | Signed units and native currency; a negative quantity is a short. |
| `contracts.csv` | `conid`, `sec_type`, `symbol`, `currency`, `multiplier` | Contract identity and cross-check against positions. |
| `balances.csv` | `account_id`, `currency`, `balance_type`, `value` | Exactly one base-currency `NetLiquidation` record; `CashBalance` by currency. |
| `prices.csv` | `conid`, `price`, `currency`, `price_type`, `market_date`, `observed_at_utc`, `is_final_bar` | Positive native-currency price, `CLOSE` or `QUOTE`; local market date stays separate from UTC observation time. |
| `fx_rates.csv` | `base_ccy`, `quote_ccy`, `rate`, `observed_at_utc` | Convention: one base currency unit equals `rate` quote units. |
| `quality.csv` | `code`, `severity`, `entity`, `details` | Published validation issues, including degraded data. |

All CSVs use UTF-8, comma separators, headers and decimal strings. Timestamps
must include a UTC offset (`Z` or `+00:00`). The input may contain additional
CSV columns; required fields cannot be empty. This checkpoint **preserves**
quantities and prices but does not convert currencies or compute exposure.

## Quality states

- `complete`: schema and quality checks pass for supported equities/ETFs.
- `degraded`: a snapshot can be opened, but a price or FX rate is missing/stale,
  a daily close is unfinished, or an instrument is unsupported. An unsupported
  position remains in `positions.csv`; downstream totals must not silently
  treat this status as full coverage.
- `failed`: structural integrity is broken (for example duplicate position,
  reversed FX direction, inconsistent contract, absent base-currency account
  value, or future observation). Publication is blocked. A malformed file or
  metadata raises a schema error and is also not published.

The CP1 staleness rule is **five elapsed calendar days**, configurable at
validation/publication, applied to both the market date and the observation
timestamp. An impossible future market date blocks publication; a market date
one day ahead of UTC is allowed for eastern exchanges. These are coarse rules;
they do not know exchange holidays or local market calendars. `market_date` is
an exchange-local label, not the UTC date of the observed quote. CP2 must record and test actual IBKR
price types, adjusted histories, exchange calendars and collection completeness.

## Storage boundary

CP1's filesystem path is a storage adapter, not the future permanent location.
A cloud adapter must preserve the same immutable snapshot ID, contents,
manifest and read verification. Credentials, account exports, raw statements,
and real snapshots stay outside Git. The source snapshot is an account
observation; it is **not** a historical point-in-time reconstruction of earlier
holdings.

## CP2 Flex boundary

`local_data/flex_reports/<report_date>/<hash>-<query_fingerprint>/` holds exact
raw Flex XML and a checksum manifest. Its `raw_unmapped` state is not a CP1
quality state and must not be displayed as a portfolio snapshot. A statement
report date is not an exact UTC observation timestamp for positions, marks or
FX; retrieval time is not a substitute. A versioned mapping contract must
define date-level semantics and validate actual Flex fields before a report
can be published through the snapshot workflow.

The separate [CP2 date-level contract](flex-daily-contract.md) now maps one
live one-day Flex statement without assigning invented UTC observation times.
It does not alter or publish through CP1 schema 1.
