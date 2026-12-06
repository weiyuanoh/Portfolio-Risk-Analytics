# Research and implementation roadmap

## Target decision

The intended decision is not simply "compute VaR." It is: **Given a dated
portfolio and a stated market view, what risk is present, and how would a
specified hedge change it at what cost?** This requires evidence at separate
stages. A beta estimate is an exposure diagnostic; it is neither a forecast nor
an instruction to short an ETF. A proposed trade needs its own objective,
constraints, before/after simulation and evaluation.

| Stage | Question | Minimum evidence |
| --- | --- | --- |
| Portfolio observation | What was actually held and when? | Signed quantities, account and contract IDs, cash, currencies, timestamps, completeness and reconciliation. |
| Risk measurement | What exposures and losses does the chosen model imply? | NAV denominator, definitions, data coverage, lookback, uncertainty and model version. |
| Hedge hypothesis | What loss or exposure is the user trying to change, over what horizon? | Falsifiable target and baseline of doing nothing. |
| Portfolio construction | Which candidate trade meets that target? | Position size, cross-exposures, before/after stress and residual risks. |
| Execution feasibility | Can the candidate be implemented at an acceptable cost? | Spread, premium/carry, liquidity, margin and instrument constraints. |
| Evaluation | Was the system useful and its estimates reliable? | Reconciliation errors, stable results, scenario calibration and realized tracking/hedge cost over time. |

## Checkpoints

### CP1 - Offline snapshot contract (implemented)

Define versioned CSVs for positions, balances, contracts, prices and FX, plus a
manifest and quality report. Use synthetic long, short, multicurrency and
unsupported-instrument examples. Preserve contract identity, price market date,
observation time and signed quantity. Write a validation/replay command.

**Verified with synthetic data:** a valid snapshot passes and is replayable; duplicate identity,
missing prices/FX, stale data and unsupported securities are reported as
different states. A reversed FX direction and missing account value block
publication. See `docs/data-contract.md` for schema and limitations. No live
credentials or cloud service are required.

### CP2 — Read-only IBKR collection

Use Flex Web Service as the primary, unattended source of completed
US-trading-day positions, balances, contract identity, statement marks and FX.
One live trial confirmed reporting access on this IBKR Lite account; IBKR's
trading API remains unavailable on Lite. Compare a Flex report with a manual TWS or Client
Portal account view for the same trading date, including a day with a trade
after the US open. Measure when the report becomes
available in SGT; start polling around 10:00 SGT, but never publish an older
report as if it covered the latest US session. The eventual scheduler needs a
host, securely stored token, bounded retries, a reporting-date check and an
explicit late/missing outcome. The token needs periodic manual renewal.

Preserve the source as a versioned date-level daily view without
overwriting an accepted run. A Flex report date alone does not establish the
exact UTC account observation time required by CP1, so do not publish it as
CP1 schema 1. Keep statement marks and FX date-level until actual observation
times are available. Test missing fields,
unsupported instruments, incomplete reports and mismatched cash/NAV. TWS or
IB Gateway is not a Lite workaround. If Flex is unavailable on this account,
seek IBKR support clarification or reconsider the account plan. See
[IBKR access options](ibkr-access-options.md) and the
[setup runbook](cp2-flex-runbook.md).

**Implemented so far:** a standard-library two-step Flex client, bounded
polling, date/account checks, token-safe statuses, immutable raw archive,
and an internally reconciled date-level mapper. The 2026-12-04 live report
contained two execution rows in the statement's 09:30–10:30 time range;
cash, five stock positions, NAV components and FX reconcile internally.
The one-attempt runner logs safe states, and the Task Scheduler job is registered
as LocalService on this PC. A manual Sunday run returned `0x0` with the service
SID and the expected `no_us_weekday_target` state. A scheduled live pull,
after-sign-out observation, independent account comparison and measured
next-day availability are still pending. The PC is expected to be off at the
scheduled time and VPS deployment is deferred, so this is a best-effort local
pilot, not a reliable daily service. See the [daily contract](flex-daily-contract.md).

**Done when:** two consecutive completed US-day runs are identifiable and
replayable; the after-open trade appears in the appropriate dated view;
an unattended scheduled collection succeeds without daily login; and a late,
failed, expired-token or incomplete pull cannot be presented as the fresh daily
report. Retain our own snapshots regardless of source.

### CP3 — Position and benchmark exposures

Compute NAV/cash reconciliation, equity NMV and GMV, weights and concentration
with explicit sign and currency rules. Estimate SPX/NDX *proxy* exposure using
SPY/QQQ histories and clearly state one-factor versus joint regression,
lookback, overlapping dates and fit uncertainty. Keep delta-adjusted derivative
exposure distinct from position market value if derivatives are added.

**Done when:** a hand-checkable long/short/FX case matches independently;
missing history blocks beta without corrupting valid position totals.

### CP4 — Scenarios and statistical risk

Add spot shock ladders and historical stress first. Then add covariance,
portfolio volatility/risk contribution and VaR with explicit horizon,
confidence level, return definition and model assumptions. A volatility ladder
for options needs Greeks or repricing inputs; it is not a spot-price shock.

**Done when:** simple analytic reference portfolios match; missing coverage and
regime sensitivity are visible; no precision is claimed where data are thin.

### CP5 — Hypothetical hedge analysis

Start with one index ETF hedge and a target exposure. Solve position size and
recompute the whole portfolio, including both SPY and QQQ exposures. Compare
the original hedge with no hedge; add alternatives only when relevant prices,
costs and constraints are available. Option comparisons require a chosen
horizon, expiry, strike, premium and repricing assumptions.

**Done when:** calculated size meets the stated target within tolerance and
the before/after risk, scenario P&L, cost and residual basis risk are visible.
No order routing.

### CP6 — Display and reporting

Build the dashboard and scheduled Telegram summary from the same published
snapshot/calculation IDs. Add an on-demand orchestrator only after the callable
functions and their failure states are stable.

**Done when:** every displayed number identifies its as-of time and calculation
version, and a stale or degraded result cannot read as a current complete one.

## How the global workflows apply

- `quant-research-review`: frame hedge hypotheses, separate diagnostic from
  signal/position, specify falsification and baseline before tuning.
- `code-change`: implement each checkpoint against an observable contract and
  verify high-consequence numerical/sign/data failure paths.
- `experiment-review`: after beta, VaR or hedge tests, assess what the evidence
  establishes, sensitivity and alternative explanations.
- `project-handoff`: keep `brief.md`, this roadmap and decisions current after
  meaningful work. Temporary runs and account-specific results stay out of
  global guidance.

No new project-specific ChatGPT skill is needed yet. The repo documents its
actual contract; a reusable skill may become useful after real repeated reviews.
