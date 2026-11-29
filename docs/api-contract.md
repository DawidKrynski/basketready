# BasketReady REST API contract (v1)

Base path: `/api/basketready/v1`, basic auth, JSON. All dates `YYYY-MM-DD`. Money in USD as numbers with 2 decimals. Every endpoint accepts an optional `asOf` query parameter (business date); default is `BasketReady.Clock.Today()` (2026-12-11 in the demo).

Already implemented: `GET /lots/next`, `GET /lots`, `GET /summary`.

## GET /pack-plan

Query: `asOf`, `horizonDays` (default 7).

Answers Sam's Monday question: how many baskets of each type can be packed today and in the horizon, what blocks the rest, and what it costs.

```json
{
  "asOf": "2026-12-11",
  "horizonDays": 7,
  "planVersion": "c3f1...",
  "totals": {
    "ordersDue": 412, "ordersPackable": 301,
    "basketsDue": 5200, "basketsPackableNow": 3810, "basketsPackableInHorizon": 4620,
    "valueDue": 182340.00, "valueAtRisk": 31250.50
  },
  "baskets": [
    {
      "productId": "PROD001", "name": "Classic Holiday Crunch Basket",
      "basketsDue": 640, "packableNow": 410, "packableInHorizon": 590, "shortfall": 50,
      "valueAtRisk": 2150.00,
      "bottleneck": {
        "componentId": "PART004", "name": "Gingerbread Cookies",
        "reason": "late-inbound",
        "detail": "PO 216a... from Golden Oven due 2026-12-14, supplier delivers 36% of lines late"
      },
      "components": [
        {"componentId": "PART004", "qtyPerBasket": 1, "eligibleNow": 410, "inboundInHorizon": 180,
         "excluded": [{"reason": "expires within 21 days", "qty": 320}, {"reason": "humidity hold", "qty": 0}]}
      ]
    }
  ],
  "blockers": [
    {
      "issueUid": "BR-BLK-PART004-20261211", "status": "workflow",
      "type": "component-shortage", "title": "Gingerbread Cookies short for 3 basket types",
      "componentId": "PART004", "affectedBaskets": ["PROD001", "PROD004", "PROD007"],
      "affectedOrders": 37, "valueAtRisk": 8420.00,
      "options": [
        {"option": "A", "name": "Expedite PO from Golden Oven", "description": "...",
         "costImpact": 640.00, "savedValue": 8420.00, "savedBaskets": 180, "recommended": true},
        {"option": "B", "name": "Substitute with Spiced Shortbread", "description": "...",
         "costImpact": 210.00, "savedValue": 6100.00, "savedBaskets": 130, "recommended": false},
        {"option": "C", "name": "Re-sequence packing to high value orders", "description": "...",
         "costImpact": 0.00, "savedValue": 3900.00, "savedBaskets": 0, "recommended": false}
      ]
    }
  ]
}
```

Rules:
- `basketsDue`: open sales order line quantity (ordered minus shipped) of basket products whose requested (or committed) ship date is on or before `asOf + horizonDays`, including overdue lines.
- A component lot is eligible for packing on day D if it is not expired, has more than 21 days of shelf life left on D (day 21 is excluded), has available quantity (quantity minus quantityReserved), and is not on humidity hold.
- Allocation is FEFO per component and by order priority (overdue first, then earliest requested ship date, then highest order value) across all basket types that share a component.
- Inbound stock counts from its risk adjusted arrival date: ETA plus the supplier's observed average delay (from the Task 1 cube), never earlier than ETA.
- `planVersion` is a stable hash of the inputs (inventory incl. reservations, open order lines, open inbound, holds, asOf, horizon). It changes whenever any input changes.

## GET /blockers/{issueUid}

The same blocker object as in `/pack-plan`, plus `rootCause`, `impact`, `affectedOrderList` (top 50 by value: orderId, customer, basket, qty, requestedShipDate, value).

Native navigation limitation: v1 does not return the numeric SCO issue ID or
Interoperability session ID. The UI can open the Management Portal and message
viewer with the issue UID as lookup context, but cannot construct a verified
direct link to that analysis's Visual Trace. Exact record/trace links require
the backend to expose those identifiers or resolved same-origin portal URLs.
Do not derive a session ID from an issue UID or use a fabricated trace link.

## POST /blockers/{issueUid}/decide

Body: `{"option": "A", "planVersion": "c3f1...", "comment": "optional"}`.

- Completes the SCO issue workflow with the selected option (`/scbi/v1/completeissueworkflow`) and applies the side effect of the option (reservations, expedite flag on the PO, substitution, re-sequencing, hold release).
- Writes reservations (lot, qty, sales order line) and raises `ProductInventory.quantityReserved` accordingly, in one transaction.
- Idempotent: repeating the same decision returns the same result with `"replayed": true` and changes nothing.
- `409` with `{"error": "stale-plan", "currentPlanVersion": "..."}` when `planVersion` does not match the current plan. `400` for an option that the issue does not offer. `404` for an unknown issue.
- Response: `{"issueUid", "option", "status": "closed", "reservations": n, "pickListLines": n, "planVersion": "<new>", "replayed": false}`.

## GET /pick-list

Query: `asOf`. Lines to pack today: `{"lines": [{"lotUid", "lotNumber", "componentId", "componentName", "qty", "zone", "basketProductId", "salesOrderId", "salesOrderLineId"}], "planVersion"}`. Ordered by zone then component.

## GET /graph

Query: `componentId` or `issueUid`. Blast radius for the UI:
`{"nodes": [{"id", "type": "shipment"|"component"|"basket"|"order"|"value", "label", "value"}], "edges": [{"from", "to", "label"}], "valueAtRisk"}`. Shipment -> component -> baskets -> orders (top 20 plus one aggregated "N more" node) -> value.

## GET /simulate

Query: `from` (default asOf), `to` (default 2026-12-24), `policy` = `none` | `recommended`. Day by day replay of the horizon: `{"policy", "days": [{"date", "basketsPacked", "ordersShippedOnTime", "ordersLate", "valueShippedOnTime", "valueLost"}], "totals": {...}}`. `recommended` applies the recommended option of each blocker on the day it appears.

## Errors

Always JSON: `{"error": "<code>", "message": "<human text>"}` with the proper HTTP status.


## Engine clarifications

- The horizon includes both endpoints and accepts integers 0..31. Missing ship
  dates cannot be scheduled and are excluded. Only actual shipped quantities
  reduce open demand. `ordersPackable` means all included lines allocated in the
  horizon; `valueAtRisk` is unallocated sales value, not an on-time guarantee.
- `packableNow` includes complete baskets already committed by application
  reservations. Pick lists include those reservations and additional unreserved
  physical picks, but never expected receipt pseudo-lots.
- Component and reused native humidity blockers overlap. Do not sum their values.
  Humidity blockers can also carry `relatedComponentIds`. Closed blockers may
  disappear when they no longer constrain demand. `type` can be
  `component-shortage`, `late-inbound`, or `humidity-hold`.
- Option savings come from re-running shared allocation; a re-sequence may have
  negative `savedBaskets` or `savedValue`. A zero-cost option can retain the
  current due-date sequence. At most one expedite PO is offered per blocker,
  selected by net recovered value.
- Decisions use the date/horizon of the last evaluated blocker. A different
  client's context can invalidate that version. Native workflow startup can
  return 409 `workflow-not-ready`; another pending decision returns 409
  `decision-in-progress`. Recurring shortages reopen the same Issue; earlier
  decision receipts remain replayable after a later decision. A workflow transport timeout returns 503
  `workflow-submit-pending` or `decision-pending`; retry the identical request.
- Simulation accepts dates only in 2026-12-11..2026-12-24. It uses a frozen initial
  snapshot, so real decisions do not contaminate the comparison. Totals add
  `decisionCost` and `netValue`. Daily late counts count completed late orders
  and, on the final day, still incomplete orders, each only once. Lost value is
  whole-order sales value for those orders, not merely unfilled components.
  See [the model](engine.md) for assumptions and limits.
