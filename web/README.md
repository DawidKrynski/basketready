# Monday Pack Plan

A small warehouse planning screen for CrunchCo. Vanilla TypeScript and Vite;
no browser framework, chart library, remote fonts, analytics, or API keys.

## Open the live screen

Start the demo stack from the repository root:

```sh
docker compose up -d
```

After setup, open **http://127.0.0.1:52773/basketready/index.html**. This stable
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
`static/` is the deployable minified bundle, about 57 KB uncompressed / 19 KB
gzipped including HTML. Production builds contain no fixture adapter or JSON.
No Node installation is required inside IRIS. Setup already calls
`BasketReady.Install.WebUI.Install(appDir)`; it compiles `web/iris/*.cls` and
updates its application settings idempotently.

To install changed classes manually from the repository root:

```sh
docker compose exec -T sco iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.Load("/home/irisowner/basketready/src/cls/BasketReady/Install/WebUI.cls","ck")
if sc { set sc=##class(BasketReady.Install.WebUI).Install("/home/irisowner/basketready") }
write !,"WEB_INSTALL_OK=",$system.Status.IsOK(sc),!
halt
OS
```

Live development: `npm run dev` proxies `/api` and `/csp` to port 52773.
Override with `BR_API_TARGET`. Sign in at
`http://127.0.0.1:5178/csp/pack/BasketReady.Home.cls`, then visit the dev server
root; API requests retain the `/csp/pack/` session cookie.

## Review fixtures without IRIS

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

The [API contract](../docs/api-contract.md) describes the live responses.
The screen loads the top ten decisions first, then retrieves any additional
pages using the same plan version. An inconsistent page invalidates writes.
Type filters retain the original global rank. The action above the queue
highlights the largest estimated gain in baskets among the recommendations.
The queue ranks by estimated net benefit in dollars.

## Meaning and behavior

Business dates always come from the API. The demo clock label is a deployment
setting; use `BR_CLOCK_MODE=business npm run build` outside the demo. No business
logic reads the workstation date.

Horizon demand includes overdue orders. Shortfall is due minus packable in the
horizon. A basket awaiting receipts says **Awaiting supply**, even when
its horizon shortfall is zero. Pick lists include physical picks and existing
reservations; checkmarks are temporary annotations, not stock movements.

Decision values may overlap; do not add them to obtain the headline total.
Filter picks by zone, component, lot or order. The printout includes visible lines only. Counts round to at most two decimal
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
BR_BASE_URL=http://127.0.0.1:52773 npm run test:live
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
**completes one native decision** on a fresh replay, checks changed plan version and risk, checks
cookie-only requests, blocked writes without the request header, and logout.
It requires an open decision, so do not rerun it on a resolved demo expecting
another action. To refresh screenshots and verify login/logout without changing
business state:

```sh
BR_BASE_URL=http://127.0.0.1:52773 BR_CAPTURE_ONLY=1 npm run test:live
```

Use `BR_CDP` to connect the browser tests to an isolated local Chromium
debugging endpoint. Each test uses a new browser context.

The [live screenshots](screenshots/) show a fresh installation. The
[decision view](screenshots/desktop-decision.png) shows the inspection workflow.
The synthetic cases under `screenshots/fixtures/` are separate. Browser tests
cover stale data, uncertain writes, queue pagination, scrolling, filtering,
lot lookup, print layout, themes and fractional forecast accumulation.
