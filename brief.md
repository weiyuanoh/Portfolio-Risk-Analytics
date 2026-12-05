# Current project brief

## Goal

Build a personal portfolio system that can answer three linked questions:

1. What positions, cash and risk exposures did I have at a specified time?
2. What happens to that portfolio under a specified market or volatility scenario?
3. How would a *hypothetical* hedge change exposures, scenario losses and costs?

The system should support a daily morning view and on-demand analysis. This is
a fresh Windows implementation; no code or behavior from the similarly named
WSL project is assumed to exist here.

## Agreed architecture

- **Data:** a scheduled, deterministic IBKR collector; dated snapshots with
  holdings, balances, market prices, FX and data-quality status.
- **Computation:** deterministic Python functions for valuations and risk;
  hypothetical trades are rerun through the same functions.
- **Display:** a dashboard consuming published results.
- **Reporting:** daily and on-demand summaries, including Telegram later.
- **Agents:** an orchestrator and task-scoped risk/hedge analysts can select
  calculations and interpret them. They do not calculate portfolio numbers by
  free-form LLM arithmetic or place orders.

## Current state

CP1 local snapshot validation, publication and replay are implemented with
synthetic data and a provider-neutral Data Agent contract. No broker connection,
cloud storage, risk calculation, conversational agent runtime or UI exists yet.
Fourteen standard-library tests passed on Python 3.14; the local validate,
publish, list and show commands were also run against the synthetic fixture.
An independent black-box probe found and prompted a fix for stale or impossible
`market_date` values with recent observation timestamps (see research log).

## Next checkpoint

CP2 will connect a read-only IBKR adapter and an optional cloud storage adapter
to the CP1 contract. Before that, inspect the actual account's instrument types,
base currency, market-data entitlements and TWS/IB Gateway connectivity.

## Unresolved inputs

- Account(s), reporting currency and actual instrument types to support first.
- Whether the first release must handle shorts, options, CFDs or futures.
- IBKR connection method and the account's API market-data entitlements.
- Private cloud location and morning schedule in Singapore time.
- Permitted hedge instruments, maximum margin/premium, and whether the objective
  is target index beta, scenario protection or another loss constraint.

These are explicit unknowns, not defaults silently chosen for implementation.
