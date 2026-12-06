# CP2 Flex setup and verification

## Account access

IBKR says its TWS API is unavailable on Lite. Flex Web Service is a distinct
reporting service; a successful 2026-12-04 live fetch verified Flex access on
this Lite account. To configure another account, in
the **Client Portal website** (not TWS), open the main menu, then Reporting or
Performance & Reports > Flex Queries. Check whether Flex Web Service
Configuration is visible and can be enabled. Do not assume that a TWS API
connection is a Lite workaround.

Sources: [Lite API FAQ](https://www.interactivebrokers.com/support/faq/content/use-api-ibkr-lite-account-76128095),
[Flex enablement](https://www.ibkrguides.com/clientportal/performanceandstatements/flex-web-service.htm).

## Query template

Create a **one-day Activity Flex Query** with period **Last Business Day**,
output **XML**, and one selected account. The saved `Portfolio Risk EOD`
template was reviewed in Client Portal with these sections and fields:

| Section | Requested fields |
| --- | --- |
| Account Information | Account ID, Currency (the account base currency) |
| Open Positions | Summary detail; Account ID, Currency, Asset Class, Symbol, Conid, Multiplier, Report Date, Quantity, Mark Price, Position Value, FX Rate To Base, plus description and option attributes |
| Cash Report | Account ID, Currency, From Date, To Date, Ending Cash, Ending Settled Cash. The selector did not offer Report Date; validate the one-day statement date and use To Date for the cash row. |
| Net Asset Value (NAV) in Base | Account ID, Currency, Report Date, Total, Cash, Stock, Options, Dividend Accruals and Interest Accruals |
| Trades | Execution detail; Account ID, Symbol, Conid, IB Execution ID, Quantity, TradePrice, Net Cash, Buy/Sell, Currency, Report Date, Date/Time, plus other reconciliation fields |

General configuration: **Include Currency Rates = Yes**; no account alias,
offsetting trade/cancel pairs, audit trail fields, or breakout by day.
Date format is `yyyyMMdd`, time format `HHmmss`, with a semicolon separator.
The live report contained `ConversionRates` rows dated to the report date.

The current XML tags and field names have been tested for one account and day;
recheck them after changing the template. Click the info icon next to the
saved Activity Flex Query to view its **Query ID**; this is distinct from the
**Current Token** in Flex Web Service Configuration. Generate a token with the desired expiry
(maximum one year). A newly generated token invalidates the previous one.
The token may be restricted to a static host IP if the eventual host supports
it. Keep the token and raw reports outside Git, and never paste it in chat.

Sources: [Open Positions](https://www.ibkrguides.com/reportingreference/reportguide/open%20positionsfq.htm),
[Cash Report](https://www.ibkrguides.com/reportingreference/reportguide/cash%20reportfq.htm),
[NAV in Base](https://www.ibkrguides.com/reportingreference/reportguide/net%20asset%20value%20%28nav%29%20summary%20in%20base.htm),
[Currency Conversion Rate](https://ibkrguides.com/reportingreference/reportguide/currency%20conversion%20ratefq.htm),
[Flex token](https://www.interactivebrokers.com/docs/web-api/flex-web-service/client-portal-configuration/enable-and-create-access-token).

## Local trial

Put `IBKR_FLEX_TOKEN`, `IBKR_FLEX_QUERY_ID` and `IBKR_ACCOUNT_ID` in the
ignored repository-root `.env` file. Run the CLI with an explicit US report
date. It makes one `SendRequest`, polls `GetStatement` at most six times
(five seconds apart), and archives raw XML only when its one-day report date
and account match. The CLI emits safe status codes: 0 for archived/already
archived, 3 for pending/wrong date/network or HTTP error, and 2 for invalid
configuration/payload or token/query failure. No position values or token
are printed.

The `--shape` command shows XML section and attribute *names* without portfolio
values. After a query edit, rerun collection with `--refresh`; the old raw
version is preserved. Normalize the newest raw version using
`python -m portfolio_risk.data.flex_daily_cli --expected-date YYYY-MM-DD`.
This creates a date-level daily portfolio, with internal reconciliation and
source replay checks; see the [daily contract](flex-daily-contract.md). It
cannot be called a CP1 `complete` timestamped snapshot. A 2026-12-04 live
trial succeeded with two opening-hour statement executions, five stock
positions, two native cash currencies and 39 rates. Compare that day with a
manual TWS/Client Portal view. Repeat on another US trading day and record
actual release times; a late-evening retrieval does not measure first availability.

## Scheduling after the trial

`scripts/collect_flex_once.ps1` is a single unattended attempt and reads the
ignored local `.env`. It archives raw XML, maps it, and appends safe JSON
statuses to ignored `local_data/flex_status/<SGT-date>.jsonl`. On this Windows
host (Singapore Standard Time), run `scripts/generate_flex_task.ps1` and import
the generated XML from `local_data/scheduler/` in Task Scheduler. It specifies
Tuesday through Saturday at 10:00 SGT and hourly repetition for nine hours.
Saturday SGT is needed for Friday's US
close. The `auto` date is the preceding SGT calendar day if it is a weekday;
US holidays are not inferred and result in a pending/wrong-date status rather
than an older report being relabeled. The computer/host must be running, and
the token must be renewed before expiry. This PC's Windows user has no account
password, yet the task must run after sign-out. The generated task uses the
low-privilege built-in **LocalService** principal (`S-1-5-19`, with no XML
`LogonType` element), which has no password and is always available. The XML
schema does not allow the `ServiceAccount` enumeration used by the PowerShell
ScheduledTasks API. It makes an outbound
HTTPS request authenticated by the Flex token, without Windows network
credentials. Do not select S4U: Microsoft says that mode cannot access the
network. Do not run the repository as SYSTEM just to avoid a password.

Before import, open an **elevated PowerShell** window and run
`& 'C:\Users\Admin\PycharmProjects\Portfolio-Risk-Analytics\scripts\configure_localservice_acl.ps1'`.
It grants LocalService read/execute on this repository root, `scripts/`,
`src/`, `.venv/`, `.uv-python/`, read on the ignored `.env`, and modify on
ignored `local_data/`. The script makes no other account an owner and does
not store a Windows password. Rerun it after an editor replaces `.env` or
the token file's ACL changes. LocalService can read the token and private
reports under these grants; keep the machine and service processes trusted.
Run `scripts/generate_flex_task.ps1` to regenerate the UTF-16 XML, import it
in an elevated Task Scheduler, verify the user shows **LOCAL SERVICE** and
the task does not request a password. Right-click **Run**, then inspect the
latest ignored `local_data/flex_status/<SGT-date>.jsonl` record for collection
and mapping states. This task was installed by the user on 2026-12-06. A
manual Sunday run returned `0x0` and logged `runner_sid=S-1-5-19` with
`no_us_weekday_target`, which is correct for Sunday and verifies the service
launcher without requiring an Admin sign-in. Initial startup failures (`0x1`,
then `0x2`) were fixed by logging the startup stage and removing an unnecessary
`Set-Location` call; the successful run used the edited script without a task
reimport. This is not yet evidence of a live HTTPS pull or of a scheduled
run after sign-out. Check the Tuesday 2026-12-08 10:00 SGT and subsequent
hourly attempts: require the service SID, the expected US report date,
successful raw collection and internally reconciled mapping. A pending or
wrong-date status means the report is not fresh. The computer must be powered
and online, and the token renewed before expiry. An independent manual account
comparison and a second-day release observation also remain.

The user expects this PC to be off at the scheduled time and has deferred a
VPS. Treat the installed task as best-effort: no run occurs while the PC is
off, and a later catch-up attempt is not a 10:00 SGT delivery guarantee.
Inspect the status log for the actual attempted time and report date before
using a daily view. CP2's unattended daily criterion remains open.

Microsoft reference: [Task Scheduler logon types](https://learn.microsoft.com/windows/win32/taskschd/taskschedulerschema-logontype-principaltype-element).
