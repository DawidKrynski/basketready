# BasketReady

Warehouse analytics, next-expiring lot selection and humidity workflows on native InterSystems SCO.\
For Sam at CrunchCo, deciding which stock to pack and which warehouse risks need attention.\
Run `git clone`, `cd basketready`, then `docker compose up -d`; no API key is needed.

## Run with Docker (path A)

```bash
git clone https://github.com/DawidKrynski/basketready.git
cd basketready
docker compose up -d
```

The repository must be accessible to your GitHub account until its public release.
Docker Engine/Desktop with Compose v2 or later is required. Images are downloaded
on first use. Then wait for application readiness:

```bash
bash scripts/wait-ready.sh
```

Open [BasketReady Warehouse](http://127.0.0.1:52773/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard).
The local demo login is `SuperUser` / `SYS`. Ports bind to loopback by default.
Setup loads CrunchCo, weather replay, six Business KPIs, six pivots, two humidity
issues and a native BI dashboard. No separate import or build step is needed.

Measured clean start on 2026-11-29: **71 seconds** from invoking `up -d` to
ready (69 seconds after `up -d` returned), with both images already pulled.
Host: Linux amd64, Ryzen 7 7800X3D, 30 GiB usable RAM; other workloads were running.
Both containers and the demo database were recreated. This excludes image download
and is one observation, not a performance guarantee.
The readiness check waits for `BASKETREADY_SETUP_OK=1`, HTTP responses and the
humidity workflows, rather than only an open IRIS port. A transient shared-cube lock
is retried up to four times, five seconds apart.
The default timeout is 300 seconds; use `BR_READY_TIMEOUT=600` on slower hosts.

The repository mount is read-only. The database lives in the SCO container;
recreating that container resets the demo, including decisions. CSV and extension
fixtures stay in the repository. A normal stop/start retains the container data.
Setup is repeatable but reloads fixture values; use a dedicated demo instance.

## The 60-second judge path

After readiness, sign in and follow these links in order:

1. Open the **BasketReady Warehouse** dashboard above. Read **Supplier delivery lines on time (%)**
   and **Booked revenue by product**: these are executable IRIS BI pivots (tasks 1 and 4).
2. Open [next lot for PART004](http://127.0.0.1:52773/api/basketready/v1/lots/next?item=PART004).
   It returns the earliest available eligible lot. Open
   [all lots](http://127.0.0.1:52773/api/basketready/v1/lots?item=PART004) to see
   why earlier lots were excluded (task 2).
3. Open [humidity issues](http://127.0.0.1:52773/api/SC/scdata/v1/issues?triggerObjectId=BR_HumidityHigh).
   Two replay alerts represent December 14 and 15, with a 92% peak. Their native
   analysis offers dry-zone handling or monitoring (task 3).
4. Return to the dashboard: expiring stock, late orders, revenue and current
   humidity share the same data and business clock (task 4).

[Five-minute walkthrough](docs/judges-script.md) includes expected numbers and
workflow execution. This checkout has the native BI screen and REST API.
Pack-plan, blocker and pick-list screens are being integrated separately;
examples in [the API contract](docs/api-contract.md) are not measured results.

Four reproducible [offline disruption scenarios](docs/judges-script.md#four-reproducible-disruption-demonstrations)
cover the holiday peak, supplier outage, demand spike and stockouts. Run
`python scripts/demo-scenarios.py` for calculated results or add `--full` for
decision options. Inputs live in [data/scenarios](data/scenarios); they are
explicitly synthetic and do not modify an installed database.

| Contest task | Feature | Where in SCO | File |
| --- | --- | --- | --- |
| 1. Supplier performance | Delivered shipment-line on-time rate by supplier | BRSupplierDelivery cube, BR_SupplierOnTime Business KPI | [SupplierDelivery.cls](src/cls/BasketReady/Cube/SupplierDelivery.cls) |
| 2. Next-expiring lot | FEFO with availability and shelf-life checks | SC_Data.ProductInventory, authenticated IRIS REST | [REST.cls](src/cls/BasketReady/API/REST.cls), [logic.py](src/python/basketready/logic.py) |
| 3. Humidity alerts | Weather ingest, daily threshold, two choices | Interoperability Service/Process/DTL, BR_HumidityHigh, Issue Management BPL/workflow | [Weather](src/cls/BasketReady/Weather), [HumidityAnalysis.cls](src/cls/BasketReady/Process/HumidityAnalysis.cls) |
| 4. Warehouse dashboard | Six native pivots | IRIS BI BasketReady/Warehouse dashboard | [warehouse-dashboard.xml](data/extensions/warehouse-dashboard.xml) |

Screenshot placeholders: `docs/img/warehouse.png`, `docs/img/supplier.png`,
`docs/img/fefo.png`, `docs/img/humidity-workflow.png`, `docs/img/production.png`.
These are planned captures, not existing screenshots. [Capture checklist](docs/img/README.md).

## How it fits together

```mermaid
flowchart LR
    CSV[CrunchCo CSV] --> Loader[Embedded Python loader]
    Loader --> SC[SCO data objects]
    Replay[Weather replay / Open-Meteo] --> Service[Business Service]
    Service --> Process[Business Process + DTL]
    Process --> Weather[SCO weather objects]
    SC --> Cubes[Five custom cubes + SalesOrderLineCube]
    Weather --> Cubes
    Clock[BasketReady.Clock] --> Cubes
    Cubes --> KPI[Six Business KPIs]
    Cubes --> BI[Six pivots / native BI dashboard]
    KPI --> Issues[Humidity issues / analysis BPL]
    Issues --> Sam[Sam chooses workflow option A or B]
    SC --> REST[FEFO REST API]
```

[Business rules](docs/business-rules.md) define the denominators, date boundaries,
loader mappings and native objects. Supplier delivery compares calendar days
against the requested PO-line date, then PO date, then shipment date. FEFO
requires **more than 21 days** remaining, so day 21 is excluded. Booked sales
line value is not recognized revenue. SCO rounds percentage KPIs up to whole
numbers; the dashboard displays exact calculated percentages to two decimals.

## Install with IPM (path B)

Use SCO CE 2026.1-1.7.3, namespace `SC`, with a running web gateway. Plain IRIS
lacks the SCO classes. The image does not provide a usable IPM CLI. For a fresh checkout
without an existing Compose stack:

```bash
export BR_INSTALL_MODE=ipm
docker compose up -d
bash scripts/install-ipm.sh
docker compose exec sco iris session IRIS -U SC
```

Wait until `docker compose logs sco` says bootstrap is deferred before installing
IPM. The script downloads the official **IPM 0.10.10** installer over HTTPS and
loads it in `%SYS`, then maps it into `SC`. In the SC terminal enter:

```objectscript
zpm "load /home/irisowner/basketready -DNoTransaction=1"
halt
```

Then run `bash scripts/wait-ready.sh`. In IPM mode the lifecycle prints
`BASKETREADY_SETUP_OK=1` in that terminal, not the Docker log; health checks
still validate the application. For an existing SCO container or details of
lifecycle ordering, see [IPM installation](docs/ipm.md).

`zpm "install basketready"` will require a published registry package. No registry
publication is claimed here; the supported and tested route is local `load`.

## Configuration and verification

| Setting | Default | Meaning |
| --- | --- | --- |
| `BR_WEB_PORT` / `BR_SUPERSERVER_PORT` | `52773` / `1972` | Host ports; set on every Compose command |
| `BR_BIND` | `127.0.0.1` | Host bind address |
| `BR_SCO_USERNAME` / `BR_SCO_PASSWORD` | image demo account | Must match an existing SCO account; these do not create or change its password |
| `BR_SCO_BASE` | `http://webgateway:80` | URL reachable from SCO for its model/KPI APIs |
| `BR_INSTALL_MODE` | `docker` | `ipm` defers application bootstrap for manual package loading |
| `BR_BASE_URL` | local published URL | Host verification target |

The business date is `2026-12-11`, separate from the OS/TLS clock. In an SC
terminal, change it and rebuild time-dependent measures:

```objectscript
set ^BasketReady("asOf")=$zdateh("2026-12-14",3)
write ##class(BasketReady.Install.Runtime).Refresh()
```

In production `SC.Core.BP.SCDefaultProduction`, select
`BasketReady.Weather.Service` and edit its Host settings: `Mode` (`replay` or
`live`), `Threshold` (70, inclusive), `LocationId` (`LOC-WARE-001`). The adapter
polls every 3600 seconds. Replay contains December 7-24, including future alerts;
the current-humidity gauge only uses observations through the business day.
Live mode uses warehouse coordinates and verified TLS to Open-Meteo, falling
back to replay with the reason in `^BasketReady("weatherLastFetch")`.
The handling estimate is USD 0.02 per sensitive on-hand unit, configurable in
`^BasketReady("handlingCostPerUnit")`. These are demo assumptions.
Business KPI warning bands and the weather ingest threshold are separate settings.

```bash
uvx pytest -q tests
node --experimental-strip-types web/tests/api.test.mjs
python scripts/benchmark.py
bash scripts/lint.sh
BR_BASE_URL=http://127.0.0.1:52773 bash tests/smoke.sh
```

Host CI runs tests, ShellCheck and Markdown lint, without an IRIS image. Smoke
checks compare KPIs to independent SQL, execute all six pivots, repeat setup
and complete one humidity workflow. They change demo state. Set
`BR_VERIFY_LIVE=1` for a strict network fetch that forbids replay fallback.
[Online demo recipe](docs/online-demo.md) covers Caddy authentication and resets;
no public demo has been deployed by this change.

The [offline resilience checks](docs/engine.md#resilience-and-performance-checks)
include a unit-at-a-time reference allocator, stock conservation, deterministic
process replay and explicit performance budgets. `scripts/benchmark.py --full-load`
also measures full decision evaluation at each requested order count. All
benchmark cases run serially; no database, browser or network is required.

## Bonus table

This is an evidence checklist, not a claim that points have been awarded.

| Bonus | How we qualify | Link |
| --- | --- | --- |
| Survey | Completion pending | TBD |
| Own dataset | Deterministic hourly weather scenario; CrunchCo remains the supplied base | [Extension fixtures](data/extensions/README.md) |
| Docker | SCO and gateway with automatic setup and application readiness | [Compose](docker-compose.yml) |
| IPM | Local package load invokes the same setup lifecycle; registry publication pending | [Manifest](module.xml), [verification](docs/ipm.md) |
| Online demo | Hosting recipe prepared; deployment pending | [Recipe](docs/online-demo.md) |
| Embedded Python | Typed CSV mapping, business rules, weather normalization inside IRIS | [Python package](src/python/basketready) |
| BI visualization | Six native IRIS BI pivots and a dashboard | [Dashboard XML](data/extensions/warehouse-dashboard.xml) |
| Community Idea | TBD | TBD |
| SCO bug reports | Links pending; no submission claimed | TBD |
| Articles | Pending | TBD |
| Video | Pending, five-minute script prepared | [Walkthrough](docs/judges-script.md) |

## Troubleshooting

- **401 after a fresh start:** first wait for setup. The initializer clears the
  forced `ChangePassword` flag for the image's demo users `SuperUser` and `_SYSTEM`.
  It does not change passwords. If credentials were customized, set matching
  `BR_SCO_USERNAME`/`BR_SCO_PASSWORD`; an old browser login may also need clearing.
- **Port conflict:** `export BR_WEB_PORT=52782 BR_SUPERSERVER_PORT=1982`, then
  `docker compose up -d` and `bash scripts/wait-ready.sh`. Use the printed URL.
- **Unhealthy or timeout:** inspect `docker compose logs sco webgateway` and
  `docker compose ps`. A running IRIS process is insufficient: setup, data and
  issue analysis must finish. `503` means setup/KPI evaluation is not ready.
- **Cube lock during startup:** bounded retries handle the observed collision
  with SCO background tasks. Persistent failures remain visible in the log.
- **Apple Silicon:** registry manifests for both pinned images list Linux amd64
  and arm64/v8 (checked 2026-11-29 with `docker manifest inspect`). Docker should
  select arm64 natively. Runtime verification here was on Linux amd64 only.
- **Changed fixture or class:** rerun `##class(BasketReady.Setup).Run("/home/irisowner/basketready")`
  in `SC`. This reloads fixture values; it is not a production data migration.
- **IPM or source mount removed:** the package copies source and data into the
  instance's manager directory. Do not uninstall it from a live demo: removing
  files does not roll back SCO data, tasks or web applications.

## API documentation

[Interactive API documentation](docs/api-docs.md) serves a local Swagger UI at
`/api/docs/` and generates OpenAPI from the compiled REST routes, so new routes
appear without editing a spec file (Community Idea DPI-I-767).
