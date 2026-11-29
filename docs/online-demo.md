# Online demo deployment recipe

Preparation only. No DNS, public service, credentials or scheduled job was
created during local verification. The deployment owner chooses the host and
domain, supplies credentials, then tests this recipe before sharing its URL.
Use a dedicated Linux host/VM with Docker Compose and Caddy 2.8 or newer.
Both SCO and the web gateway images advertise amd64 and arm64/v8; only amd64
runtime has been tested here. Size memory/disk for the SCO image and demo load.

## Start the disposable application

Check out the reviewed revision at `/opt/basketready`. Create a root-readable
`/etc/basketready/compose.env` outside Git, containing:

```dotenv
COMPOSE_PROJECT_NAME=basketready-demo
BR_BIND=127.0.0.1
BR_WEB_PORT=52773
BR_SUPERSERVER_PORT=1972
BR_INSTALL_MODE=docker
```

Use the same project name and environment for interactive operations and the
reset service. Start with:

```bash
cd /opt/basketready
set -a
. /etc/basketready/compose.env
set +a
docker compose up -d
bash scripts/wait-ready.sh
```

Only Caddy's 80/443 ports should be reachable externally. Keep 1972 and 52773
bound to loopback. Point the selected hostname's DNS A/AAAA records at this host;
Caddy obtains its HTTPS certificate when DNS and inbound connectivity are ready.

## Authenticate before proxying

Use a separate guest identity at Caddy. Obtain its bcrypt hash using
`caddy hash-password`; never put the plaintext password in Git or command-line
arguments. Supply these values through a root-owned mode-0600 environment file
for the Caddy service, for example `/etc/basketready/caddy.env`:

- `DEMO_DOMAIN`: the chosen hostname.
- `DEMO_GUEST_USER`: the visitor login.
- `DEMO_GUEST_HASH`: its bcrypt hash.
- `SCO_UPSTREAM_AUTH`: the full `Basic <base64(user:password)>` header for the
  existing demo SCO account, generated and stored privately by the deployment owner.

Base64 is reversible, so protect the last value as a password. The guest login
and SCO identity are distinct. Without replacing the Authorization header,
SCO would receive the guest's credentials and return a second 401.

Install this site block in Caddy's configuration:

```caddyfile
{$DEMO_DOMAIN} {
    basic_auth {
        {env.DEMO_GUEST_USER} {env.DEMO_GUEST_HASH}
    }
    @demo path /csp/basketready/* /api/basketready/* /api/deepsee/v3/SC/* /api/SC/scbi/v1/* /api/SC/scdata/v1/* /csp/broker/*
    handle @demo {
        reverse_proxy 127.0.0.1:52773 {
            header_up Authorization "{env.SCO_UPSTREAM_AUTH}"
        }
    }
    handle / {
        redir /csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard 302
    }
    handle {
        respond "Not exposed by this demo" 404
    }
}
```

The allowlist deliberately omits Atelier, model editing, Management Portal and
Web Gateway administration. BI data and issue APIs remain writable for the demo;
all visitors share a disposable dataset and decisions. This is not tenant
isolation or a production warehouse deployment. The legacy BI viewer can require
additional static asset paths: inspect failed requests during the browser
acceptance step and permit only the needed assets, not an entire admin portal.
When the custom pack-plan UI lands, add its actual route after review.

Add `EnvironmentFile=/etc/basketready/caddy.env` under `[Service]` in a Caddy
systemd drop-in. Validate the Caddyfile with those variables loaded in the same
execution environment, then reload the Caddy service. Do not log the expanded
configuration or Authorization headers. See Caddy's official
[basic_auth](https://caddyserver.com/docs/caddyfile/directives/basic_auth) and
[reverse_proxy header handling](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#headers)
documentation.

## Nightly reset at 04:00 UTC

The demo database is in the SCO container. Recreating only this project's two
services resets decisions and restores committed fixtures. This is intentional
loss of disposable demo state; do not apply this recipe to a real data volume.
The Caddy service and other Docker projects are unaffected.

Create `/etc/systemd/system/basketready-demo-reset.service`:

```ini
[Unit]
Description=Restore BasketReady disposable demo fixtures
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
WorkingDirectory=/opt/basketready
EnvironmentFile=/etc/basketready/compose.env
ExecStart=/usr/bin/docker compose up -d --force-recreate sco webgateway
ExecStart=/usr/bin/bash /opt/basketready/scripts/wait-ready.sh
TimeoutStartSec=600
```

Create `/etc/systemd/system/basketready-demo-reset.timer`:

```ini
[Unit]
Description=Nightly BasketReady demo reset

[Timer]
OnCalendar=*-*-* 04:00:00 UTC
Persistent=true
Unit=basketready-demo-reset.service

[Install]
WantedBy=timers.target
```

Validate with `systemd-analyze verify`, then `systemctl daemon-reload` and
`systemctl enable --now basketready-demo-reset.timer`. Check the first manual
reset using `systemctl start basketready-demo-reset.service` and
`journalctl -u basketready-demo-reset.service`. A nonzero readiness exit must be
treated as a failed reset, not a successful but empty website. There is brief
nightly downtime while SCO starts; do not run an unattended Git pull during reset.

## Acceptance before sharing the URL

1. Check `/api/basketready/v1/summary` without credentials: expect 401 from Caddy.
2. Sign in over HTTPS and follow [the judge script](judges-script.md). Verify
   dashboard assets, FEFO, issue details and one real workflow decision.
3. Confirm `/api/atelier/v1/SC/` and `/csp/sys/` return 404 even after guest login.
4. Confirm the superserver and gateway ports cannot be reached from another host.
5. Run one reset and wait for readiness. Expect six KPIs, 432 weather hours,
   18 daily aggregates and two pending humidity workflows again.
6. Record the approved URL in the README bonus table only after that acceptance.

Public TLS, guest authentication, visual asset loading and the timer have not
been exercised on a deployment host by the local development task.
