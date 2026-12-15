# BasketReady REST API contract (v3, implemented)

Base: `/api/basketready/v1`, authenticated JSON. Dates are `YYYY-MM-DD`; monetary
values are USD rounded to cents. Snapshot defaults to 2026-12-11; plan date defaults
to 2026-12-14. `asOf` overrides the plan date without changing the global clock.
Count fields are whole numbers (nearest integer); money and unit costs are cents.
Where a quantity is fractional internally, its `expected` + capitalized field
name companion retains up to six decimal places, e.g. `expectedBasketsPacked`,
`expectedForecastNet`, `expectedUnits`. These are expectations, not physical picks.
Successful responses expose `snapshotDate` and `planDate`. Read-only summary cubes
are fixed to the current clock: a different or invalid `asOf` returns JSON 400.

## GET /pack-plan

Parameters: `asOf`, `horizonDays` (integer 0..31, default 7, both endpoints included).
Returns `asOf`, `snapshotDate`, `planDate`, `horizonDays`, `planVersion`, `totals`,
`baskets`, `demand`, `headline`, `waste`, `decisionCounts`, and `decisions`.
`decisions` contains the top ten material open decisions by recommended net USD.
`decisionCounts` contains shortage, waste, buying, humidity and total counts over
the entire ranked list, before pagination. The same input version fixes the order. `blockers` is an identical
alias for one compatibility version.

- `demand`: `openOrders`, `forecastGross`, `forecastConsumed`, `forecastNet`, `total`,
  `horizonEnd`, and `throughHorizon` with the same counts through January 31.
  Forecast consumes orders in the same product/location/bucket and spreads the
  remainder evenly. Real orders win allocation ties. Fractional forecast baskets
  are expectations; they never create physical pick-list lines.
- `headline`: `packReadyToday`, `basketsDueThisWeek` (seven dates, including overdue),
  `wasteValue`, `wasteUnits`, `unneededPoValue`, `valueAtRisk`.
  `packReadyToday` is orders plus expected forecast packable on the plan date.
  `basketsDueThisWeek` is demand due over seven dates, including overdue demand.
  `wasteValue` is projected unused **existing on-hand** stock at purchase cost;
  inbound stock is excluded.
  `wasteUnits` is the corresponding existing-stock unit count.
  `unneededPoValue` is open PO cash above potential ingredient demand through the
  known horizon, including demand still unfilled after its due date.
  `valueAtRisk` is the full sales value of real orders that cannot finish on time
  through the demand horizon, including already overdue orders; forecast is excluded.
  These are separate cost, cash and sales measures, with no combined exposure total.
  Decision benefits still overlap and must not be summed.
- `totals`: `ordersDue`, `ordersPackable` (real orders only), `basketsDue`,
  `basketsPackableNow`, `basketsPackableInHorizon`, `valueDue`, `valueAtRisk`
  (unallocated order/forecast sales value). `baskets[]` keeps the same per-product
  counts, components, exclusions and bottleneck detail as v1.
- `waste`: `units`, `value`, `unknownCostUnits`, `lots[]`. Each lot has `lotUid`,
  `componentId`, `units`, `value` (null if cost unknown), `unitCost`, `unusableDate`,
  `expirationDate`, `location`, `inbound`, `expired`.
- Eligibility on day D requires `expiration day - D > 21`: exactly 21 is excluded.
  Unknown expiry and humidity holds exclude supply. Shared FEFO is atomic across
  each basket recipe. Risk-adjusted inbound on or before D counts as planning
  availability; expected receipts do not appear on the physical pick list.
  Approved alternates use their native replacement quantities. Component
  explanations include `locationIds`; only stock at the relevant warehouses
  contributes to availability and shortage explanations.
- `planVersion` hashes every planning input, including forecast, weighted purchase
  costs, native decision effects, reservations and context. Default plans are
  precomputed by refresh; a new context can require a cold calculation.

## GET /decisions?type=&offset=0&limit=10

Optional type: `shortage | waste | buying | humidity`; invalid type returns 400.
`offset` is an integer >= 0; `limit` is 1..100, default 10; invalid values return 400.
Returns `{snapshotDate, planDate, planVersion, decisions, total, offset, limit,
nextOffset, decisionCounts}`. `total` is after type filtering; `nextOffset` is null
at the end. Ranks remain global when filtering. Reload pagination if planVersion
changes. Beyond-end pages are empty. No open decision is omitted from this endpoint
by the ten-item overview limit. Materiality is configurable in PackAssumption:
engine default $250; demo fixture $8,500 (see model rationale).
`GET /decisions/{uid}` returns detail; `GET /blockers/{uid}` remains an alias.

Common fields: `issueUid`, `status`, `type`, `title`, `componentId`,
`affectedBaskets`, `affectedOrders`, `valueAtRisk`, `rootCause`, `impact`,
`affectedOrderList` (top 50), `options`, `rank`, `netValue`, `why`.
`netValue` is recommended savedValue minus costImpact; `why` is a numeric one-sentence
explanation of that recommendation, also present on each option. Empty affected lists are normal for waste
and buying. Each option has `option`, `name`, `description`, `costImpact`,
`savedValue`, `savedBaskets`, `recommended`, `netValue`, `why`.
Shortage options expose `horizonBasketChange`; negative-volume choices have a
`tradeOff` and are never automatically recommended. These values are estimates under [the model assumptions](engine.md).

- Shortage: component Issue `BR-BLK-<component>-<YYYYMMDD>`; reason is
  `component-shortage`, `late-inbound` or `humidity-hold`. `locationIds` identifies
  the warehouses with unmet component demand. When components share a
  recommended expedite, one `BR-SHT-<PO prefix>-<YYYYMMDD>` PurchaseOrder Issue
  carries `relatedComponentIds` and the union of distinct alternatives. Its benefit
  is evaluated once, not summed from component decisions. `componentLocations`
  retains each component's affected warehouses. Exposure and order counts use
  distinct sales lines before the top-50 detail limit; detail rows include `lineId`
  so separate lines of the same product and order remain distinct.
  Forecast demand contributes to shortage value but is excluded from
  `affectedOrders` and `affectedOrderList`. Graph labels identify forecast demand.
- Humidity: reused native daily humidity Issue with `alertDate`, two choices, optional
  `relatedComponentIds` and `componentLocations`. Inspection/release affects exposed lots.
- Waste: Product Issue `BR-WST-<component>-<YYYYMMDD>`, with `units`, `lots[]`.
  A prioritizes this week's baskets (`recoveredUnits`); B short-dated promotion;
  C donation; D write-off. B/C/D include `movedUnits`, persist native
  `PackDisposition` records and reduce planning/lot availability. Actions floor
  unused units after protecting potential demand even if another component is
  missing or stock awaits inspection; they never remove reserved units.
- Buying: one PurchaseOrder Issue `BR-BUY-<supplier/component hash>-<YYYYMMDD>`
  per supplier/component. `purchaseOrderId` is the earliest affected PO (arrival,
  then UID); `purchaseOrderIds`, `supplierId`, `supplierName`, `componentId`,
  `unneededValue`, `lines[]` expose the group. Lines include purchaseOrderId,
  receiptId, lineId, quantity, needed (whole units rounded up), unneeded, unitCost,
  arrival, neededDate and futureWasteAvoided. Split receipts retain receipt-level
  rows; their needed quantities sum to the native PO-line retained quantity.
  A postpones each listed component line to its first need; B reduces all listed
  lines atomically; C records group review. Unrelated PO lines are untouched.
  Options include cashSaved, cashDeferred and futureWasteAvoided; the latter is
  not added to savings. Reviewed keep groups leave the open queue, while exposure
  remains. Later demand is unknown; excess is not proven expiry loss.

## POST /decisions/{uid}/decide

Alias: `POST /blockers/{uid}/decide`.
Body: `{"option":"B","planVersion":"...","comment":"optional, up to 512 chars"}`.
The API submits native `completeissueworkflow`; resumed BPL validates and commits
policy/native fields, physical reservations when applicable, and decision receipt
in one transaction. Waste/buying decisions do not reserve baskets.
Response: `{snapshotDate, planDate, issueUid, option, status:"closed", reservations,
pickListLines, planVersion, replayed:false}`. Identical retries return the original
receipt with `replayed:true`, including after later decisions. Stale inputs return
409 `stale-plan` and `currentPlanVersion`; unknown UID 404; invalid option/body 400.
Native workflow may return 409 `workflow-not-ready` or `decision-in-progress`.
503 `workflow-submit-pending` / `decision-pending` means retry the identical request.

## Other routes

- `GET /lots`, `GET /lots/next`: `item` required; `asOf`, `location`, `minDays`
  optional (default 21, exclusive). Subtract reservations and native dispositions.
  Uses the planner's stock projection and excludes active humidity holds;
  dry-room stock and inspected/released lots remain subject to shelf-life checks.
  No eligible next lot returns 404 with `lot:null`, `skipped`, `error`, `message`.
- `GET /summary`: six native KPIs, `humidityExposure` and weather provenance
  (`weather.source`, `weather.observedAt`, `weather.stale`). Optional `asOf` must
  equal the configured plan date. Invalid or unsupported dates return 400.
- `GET /pick-list`: `asOf`; `{snapshotDate,planDate,lines,planVersion}`. Physical
  real-order picks only, ordered by zone/component; includes existing reservations.
- `GET /graph`: `componentId` or `issueUid`; `{nodes,edges,valueAtRisk}` plus dates.
  Component lookup includes every component of a merged decision; an explicit
  `issueUid` takes precedence. Component and basket node values use their own
  affected lines, while shipment quantities sum all relevant receipt lines.
  Shortages show shipment/component/basket/order/value; waste/buying show exposure.
  Native issue/session deep links are not fabricated; use UID in the SCO portal.
- `GET /simulate`: `from` defaults to plan date, `to` to 2027-01-31,
  `policy=none|recommended`. Range must stay within 2026-12-14..2027-01-31.
  Returns dates, policy, `days[]`, `totals`. Daily fields: `date`, `basketsPacked`,
  `ordersShippedOnTime`, `ordersLate`, `valueShippedOnTime`, `valueLost`, `wasteValue`,
  `wasteUnits`, `poCash`, `poCashSaved`, `poCashDeferred`, `recoveryValue`,
  `dispositionCostValue`. Totals add `decisionCost`, `netValue`. Receipts count once;
  only real complete orders count as shipments. Later orders still consume their
  product/location forecast bucket before the simulation window is selected.
  A due order requires every open line for completion, including lines after
  `to`; incomplete due orders count as late at `to`, with full remaining order
  value in `valueLost`. Orders wholly after `to` are excluded from shipment totals.
  Both policies use the same frozen
  initial snapshot. Setup precomputes both default policies; their cached results
  follow the baseline input hash. A custom range requires a cold calculation.
  Daily money is rounded; sum may differ from totals by cents. Display counts
  round independently, so aggregate using expected companions where present.
  Recommended uses the configured materiality and accepts actions only if the
  complete remaining horizon preserves basket volume; no automatic trade-off
  permits fewer baskets than the none policy.

## Errors

All application errors and unknown routes are JSON with `error` and `message` and
appropriate HTTP status. Server authentication can return its own 401 challenge.
Examples: `invalid-parameters`, `unsupported-date`, `invalid-type`, `not-found`,
`stale-plan`, `setup-in-progress`. Unknown routes return JSON 404, not an empty body.
