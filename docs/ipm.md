# IPM installation on SCO CE

The tested target is SCO CE `2026.1-1.7.3` (IRIS `2026.1.0.234.1com`), namespace
`SC`, with Embedded Python and a reachable SCO web gateway. Installation loads
the bundled demo data and adjusts the local demo users' forced-password-change
flags. Use a dedicated demo instance and an account with installation privileges.

## Fresh Compose instance

Do not switch modes on a populated container expecting a clean test. For a new
checkout/project, run:

```bash
export BR_INSTALL_MODE=ipm
docker compose up -d
docker compose logs -f sco
```

After the log says **BasketReady bootstrap deferred**, exit log following with
Ctrl-C. The container remains running, initially unhealthy because the app has
not been installed. Then:

```bash
bash scripts/install-ipm.sh
docker compose exec sco iris session IRIS -U SC
```

In SC:

```objectscript
zpm "load /home/irisowner/basketready -DNoTransaction=1"
halt
```

Run `bash scripts/wait-ready.sh`, then open the URLs it prints. The IPM lifecycle
prints `BASKETREADY_SETUP_OK=1` in the interactive terminal. The health probe
checks the same application state as Docker mode, including native workflows.

## Existing SCO container

Mount this checkout read-only at `/home/irisowner/basketready`, or copy it into
the container. The installer needs `src/`, `data/` and `module.xml`. Keep the
Compose service name `sco` to use the helper script; otherwise download the
[official IPM installer](https://pm.community.intersystems.com/packages/zpm/0.10.10/installer),
copy it to a readable path and load it in a `%SYS` terminal:

```objectscript
do $system.OBJ.Load("/tmp/basketready-ipm.xml","ck")
zpm "enable -map -namespaces SC"
zpm "version"
zn "SC"
zpm "load /home/irisowner/basketready -DNoTransaction=1"
```

Set `BR_SCO_BASE` to a gateway URL reachable **inside** the SCO container, plus
`BR_SCO_USERNAME` and `BR_SCO_PASSWORD` matching the existing SCO account. These
variables configure API calls, not account creation. The supplied Compose
network uses `http://webgateway:80`. Without it, `localhost` refers to the SCO
container itself, not a separate gateway container or the host.

The helper downloads over HTTPS with curl's certificate verification enabled.
It pins IPM 0.10.10; `BR_IPM_VERSION` allows another explicit version. The XML
must be readable by `irisowner`: `docker compose cp` preserves permissions.
No registry credentials are required for local loading. The helper explicitly
maps the manager into `SC`, including its document handler.
See the [official IPM installation guide](https://github.com/intersystems/ipm#installing-the-intersystems-package-manager-client)
and [manifest reference](https://github.com/intersystems/ipm/wiki/03.-IPM-Manifest-(module.xml)).

## Lifecycle and limitations

[The manifest](../module.xml) initially compiles only
`BasketReady.Install.IPM`. It copies `src/`, `data/` and the prebuilt `web/static/` bundle into
`${mgrdir}basketready/`, then calls the installer **after Activate**. The installer
loads and invokes `BasketReady.Setup.Run`, which creates SCO weather objects
before compiling their dependent DTL, cubes and application classes. Packaging
the whole class tree as a normal eagerly compiled resource would reverse this
necessary order on a clean instance.

`-DNoTransaction=1` is required: the CSV loader owns per-file transactions, and
Setup calls SCO REST endpoints from other sessions. IPM activation otherwise wraps
the hook in an outer transaction, causing `Loader requires no active transaction`.
The adapter rejects that case before modifying application data. File-level
rollback remains in the loader; an entire installation is not atomic. A failed
installation can be retried on the dedicated demo instance.

The shared refresh adapter handles bounded cube-lock retries in both modes.
The installer never retries the entire setup for a cube lock.
Copies are retained inside the instance, so runtime Python and replay files do
not depend on an IPM download cache or a developer's source mount. The package
is a demo installer, not a transactional migration of an existing warehouse.
Uninstalling it does not undo SCO data, registered tasks, workflow objects or
web applications. Recreate a disposable container for a clean removal.

`zpm "install basketready"` requires registry publication, which is pending.
No package was published as part of this work.

## Runtime verification

The platform acceptance results below supersede the earlier installer snapshot.
Verified on 2026-11-29, Linux amd64 with images already available locally:

| Measurement | Seconds |
| --- | ---: |
| Docker `up -d` through full application readiness | 42.15 |
| Official IPM 0.10.10 installer and namespace mapping | 17.52 |
| IPM application `load` | 27.66 |
| IPM `load` through full application readiness | 32.53 |

Both clean paths passed the complete smoke suite, including 96 live weather
hours, six KPI comparisons/pivots, native packing decisions as `sam`, and
application readiness. Both passed the security/health and in-process platform
adapter checks. A live mode with no stored observations also passed readiness. After IPM smoke, appDir remained `/usr/irissys/mgr/basketready`.
The test setup repetition now uses the installed appDir in both smoke modules.

Host suite: **108 passed**. ShellCheck and lint of the changed documents passed.
Full repository Markdown lint still fails on existing raw tabs and HTML details
in `docs/sco-bugs/`; those files were not changed.

Each up/down cycle left `git status --porcelain` unchanged. `down -v` removed
the gateway volume; the checkout's gateway directory contained only CSP.ini
and CSP.conf, both owned by the invoking user. The final stack is left running.

Both paths are rechecked on isolated, disposable SCO CE 2026.1-1.7.3 containers,
with only one stack running at a time. The web UI bundle is included in IPM
FileCopy so package runtime does not depend on the original source mount.

Commands (set the port environment on every invocation):

```bash
export BR_WEB_PORT=52782 BR_SUPERSERVER_PORT=1982
export BR_BASE_URL=http://127.0.0.1:52782
export BR_TEST_OPERATOR=1 BR_VERIFY_LIVE=1
bash scripts/wait-ready.sh
bash tests/smoke.sh
python3 tests/smoke_platform.py
```

The additional platform check completes a separate native humidity workflow as
`sam`, verifies protected applications and source SQL privileges, and compares
operator HTTP 403 on the Portal users page with administrator HTTP 200.
It leaves its test issue closed; use only on the disposable acceptance stack.
The read-lock check holds the refresh lock in a separate IRIS process and
verifies that a summary request waits for its release.
The in-process adapter checks in `tests/PlatformChecks.cls` verify source
switching, archive retention, stale metadata, thresholds, orphan cleanup and
valuation. Unit tests cover invalid live values and bounded #20005 retries.

Compatibility findings on this exact image:

- Direct installation of IPM into `SC` fails while importing its own manifest:
  `ERROR #5770: Object open failed because Name key value zpm was not found`.
  Observed with official installers 0.10.10, 0.10.5 and 0.9.2. The image has
  package metadata even though its package-manager CLI is unavailable initially.
  Installing 0.10.10 into `%SYS` succeeds; the helper uses this route. The cause
  of the failed indexed metadata lookups in `SC` is not established.
- A visible `zpm version` in `SC` is insufficient: without explicit
  `enable -map -namespaces SC`, loading the application gives `ERROR #5844:
  User defined document basketready.ZPM not supported`. The explicit map
  registers the document handler as well as exposing the manager.
- Bare `load` runs activation in a transaction; use the documented
  `-DNoTransaction=1` flag. A manifest default alone did not disable batch
  activation transactions in IPM 0.10.10.

These are observed compatibility failures/workarounds, not independently
confirmed vendor defects or submitted bug reports.

## Additional platform findings

- The native single-issue endpoint can return HTTP 500
  `<UNDEFINED>GetIssueById+2^datamodelAPI.impl.1 *statusCode` to `sam` while a new
  analysis has not reached workflow. The same issue returned 200 to SuperUser,
  and returned 200 to `sam` after workflow creation. A separate SELECT grant on
  IssueAnalysis did not eliminate all occurrences. This is a candidate SCO
  error-handling defect, not an established root cause. Acceptance polls the
  issue collection during transitions and fetches detail after workflow/closure.
  The 500 emits a severity-2 REST message; the final tests using collection
  polling emit no such message. Clients should use that workaround too.
- Removing custom HumidityDay source rows and evaluating an empty humidity cube
  returned `totalImpactedRecords=0, closedIssue=0`, leaving earlier issues open.
  The application now explicitly marks linked issues closed/noLongerValid when
  reconciling orphaned or inactive-source days, before removing those days.
- Embedded Python `iris.sql.exec` can raise SQLError on a DELETE matching zero
  rows (SQLCODE 100). Projection switching and test cleanup check for rows first.
  This is an adapter behavior, not a claimed SCO defect.

During an additional full live-mode check Open-Meteo returned HTTP 503. The
poll completed without replay ingestion, reported stale data, and switching
back restored replay from its separate history. Successful live retrieval was
verified independently in both clean-path smoke suites.

A health request overlapping a cube rebuild previously caused native
`<INVALID OREF>ConstructKpiValueResponse+2` (the error family already described
in the SCO reference). KPI value reads through the application adapter now hold
`refreshLock` across the native HTTP call, preventing that race without changes
to the REST dispatch class. The health probe may still report genuine setup or
service failures; it is independent of IRIS's historical alert state.
