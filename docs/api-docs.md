# Automatic interactive API documentation

RESTDocs is an independent package for compiled `%CSP.REST` applications.
It reads the namespace's enabled web applications from `Security.Applications`,
then builds OpenAPI 3.0.3 from their compiled `XData UrlMap`, method signatures
and documentation comments. No handwritten specification, source checkout of
the documented application, external service or runtime package download is needed.

- Explorer: `/api/docs/?app=%2Fapi%2Fbasketready`
- Registry: `/api/docs/apps`
- Specification: `/api/docs/openapi.json?app=%2Fapi%2Fbasketready`

Select an application, expand an operation, choose **Authorize** if it needs
Basic credentials, then **Try it out** and **Execute**. Calls go directly to the
selected application on the same origin, with the current browser credentials
or the credentials entered in Swagger UI. These are real calls, including any
mutations the selected operation performs. Credentials are not saved in local
storage. Switching application recreates the explorer and clears its explicit
authorization state; browser-managed authentication and sessions remain subject
to the browser and the target application's settings.

![Generated API explorer with an executed request](img/api-docs.png)

## Installation in BasketReady

The [standard Docker setup](../README.md#run-with-docker-path-a) installs
RESTDocs automatically. [BasketReady.Setup](../src/cls/BasketReady/Setup.cls)
loads the classes and calls [the installer](../src/cls/BasketReady/Install/Docs.cls).

Open the [local explorer](http://127.0.0.1:52773/api/docs/?app=%2Fapi%2Fbasketready)
and sign in with the local demo account. Expand `GET /v1/summary` and choose
**Try it out**, then **Execute**. Look for the plan date and humidity exposure.
To test a warehouse scanner integration, try `GET /v1/lots/next` with an item
from the pick list. After **Authorize** and **Try it out**, enter `PART004`
in the required `item` field. Leave the three optional fields empty. Before
inspection expect 60 available units expiring 2027-01-24. Try `PART002` for a
404 with rejection reasons on the same initial stock. The summary returns
`asOf` and `planDate` of 2026-12-14, with `snapshotDate` of 2026-12-11.

## Reuse in another project

Copy `src/cls/RESTDocs` and `src/python/restdocs` (including `assets` and its
licenses). No BasketReady classes or Python modules are dependencies. In the
namespace containing the APIs:

```objectscript
set sc=$system.OBJ.LoadDir("/opt/project/src/cls/RESTDocs","ck",.errors,1)
set sc=##class(RESTDocs.Installer).Run("/opt/project/src/python","/api/docs")
```

Check both returned statuses. The installer validates local files, creates or
updates only its own web application, and refuses an existing path belonging to
another dispatch class or namespace. Repeated installation is safe. The Python
directory must remain readable by IRIS. Embedded Python is required; parsing
uses only the Python standard library.

The default documentation resource is `%Development` and password authentication
is mandatory. Installation requires permission to manage web applications.
Readers need access to the class dictionary and the `Security.Applications`
registry in `%SYS`; RESTDocs does not grant application roles or elevate the
caller. Applications with a `Resource` the caller cannot use are omitted.
Method-specific authorization still runs in the target API when trying a call.
The local demo is verified with its existing SuperUser account. Permission
sets for other deployments must be configured by their administrator.

The supplied gateway configuration adds a Basic challenge on `/api/docs`.
This is needed on the tested SCO image because its default REST login returns
401 without `WWW-Authenticate` before authentication. The underlying cause has
not been isolated. If another gateway already sends the challenge, no extra
configuration is needed. Use the equivalent challenge rule on your gateway
when necessary; the package also accepts preauthenticated requests. Do not
enable anonymous access to the namespace or grant application roles as a workaround.

To generate a specification programmatically, after installation:

```objectscript
write ##class(RESTDocs.Generator).Generate("MyApp.REST","/api/myapp")
```

Optionally install the three-route demonstration:

```objectscript
set sc=##class(RESTDocs.Installer).Application("/api/restdocs-demo","RESTDocs.Demo.REST")
```

Open `/api/docs/?app=%2Fapi%2Frestdocs-demo`. `GET /ping` demonstrates a response
example; `GET /items/:id` demonstrates an integer path argument and a date query;
`GET /v1/echo/:value` is forwarded to `RESTDocs.Demo.Nested` and has no tags.
The installer does not enable the demo web application unless explicitly called.

## Optional documentation tags

Ordinary `///` comments become the operation description, with the first line
as its summary. Tags occupy one line each:

```objectscript
/// Find inventory for an item.
/// @tag Inventory
/// @query item! string Required item identifier
/// @query asOf date Business date
/// @query limit integer Maximum number of results
/// @response 200 {"items":[{"id":7}]}
/// @response 400 {"error":"invalid-item"}
ClassMethod Items() As %Status
```

- `@tag <label>` can be repeated. Otherwise the implementing class is the tag.
- `@query <name>[!] <type> <description>` declares a query parameter. `!` marks
  it required. Without `!` it is optional. Supported scalar types include
  string, integer, number/numeric, boolean, date and date-time/timestamp,
  including their corresponding `%Library` types.
- `@response <HTTP status|default> <single-line JSON>` attaches an example. It
  does not infer a formal response schema from one sample.
- `:name` in a route becomes `{name}` and a required path parameter. Its type
  comes from the corresponding positional method argument, or string when
  unavailable. Signatures are also included as `x-iris-signature` and
  `x-iris-return-type`; an ObjectScript `%Status` return is not an HTTP response.
- Unannotated routes remain visible with their method name and existing prose,
  and an explicitly unspecified default response. Internal arguments are not
  guessed to be query parameters. Invalid tags produce visible documentation
  notes instead of hiding the route.

## Discovery and cache behavior

The parser handles XML namespaces, routes with multiple HTTP verbs, nested
`Map Prefix`/`Forward` dispatch classes, inherited metadata, and
`Call="Package.Class:Method"` targets. Cyclic maps produce a warning. Duplicate
path/method pairs keep the first route and produce a warning.

Each worker caches at most 32 documents, separately for namespace, dispatch
class and application base path. Every request checks the compiled
`TimeChanged` timestamp of the dispatch, forwarded classes, method owners and
superclasses. A changed timestamp regenerates the document. Compilation
during generation is detected and retried, at most three times. No installer,
cache-clearing command or worker restart is necessary after a class compiles.
Uncompiled source changes do not alter the running API's documentation.
The registry is read fresh and JSON responses use `Cache-Control: no-store`.

## How this addresses DPI-I-767

The [idea and discussion](https://ideas.intersystems.com/ideas/DPI-I-767)
request automatic interactive documentation, including legacy dispatch classes,
and updates as those classes evolve. The comments distinguish schema-generation
utilities from a ready-to-use interactive explorer and refer to the native
specification-first facilities.

| Request | Implementation |
| --- | --- |
| Discover REST APIs without individually wiring documentation | One installed namespace-level application discovers enabled `%CSP.REST` web apps from the registry. |
| Generate from routes, signatures and annotations | Compiled UrlMap, path argument types, method comments and optional query/response tags generate OpenAPI 3.0.3. |
| Interactive documentation and testing | Vendored Swagger UI, application picker, Basic authorization and direct same-origin try-it calls. |
| Stay synchronized with the implementation | Compile timestamp checks include nested dispatches, inherited members and external method owners. |
| Support legacy applications | The [optional demo](#reuse-in-another-project) exposes `GET /v1/echo/{value}` from a [nested dispatch class](../src/cls/RESTDocs/Demo/Nested.cls) without structured documentation tags. The explorer reads the path parameter from the route and method signature. |
| Reduce per-project manual setup | One installer enables discovery across the namespace. BasketReady adds query tags so Sam can enter a component ID and check eligible stock directly in the explorer. |

This package supplies a central `/api/docs` endpoint after one installation.
It does not patch IRIS to inject `/docs` into every application's dispatch map
at class creation time. Specification-first generated dispatch classes can be
listed, but full original specification schemas are not imported or merged.
Contest eligibility and bonus points are determined by the organizers.

## Limits

- The generator describes literal UrlMap routes and named `:parameters`.
  Arbitrary custom dispatch code, regular-expression route syntax, runtime
  conditions and alternative routes collapsing to the same OpenAPI path cannot
  all be represented faithfully. These require an explicit specification.
- Query parameters and JSON response examples need tags. Request bodies,
  complex object schemas, content negotiation, OAuth and API-key authentication
  are not inferred. The advertised security scheme is Basic; actual API
  authorization remains authoritative.
- Maximum nested dispatch depth is 32. Metadata removed from deployed classes
  cannot be reconstructed; unavailable method metadata gets a fallback label.
  A missing dispatch or malformed UrlMap is an explicit documentation error.
- There is no automatic refresh of an already open browser view. Reload it or
  reselect the application to request the current compiled document.
- The local setup uses HTTP on loopback. Deploy Basic authentication behind
  HTTPS when serving it outside the local machine.

## Bundled UI and verification

`src/python/restdocs/assets` vendors Swagger UI **5.36.0** from the official
[`swagger-ui-dist` distribution](https://www.npmjs.com/package/swagger-ui-dist).
Only the bundle, CSS, Apache-2.0 license, NOTICE and bundle license notices are
included, about 2.03 MB before compression. Source maps and unused distributions
are omitted. Four Unicode dash characters in the bundle were replaced with
ASCII hyphens to follow the repository's text convention; this is recorded in
NOTICE. RESTDocs' own HTML, JavaScript and CSS live alongside it.
The remote validator is disabled and the explorer makes no CDN requests.

```sh
uvx pytest -q tests
BR_WEB_PORT=52783 BR_SUPERSERVER_PORT=1983 BR_BASE_URL=http://127.0.0.1:52783 bash tests/smoke.sh
# Documentation checks only, including idempotent installation and recompilation:
BR_WEB_PORT=52783 BR_SUPERSERVER_PORT=1983 BR_BASE_URL=http://127.0.0.1:52783 python tests/smoke_restdocs.py
# Install Playwright outside the checkout, then run the real browser check:
npm install --prefix /tmp/restdocs-browser --no-audit --no-fund playwright@1.61.1
RESTDOCS_PLAYWRIGHT=/tmp/restdocs-browser/node_modules/playwright BR_BASE_URL=http://127.0.0.1:52783 node tests/restdocs-browser.cjs
```

Playwright needs its Chromium binary installed (`playwright install chromium`
if it is not already available). The browser script checks an authenticated
BasketReady Summary call, a PART004 lookup and a demo request with path/query parameters, rejects
external requests, and writes `docs/img/api-docs.png`. Runtime tests temporarily
add and compile a fourth demo route, verify it in the same cached process and
through HTTP, then reload the original class in a `finally` block. They do not
edit the source files. Use only an isolated local test stack for smoke checks.
