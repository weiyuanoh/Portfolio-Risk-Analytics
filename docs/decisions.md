# Decisions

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
