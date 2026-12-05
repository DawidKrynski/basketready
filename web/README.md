# Monday Pack Plan

A small warehouse planning screen for CrunchCo. Vanilla TypeScript and Vite;
no browser framework, chart library, remote fonts, analytics, or API keys.

## Open the live screen

Start the UI worktree's own stack from the repository root:

```sh
BR_WEB_PORT=52785 BR_SUPERSERVER_PORT=1985 docker compose up -d
```

After setup, open **http://127.0.0.1:52785/basketready/index.html**. This stable
entry redirects to `/csp/pack/BasketReady.Home.cls`, which displays the native
IRIS login form. Use the instance's configured account. The local image's demo
account is `SuperUser` with password `SYS`. No credentials are in the bundle.
The **Sign out** link ends the CSP session and returns to the login form.

The installer creates these applications:

| Application | Purpose | Authentication |
| --- | --- | --- |
| `/basketready` | A public HTML file containing only a fixed entry link/redirect | No data or bundle served here |
| `/csp/pack` | Native CSP page and protected JS/CSS | Password, `ServeFiles=3` |
| `/csp/pack/api` | Session-preserving subclass of the current REST API | Password, `UseSession=1` |

The page and session API share `CookiePath=/csp/pack/`. Fetch uses same-origin
cookies, never Basic headers or stored passwords. Session writes require
`X-BasketReady-Request: 1`; missing headers return JSON 403 before dispatch.
The normal `/api/basketready/v1` API remains unchanged for non-browser clients.
The session subclass inherits its routes and business methods, so backend route
additions do not require copying dispatch logic.

The installer copies `Resource` and `MatchRoles` from `/api/basketready` to the
protected page and session API. Install platform security before `WebUI.Install`,
or rerun this installer after changing that policy. The public redirect contains
no protected content. Verification with the upcoming `sam` account still belongs
to the integrated platform stack; that account does not exist in this checkout.

Why a CSP page: unauthenticated `ServeFiles=3` requests to `index.html` return
404 for `%CSP.StreamServer.cls` on this image, including under `/csp/...`.
The native page supplies the working form and its login-CSRF token. Static assets
are subsequently fetched inside that session. Logout uses the documented
[`CacheLogout=end` mechanism](https://docs.intersystems.com/irislatest/csp/docbook/DocBook.UI.Page.cls?KEY=GCSP_authshare).

## Build and install

With Node 22.12+ or a current supported Node release:

```sh
cd web
npm ci
npm run build
```

Keep the lockfile, sources, `entry/`, `iris/` and **`static/`** together.
`static/` is the deployable minified bundle, about 43 KB uncompressed / 15 KB
gzipped including HTML. Production builds contain no fixture adapter or JSON.
No Node installation is required inside IRIS. Setup already calls
`BasketReady.Install.WebUI.Install(appDir)`; it compiles `web/iris/*.cls` and
updates its application settings idempotently.

To install changed classes manually from the repository root:

```sh
BR_WEB_PORT=52785 BR_SUPERSERVER_PORT=1985 docker compose exec -T sco iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.Load("/home/irisowner/basketready/src/cls/BasketReady/Install/WebUI.cls","ck")
if sc { set sc=##class(BasketReady.Install.WebUI).Install("/home/irisowner/basketready") }
write !,"WEB_INSTALL_OK=",$system.Status.IsOK(sc),!
halt
OS
```

Live development: `npm run dev` proxies `/api` and `/csp` to port 52785.
Override with `BR_API_TARGET`. Sign in at
`http://127.0.0.1:5178/csp/pack/BasketReady.Home.cls`, then visit the dev server
root; API requests retain the `/csp/pack/` session cookie.

## Review upcoming API shapes without IRIS

```sh
cd web
npm run dev:fixtures
```

Open `http://127.0.0.1:5178/?scenario=monday` in a new browser context for all
four decision types, Monday/Friday framing, and the five headline values.
The default `/` scenario preserves the older `blockers` contract. Fixture state
is isolated by a session cookie; use a new context to switch scenarios.
The top line explicitly says **Fixture review / demo clock**.

Fixtures are synthetic UI examples, not SCO behavior or real warehouse totals.
Product names and BOM relationships come from `data/crunchco/`. The first
fixture decision returns 409; review the refreshed options and choose again.
The fixture server never enters the production build. Regenerate with:

```sh
python web/fixtures/generate.py
```

The checked-in API contract predates the parallel engine-v2 change. The UI uses
the exact fields specified in that work order:

- `planDate` and `snapshotDate` produce, for example,
  **Monday, Dec 14 - data as of Friday, Dec 11 close**. Otherwise it shows `asOf`.
- `headline`: `packReadyToday`, `basketsDueThisWeek`, `wasteValue`,
  `unneededPoValue`, `valueAtRisk`. Missing/null values say **Not available**;
  they do not become zero. `wasteUnits` is supported by the fixture shape.
- `decisions` takes precedence even when empty; otherwise use `blockers`.
  Common fields remain `issueUid`, `status`, `title`, `valueAtRisk`, `options`.
- Types `shortage`, `waste`, `buying`, `humidity` have explicit plain-language
  labels. Older `humidity-hold` maps to humidity; other old shortage reasons
  retain shortage treatment.
- With `decisions`, writes use `/decisions/{uid}/decide`. Detail reads first try
  `/decisions/{uid}`, falling back to `/blockers/{uid}` only on HTTP 404 because
  the work order guarantees the old detail route, not the new one. Writes are
  never retried against an alternate route.
- Missing affected-order lists and options render safely. Basket recovery is
  omitted when an option does not report it. New option-specific money fields
  can be added here once their final contract is available.

## Meaning and behavior

Business dates always come from the API. The demo clock label is a deployment
setting; use `BR_CLOCK_MODE=business npm run build` outside the demo. No business
logic reads the workstation date.

Horizon demand includes overdue orders. Shortfall is due minus packable in the
horizon. A basket awaiting receipts says **Waiting for usable stock**, even when
its horizon shortfall is zero. Pick lists include physical picks and existing
reservations; checkmarks are temporary annotations, not stock movements.

Decision values may overlap; do not add them to obtain the headline total.
Negative recovery values remain visible. Counts round to at most two decimal
places; money shows cents when needed. Large values and long names wrap.

The impact graph groups columns larger than four nodes into three nodes plus
an aggregate. All original edges and full identifiers remain in the accessible
text view. Bare UUID labels are shortened in the drawing. The plot scales to
small quantities and uses the dates actually returned by simulation. Requests
leave the simulation period to the backend, supporting both December-only and
January horizons. The comparison remains a policy scenario, not the user's
particular sequence of actions.

A decision sends the visible plan version. Writes are disabled while pending.
A 409 refreshes the plan and options and requires another deliberate choice;
it does not claim that every kind of conflict proves no server work occurred.
Other uncertain failures require review/refresh before retrying. A decision
removed from the refreshed plan gets a completed panel rather than a 404 error.
Graph failure never hides available options.

After any uncertain write or failed plan refresh, the previous plan remains
read-only, including after closing and reopening a decision. A successful new
plan read is required to enable writes again. A detail read alone cannot restore
permission. Requests awaiting the same refresh wait for its actual result;
responses from an older refresh cannot authorize a newer decision. After a
write, any earlier read finishes before a new inventory request is made.

Native BI, SQL and Visual Trace links remain available. Exact issue/trace deep
links still require identifiers absent from the current API; none are invented.

## Verification and screenshots

The HTTP client boundary tests need no browser, dependencies or running server:

```sh
node --experimental-strip-types web/tests/api.test.mjs
```

Run that command from the repository root, or `npm run test:api` from `web/`.
It checks malformed and non-object JSON, expired sessions, 409 conflicts, 422
source-data errors, 503 failures and exactly one submission after a network error.
Malformed successful responses fail visibly instead of becoming empty plans.
The merged bundle was rebuilt with the lockfile versions, including Vite 7.3.8
and TypeScript 5.9.3. Only the assets referenced by `static/index.html` remain.
The sandbox denied the local fixture server, so browser acceptance was not rerun.

From `web/`:

```sh
npm run build
npm run test:unit
npm test
BR_BASE_URL=http://127.0.0.1:52785 npm run test:live
```

`npm run test:unit` runs 39 HTTP client and decision-state tests with Node's built-in runner,
one worker, and no browser or server. It covers stale views, uncertain writes,
refresh failures, overlapping reads/writes, changed versions, invalid versions
and late responses. The
browser regressions also cover reopening an uncertain decision and recovering
after a failed manual refresh; these browser checks are separate from unit tests.

`BR_CHROMIUM` may select an existing Chromium binary. Live tests use the local
demo account above, or `BR_SCO_USERNAME` / `BR_SCO_PASSWORD` from the environment.
They start with an empty browser context and no HTTP credentials. The full test
**completes one native decision**, checks changed plan version and risk, checks
cookie-only requests, blocked writes without the request header, and logout.
It requires an open decision, so do not rerun it on a resolved demo expecting
another action. To refresh screenshots and verify login/logout without changing
business state:

```sh
BR_BASE_URL=http://127.0.0.1:52785 BR_CAPTURE_ONLY=1 npm run test:live
```

Six images in `screenshots/` come from the live stack. The current captures show
state after the accepted recovery decision, including zero open blockers.
`npm test` writes only to `screenshots/fixtures/`, including the four upcoming
decision types. Fixture screenshots cannot overwrite live captures.

Historical UI verification before the engine/resilience integration:

- Build: TypeScript and Vite pass; no extra production dependencies.
- `uvx pytest -q tests`: **96 passed**.
- `npm test`: **12 passed**, including both themes, 390px/1440px, keyboard focus,
  409, uncertain writes, four decision types, headline/date fallback, 30 decisions,
  1/30 graph orders, long labels, large/small/unknown values and text contrast.
- Full live browser: **passed**. `BR-BLK-PART002-20261211`, option A, created
  **765 reservations / 765 pick lines**; value at risk **$419.88 -> $0**.
  Logout denied both reads and writes with HTTP 401.
- Reinstallation and the read-only capture/login/logout pass on the resolved
  stack. Setup rerun preserved the decision and reservations.

Shared acceptance from the repository root:

```sh
UV_CACHE_DIR=/tmp/br-ui2-uv UV_TOOL_DIR=/tmp/br-ui2-uv-tools uvx pytest -q tests
BR_WEB_PORT=52785 BR_SUPERSERVER_PORT=1985 BR_BASE_URL=http://127.0.0.1:52785 bash tests/smoke.sh
```

The unmodified shared smoke **fails at `tests/smoke.py:136` after reservations**.
Its SQL uses `quantity-IFNULL(quantityReserved,0)`. On this IRIS image,
`IFNULL(12,0)` returns NULL, whereas `COALESCE(12,0)` returns 12. Consequently the
SQL skips partly reserved eligible lots although the FEFO API correctly returns
them. `PART004` had 50 units, 12 reserved, and correctly returned 38 available.
This is a test/query mismatch, not a newly established SCO defect.

A diagnostic run replacing only those two IFNULL expressions with COALESCE
**in memory**, without editing shared tests, passed all runtime smoke checks:
six pivots, KPI/SQL comparisons, setup idempotency, native closed issues, FEFO,
picks and both simulations. `/pack-plan` took **0.117 s** in that run. The
canonical smoke still needs that two-expression correction in its owning work
order. No inventory or reservations were reset to hide the failure.

The UI stack remains running on ports 52785/1985. Engine-v2 live data and the
platform's restricted `sam` role require integration acceptance after merge;
only their UI contract compatibility is covered here.
