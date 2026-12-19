# BasketReady

**TL;DR:** BasketReady turns CrunchCo's orders, stock, supplier receipts and weather
into a Monday packing plan on native InterSystems SCO. It explains shortages,
compares actions, prepares FEFO picks and separates expiry loss, unnecessary
purchasing and late-order sales exposure.

**[Try the interactive replay](https://dawidkrynski.github.io/basketready/)** ·
[Download the full SCO demo (ZIP)](https://github.com/DawidKrynski/basketready/archive/refs/heads/main.zip) ·
[Five-minute walkthrough](https://github.com/DawidKrynski/basketready/blob/main/docs/judges-script.md)

Open **Lot lookup** and switch between **Keep on hold** and **Inspection passed**.
The gingerbread pick changes because the released stock is reserved for orders.
Try PART002 for a component with no eligible lot in the starting plan.
The replay uses two recorded SCO results and works offline by opening
`web/replay/index.html` in the extracted ZIP. It makes no server calls.
Use Docker for live decisions, the API explorer and native BI.

## Run with Docker (path A)

```bash
(umask 022 && git clone https://github.com/DawidKrynski/basketready.git)
cd basketready
docker compose up -d
```

**From the ZIP instead:** extract it and run `docker compose up -d` inside
`basketready-main` (the folder containing `docker-compose.yml`). On Linux with a
restrictive umask, extract the public archive in a fresh directory using
`(umask 022 && unzip basketready-main.zip)`. The container reads the checkout
with its own user ID. This setting applies only to the extraction or clone.

Use Docker Engine/Desktop with Compose v2 or later, Bash and Python 3 on the
host. Use a dedicated demo instance. Setup loads fixtures, adjusts local demo
accounts and takes over the SC refresh schedule. No API key, Node or frontend
build is needed. Images download on first use. Wait for readiness:

```bash
bash scripts/wait-ready.sh
```

Open [Monday Pack Plan](http://127.0.0.1:52773/basketready/index.html).
The local demo login is `SuperUser` / `SYS`. Ports bind to loopback by default.
Setup loads CrunchCo, weather replay, six Business KPIs, six pivots, two humidity
issues, the packing screen and a native BI dashboard. No separate import or build step is needed.
The plan date is Monday, December 14, with source data as of Friday, December 11.
The screen labels both dates; neither comes from the workstation clock.

With images cached on Linux amd64, allow about three minutes. The public
ZIP reached readiness in 155 seconds on a fresh instance with custom ports.
Allow additional time for image downloads and slower hosts.
The readiness check waits for `BASKETREADY_SETUP_OK=1`, HTTP responses and the
humidity workflows, rather than only an open IRIS port. A transient shared-cube lock
is retried up to five times, one second apart.
The default timeout is 300 seconds; use `BR_READY_TIMEOUT=600` on slower hosts.

The repository mount is read-only. The database lives in the SCO container;
recreating that container resets the demo, including decisions. CSV and extension
fixtures stay in the repository. A normal stop/start retains the container data.
Repeated setup preserves operational decisions, reservations and the baseline.
Only `BasketReady.Setup.ResetDemo()` explicitly restores fixtures; use a dedicated demo instance.

## The 60-second judge path

![Monday packing plan with a humidity inspection and ranked decisions](web/screenshots/desktop-plan.png)

1. Read the green panel. On a fresh replay, **109** baskets are ready today,
   **373** more are expected by December 21 and **701** remain short.
   Demand includes both store orders and forecast. Expand a basket for its recipe
   and select a component to see its eligible lots.
2. Select **Review action**. The December 14 humidity alert affects 60 actual orders.
   Compare the [inspection options](web/screenshots/desktop-decision.png).
   On a disposable demo, assume the indoor inspection passed and choose **Decide A**.
   This records a real SCO workflow decision. The refreshed plan covers **266**
   baskets today and **789** by December 21, up from 482. The estimated value
   of unfilled demand falls from $36,739.26 to $22,040.35. This is a forecast
   under demo assumptions, not realized income.
3. Filter **Today's pick list** by zone or component. **Lot lookup** explains
   which stock was excluded. Move the date slider in **Packing outlook** to
   compare two policies from the same frozen starting point.
4. Open [BasketReady Warehouse](http://127.0.0.1:52773/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard)
   for the six native IRIS BI views, including supplier performance and humidity.

[Five-minute walkthrough](https://github.com/DawidKrynski/basketready/blob/main/docs/judges-script.md) covers the decision, pick-list,
comparison and native BI screens. [Engine rules](https://github.com/DawidKrynski/basketready/blob/main/docs/engine.md) explain the
assumptions and [the API contract](https://github.com/DawidKrynski/basketready/blob/main/docs/api-contract.md) describes the responses.
Contract examples and synthetic UI fixtures are not measured business outcomes.

Four reproducible [offline disruption scenarios](https://github.com/DawidKrynski/basketready/blob/main/docs/judges-script.md#four-reproducible-disruption-demonstrations)
cover the holiday peak, supplier outage, demand spike and stockouts. Run
`python scripts/demo-scenarios.py` for calculated results or add `--full` for
decision options. Inputs live in [data/scenarios](https://github.com/DawidKrynski/basketready/tree/main/data/scenarios); they are
explicitly synthetic and do not modify an installed database.

| Contest task | Feature | Where in SCO | File |
| --- | --- | --- | --- |
| 1. Supplier performance | Delivered shipment-line on-time rate by supplier | BRSupplierDelivery cube, BR_SupplierOnTime Business KPI | [SupplierDelivery.cls](https://github.com/DawidKrynski/basketready/blob/main/src/cls/BasketReady/Cube/SupplierDelivery.cls) |
| 2. Next-expiring lot | FEFO with availability and shelf-life checks | SC_Data.ProductInventory, authenticated IRIS REST | [REST.cls](https://github.com/DawidKrynski/basketready/blob/main/src/cls/BasketReady/API/REST.cls), [logic.py](https://github.com/DawidKrynski/basketready/blob/main/src/python/basketready/logic.py) |
| 3. Humidity alerts | Weather ingest, daily threshold, two choices | Interoperability Service/Process/DTL, BR_HumidityHigh, Issue Management BPL/workflow | [Weather](https://github.com/DawidKrynski/basketready/tree/main/src/cls/BasketReady/Weather), [HumidityAnalysis.cls](https://github.com/DawidKrynski/basketready/blob/main/src/cls/BasketReady/Process/HumidityAnalysis.cls) |
| 4. Warehouse dashboard | Six native pivots | IRIS BI BasketReady/Warehouse dashboard | [warehouse-dashboard.xml](https://github.com/DawidKrynski/basketready/blob/main/data/extensions/warehouse-dashboard.xml) |

More live views: [phone](web/screenshots/phone-plan.png),
[pick list](web/screenshots/desktop-pick-list.png),
[outlook](web/screenshots/desktop-outlook.png) and
[native dashboard](docs/img/warehouse.png).

## Verify the scanner and the inspection

On a fresh demo, run these read-only calls from the host. Curl prompts for
the local demo password. Use the port printed by the readiness script.

```bash
base=http://127.0.0.1:${BR_WEB_PORT:-52773}/api/basketready/v1
curl -sS -u SuperUser "$base/lots/next?item=PART004"
curl -sS -u SuperUser "$base/lots/next?item=PART002" -w '\nHTTP %{http_code}\n'
```

| Check | Expected result on the supplied replay |
| --- | --- |
| PART004 before inspection | 60 available, expires Jan 24. The Jan 4 lot has exactly 21 days left and the Jan 14 lot is on humidity hold. |
| PART002 before inspection | HTTP 404 with `lot: null` and a list of skipped lots. Never substitute the earliest rejected lot. |
| PART004 after **Decide A** on Dec 14 | Reservations consume the newly eligible Jan 14 lot and the Jan 24 lot. The next pick has 3 available, expiring Jan 27. |
| Retry a confirmed action | The same option and plan version return the stored receipt. A stale plan cannot apply a different decision. |

For a browser check, open the [local API explorer](http://127.0.0.1:52773/api/docs/?app=%2Fapi%2Fbasketready).
Choose **Authorize**, enter the demo credentials, expand **GET /v1/lots/next**,
click **Try it out**, set `item` to `PART004` and click **Execute**.
[Inventory tests](https://github.com/DawidKrynski/basketready/blob/main/tests/test_lot_api.py)
and [native decision checks](https://github.com/DawidKrynski/basketready/blob/main/tests/smoke_engine.py)
cover the exclusion and retry rules.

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
    SC --> Plan[Shared allocation and decision engine]
    Plan --> UI[Monday plan / pick list / policy comparison]
    UI --> Issues
```

[Business rules](https://github.com/DawidKrynski/basketready/blob/main/docs/business-rules.md) define the denominators, date boundaries,
loader mappings and native objects. Supplier delivery compares calendar days
against the requested PO-line date, then PO date, then shipment date. FEFO
requires **more than 21 days** remaining, so day 21 is excluded. Booked sales
line value is not recognized revenue. SCO rounds percentage KPIs up to whole
numbers; the dashboard displays exact calculated percentages to two decimals.

### What changes when Sam approves an action?

1. The [planning service](https://github.com/DawidKrynski/basketready/blob/main/src/python/basketready/packservice.py)
   reads the stock, reservations, holds, recipes, demand and receipts into a
   versioned plan. Matching store orders consume forecast before the planner adds the remainder.
2. SCO presents alternatives as a native Issue. The decision carries the issue
   UID, option and plan version. The workflow rechecks the inputs before
   committing its effects and receipt. Later refreshes preserve the decision.
3. [Physical picks](https://github.com/DawidKrynski/basketready/blob/main/docs/api-contract.md#other-routes)
   exclude future receipts and forecast. The separate policy comparison starts
   from the same frozen baseline on both sides, even after a decision.
4. [Smoke checks](https://github.com/DawidKrynski/basketready/blob/main/tests/smoke.py)
   compare SCO outputs to SQL, execute all six pivots and verify setup can run
   again. Use a disposable instance for these checks because they write decisions.

## Install with IPM (path B)

Use SCO CE 2026.1-1.7.3, namespace `SC`, with a running web gateway. Plain IRIS
lacks the SCO classes. The image does not provide a usable IPM CLI. For a fresh checkout
without an existing Compose stack:

```bash
export BR_INSTALL_MODE=ipm
docker compose up -d
docker compose logs -f sco
```

When the log says **BasketReady bootstrap deferred**, press Ctrl-C to stop
following logs. Leave the containers running.

```bash
bash scripts/install-ipm.sh
docker compose exec sco iris session IRIS -U SC
```

The script downloads the official **IPM 0.10.10** installer over HTTPS and
loads it in `%SYS`, then maps it into `SC`. In the SC terminal enter:

```objectscript
zpm "load /home/irisowner/basketready -DNoTransaction=1"
halt
```

Then run `bash scripts/wait-ready.sh`. In IPM mode the lifecycle prints
`BASKETREADY_SETUP_OK=1` in that terminal, not the Docker log; health checks
still validate the application. For an existing SCO container or details of
lifecycle ordering, see [IPM installation](https://github.com/DawidKrynski/basketready/blob/main/docs/ipm.md).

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

The default plan date is `2026-12-14`, and the source snapshot is `2026-12-11`,
separate from the OS/TLS clock. In an SC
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
Live mode uses warehouse coordinates and verified TLS to Open-Meteo. If fetching
fails, it preserves the last live observations and marks them stale; replay is
a separate explicit mode.
The handling estimate is USD 0.02 per sensitive on-hand unit, configurable in
`^BasketReady("handlingCostPerUnit")`. These are demo assumptions.
Business KPI warning bands and the weather ingest threshold are separate settings.

```bash
uvx pytest -q tests
cd web && npm ci && npm run test:unit && npm run build
cd ..
node --experimental-strip-types web/tests/api.test.mjs
python scripts/benchmark.py
bash scripts/lint.sh
BR_BASE_URL=http://127.0.0.1:52773 bash tests/smoke.sh
```

The host checks include tests, ShellCheck and Markdown lint without an IRIS image. Smoke
checks compare KPIs to independent SQL, execute all six pivots, repeat setup
and apply the pending recommendations. Use a disposable demo for these writes. Set
`BR_VERIFY_LIVE=1` for a strict network fetch that forbids replay fallback.
[Online demo recipe](https://github.com/DawidKrynski/basketready/blob/main/docs/online-demo.md) covers Caddy authentication and resets;
the public replay runs entirely in the browser. The SCO instance stays local.

The [offline resilience checks](https://github.com/DawidKrynski/basketready/blob/main/docs/engine.md#resilience-and-performance-checks)
include a unit-at-a-time reference allocator, stock conservation, deterministic
process replay and explicit performance budgets. `scripts/benchmark.py --full-load`
also measures full decision evaluation at each requested order count. All
benchmark cases run serially; no database, browser or network is required.

## Bonus Table

The rows marked + link to the implementation and a way to check it.

| Bonus Title | Proof | Added |
| --- | --- | :---: |
| Build Your Own Dataset | The [loader](https://github.com/DawidKrynski/basketready/blob/main/src/python/basketready/extensions.py) creates [custom SCO tables](https://github.com/DawidKrynski/basketready/blob/main/data/extensions/README.md#synthetic-packing-extensions) and fills them from [synthetic data](https://github.com/DawidKrynski/basketready/tree/main/data/extensions). `PackLotZone` maps 120 lots to three zones. `PackComponent` flags 10 of 16 components as moisture-sensitive. During a humidity alert the [planner](https://github.com/DawidKrynski/basketready/blob/main/src/python/basketready/packdata.py) holds sensitive lots outside the dry room for inspection. | + |
| Business Intelligence Visualization | The [warehouse dashboard](docs/img/warehouse.png) runs in IRIS BI. No external BI bonus claimed. | |
| Embedded Python | The [SCO REST service](https://github.com/DawidKrynski/basketready/blob/main/src/cls/BasketReady/API/REST.cls) runs [packing calculations](https://github.com/DawidKrynski/basketready/blob/main/src/python/basketready/packplan.py) inside IRIS. Compare the plan before and after the [inspection](https://github.com/DawidKrynski/basketready/blob/main/docs/judges-script.md). | + |
| Docker Container Usage | [Compose](https://github.com/DawidKrynski/basketready/blob/main/docker-compose.yml) starts SCO and the gateway. Follow the [setup](https://github.com/DawidKrynski/basketready/blob/main/README.md#run-with-docker-path-a) and [one-minute walkthrough](https://github.com/DawidKrynski/basketready/blob/main/README.md#the-60-second-judge-path) to release inspected lots and print a pick list. | + |
| IPM Package Deployment | Local [package installation](https://github.com/DawidKrynski/basketready/blob/main/docs/ipm.md) only. | |
| Online Demo | [Browser replay](https://dawidkrynski.github.io/basketready/) of two recorded states. No hosted SCO bonus claimed. | |
| Implement an InterSystems Community Idea | [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767). The [interactive explorer](https://github.com/DawidKrynski/basketready/blob/main/docs/api-docs.md#how-this-addresses-dpi-i-767) generates OpenAPI from compiled REST routes. Sam can [test a scanner lookup](https://github.com/DawidKrynski/basketready/blob/main/README.md#verify-the-scanner-and-the-inspection) to choose a lot for picking. Before inspection, try PART004 to see why the earliest lots are skipped, then PART002 to see why none qualify. [Browser test](https://github.com/DawidKrynski/basketready/blob/main/tests/restdocs-browser.cjs) | + |
| Find a Bug in Supply Chain Orchestrator | | |
| Complete the Survey | | |
| First Article on Developer Community | | |
| Second Article on Developer Community | | |
| Video | | |

## Troubleshooting

- **Permission denied on iris-init.sh:** Linux directories must be searchable
  and public source files readable by the SCO container. Retry the extraction
  above in a new directory. Keep private files and configuration outside the
  checkout. Compose invokes Bash explicitly so a ZIP tool can drop the script
  executable bit without breaking startup.
- **401 after a fresh start:** first wait for setup. The initializer clears the
  forced `ChangePassword` flag for the image's demo users `SuperUser` and `_SYSTEM`.
  It does not change passwords. If credentials were customized, set matching
  `BR_SCO_USERNAME`/`BR_SCO_PASSWORD`; an old browser login may also need clearing.
- **Repeated sign-ins return 503:** the Community Edition has limited license
  capacity. Use **Sign out** before closing a demo browser and check the SCO log
  for a license limit message. Wait for old sessions to expire.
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
- **Changed class or source:** rerun `##class(BasketReady.Setup).Run("/home/irisowner/basketready")`
  in `SC`. This preserves existing decisions and reservations. Restoring baseline
  fixture values requires an explicit `BasketReady.Setup.ResetDemo()` call.
- **IPM or source mount removed:** the package copies source and data into the
  instance's manager directory. Do not uninstall it from a live demo: removing
  files does not roll back SCO data, tasks or web applications.

## API documentation

[Interactive API documentation](https://github.com/DawidKrynski/basketready/blob/main/docs/api-docs.md) serves a local Swagger UI at
`/api/docs/` and generates OpenAPI from the compiled REST routes, so new routes
appear without editing a spec file (Community Idea DPI-I-767).
