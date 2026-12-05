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

## Historical native BI verification

The following native BI measurements are from November 29, before the current
pack-plan integration. They are retained as a verification reference, not current
inventory or decision promises. Re-measure them after stock, holds or reservations
change. Historical verification used port 52782; the README uses 52773.
The local demo account is `SuperUser` / `SYS`. Default business date: 2026-12-11.
These numbers were measured on SCO CE 2026.1-1.7.3, Linux amd64, on 2026-11-29.
HTTP, pivot execution, SQL comparisons and workflow completion were tested.
Visual click-through remains to be checked: the browser automation host was
unavailable. Link names below are in the README; widget titles are from the
imported and executed dashboard definition.

### Historical warehouse snapshot

Click **BasketReady Warehouse** in the README. Sign in if prompted. The title
is **BasketReady Warehouse - business snapshot 2026-12-11**.
Read these widgets:

| Widget | Expected result |
| --- | --- |
| On-hand quantity expiring within 21 days (%) | 56.73%, from 69,660 / 122,783 units |
| Late sales orders | 1,156 |
| Booked revenue by product | Eight products, USD 361,968.39 total |
| Latest warehouse humidity (%) | 50% at the business snapshot |
| Daily peak humidity (%) | December 14 and 15 reach 92% |

Say: "This is the December 11 snapshot. The 92% alerts are part of the future
replay scenario, not today's measured weather. Revenue is booked line value."
The SCO percentage Business KPI returns 57% for expiring stock because SCO
rounds up; the dashboard calculated measure retains two decimals.

### Historical supplier rates (task 1)

Read **Supplier delivery lines on time (%)**. The denominator counts delivered
shipment lines with PO/PO-line references, not entire orders.

| Supplier | On time / delivered | Dashboard % | SCO Business KPI % |
| --- | --- | --- | --- |
| Cocoa Ridge Chocolatiers | 385 / 427 | 90.16 | 91 |
| Golden Oven Bakery | 296 / 462 | 64.07 | 65 |
| Harvest Hollow Nut Co. | 364 / 392 | 92.86 | 93 |
| North Pole Confections | 460 / 489 | 94.07 | 95 |
| Prairie Crunch Snacks | 252 / 414 | 60.87 | 61 |
| Ribbon & Box Packaging | 409 / 418 | 97.85 | 98 |

Say: "Prairie Crunch and Golden Oven are where I start. A delivery on its
requested calendar day is on time, even if it arrives late in the evening."

### Historical eligible lot (task 2)

Return to the README and click **next lot for PART004**. The JSON returns:

- `uid`: `7c6c1fec-05e8-4c04-864c-c1be8d6d942e`
- `expirationDate`: `2027-01-04`
- `available`: `93`

Click **all lots** in the README to inspect `eligible` and `reason` on the older
lots. Day 21 is excluded; the selected lot has 24 calendar days remaining.
Availability subtracts reservations. A valid query with no eligible lot returns
404; invalid item/date/threshold/location returns JSON 400.

Say: "This is a packing rule backed by SCO inventory. It skips stock that
would expire within the next three weeks, rather than choosing it just because
it expires first."

### Native humidity workflow alternative (task 3)

Click **humidity issues** in the README. On a fresh demo there are two rows,
for `HD-LOC-WARE-001-20261214` and `HD-LOC-WARE-001-20261215`. Their `uid` values
are generated for each installation and are not fixed in this script.
Open `/api/SC/scdata/v1/issues/<uid>` for either row. Read `latestAnalysis`:

- Status is `workflow` before a decision.
- Option A: **Move sensitive lots to the dry zone and inspect**, USD 531.74.
- Option B: **Monitor only**, USD 0.
- Exposure: 26,587 sensitive on-hand units. Stock value is unknown in the input,
  so the estimate is handling cost at USD 0.02 per unit, not inventory value.

Say: "The polling service sends weather through a Business Process and DTL.
A daily SCO object feeds a Business KPI; its issue runs an analysis BPL and waits
on a native workflow task. Choosing A records the decision; staff move the stock."

As an alternative to the current decision button, the native REST action below
can complete a pending issue copied from the response. This is a real write to
the disposable demo:

```bash
export BR_BASE_URL=http://127.0.0.1:52773
read -r -p 'Pending issue uid: ' ISSUE_UID
curl --fail-with-body --user SuperUser:SYS \
  --header 'Content-Type: application/json' \
  --data '{"selectedOption":"A","comment":"Dry-zone handling and inspection selected."}' \
  "$BR_BASE_URL/api/SC/scbi/v1/completeissueworkflow/$ISSUE_UID"
```

Reload its detail URL until `status` is `closed` and
`latestAnalysis.actionTaken` is `A` (normally within seconds). The smoke suite
already completes one workflow; choose the other pending row if it has run.
Setup repetition does not reopen a completed issue. Use a fresh demo container
when you need both pending choices again.

### Native dashboard implementation (task 4)

Click **BasketReady Warehouse** again. Point out that the six widgets are native
IRIS BI pivots over SCO data, with an application-owned refresh task each minute.
For implementation evidence, open the files linked in the README task table.
There is no external dashboard client required.

## Refresh verification after data changes

Re-measure stock availability, expiring percentage, humidity exposure, handling
cost and issue state if reservations or holds change. Re-measure packable baskets,
shortfall, value at risk and simulation results; contract examples are placeholders.
Supplier rates and booked revenue stay stable only if their source orders and
shipments stay unchanged. Rerun the smoke suite before presenting current totals.

## Four reproducible disruption demonstrations

These are **synthetic input snapshots**, separate from the installed CrunchCo
inventory. Product names and primary recipes match the supplied catalogue;
orders, customers, quantities, prices and disruptions are invented. The optional
shortbread substitution is a demonstration assumption requiring label and
customer acceptance. All quantities are EACH and all amounts are USD.
The business date is fixed at December 11, 2026, with an inclusive seven-day
lookahead ending December 18. No system date or network fetch changes the result.

Print the four calculated summaries, or inspect a specific input and its choices:

```bash
python scripts/demo-scenarios.py
python scripts/demo-scenarios.py --scenario supplier-outage --full
python scripts/demo-scenarios.py --scenario stockouts --input
```

The command computes results using the same Python allocation engine as the
application and checks independently specified totals. It prints JSON only;
it does not load a database, reserve inventory or apply a decision. `--full`
includes calculated public choices. The raw fixture files can be reviewed in
[data/scenarios](../data/scenarios); `scenario(name)` regenerates them exactly.
These checks validate the engine offline, not an installed IRIS or browser flow.

| Scenario | Baskets due | Ready now | Packable by Dec 18 | Unfilled basket value |
| --- | ---: | ---: | ---: | ---: |
| `holiday-peak` | 960 | 700 | 960 | USD 0 |
| `supplier-outage` | 260 | 160 | 160 | USD 3,600 |
| `demand-spike` | 500 | 320 | 320 | USD 9,900 |
| `stockouts` | 260 | 30 | 30 | USD 9,100 |

"Packable by Dec 18" is horizon capacity, not a promise that every requested
shipping date is met. "Unfilled basket value" is the engine's partial basket
shortfall value, not recognized revenue, waste cost or whole-order late value.
Do not add those economic measures together.

1. **Holiday peak:** twelve store orders need 960 baskets. Of 720 local wrap
   sets, 20 are reserved; the other 700 can be used immediately. A receipt of
   260 on December 14 removes the horizon shortfall. Show that neither reserved
   units nor an early use of the receipt contribute to the pick list.
2. **Supplier outage:** 100 gingerbread packs are delayed ten days from December
   12 to December 22. Only 20 of the 120 cookie baskets can use current stock.
   The approved-shortbread scenario recovers 100 baskets and USD 3,600 of
   unfilled basket value. Its recipe needs two shortbread tins per cookie basket
   because the original recipe already contains one. Expediting is a request
   requiring supplier confirmation, not evidence that the outage has ended.
3. **Demand spike:** a corporate promotion raises chocolate orders from the
   forecast 60 to 300. Those orders consume the forecast, so total demand is
   500, not 560. Current truffles cover 120 chocolate baskets. Advancing the
   outstanding 360 truffle boxes from December 20 recovers another 180 baskets
   and USD 9,900 within the horizon, with an explicit expedite cost.
4. **Stockouts:** the ledger includes 600 expired wrap sets, 400 at the excluded
   day-21 boundary, 200 without expiry, 70 on humidity hold, 300 at another site,
   and 20 reserved. Only 30 are usable locally. Inspection and release can add
   70, reaching 100 baskets; it cannot silently transfer the remote 300 or make
   expired stock eligible. Review the shortage even when global stock is high.

`tests/test_demo_scenarios.py` checks the table, exact fixture regeneration,
recipe and catalogue references, physical supply conservation, forecast
consumption, receipt dates and the counterfactual choice quantities above.
For larger offline cases, `basketready.demo.stress_snapshot(orders=1000,
lots_per_component=8, seed=1729)` produces repeatable fragmented stock, holds,
reservations, overdue orders, receipts and a small net forecast. It uses a local
random stream and does not change the process's shared random state.
