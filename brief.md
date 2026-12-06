# Current project brief

## Goal

Build a personal portfolio system that can answer three linked questions:

1. What positions, cash and risk exposures did I have at a specified time?
2. What happens to that portfolio under a specified market or volatility scenario?
3. How would a *hypothetical* hedge change exposures, scenario losses and costs?

The system should support a daily view and on-demand analysis. The preferred
daily report uses the completed US trading day's positions, including trades
made at the US open the previous Singapore night. Around 10:00 SGT is an
earliest desired delivery time, not a hard deadline: send the report only after
that trading day's source data is available and verified. This is a fresh
Windows implementation; no code or behavior from the similarly named WSL
project is assumed to exist here.

## Agreed architecture

- **Data:** a scheduled, deterministic IBKR collector; dated snapshots with
  holdings, balances, market prices, FX and data-quality status. Prefer a
  no-daily-login Flex Web Service source for completed US-day reports, with
  one live Lite-account report verified. TWS remains a manual
  comparison path.
- **Computation:** deterministic Python functions for valuations and risk;
  hypothetical trades are rerun through the same functions.
- **Display:** a dashboard consuming published results.
- **Reporting:** daily and on-demand summaries, including Telegram later.
- **Agents:** an orchestrator and task-scoped risk/hedge analysts can select
  calculations and interpret them. They do not calculate portfolio numbers by
  free-form LLM arithmetic or place orders.

## Current state

CP1 local snapshot validation, publication and replay are implemented with
synthetic data and a provider-neutral Data Agent contract. CP2 Flex Web Service
successfully collected a 2026-12-04 Activity report on this Lite account,
including two execution rows. It archived the exact XML and produced an
internally reconciled, versioned date-level portfolio view (cash, NAV, five
stock positions and FX). This does not supply CP1's exact account and market
observation timestamps; no CP1 snapshot was fabricated. The TWS trading API
remains unavailable on Lite. The one-attempt Windows runner is registered in
Task Scheduler as LocalService; its Sunday manual smoke test returned `0x0`.
The first scheduled live Flex retrieval and an after-sign-out run remain to be
observed. The user expects this PC to be off at 10:00 SGT and is deferring a
VPS, so the Windows task is currently a best-effort pilot rather than a
reliable unattended daily source.
No cloud storage, risk calculation, conversational agent runtime or UI exists yet.
The local validate,
publish, list and show commands were also run against the synthetic fixture.
An independent black-box probe found and prompted a fix for stale or impossible
`market_date` values with recent observation timestamps (see research log).

## Next checkpoint

CP2 next tests the dated Flex view against a manual TWS/Client Portal view,
then observes at least one more US session and measures actual release times.
The registered schedule needs a live report under LocalService when the PC is
available; reliable daily collection needs an always-available host later.
A daily
login must not be required; periodic manual token renewal is acceptable.
See [CP2 source research](docs/ibkr-access-options.md).

## Unresolved inputs

- Additional accounts or instrument types beyond the one observed stock account.
- Whether the first release must handle shorts, options, CFDs or futures.
- Actual release time and reliability across days; manual account view for comparison.
- Private hosting/storage location and final delivery window in Singapore time.
- Permitted hedge instruments, maximum margin/premium, and whether the objective
  is target index beta, scenario protection or another loss constraint.

These are explicit unknowns, not defaults silently chosen for implementation.
