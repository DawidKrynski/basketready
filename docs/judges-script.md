# Five-minute judge walkthrough

Start the repository's Docker stack and run `bash scripts/wait-ready.sh` as shown
in the [README](../README.md). Open
[Monday Pack Plan](http://127.0.0.1:52773/basketready/index.html), adjusting the port
if configured differently. Sign in with the local demo account from the README.
The checked-in static bundle is installed by setup; Node is not needed in SCO.

This path follows the shipped screen and source contracts. It was reviewed
statically and covered by lightweight unit tests during the current audit.
A fresh SCO installation and browser walkthrough were not run during that audit.
Do not treat old screenshots or synthetic fixtures as current warehouse totals.

## 0:00-0:45 - What can Sam pack on Monday?

Read the heading: Monday, December 14 is the plan date; Friday, December 11 is the
source snapshot. Show packable baskets, this week's demand and the three money
exposures. Explain that existing stock loss is at cost, unnecessary purchases are
cash commitments, and late-order exposure is sales value. They are not additive.

Show a basket's shortfall and expand **Why this basket is short**. Shared components
are allocated once. Receipts expected later are planning supply, not today's picks.

## 0:45-2:00 - Turn a cause into a decision

Open an available row under **Decisions to review**. Read **What needs attention**,
**Where the impact lands**, the alternatives, their costs and recovered value.
A recommendation compares the shared plan, including other baskets that consume
the same component. Approved replacements use their own BOM quantities.

For humidity, explain that outdoor weather is an inspection proxy. Held stock
requires an inspection/dry-zone workflow; a financial recommendation does not
certify food quality. Promotion and donation still require operational acceptance.

On a disposable demo, choose **Decide** once. This writes a native SCO action,
then refreshes the plan. Expected receipts cannot create physical reservations.
If the response is uncertain or the refresh fails, the screen requires a fresh
plan read before another action, including after closing and reopening the panel.
A conflict requires reviewing current options and choosing again.

Completed decisions may disappear. A fresh demo may have different open decisions
from the screenshots. Repeating setup preserves decisions; do not reset an
instance containing work you need to keep.

## 2:00-2:45 - Hand the warehouse a usable pick list

Open **Today's pick list**. Show lot, quantity, basket, sales order and storage zone.
Checkmarks are temporary annotations. Printing does not consume stock.

Open **Lot lookup**, enter PART004 and choose **Find eligible lot**. Read the
exclusion reasons. The API and planner use the same inventory projection:
reservations and recorded dispositions reduce availability, humidity holds block
ambient stock, and exactly 21 days of shelf life is insufficient. If no eligible
lot remains, show that result instead of promising unavailable stock.

## 2:45-3:30 - Explain the policy comparison

Return to **Pack plan** and read **Christmas outlook**. It compares a frozen
baseline under no actions and the recommended policy, through the dates shown.
It is not a replay of the current user's sequence of decisions or accounting profit.

Real orders consume forecast within each product/location bucket even when an
order's date falls after the displayed simulation window. Only a complete real
order earns on-time sales value. An order with an unfilled later line cannot be
presented as a complete shipment merely because the window ends earlier.

## 3:30-4:30 - Show the required native SCO features

Open **Open native IRIS BI dashboard** from the screen footer:

- **Supplier delivery lines on time (%)**: delivered shipment lines compared with
  the requested PO-line date, then PO date, then shipment date. Same-day arrivals
  count as on time. This is not a percentage of complete purchase orders.
- **Booked revenue by product**: booked sales-line value, not recognized revenue.
- **On-hand quantity expiring within 21 days (%)**, late orders and humidity
  use the shared business clock and native BI pivots.

The native Business KPI can round a percentage up while the dashboard calculated
measure displays two decimals. Do not copy old measured values into this walkthrough
without rerunning the runtime checks on the actual instance.

## 4:30-5:00 - Leave a traceable result

From the decision detail, use the native SQL and Visual Trace links. The detail
shows the issue UID; use it to inspect the corresponding `SC_Data.Issue` and
analysis. The links open native tools, not a preselected record.

Finish with the refreshed plan, the [engine assumptions](engine.md),
[API contract](api-contract.md) and [contest audit](../KONKURS_AUDIT.md).
The demonstration's outcome is a specific decision and its updated plan,
not the sum of overlapping estimated savings.
