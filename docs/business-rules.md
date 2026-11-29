# Business rules and native SCO objects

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

The production uses `BasketReady.Weather.Service` (hourly),
`BasketReady.Weather.Process`, the native WeatherObservation DTL and humidity
analysis BPL. The `BasketReady Sam` workflow role includes both `sam` and
`SuperUser`. Threshold (default 70) and LocationId remain service settings.

The active weather mode defaults to replay and is persisted per location.
Change it through the serialized entry point, then poll:

```objectscript
write ##class(BasketReady.Weather.Source).Configure("live","LOC-WARE-001")
write ##class(BasketReady.Weather.Source).Poll()
write ##class(BasketReady.Install.Runtime).Refresh()
```

Use `"replay"` to restore the demo. Setup respects the selected mode. Replay
contains the December 7-24 scenario, including December 14-15 high-humidity
alerts. Live retrieval uses warehouse coordinates and certificate-verifying
HTTPS. A network error or invalid response retains the last live observations,
marks them stale and returns an empty batch. It never reads replay as fallback.
The legacy Fetch `fallback` argument is accepted for compatibility but has no
fallback effect. Configure rebuilds the active KPIs when the app is ready.

Every observation has `source=live|replay` and UID
`WW-<source>-<location>-<hour>`. `BasketReady.Weather.History` preserves both
sources; `SC_Data.WarehouseWeather` is the active projection used by existing
native cubes. A mode change restores only that source's archived observations.
Legacy source labels are migrated without discarding their observations.
The DTL, history writes and aggregate updates share the ingestion transaction.

Daily UIDs also include source. Aggregation uses each location's own persisted
threshold in `^BasketReady("humidityThreshold",location)`, with 70 as default.
It reconciles that location's daily rows, including removal of orphaned days.
Associated native humidity issues are closed as noLongerValid before removing
a daily row, including when its source becomes inactive.
Threshold comparisons are inclusive. Equivalent timestamp strings are rejected
as duplicate hours before mutation. Ingest rejects batches from an inactive mode.

REST integration: add `weather: weather_status("LOC-WARE-001")` to summary,
importing `basketready.runtime.weather_status`. The equivalent ObjectScript
method is `BasketReady.Weather.Source.Status(location)`, returning JSON with
`source`, `mode`, `observedAt`, `stale`, and an optional error. `observedAt` is the
latest observation no later than the business day. A live observation older
than that day is stale even after a successful network retrieval. Forecast hours
can still create upcoming risk alerts; the current gauge uses the business date.

Humidity is an outdoor storage-risk proxy, not a measurement of indoor damage.
Sensitivity comes from `data/extensions/component-sensitivity.csv`, including
cookies, gingerbread and chocolate pretzels. An unlisted component is treated
as sensitive until explicitly classified. No family/category matching is used. The packing adapter still reads the
insert-only PackComponent projection; its owner must align the conservative
missing-component rule if new components are introduced.
The handling rate defaults to USD 0.02 per sensitive on-hand unit and is
configurable in `^BasketReady("handlingCostPerUnit")`.

Known lot inventory values are retained. Missing values are estimated using
component weighted PO unit cost: sum(line value) / sum(line quantity), over
positive-quantity, nonnegative, priced PO lines. This assumes USD and consistent
component units in the contest dataset; it is not landed cost. Exposure includes
`valuation` (`recorded`, `estimate`, `partial`, `unknown`), `knownStockValue`,
`estimatedStockValue`, `estimatedLots` and `unvaluedLots`. Any remaining unvalued
lot makes total `stockValue` null. Handling cost is separate from stock value.

## Refresh ownership

This dedicated demo suspends and drains `SC_MasterTask` and `SC_SCDailyTask`
in namespace SC before setup mutates data. `BasketReady Refresh` owns the six
used cube builds, humidity KPI evaluation and native analysis/status processing.
The native log purge task is retained. Unused native daily forecasting and cube
maintenance are not scheduled by this demo; this is not an installer for a
shared production SCO namespace.

Setup, refresh and native KPI reads through `install.api` share `refreshLock`.
The reader releases it on success and failure; an unready app does not call the
native KPI endpoint. Ingestion and projection switching share
`weatherLock`; refresh and packing requests also serialize on `packLock`.
Native analysis is queued by the packing evaluator, with a humidity-only fallback
when that evaluator did not queue it. No second uncoordinated master task runs.
Cube error #20005 gets at most six attempts, one second apart. Other build errors
fail immediately. A cube collision never reruns fixture loading or all of setup.

## Demo access and readiness

Local operator login: `sam` / `BasketReadyDemo1!`. This is a documented public
demo default, not a deployment secret. Existing account passwords are preserved.
Only the named demo accounts (`sam`, `SuperUser`, `_SYSTEM`) have forced change
disabled. Ports bind to loopback by default.

The `BasketReady` role and resource protect `/api/basketready`,
`/csp/basketready` and `/basketready`. `SuperUser` also receives the role.
The role grants source-table SELECT, IssueAnalysis SELECT for guarded decisions,
application-table writes, BI viewing and
SCO data read/issue workflow access. Native object/workflow persistence requires
SC database read/write resource access, but source-table SQL UPDATE is not
granted. No security administration, terminal login or development role is added.
SCO dictionary/KPI SELECT roles are added only inside the relevant native apps.
Schema/table privileges use native [SQL GRANT](https://docs.intersystems.com/irislatest/csp/docbook/DocBook.UI.Page.cls?KEY=RSQL_grant).
The UI installer should set
`p("Resource")=##class(BasketReady.Install.System).Resource()`; System.Run also
pre-creates the protected UI registration before WebUI.Install configures it.

Docker health uses `scripts/check-ready.py`: HTTP summary (which checks the
application ready flag), six populated KPI results, the BI page and completion
of any humidity analyses. Zero humidity issues is valid in live mode. It does
not use `iris qlist` or fail because IRIS has an historical alert state.

On the tested image, severity-2 messages already exist for an old SQL collation
mismatch, apparent failover from `buildkitsandbox`, and retained journal files
at startup. These are not application readiness failures. Handled weather
transport/validation errors are stored as stale metadata without generating an
Interoperability error. TLS uses a verified bundle excluding expired roots.
Inspect new severity-2/3 messages independently; health does not erase them.

Gateway configuration files remain read-only binds. Its writable durable state
uses the project-scoped `gateway-state` named volume. `docker compose down -v`
removes that state; it does not create root-owned files inside the checkout.

## Endpoints and verification

- `GET /api/basketready/v1/lots/next?item=PART004&asOf=2026-12-11&minDays=21&location=LOC-WARE-001`
- `GET /api/basketready/v1/lots?item=PART004`
- `GET /api/basketready/v1/summary`

All six BR_ Business KPIs are registered in `/api/SC/scbi/v1/kpi/definitions`.
The native dashboard imports six executable pivots, independently of any
external dashboard client.

Run `uvx pytest -q tests` for host verification.
Run `tests/smoke.sh` against the local stack; it checks all endpoints,
compares supplier/warehouse KPIs with independent SQL, runs every pivot,
reruns setup, verifies stable counts, and completes one humidity workflow.
This intentionally changes the demo issue state from workflow to closed.
Set `BR_VERIFY_LIVE=1` for a live Open-Meteo retrieval check; omit it for
fully offline acceptance. Live retrieval never falls back to replay. The script supports BR_BASE_URL and the demo
credential environment variables.
