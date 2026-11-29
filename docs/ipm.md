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
`BasketReady.Install.IPM`. It copies `src/` and `data/` into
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

The same entry point handles the bounded startup cube-lock retry in Docker mode.
Copies are retained inside the instance, so runtime Python and replay files do
not depend on an IPM download cache or a developer's source mount. The package
is a demo installer, not a transactional migration of an existing warehouse.
Uninstalling it does not undo SCO data, registered tasks, workflow objects or
web applications. Recreate a disposable container for a clean removal.

`zpm "install basketready"` requires registry publication, which is pending.
No package was published as part of this work.

## Runtime verification

Clean-instance verification on 2026-11-29: official IPM 0.10.10 installed and
mapped in **20 seconds**. Application `load` took **18 seconds**;
full readiness including native workflows took **128 seconds** from invoking
`load`. The instance had neither `BasketReady.Setup` nor
`SC.Data.WarehouseWeather` before loading. Activation returned success and
`^BasketReady("appDir")` was `/usr/irissys/mgr/basketready`.

Full runtime smoke passed with `BR_VERIFY_LIVE=1`: six KPI definitions and
six executable pivots; supplier and warehouse measures matched independent SQL;
setup repetition kept 432 weather hours, 18 days, two issues, four production
items, one refresh task and one workflow membership. Completing option A closed
a native humidity workflow. Strict Open-Meteo retrieval returned 96 hourly
observations with replay fallback disabled.

```bash
BR_WEB_PORT=52782 BR_SUPERSERVER_PORT=1982 BR_INSTALL_MODE=ipm \
  BR_BASE_URL=http://127.0.0.1:52782 BR_VERIFY_LIVE=1 bash tests/smoke.sh
```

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
