# CP2 IBKR access options (2026-12-05 research)

## Target

Run a daily, unattended collection for the completed US trading session and
deliver a portfolio report in Singapore time. A trade placed at the US open
the previous Singapore night must appear in the resulting holdings. Begin
checking around 10:00 SGT, but accept later delivery when the correct dated
report is not yet available. Never relabel the previous US session as current.
This objective is end-of-day portfolio observation, not intraday trading.

## Alternatives

| Source | Current positions without TWS? | Daily unattended access? | Fit for completed US-day report |
| --- | --- | --- | --- |
| TWS / IB Gateway API | Requires a logged-in local application and brokerage session; IBKR says its API is unavailable to Lite accounts. | No for this Lite account. | Manual TWS account view remains useful for comparison; do not build an API fallback without changing account eligibility. |
| Client Portal Gateway Web API | On eligible accounts, read-only portfolio endpoints can work without a brokerage session, but the gateway runs locally. Market-data endpoints require a brokerage session. IBKR Lite API access is unavailable. | No for this Lite account; eligible individual accounts must authenticate manually through a browser daily. | Not a Lite fallback. |
| Flex Web Service | Activity Flex Query supplies dated open positions, cash, NAV and configured statement fields after reporting closes. | Yes in a one-day live Lite-account trial while its token is valid; no TWS process or daily login. Token lifetime is configurable from 6 hours to 1 year, then manual renewal is needed. | Primary CP2 source; one report mapped and internally reconciled. Release-time reliability and independent account comparison remain open. |
| Direct OAuth Web API | Direct access without a gateway for eligible institutional account types. | Potentially, after onboarding. | IBKR says individual accounts cannot currently use OAuth; do not assume access. |

IBKR references:

- [Web API sessions](https://www.interactivebrokers.com/docs/web-api/authentication/trading):
  read-only portfolio data versus brokerage-session market data.
- [Gateway FAQ](https://www.interactivebrokers.com/docs/web-api/authentication/cpgw/client-portal-gateway-faq):
  manual daily reauthentication.
- [REST access FAQ](https://www.interactivebrokers.com/support/faq/content/apply-rest-web-api-29950119):
  individual accounts use the gateway; OAuth eligibility.
- [Flex introduction](https://www.interactivebrokers.com/docs/web-api/flex-web-service/introduction):
  configured queries retrieved over HTTPS.
- [Flex token configuration](https://www.interactivebrokers.com/docs/web-api/flex-web-service/client-portal-configuration/enable-and-create-access-token):
  six-hour to one-year validity and optional IP restriction.
- [Flex open positions fields](https://www.ibkrguides.com/reportingreference/reportguide/open%20positionsfq.htm):
  report date, conid, quantity, multiplier, currency and closing mark.
- [IBKR Lite API FAQ](https://www.interactivebrokers.com/support/faq/content/use-api-ibkr-lite-account-76128095):
  trading API is unavailable on Lite. The Flex reporting guide lists individual
  accounts; live access was separately verified on this Lite account.

## Availability and time semantics

US regular equity trading closes at 05:00 SGT in New York standard time and
04:00 SGT in daylight saving time. IBKR's stated securities statement cutoff
of 20:20 New York time is 09:20 / 08:20 SGT respectively. The completed
statement is *not* guaranteed ready at 10:00 SGT. IBKR says statements are
available around midnight New York time in one API guide and generally by
05:00 New York time in a support FAQ. These correspond approximately to
12:00-13:00 and 17:00-18:00 SGT respectively, depending on daylight saving
time. Neither statement is a measured Flex availability SLA for this account.
After-open US trades should belong to that US trading day's later activity
statement, subject to IBKR's trade-date/cutoff conventions.

- [Statement cutoff and inclusion](https://www.ibkrguides.com/complianceportal/statements.htm)
- [Account Management API statement availability](https://www.interactivebrokers.com/docs/web-api/account-management/reporting/activity-statements)
- [Daily statement support FAQ](https://www.interactivebrokers.com/support/faq/content/am-only-able-download-monthly-45144711)
- [Trade-confirmation timing](https://www.interactivebrokers.com/support/faq/content/download-trade-confirmation-reports-43883490)

The CP1 `snapshot.json` requires an exact `as_of_utc` account observation
time. A Flex statement's report date is not itself an exact observation
timestamp. Before mapping Flex into CP1, define a defensible cutoff/as-of
policy or extend the versioned contract to preserve report date, source
cutoff and retrieval time separately. Never use retrieval time as the holdings
observation time. Keep each instrument's market date separate as well.

## Minimum viability test

1. Configure one Activity Flex Query with Open Positions, Account Information,
   Cash Report / Forex Balances, NAV, relevant FX and instrument fields, and
   Trades. Confirm exact columns and report date on an actual output. Keep the
   token and raw account data outside Git.
2. On a day with a trade at the US open, record a manual TWS account view after the
   close. Poll the matching Flex query from 10:00 SGT at a bounded interval.
   Log response times, report dates and errors; do not publish a prior-day
   report as if it were the expected trading day.
3. Reconcile contract IDs, signed quantities, currencies, cash, NAV and
   closing marks against the live view, explaining timing and accounting
   differences. Repeat across two consecutive US trading days and a holiday
   or no-trade interval.
4. Exercise expired token, missing report and incomplete section handling.
   Produce an explicit late/missing status, and send only a dated verified
   snapshot. Never write the token or token-bearing request URL to logs.
   Schedule on a host only after this trial establishes reliability.

An unattended *daily run* is technically feasible with this account's live
Flex token and query, subject to a host that runs the prepared schedule.
Permanent access without any future login is not: token renewal, host and
secret storage are operational requirements. Release time across sessions and
independent TWS/Portal agreement remain unverified. CP1's exact observation
timestamps are absent; use the separate [date-level daily contract](flex-daily-contract.md).
