# The Monday model

The snapshot is **2026-12-11**; planning starts **2026-12-14**. Both dates are
configurable through `Clock.SnapshotDate()` and `Clock.Today()`. `asOf` changes
only the requested plan. The default plan spans today plus seven days; the
headline week spans seven dates. Waste and buying look through **2027-01-31**.

Demand combines unshipped open sales lines and `SC_Data.DemandPlan`. Within each
product/location/bucket, subtract orders from forecast, floor at zero, then spread
the remainder evenly across bucket days. Only days inside the horizon count.
Real orders have priority and whole baskets; forecast uses fractional expected
baskets and never creates reservations or shipments. All CrunchCo sales originate
at its single warehouse. Real basket value is line value/quantity; forecast value
uses quantity-weighted sales-line prices. These are sales values, not margins.

Shared FEFO allocates every basket's components atomically. Eligibility requires
`expiration day - packing day > 21`: day 21, unknown expiry and humidity holds
are excluded. Risk-adjusted inbound is ETA plus rounded-up mean positive supplier
delay; arrivals on/before the plan date count as planning supply, never physical
picks. Assumed inbound life is **90 days from modeled receipt**, since receipt
expiry is missing. Overdue expected receipts are modeled as arriving today.

Waste projection consumes daily demand, placing overdue orders on day one and
crediting reserved baskets once. Remaining units become unusable on
`expiration day - 21`; only losses inside the horizon count. Cost is
`SUM(PO line value)/SUM(PO line quantity)` across open and historical positive
quantities with known value, in USD. Unknown-cost units are separate. Options:

- A: pull up to six days of demand forward with a persistent component priority;
  report the reduction in total inventory loss, including other ingredients.
- B: short-dated promotion recovers **50% of cost**, less **$0.02/unit** handling.
- C: donation recovers an assumed **10% of cost** plus **$0.02/unit** avoided
  disposal, less handling. Eligibility and deduction value require human review.
- D: write off, with zero recovery. Expired/held food has no promotion/donation
  recovery. B/C/D append native `PackDisposition` records; packing and lot APIs
  subtract them while retaining raw inventory history.

Buying covers potential component demand even if another ingredient is short,
using eligible on-hand then earlier inbound. Excess is against **known demand**;
post-January demand is unknown. A postpones to first need or February 1, preserving
later receipt dates; it sets native requested dates and records accepted modeled
arrival. B reduces native quantities/value and closes fully reduced lines. A/B
set `changeOrderDate`; C records review while leaving exposure visible. No supplier
cancellation fee is assumed. Deferred cash is not profit; saved cash and avoided
expiry loss overlap. With 90-day receipt life, most future expiry is outside the
horizon and cannot honestly be called proven waste.

Shortage options re-run shared allocation. Expedite assumes **$75/PO + $0.15/unit**
and **one-day** lead time; native alternate approval **$0.10/unit**; inspection
**$0.02/unit**. Humidity release requires inspection: outdoor replay is a proxy.
All rates are insert-only `PackAssumption` settings. Recommendations maximize
estimated net value. Headline risk adds unallocated sales value and inventory
loss, keeping purchase cash separate. Decision impacts overlap; do not sum them.

Native Issues, BPL scenarios and workflow guard every decision with an input hash.
Native effects, physical real-order reservations and replay receipts commit
atomically. `Setup.Run()` imports once and preserves operations;
`Setup.ResetDemo()` explicitly restores fixtures and the frozen baseline. Normal
refresh precomputes the default plan; changed inputs invalidate its hash. A new
context may need a cold calculation. See [the API](api-contract.md) for errors.

Setup precomputes both December 14-January 31 simulations from the same frozen
snapshot, avoiding a long HTTP request; their cache follows the baseline hash. Recommended
re-evaluates waste/buying after each earlier choice, then positive-net shortage
actions daily. Supply is received/consumed once. Only complete real orders earn
on-time sales; late/incomplete orders lose their entire sales value. Totals show
purchase cash, recovery, disposed cost, expiry loss and action costs separately.
`netValue = on-time sales + recovery - action costs - expiry loss - disposed cost`:
a scenario comparison, **not accounting profit**. Cash savings remain separate.
No labor limits, transfers, partial-order revenue or later demand are assumed.
