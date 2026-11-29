# Five-minute judge walkthrough

Use the links in the README, with host port 52773 by default. Verification used
52782; substitute your port throughout. Run `bash scripts/wait-ready.sh` first.
The local demo account is `SuperUser` / `SYS`. Default business date: 2026-12-11.
These numbers were measured on SCO CE 2026.1-1.7.3, Linux amd64, on 2026-11-29.
HTTP, pivot execution, SQL comparisons and workflow completion were tested.
Visual click-through remains to be checked: the browser automation host was
unavailable. Link names below are in the README; widget titles are from the
imported and executed dashboard definition.

## 0:00-0:45 - Start with the warehouse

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

## 0:45-1:35 - Which suppliers need a call? (task 1)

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

## 1:35-2:20 - Pick the oldest usable lot (task 2)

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

## 2:20-4:20 - A humidity alert reaches a real workflow (task 3)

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

The current checkout does not have a custom decision button. To demonstrate
completion, use the native REST action below with a pending issue uid copied
from the response. This is a real write to the disposable demo:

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

## 4:20-5:00 - Close on the warehouse screen (task 4)

Click **BasketReady Warehouse** again. Point out that the six widgets are native
IRIS BI pivots over SCO data, with an application-owned refresh task each minute.
For implementation evidence, open the files linked in the README task table.
There is no external dashboard client required.

## Update when the pack-plan UI lands

The navigation and decision steps above must be replaced with the actual
pack-plan screen and its option buttons after integration. Re-measure stock
availability, expiring percentage, humidity exposure/handling cost and issue
state if reservations or holds change. Re-measure every new packable-basket,
shortfall, value-at-risk and simulation number; contract examples are placeholders.
Supplier rates and booked revenue should stay stable if source orders and
shipments stay unchanged. Do not present them as verified after a data change
without rerunning the smoke suite.
