# Decisions

## 2026-12-06 - Development orchestrator and durable project instructions

- **Status:** user-directed architecture and governance.
- **Decision:** the development agent owns cross-checkpoint architecture,
  implementation, validation, documentation and handover; it is distinct from
  the future daily routine manager and runtime analytical agents. Root
  `AGENTS.md` is the canonical provider-neutral onboarding instruction and
  routes incoming agents to the brief, roadmap, decisions, research log,
  contracts and runbooks.
- **Consequence:** deterministic software supplies collection, risk, scenario,
  hypothetical hedge calculations and standard reports. AI judgement may
  interpret results and propose hypothetical trades, which must be evaluated
  by that software and remain subject to human investment judgement. Audit
  evidence must separate implementation, testing, independent verification
  and operational validation. Project-specific skills or specialist agents
  require a recurring, justified task, rather than being created by default.
- **Current priority:** close CP2's outstanding acceptance criteria before
  expanding the AI development infrastructure.

## 2026-12-05 — Fresh Windows project

- **Status:** accepted by user.
- **Decision:** build this Windows repository as a fresh portfolio monitoring
  project. The similarly named WSL environment is also empty.
- **Consequence:** no inherited implementation, tests or project-specific skill.

## 2026-12-05 — Deterministic core before orchestration

- **Status:** working architecture, subject to implementation review.
- **Decision:** data pulls and financial calculations will be code with
  versioned inputs/outputs. Agents will interpret results and compare
  hypotheses, rather than generate portfolio arithmetic from prose.
- **Reason:** reproducible numbers and explicit data-quality failures are needed
  before daily reporting or hedge suggestions are trustworthy.
- **Unresolved:** broker adapter, model provider, runtime and hosting choices.

## 2026-12-05 — Local CP1 storage and portable agent contract

- **Status:** accepted by user and implemented for synthetic data.
- **Decision:** save immutable CSV snapshots in an ignored local directory for
  CP1. Define the Data Agent in plain Markdown with deterministic Python
  operations; add live IBKR and cloud storage adapters after hosting and
  storage choices are made.
- **Reason:** the data contract can be checked without broker credentials or a
  particular AI model provider.
- **Unresolved:** actual account coverage, market calendar policy, broker
  connection reliability, private storage choice and schedule.

## 2026-12-05 — Validate bar date and timestamp separately

- **Status:** implemented after an independent synthetic probe.
- **Decision:** flag an old exchange-local `market_date` even when the quote's
  observation timestamp is recent; block a date more than one day ahead of
  its UTC observation. Keep a one-day allowance for exchanges ahead of UTC.
- **Evidence:** the original CP1 accepted both a three-month-old and an
  impossible future market date as complete. The fixed validator classifies
  them as degraded and failed respectively; 14 unit tests pass.
- **Caveat:** a five-calendar-day threshold is provisional pending exchange
  calendars and actual IBKR timestamps in CP2.

## 2026-12-05 - Prefer unattended Flex collection for completed US-day reports

- **Status:** user preference accepted; source feasibility and timing unverified.
- **Decision:** pursue Flex Web Service as CP2's primary candidate for a
  scheduled, no-daily-login portfolio report. Begin checking near 10:00 SGT
  for the completed US trading day and deliver later if the correct report is
  unavailable. A trade placed at the US open the previous Singapore night
  must be included. Use a manual TWS/Client Portal view for comparison.
- **Reason:** Flex can retrieve dated statements without TWS or a daily login
  while a configured token is valid; an individual account's Client Portal
  Gateway requires daily manual authentication.
- **Consequence:** no old report may masquerade as current. The scheduler must
  check report date, handle late/error states and use securely stored secrets.
  Token renewal remains manual, at most yearly.
- **Unresolved:** actual Flex publication time, field coverage, exact
  statement cutoff/as-of mapping to CP1, and choice of host. See
  [source options](ibkr-access-options.md).

## 2026-12-05 - Lite account and staged CP2 raw archive

- **Status:** live Flex reporting access verified on this Lite account.
- **Decision:** do not use TWS/IB Gateway trading API as a CP2 requirement
  while the account is IBKR Lite. Build a Flex-only read-only retrieval and
  immutable raw archive first. A date-matched archive is `raw_unmapped`,
  never a CP1 complete snapshot or a finished daily portfolio report.
- **Reason:** IBKR's Lite API restriction is explicit, while its reporting
  service documentation lists individual users without a Lite guarantee.
  Published field names do not verify the actual XML tags or exact UTC
  account observation time.
- **Consequence:** one real one-day Activity Flex XML report was obtained and
  mapped to a separate daily contract, with no fabricated CP1 as-of time.
  The scheduled runner was later registered as LocalService on this PC.
- **Unresolved:** cross-day release timing, manual account comparison, hosting
  and token renewal. See
  [CP2 runbook](cp2-flex-runbook.md).

## 2026-12-05 - Versioned date-level Flex view

- **Status:** implemented and internally reconciled on one live US trading day.
- **Decision:** keep exact raw XML and a separate immutable daily portfolio
  model with statement date, retrieval time, source hash, mapper version,
  balances, NAV, positions, trades and FX. Do not convert a report date into
  CP1's exact `as_of_utc` or claim that statement marks have observation times.
- **Evidence:** 2026-12-04 query includes two opening-hour statement executions;
  selected NAV components, currency cash, stock marks and FX reconcile within
  the report after adding dividend and interest accrual fields.
- **Unresolved:** independent account view, cross-day position reconciliation,
  actual release time, and a live scheduled service-account pull. The internal quality
  state does not certify any of those.

## 2026-12-06 - Passwordless unattended Windows host

- **Status:** task registered; Sunday service-account smoke test passed.
- **Decision:** run `PortfolioRiskFlex` as built-in LocalService on this PC,
  using narrow read/execute access to code and interpreter, read access to
  `.env`, and modify access to ignored `local_data`. Schedule Tuesday through
  Saturday at 10:00 SGT with hourly attempts for nine hours.
- **Evidence:** Task Scheduler returned `0x0`; the safe status log recorded
  `runner_sid=S-1-5-19` and `no_us_weekday_target` for the Sunday manual run.
  Earlier `0x1` and `0x2` startup failures were resolved by moving failure
  logging into the launcher and removing its unnecessary directory change.
- **Unresolved:** no live Flex HTTPS retrieval, scheduled trigger, or run after
  Windows sign-out has yet been observed under LocalService. The PC must remain
  on and online; periodic token renewal is still manual.

## 2026-12-06 - Defer always-on hosting

- **Status:** user decision.
- **Decision:** hold off on VPS deployment. This PC will generally be off at
  10:00 SGT, so the installed Windows schedule is only a best-effort pilot.
  A missed trigger while the PC is off is an availability gap, not evidence of
  an IBKR or mapping failure.
- **Consequence:** CP2's unattended daily collection criterion is not met.
  Keep the date-checked collector and local archive for manual or opportunistic
  runs; do not promise daily delivery. Resume host selection when reliable
  scheduling becomes a priority.
