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
