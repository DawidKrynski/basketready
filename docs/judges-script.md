# Five-minute judge walkthrough

For a quick preview, open the [browser replay](https://dawidkrynski.github.io/basketready/)
or extract the [ZIP](https://github.com/DawidKrynski/basketready/archive/refs/heads/main.zip)
and open `web/replay/index.html`. Switch the inspection outcome, then check
PART004 and filter the picks by zone. The replay shows two saved states from
the workflow below. It aggregates pick quantities by zone, component and lot,
shortens lot IDs to eight characters and omits customer and order identifiers.
It does not connect to a server. To reproduce the results with real SCO calls,
start the repository's Docker stack and run `bash scripts/wait-ready.sh` as shown
in the [README](../README.md). Open
[Monday Pack Plan](http://127.0.0.1:52773/basketready/index.html), adjusting the port
if configured differently. Sign in with the local demo account from the README.
The checked-in static bundle is installed by setup; Node is not needed in SCO.

The numbers below come from a fresh SCO CE 2026.1-1.7.3 installation with
the supplied replay. Use the actual numbers on screen if decisions already exist.

## 0:00-0:45 - What can Sam pack on Monday?

Read the heading: Monday, December 14 is the plan date; Friday, December 11 is the
source snapshot. Show packable baskets, this week's demand and the three money
exposures. Explain that existing stock loss is at cost, unnecessary purchases are
cash commitments, and late-order exposure is sales value. They are not additive.

Expand **Classic Holiday Cookie Basket** and check the gingerbread shortage. Shared components
are allocated once. Receipts expected later are planning supply, not today's picks.

## 0:45-2:00 - Turn a cause into a decision

Choose **Review action**. The shortcut highlights the recommended action
with the largest estimated basket gain. The full queue ranks by estimated net
benefit in dollars. Filter by **Shortage** to see a delivery decision below the
first ten, or **Humidity** to distinguish the two daily alerts by date.

Open the December 14 alert. Outdoor humidity prompts inspection. Only release
lots that pass an indoor inspection. On a disposable demo, assume the check
passed and choose **Decide A**. This commits the native SCO action and refreshes
the plan. Compare the receipt with the previous plan.

| Measure | Before | After |
| --- | ---: | ---: |
| Ready today, including forecast | 109 | 266 |
| Baskets covered through December 21 | 482 | 789 |
| Store orders fully covered by December 21 | 63 of 123 | 123 of 123 |
| Unfilled demand value through December 21 | $36,739.26 | $22,040.35 |

The action recovered an estimated 307 baskets by December 21. The change in
today's readiness is smaller. Some demand is covered by later receipts. A covered
order can still be late. The longer projection includes displacement of future demand.

Completed decisions may disappear. A fresh demo may have different open decisions
from the screenshots. Repeating setup preserves decisions; do not reset an
instance containing work you need to keep.

## 2:00-2:45 - Hand the warehouse a usable pick list

Open **Today's pick list**. Filter by zone and component. Show the physical lot and quantity.
Checkmarks are temporary annotations. Printing does not consume stock.

Open **Lot lookup**, enter PART004 and choose **Find eligible lot**. Read the
exclusion reasons. The API and planner use the same inventory projection:
reservations and recorded dispositions reduce availability, humidity holds block
ambient stock, and exactly 21 days of shelf life is insufficient. If no eligible
lot remains, show that result instead of promising unavailable stock.

## 2:45-3:30 - Explain the policy comparison

Return to **Pack plan** and read **Packing outlook**. Move the date slider. It compares a frozen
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

Open a remaining decision and use the native SQL and Visual Trace links. The detail
shows the issue UID; use it to inspect the corresponding `SC_Data.Issue` and
analysis. The links open native tools, not a preselected record.

Finish with the refreshed plan, the [engine assumptions](engine.md),
[API contract](api-contract.md).
The demonstration's outcome is a specific decision and its updated plan,
not the sum of overlapping estimated savings.

## Native BI cross-check

At the default Monday business date the [dashboard](img/warehouse.png) reports
73,117 out of 122,783 units expiring within 21 days, 1,171 late sales orders
and $361,968.39 of booked sales lines. The replay peaks at 92% humidity.
Prairie Crunch Snacks delivered 252 of 414 lines on time (60.87%).
These are warehouse-wide measures. The packing plan has a shorter demand window.
The smoke test checks the six pivots and compares the underlying counts to SQL.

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
