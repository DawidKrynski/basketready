# BasketReady

Native Supply Chain Orchestrator warehouse analytics, FEFO lot selection,
weather integration, humidity issue workflows, and an IRIS BI dashboard.

## Run

`docker compose up -d` starts SCO CE 2026.1-1.7.3 and the web gateway.
The local demo uses the image's SuperUser/SYS credentials. Set
`BR_SCO_USERNAME` and `BR_SCO_PASSWORD` to match an already configured
instance when changing them. The initializer disables forced password changes
for the local demo users, loads CrunchCo, and installs all application objects.

The mounted repository is read-only inside SCO. Recreating the containers
discards their demo database and installs everything again. The repository's
CSV and extension fixtures remain intact.

- REST: `http://127.0.0.1:52773/api/basketready/v1/summary`
- Dashboard: [BasketReady Warehouse](http://127.0.0.1:52773/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard)
- API and dashboard require password authentication.
- The initializer prints its completion marker and dashboard URL.
- Setup can be repeated: `##class(BasketReady.Setup).Run("/home/irisowner/basketready")` in namespace SC.

## Business definitions

The data represents December 11, 2026. Setup initializes
`^BasketReady("asOf")` to that IRIS logical date only when unset.
`BasketReady.Clock.Today()` is the business clock; changing it and running
`BasketReady.Install.Runtime.Refresh()` rebuilds time-dependent levels.
The operating system clock and TLS certificate checks remain real-time.

Supplier performance counts **shipment lines**, because these contain the
purchase-order and purchase-order-line links. A delivered line is on time
when the actual arrival calendar date is on or before its requested PO-line
delivery date, otherwise the PO delivery date, otherwise the shipment's
requested arrival date. This includes the entire requested day. Missing
actual arrival means Open/InTransit; missing all due dates means Unknown,
which remains in the delivered denominator but not the on-time numerator.
The delivery-month dimension uses actual arrival for delivered lines and
ETA, then requested arrival, for open lines. Average days late excludes
on-time and open lines. Total value uses shipment-line value, falling back
to PO-line value; it is booked line value, without allocating partial receipts.

FEFO availability is `quantity - IFNULL(quantityReserved,0)`.
Expiration dates use calendar days. Eligible lots have positive availability
and **more than** minDays remaining (default 21). Day 21 is excluded.
Lots sort by expiration date, then uid. Missing expiration dates are ineligible
with reason `unknown expiration date`. Unknown items/locations and invalid
parameters return JSON 400; a valid query with no eligible lot returns JSON 404.

Expiring inventory is positive on-hand quantity with an expiration date on or
before business date + 21 days, including expired stock, divided by all
positive on-hand quantity. Missing expiration is retained in the denominator.
Late sales orders count each order once when either an Open order has its
committed ship day (requested ship day as fallback) before the business day,
or any linked shipment left after that due day. Same-day shipment is on time.
Revenue is booked SalesOrderLine value, not recognized or collected revenue.

SCO Business KPI percentage responses round up to whole percentages.
Their `details.rawValue/baseValue` retain exact counts; dashboard calculated
measures show the exact percentage to two decimals.

## Weather integration and issues

[Extension fixtures](data/extensions/README.md) describe the synthetic replay.
The default production has these additional items:

- `BasketReady.Weather.Service`: polling service, adapter CallInterval 3600
  seconds; Host settings Mode (`replay` or `live`), Threshold (70), LocationId.
- `BasketReady.Weather.Process`: transactional upserts through
  `BasketReady.DTL.WeatherObservation`, then daily aggregation.
- `BasketReady.Process.HumidityAnalysis`: BPL analysis with two workflow options.
- `BasketReady Sam`: native workflow operation and SuperUser role membership.

Setup creates WarehouseWeather and HumidityDay through the SCO model API,
not by replacing SCO tables. Stable location/hour and location/day uids
make repeated polling and setup idempotent. Threshold comparisons are
inclusive. Each daily aggregate stores its threshold and hours at/above it.

Replay loads the entire December 7-24 scenario, including December 14-15
alerts beyond the business snapshot. The current-humidity gauge uses the
latest hourly observation no later than the end of the business day.
Live mode fetches Open-Meteo with coordinates from SC_Data.Location and
an application-owned, certificate-verifying HTTPS configuration. Failure
uses deterministic replay and records the reason in
`^BasketReady("weatherLastFetch")`. Strict live verification disables fallback.

Humidity is a storage-risk proxy. The configurable 70% RH threshold and
USD 0.02 handling estimate per sensitive on-hand unit are demo assumptions.
The handling rate can be changed in `^BasketReady("handlingCostPerUnit")`.
Products match family/category containing candy cane, hard candy,
peppermint, or chocolate. Analysis lists quantities and stock value;
missing inventoryValue is explicitly unknown. Selecting option A records
the dry-zone handling/inspection decision; staff perform the physical work.
Option B records monitoring without a handling cost.

The application-owned Task Manager task `BasketReady Refresh` rebuilds its
five custom cubes and SalesOrderLineCube every minute, re-evaluates
BR_HumidityHigh, and invokes native issue analysis/status synchronization.
It serializes refreshes and pauses during setup. SCO's master task alone
does not synchronize custom cubes.

## Endpoints and verification

[Interactive API documentation](docs/api-docs.md) provides a local Swagger UI
and automatically generates OpenAPI from compiled REST routes, including newly
added routes. Install with `bash scripts/install-docs.sh` after setup.

- `GET /api/basketready/v1/lots/next?item=PART004&asOf=2026-12-11&minDays=21&location=LOC-WARE-001`
- `GET /api/basketready/v1/lots?item=PART004`
- `GET /api/basketready/v1/summary`

All six BR_ Business KPIs are registered in `/api/SC/scbi/v1/kpi/definitions`.
The native dashboard imports six executable pivots, independently of any
external dashboard client.

Run `python -m pytest -q` with pytest installed.
Run `tests/smoke.sh` against the local stack; it checks all endpoints,
compares supplier/warehouse KPIs with independent SQL, runs every pivot,
reruns setup, verifies stable counts, and completes one humidity workflow.
This intentionally changes the demo issue state from workflow to closed.
Set `BR_VERIFY_LIVE=1` for a strict live Open-Meteo fetch; omit it for
fully offline acceptance. The script supports BR_BASE_URL and the demo
credential environment variables.
