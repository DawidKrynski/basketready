#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
timeout=${BR_READY_TIMEOUT:-300}
[[ "$timeout" =~ ^[1-9][0-9]*$ ]] || { echo 'BR_READY_TIMEOUT must be positive seconds.' >&2; exit 2; }
started=$SECONDS
echo "Waiting up to ${timeout}s for BasketReady setup and application health..."
while (( SECONDS - started < timeout )); do
    container=$(docker compose ps -aq sco)
    if [[ -z "$container" ]]; then
        echo 'No SCO container. Run docker compose up -d first.' >&2
        exit 1
    fi
    state=$(docker inspect --format '{{.State.Status}}' "$container")
    if [[ "$state" == exited || "$state" == dead ]]; then
        if docker compose logs --no-color sco | grep -i 'iris-init.sh.*permission denied' >/dev/null; then
            echo 'SCO cannot read the checkout. See README > Troubleshooting for ZIP and Linux permissions.' >&2
        fi
        echo 'SCO stopped before becoming ready. Inspect docker compose logs sco webgateway.' >&2
        exit 1
    fi
    since=$(docker inspect --format '{{.State.StartedAt}}' "$container")
    logs=$(docker compose logs --no-color --since "$since" sco)
    if [[ "$logs" == *BASKETREADY_SETUP_OK=0* ]]; then
        echo 'Setup reported failure. Inspect docker compose logs sco webgateway.' >&2
        exit 1
    fi
    health=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$container")
    # IPM lifecycle output is in the invoking terminal, not Docker logs.
    mode=$(docker compose exec -T sco printenv BR_INSTALL_MODE)
    if [[ "$health" == healthy && ( "$logs" == *BASKETREADY_SETUP_OK=1* || "$mode" == ipm ) ]]; then
        base=${BR_BASE_URL:-http://127.0.0.1:${BR_WEB_PORT:-52773}}
        BR_BASE_URL="$base" python3 scripts/check-ready.py
        printf 'Ready after %ss of waiting.\nPlan: %s/basketready/index.html\nAPI explorer: %s/api/docs/?app=%%2Fapi%%2Fbasketready\nDashboard: %s/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard\nSummary: %s/api/basketready/v1/summary\n' "$((SECONDS - started))" "$base" "$base" "$base" "$base"
        exit 0
    fi
    sleep 2
done
echo "Timed out after ${timeout}s. Inspect docker compose logs sco webgateway and docker compose ps." >&2
echo 'HTTP 401: check SCO credentials. Port conflict: set BR_WEB_PORT and BR_SUPERSERVER_PORT.' >&2
exit 1
