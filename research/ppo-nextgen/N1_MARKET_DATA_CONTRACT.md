# PPO Next Generation — N1 Canonical Market Data Contract

**Status:** DESIGN PROPOSED — pending checkpoint review  
**Scope:** New PPO only; daily US equities; offline historical datasets  
**Contract ID:** `stmaa.ppo_nextgen.market_data`  
**Contract version:** `1.0.0-draft`

## 1. Design objective

Provide a reproducible, point-in-time market-data record that separates observable market information from executable prices. Preserve provider payloads and corporate-action events; never manufacture bars or silently repair missing observations. The contract is independent of the legacy PPO data contract.

## 2. Source and initial scope

- Initial provider/feed: Alpaca Market Data, SIP, US listed equities.
- Initial bar interval: one regular-session daily bar per active symbol per NYSE session.
- The provider adapter must be replaceable; provider-specific fields must not leak into the canonical schema.
- No extended-hours bars, intraday bars, options, fundamentals, news, or alternative data in N1.
- Persist the exact request (provider, feed, symbols, inclusive start, exclusive end, timeframe, adjustment request, retrieval timestamp and adapter version) and immutable raw response bytes/rows with SHA-256.
- Dataset identity binds request, canonical schema version, source revision, raw snapshot hash and transformation version.

## 3. Canonical records

Each bar record must identify:
- stable instrument identifier where available, provider symbol, exchange, currency and asset type;
- session date in the exchange calendar;
- original provider bar timestamp, preserved as timezone-aware UTC;
- session open/close timestamps in the exchange timezone, converted to UTC;
- `available_at_utc`: earliest timestamp at which the completed bar is allowed into an agent observation; it must be no earlier than session close and provider finalization;
- raw, unadjusted `open/high/low/close/volume`, provider precision and units;
- provider/feed/timeframe, retrieval timestamp, adjustment semantics and source-row hash;
- bar status and quality flags.

Canonical OHLCV values are finite numeric values. Prices must be positive; volume must be non-negative. Enforce `high >= max(open, close, low)` and `low <= min(open, close, high)`. Reject duplicate instrument/session records, non-monotonic timestamps, ambiguous symbols, invalid currency/units and malformed values.

## 4. Price tracks and corporate actions

Three concepts must never be conflated:

1. **Raw execution track:** unadjusted OHLCV as reported for that historical session. Only this track may supply simulated fill prices.
2. **Causal feature track:** split-normalized OHLCV generated as-of each decision time using only split events effective on or before that time. This prevents artificial split discontinuities without applying future corporate actions retrospectively. For a split, transform historical prices and volume consistently into the share basis known at that decision time.
3. **Cash corporate-action ledger:** dividends and other cash entitlements are events, not synthetic price adjustments. Record announcement/effective/ex-date/pay-date when supplied, amount, currency, ratio, source and provenance. N5 will define exact accounting/settlement timing.

Do not use provider `adjustment=all` series as execution prices. Do not use a present-day fully adjusted history as a point-in-time feature series unless its adjustment factors are reconstructed using only events effective by each historical decision time.

N1 must retain source corporate-action records and flag unsupported or ambiguous events (merger, spin-off, symbol change, delisting, special distribution). Affected instruments/periods must fail closed or be explicitly excluded with a recorded reason; never silently drop them.

## 5. Time, sessions and information availability

- Store timestamps as timezone-aware UTC; store exchange-local session date and exchange calendar identity separately.
- Use the official NYSE session calendar for the initial US-equity universe, including holidays and early closes.
- A daily bar becomes observable only after that session has closed and the provider's finalization delay has elapsed. Record the actual `available_at_utc`; do not infer availability solely from the bar's date label.
- Agent decision at time t may consume only records with `available_at_utc <= decision_time`.
- Simulated execution may occur no earlier than the next eligible session, using raw prices and the fill rule later specified in N5.
- Align assets on the union of session dates while retaining per-instrument availability/status. Never forward-fill OHLCV or create synthetic tradable bars to force a rectangular panel.

## 6. Missing data, halts and universe history

- Generate the expected session sequence from the NYSE calendar for the requested interval. Exchange holidays and weekends are not expected sessions and must not be represented as missing bars.
- Maintain point-in-time instrument coverage with explicit inclusive listing and delisting effective dates. Sessions before listing are `pre_listing`; sessions after the last active date are `post_delisting`. Coverage dates must come from a recorded source; absent or unverifiable membership history remains `UNKNOWN`.
- Align the asset panel date-major on the complete union of expected NYSE sessions. Each instrument/session cell retains its own status and bar availability; assets with different listing dates are not forced into a rectangular tradable-price matrix.
- A valid bar is `tradable` or explicitly `non_tradable`. A missing bar with sourced exchange evidence of a halt/no trade is `halted_no_trade`; the evidence source and SHA-256 must be retained.
- An active expected session with neither a valid bar nor sourced halt/no-trade evidence is `provider_missing` and a quality failure. Alignment fails closed by default and exposes the failing instrument/session cells for diagnosis.
- Corrupt or incomplete bars fail validation; they are not converted into missing observations. A bar outside the instrument's active dates is rejected.
- Never forward-fill, backward-fill, interpolate, or manufacture OHLCV or executable prices. N5 must define conservative valuation treatment for held assets with no current bar; no new order may be filled from a fabricated price.
- Do not infer a halt from a provider omission, or infer historical membership from today's surviving ticker list. If delisted/inactive instruments and historical membership cannot be sourced, label the universe limitation and do not claim survivorship-bias-free results.

## 7. Provenance and reproducibility

Dataset manifest must include:
- provenance schema, contract/schema and transformation versions;
- provider, feed, exact request, timeframe, adjustment request, adapter version and UTC retrieval timestamp;
- instrument universe, point-in-time membership status and effective-date source; unverifiable values must be `UNKNOWN`;
- requested inclusive/exclusive date range;
- exchange calendar identity/library version, calendar timezone database version, and active system zoneinfo database version where available; unavailable versions must be `UNKNOWN`, never guessed;
- corporate-action request/provider/feed/adapter/retrieval metadata, immutable raw snapshot and canonical event artifact; if unavailable or not verified, record `UNKNOWN`;
- immutable raw snapshot path, byte size and SHA-256; raw row count remains `UNKNOWN` unless parsed and independently established;
- canonical artifact path, byte size, exact row count and SHA-256;
- source commit and deterministic transformation version/parameters.

Canonical JSONL serialization is deterministic and content-addressed. The manifest digest binds all fields above. Raw snapshots, canonical artifacts and manifests are immutable; reprocessing creates new content-addressed artifacts and a new manifest, never overwriting prior evidence.

## 8. Required validation gates

- Schema, type, units, finite-value and OHLC invariants.
- Strict ordering and uniqueness by instrument/session.
- Session-calendar consistency, early-close/holiday handling and timezone/DST correctness.
- Availability-time gate preventing same-session/incomplete-bar leakage.
- Corporate-action tests: split continuity, no future-event influence on earlier features, dividends represented as ledger events rather than adjusted execution prices.
- Multi-asset alignment tests covering different listing dates, missing sessions, halts and delistings.
- Reproducible canonical serialization and SHA-256 verification.
- Negative tests proving missing/corrupt/ambiguous inputs fail closed.

## 9. Explicit N1 exclusions and dependencies

N1 does not define feature formulas/patterns (N2), portfolio accounting (N3), action feasibility (N4), fill/cost/valuation behavior (N5), reward or temporal experiment splits (N6). It supplies the time and data guarantees those components must obey. No training, tuning, broker access or Paper operation is authorized by this document.

## 10. Open source-data dependency

The exact historical coverage and point-in-time completeness of Alpaca's corporate-action and delisted-instrument data must be verified before claiming those records are complete. Until verified, provenance fields must say `UNKNOWN`; the contract must not infer missing events or historical universe membership.
