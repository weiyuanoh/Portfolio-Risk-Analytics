# Research and validation log

## 2026-12-05 — Independent CP1 market-date probe

**Question:** Does the offline validator identify a stale completed bar even
when its observation timestamp appears recent?

**Method:** build a separate synthetic USD stock snapshot outside the tracked
fixtures. Change only the bar's `market_date` and `observed_at_utc` across four
cases; call the public validation, publication and replay operations.

| Case | Expected | Initial CP1 | After correction |
| --- | --- | --- | --- |
| Current date and observation | Complete | Complete | Complete |
| Three-month-old market date, recent observation | Degraded | **Complete** | Degraded (`STALE_MARKET_DATE`) |
| Impossible 2031 market date, recent observation | Failed | **Complete** | Failed (`FUTURE_MARKET_DATE`), not published |
| Old market date and observation | Degraded | Degraded (`STALE_PRICE`) | Degraded (`STALE_PRICE`, `STALE_MARKET_DATE`) |

**Interpretation:** initial checks used observation age alone, so a recently
retrieved old bar could pass as current. The correction checks both fields.
The one-day local-date/UTC allowance is covered by a separate regression test.
Fourteen unit tests passed on Python 3.14 after the correction.

**Limit:** this is an offline synthetic check. Exchange holidays, broker bar
semantics and an actual account are unresolved until CP2. The probe did not
assess portfolio valuation or financial risk calculations.

## 2026-12-05 - Unattended IBKR source and 10:00 SGT target

**Question:** Can a completed US-session portfolio report, including trades
from its US open, be scheduled without a daily TWS or browser login?

**Desk research:** IBKR documents Flex Web Service tokens valid from six hours
to one year, with programmatic retrieval of configured Activity Flex Queries.
Individual-account Client Portal Gateway authentication is manual and daily.
IBKR's 20:20 New York securities statement cutoff is before 10:00 SGT, but
statement availability is described as around midnight New York time in its
API guide and generally by 05:00 New York time in a support FAQ. A 10:00 SGT
delivery therefore cannot be promised from Flex alone. Source links and
timezone conversions are in [IBKR access options](ibkr-access-options.md).

**Interpretation:** unattended collection is plausible for a dated EOD
report, with periodic manual token renewal. Start polling around 10:00 SGT;
publish only when the expected US trading date and required sections are
verified. The report may arrive later. Flex is not an intraday account feed.

**Next experiment:** configure an actual query, measure release times across
two US sessions, and reconcile a day with a trade after the US open against
a manual TWS/Client Portal view. Confirm cash, NAV, instrument and FX fields before changing CP1's
as-of policy. No live Flex query or scheduled job was run in this research.

## 2026-12-05 - CP2 transport implementation and Lite restriction

**Observed:** the user reports an IBKR Lite account. IBKR's
[Lite API FAQ](https://www.interactivebrokers.com/support/faq/content/use-api-ibkr-lite-account-76128095)
states its trading API is unavailable on Lite. TWS was running locally, but
the standard TWS API ports were not listening; that observation alone does
not prove the account restriction caused the absent ports. Flex is a separate
reporting service documented for individual users, without an explicit Lite
eligibility guarantee.

**Implementation:** two-step version 3 Flex retrieval, bounded statement
polling, sanitized transport errors, one-day report-date and account checks,
immutable raw XML archive with SHA-256 verification, and XML shape inspection
that prints field names but not values. Synthetic tests cover successful
retrieval, pending, wrong date, invalid/expired token, changed query/account,
corrupt archive and secret-safe HTTP failures. The raw state is
`raw_unmapped`; no CP1 snapshot is published from guessed XML fields.

**Limit and next test:** no Flex token, Query ID, live XML sample or scheduled
host is configured. Verify the Client Portal Lite entitlement, then test one
real report and map its actual sections and date semantics. A manual TWS or
Portal view replaces the TWS API reconciliation in the prior plan.

## 2026-12-05 - Live Lite-account Flex trial and date-level mapping

**Observed:** Flex Web Service enabled and returned the one-day 2026-12-04
Activity Flex XML report without a TWS API session. The account and statement
dates matched the configured target. The first query contained two same-day
executions, five stock positions, two native cash currencies, a base cash
summary, two NAV rows (prior and current day), and 39 conversion rates. The
two execution statement times fall in 09:30–10:30; the XML does not declare
their time zone. This late-evening Singapore retrieval proves availability at
that moment, **not** when the report first became available after US close.

**Reconciliation:** positions' signed quantity × mark × multiplier, their
FX rate, currency cash versus NAV cash, and stock values versus NAV stock
matched. The first query's selected NAV components left a 0.02253% residual
against total NAV. IBKR's NAV reference lists dividend and interest accruals;
after those fields were added and the same day refetched, all selected NAV
components added to total. Both raw versions remain immutable; the current
date-level mapping identifies its source hash and mapper version.

**Interpretation and limit:** this confirms Flex reporting access on this
Lite account and internal arithmetic for one day. It does not establish an
exact account observation timestamp, trade time zone, cross-day trade-to-
position reconciliation, independent TWS/Portal agreement, or release time.
No CP1 timestamped snapshot was published. Windows one-attempt collection
and mapping run locally with a safe JSONL log; Task Scheduler registration
uses an importable LocalService task designed for after-sign-out operation;
the Task Scheduler API and ACL changes were denied in this execution environment.
Thirty-one standard-
library tests pass after mapping, with synthetic FX, date, account, identity,
NAV gap and source-integrity failure cases.

## 2026-12-06 - LocalService scheduler smoke test

**Observed:** the user imported the generated task as LocalService and granted
the required local ACLs. The first manual Task Scheduler run returned `0x1`
without a status entry. After startup logging was added, the next run returned
`0x2` with `runner_sid=S-1-5-19` and `stage=startup`. Removing the unnecessary
`Set-Location` from the script led to a third run with Task Scheduler result
`0x0`, service SID `S-1-5-19`, and `no_us_weekday_target` on Sunday 2026-12-06.

**Interpretation:** the registered task can start this PowerShell script under
LocalService and write to local status storage. The Sunday branch exits before
loading credentials or requesting IBKR data; it does not verify outbound HTTPS,
the first scheduled trigger or operation after Windows sign-out. Check the next
US trading day's report date, collection and mapping in the service-run log.
