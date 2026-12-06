# CP2 date-level Flex portfolio contract (schema 1, mapper 2)

The raw statement is archived at `local_data/flex_reports/<report-date>/<raw-sha>-<query-fingerprint>/`.
The deterministic daily view is stored at
`local_data/daily_reports/<report-date>/<raw-sha>-<query-fingerprint>-m<mapper-version>/`.
Both directories are ignored by Git. The daily manifest hashes `portfolio.json`
and points to a raw report whose hash is checked on replay. Changing mapper
semantics requires incrementing `MAPPER_VERSION`; the previous view stays
immutable and can be replayed.

`portfolio.json` records account ID, base currency, US statement `report_date`,
raw report hash, retrieval time, NAV total/components, currency cash balances,
signed positions and native mark/value, statement execution rows, date-level
conversion rates and reconciliation issues. Decimals are strings. The cash
`BASE_SUMMARY` row is used only as a check, never added to the currency rows.
The current-day NAV row is selected by exact report date rather than summing
the prior- and current-day rows.

`quality.state=internally_reconciled` means the following **within the Flex
statement**: each position's signed quantity × mark × multiplier agrees with
native position value; its FX rate agrees with the conversion table; native
cash currencies and base summary agree with NAV cash; stock positions in base
agree with NAV stock; selected NAV components add to reported NAV total. A
unexplained NAV component produces `review_required` with an explicit
`NAV_COMPONENT_GAP`. Unsupported asset categories and other mismatches also
prevent the internally reconciled label. A nonzero option or other asset
component also requires separate position-level validation. This state does
**not** mean an
independent TWS/Client Portal comparison or cross-day trade-to-position
reconciliation has passed. A missing trade row cannot be inferred from one
day's ending holdings alone.

The date-level source has no exact `as_of_utc`, price `observed_at_utc`, or FX
observation time. Retrieval time is when our code received the XML, not when
IBKR observed the account. `mark_price` is the statement mark; it is not
asserted to be an exchange final bar. `statement_date_time` is stored as
provided, without assigning an unverified time zone. These daily views are
**not CP1 schema-1 snapshots** and must not be fed to CP1's timestamped
validator by fabricating times. Later risk calculations should accept this
date-level contract explicitly or a revised schema with verified timestamps.

The current one-day mapper requires the configured Account Information, Cash
Report, NAV in Base, Open Positions, Trades and ConversionRates sections,
one-day dates, one account, unique conids/execution IDs and explicit currency
conversion to the account base. The selected report uses execution times in
`yyyyMMdd;HHmmss` and stock (`STK`) positions. A different account, field
selector, instrument class or market trading day needs a new validation pass.
