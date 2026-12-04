# Monday planning rules

Snapshot: **2026-12-11**. Default plan: **2026-12-14**. Both come from
`BasketReady.Clock`; `asOf` changes only the requested plan. The plan covers today
plus seven days; the headline week contains seven dates. Waste, buying and the
simulation look through **2027-01-31**. Later demand is unknown.

Demand combines open, unshipped sales lines with SCO DemandPlan buckets. Subtract
orders in each product/location/bucket from forecast, floor at zero, and spread
the remainder over bucket days. Orders take priority. Shared FEFO consumes every
recipe atomically. Real baskets and physical actions use whole quantities;
forecast stays fractional internally and never creates reservations. API counts
are nearest integers; documented `expected*` companions preserve expectations.
Money is rounded to cents only at the presentation/economic boundary.
Approved alternates use the replacement BOM's units per basket, including when
multiple requirements merge into one component. Shortages, release candidates,
receipts and explanatory graphs are scoped to the warehouses with unmet demand;
remote stock is not a transfer and cannot hide a local shortage.

Shelf life must exceed 21 days on the packing date; exactly 21, missing expiry
and humidity holds are excluded. Receipt date is ETA plus rounded-up mean positive
supplier delay, clamped to today for overdue receipts. Expected receipts are
planning supply, never physical picks. Missing inbound shelf life is assumed to
be **90 days from receipt**. Lot cost is quantity-weighted PO-line value across
historical and open purchases; basket sales value comes from sales lines.
The next-lot API and planner share the same inventory projection: reservations
and recorded dispositions reduce available stock once; active humidity holds
exclude ambient sensitive stock until inspection/release. Future holds are not
retroactive, and stock already in a dry room is protected.
Missing component sensitivity is conservatively treated as sensitive until
explicitly classified.

Daily waste projection carries unfilled demand forward and records stock unused
when it crosses the 21-day boundary. Waste actions also protect ingredient demand
independently of other shortages, including stock usable after inspection. B/C/D
remove only the floor of the unused, unprotected lot quantity. A pulls up to six
days of demand forward. B assumes **50% of cost** recovery; C assumes **10% of
cost plus $0.02/unit** avoided disposal; both cost **$0.02/unit** handling. D has
zero recovery. Expired or held food has no promotion/donation value. Native
PackDisposition rows preserve raw inventory history. Store acceptance and food
bank eligibility remain human decisions.

Buying covers each ingredient's potential demand, including overdue backlog,
using on-hand and then earlier receipts. Retained PO quantities round up. Each
supplier/component has one Issue, referencing the earliest affected PO and
listing every receipt/PO line. A postpones each PO's listed component lines to
first need (or February 1), preserving later arrivals and unrelated components.
B reduces every listed line, updates native values/statuses and `changeOrderDate`.
C records review of the group. No cancellation fee is assumed. Cash saved is not
profit; potential future expiry savings are not added to it.

Shortages solved by the same expedited PO become one decision with alternatives
and benefit evaluated once for the shared plan. Its exposure is the union of
affected sales lines, independent of the top-50 detail limit. Graphs preserve
component-to-warehouse relationships and include every related component and
receipt line, without adding unrelated orders from another warehouse.
Expedite costs **$75/PO plus
$0.15/unit**, with **one-day** lead time; alternate approval costs **$0.10/unit**;
inspection costs **$0.02/unit**. A recommendation must preserve the full horizon
basket count. Volume-reducing alternatives have an explicit trade-off and require
a manual choice. Each recommendation explains recovery, cost and net dollars.

All decisions rank by recommended net dollars. The engine materiality default is
**$250**, configured through insert-only PackAssumption `decisionMateriality`.
The demo fixture sets **$8,500**: its many suppliers yield 62 material buying groups
at $250, incompatible with fewer than 25 total decisions. This higher demo setting
is explicit, adjustable, and does not change headline exposures. `/pack-plan`
shows ten decisions and full counts; `/decisions` pages all material decisions.
Reviewed and sub-threshold groups remain represented in exposure, not open tasks.
Decision benefits can overlap and must not be summed.

Headline money has separate meanings: existing stock loss at cost, unneeded open
purchase cash, and sales value of complete real orders missing their due date.
There is no combined dollar-risk total. Forecast sales and future inbound losses
are not folded into those fields. See [the contract](api-contract.md).

Native Issues, BPL scenarios and workflow validate an input hash. Native effects,
real-order reservations and retry receipts commit atomically. SCO 1.7.3 can reject
WorkflowActionStatus despite SQL showing a triggered workflow; the guarded
fallback closes the native Issue only for the exact analysis and selected option,
inside that same transaction. `Setup.Run()` keeps
operational state; only `ResetDemo()` restores fixtures. Default plans and both
simulation policies are cached by input version. Warm plan reads target one second.
Simulation re-evaluates actions after earlier choices, applies the same threshold,
and checks the full remaining horizon before acting. Receipts and consumption
count once; only complete real orders earn on-time sales. Its
`netValue = on-time sales + recovery - action costs - expiry loss - disposed cost`
is a scenario comparison, not accounting profit. Cash savings stay separate.
There are no labor limits, transfers, partial-order revenue or post-January demand.
For a shortened simulation window, later real orders still consume the forecast
of their product/location bucket. All open lines of a due real order are required
for completion, including lines beyond the window. An incomplete due order is
reported as late at the window end with its full remaining sales value; orders
entirely after the window are excluded.
