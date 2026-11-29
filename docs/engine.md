# Packing decisions

Sam can see a shared packing plan, inspect a native SCO Issue, choose a costed
option and get a lot-level pick list. The planner allocates whole baskets across
all products, so the same cookies cannot satisfy two different orders. The
business date is BasketReady.Clock; the default is December 11, 2026.

Open basket demand is ordered quantity less actually shipped quantity. Requested
line ship date, requested order ship date, then committed order ship date decide
inclusion. Overdue lines remain demand. Allocation uses overdue first, due day,
highest order value, then stable ids. Components use FEFO, including timestamps.
Missing expiration, nonpositive availability, expiry within 21 days (including
exactly day 21), and humidity holds exclude a lot. Multi-component baskets are
allocated atomically. Already reserved complete baskets count as committed;
they are not consumed twice and are not presented as actual shipments.

The horizon includes today and its final day. The engine walks each day, consumes
shared stock and only then adds later feasible baskets. A lot that expires while
waiting for another component cannot be used. Open inbound is remaining PO
quantity, subtracting actual receipts and avoiding double counting shipment lines.
ETA plus the ceiling of observed average positive supplier delay sets arrival.
This uses the same delivered-line/due-date calculation as BRSupplierDelivery;
unknown history adds zero delay. Inbound shelf life is an explicit 90-day
assumption because source receipts have no expiration date. Expected receipts
are planning supply, not inventory rows, and cannot appear on today's pick list.

Dock and ambient moisture-sensitive lots are held from the first replay humidity
breach until inspection and dry-room handling. Future weather does not exclude
stock packed before that day. The weather is synthetic and an outdoor proxy,
not a warehouse sensor or food-safety determination. Native humidity Issues are
reused alongside deterministic component Issues. Their impacts overlap: do not
sum blocker values. The total at risk is unallocated basket sales value at the
horizon, not gross margin, damages, or a promise of on-time delivery.

Options re-run the full shared allocation. Saved value is the difference in total
at-risk value; saved baskets can be negative for a re-sequence. The recommendation
maximizes recovered revenue less estimated action cost. Keeping the due-date
sequence is a zero-cost, zero-recovery alternative. An expedite changes a native
PO-linked PackExpedite record. An alternate creates an explicit policy from native
BOM rows. Inspection releases holds and moves lot metadata to the dry room.
Costs and receipt assumptions are configurable SC_Data.PackAssumption rows;
[data/extensions](../data/extensions/README.md) explains all synthetic inputs.

Each Issue has a real BPL analysis and Ens workflow. API decisions persist a
pending request, then submit SCO completeissueworkflow. The resumed BPL checks
the input hash again and commits policies, reservations, native quantityReserved,
and completion together. A failed transaction leaves stock unchanged. The HTTP
caller waits for the committed result. A transport timeout returns 503 and an
identical retry reconciles the durable request. Replay receipts are keyed by issue, option
and input version and survive later decisions. A recurring shortage reopens the
same native Issue. Other versions get 409. External writers must honor ordinary
IRIS object locking; the application serializes its own refreshes and decisions.

Simulation uses an immutable pre-decision snapshot captured during setup. Both
policies start with the same stock and demand. Each day receives supply once,
allocates up to seven days ahead, consumes physical units and ships only complete
orders. Recommended policy repeatedly re-evaluates positive-net options; it does
not add overlapping savings. A completed order counts once, on its completion
day. A late or still-incomplete order loses its entire sales value in this
holiday-window model, including its partial packs. Unfinished orders are counted
once on the last day. Costs are separate; netValue subtracts decisionCost from
on-time sales. These are deterministic planning scenarios, not a sales forecast.

Limits: one warehouse, no labor/capacity constraint, whole baskets, no transfer
lead times, no partial-order shipment credit, and no physical receipt generated
by an expedite. Supplier acceptance and inspection are human assertions at the
point of decision. The default 7-day plan need not have five distinct component
blockers; no extra shortage is fabricated to fill a ranking.
