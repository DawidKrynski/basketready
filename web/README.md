# Monday Pack Plan

A small warehouse planning screen for CrunchCo: eight basket types, blockers
ordered by value at risk, native workflow decisions, a zone-based pick list,
FEFO lot lookup, and a two-policy Christmas outlook. Vanilla TypeScript and Vite;
no browser framework, chart library, remote fonts, analytics, or API keys.

## Review without IRIS

From `web/`, with Node 22.12+ or a current supported Node release:

```sh
npm ci
npm run dev:fixtures
```

Open `http://127.0.0.1:5178`. The top line explicitly says **Fixture review /
demo clock**. Data stays in this development server, isolated by a session
cookie. The first decision returns HTTP 409. The screen reloads the current
plan and options without resubmitting. Select again to see 3,810 become 4,130
packable baskets and $31,250.50 become $16,550.50 at risk. The pick list updates
as well. Reloading the page preserves the session; a new browser context or a
server restart resets it. This is a UI review scenario, not a replacement for
SCO workflow behavior.

`fixtures/*.json` uses the v1 response shapes. `generate.py` gets all basket and
component names and BOM relationships from `data/crunchco/`; order IDs,
quantities, risk values, arrival explanations and decision effects are
explicitly synthetic. The lot fixture covers PART004. The review endpoints use
the fixed business date/horizon; use live mode for arbitrary date or item
queries. Regenerate the fixtures from the repository root with:

```sh
python web/fixtures/generate.py
```

## Build and install

```sh
cd web
npm ci
npm run build
```

Keep `package-lock.json`, sources, fixtures and **`web/static/`** together in the
reviewed change. `web/static/` is the deployable, minified bundle. It is small
(about 38 KB uncompressed) and deterministic for the same lockfile, sources and
clock-mode setting. Do not commit `node_modules`, `dist` or test runner output.
No Node installation is required in IRIS. Production builds contain no fixture
adapter or fixture JSON and never substitute sample data for a failed API.

The lead adds this call to setup, after the class directory has been compiled:

```objectscript
set sc=##class(BasketReady.Install.WebUI).Install(appDir)
```

Until that call is integrated, install manually in the UI worktree's own stack:

```sh
BR_WEB_PORT=52783 BR_SUPERSERVER_PORT=1983 docker compose exec -T sco iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.Load("/home/irisowner/basketready/src/cls/BasketReady/Install/WebUI.cls","ck")
if sc { set sc=##class(BasketReady.Install.WebUI).Install("/home/irisowner/basketready") }
write !,"WEB_INSTALL_OK=",$system.Status.IsOK(sc),!
halt
OS
```

Entry point: `http://127.0.0.1:52783/basketready/index.html`.
The installer reads the mounted `web/static` directory and creates or updates
only `/basketready`. It checks for `index.html` first and is idempotent.
`AutheEnabled=32` requires password authentication. `ServeFiles=3` applies CSP
security to HTML, JavaScript and CSS; unauthenticated static requests return
404 in this IRIS version. Modes 1 and 2 would expose static files without CSP
authentication and are deliberately not used. Use the instance's configured
Basic authentication; credentials are never embedded in the bundle.
`Setup.cls` and the existing REST dispatch class are unchanged.

Live development: `npm run dev` proxies `/api` and `/csp` to port 52783.
Override with `BR_API_TARGET`. The deployed bundle uses only same-origin
`/api/basketready/v1` URLs and the browser's existing authentication.

## Meaning of the numbers

- The authoritative date is `/pack-plan.asOf` (or `/summary.asOf` if the new
  endpoint is unavailable). No business decision uses the workstation clock.
- The demo deployment uses the configured `BasketReady.Clock` snapshot. The
  bundle labels it **Demo business clock**. If installing outside the demo,
  build with `BR_CLOCK_MODE=business npm run build` for **Business clock**.
  The v1 payload has no runtime clock-mode flag, so this label is a deployment
  setting, not inferred by comparing against the machine's date.
- Due quantity includes overdue orders and orders due through the stated
  horizon end. Shortfall is `basketsDue - packableInHorizon`, not today's gap.
- The chart accumulates `days[].basketsPacked` over Dec 11-24 separately for
  `none` and `recommended`. It is a policy scenario, not a claim that the user's
  particular decisions equal the recommended policy. Daily values remain
  available in the accessible table.
- A decision sends the version that was visible when the blocker was opened.
  Writes are disabled while pending. A 409 reloads data and requires another
  deliberate choice. Other uncertain write failures require refreshing before
  retrying; the UI never silently repeats a write. Confirmed results remain
  visible if a later refresh fails.
- Pick-list checkmarks are temporary screen annotations, not inventory updates.
  Printing uses a dedicated high-contrast, landscape layout grouped by zone.

## Native navigation and current integration boundary

The IRIS BI dashboard, Management Portal SQL page, and Interoperability message
viewer links were checked on this stack. The blocker panel displays the issue
UID and instructions to locate `SC_Data.Issue` and the analysis request's
Visual Trace. **Exact issue-record and trace deep links are not possible from
the present v1 contract**, which omits the numeric issue/session IDs. This
limitation is recorded in `docs/api-contract.md`; no session IDs are invented.

The isolated worktree currently has only `/lots/next`, `/lots` and `/summary`.
Until the parallel packing backend is integrated, live mode explicitly reports
that the plan endpoint is unavailable while lot lookup and the native dashboard
remain usable. Complete packing decisions and simulations are browser-tested
against fixtures, not claimed as live SCO acceptance.

## Verification

From `web/`:

```sh
npx playwright install chromium  # only if a browser is not already installed
npm run build
npm test
BR_BASE_URL=http://127.0.0.1:52783 npm run test:live
```

`BR_CHROMIUM` may specify an existing Chromium executable. Live tests use the
same local demo credentials as the stack by default, or the already-configured
`BR_SCO_USERNAME` and `BR_SCO_PASSWORD` environment variables. They check the
protected index and both assets, `/summary`, and live FEFO lookup in Chromium.
They do not change inventory. The API request context intentionally sends Basic
authentication to validate static files even though unauthorized requests are
404 rather than an authentication challenge.

The browser suite checks 1440x900 and 390x844, both themes, keyboard modal
focus and Escape, the 409 path and new planVersion, visible changed quantities,
print styles, empty/error states, graph failure isolation, escaped server
text, idempotent replay, and normal-text color contrast of at least 4.5:1. Six review images live in `screenshots/`; these are browser captures, not
rendered design mockups. `npm test` refreshes them.

From the repository root, the shared acceptance checks are:

```sh
uvx pytest -q tests
BR_WEB_PORT=52783 BR_SUPERSERVER_PORT=1983 BR_BASE_URL=http://127.0.0.1:52783 bash tests/smoke.sh
```

The backend smoke script intentionally completes one native humidity workflow
in this demo stack and reruns setup. Leave the UI stack running after review.
