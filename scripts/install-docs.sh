#!/usr/bin/env bash
# Install in the Compose stack for this checkout, after BasketReady setup.
set -euo pipefail
cd "$(dirname "$0")/.."
export BR_WEB_PORT="${BR_WEB_PORT:-52783}"
export BR_SUPERSERVER_PORT="${BR_SUPERSERVER_PORT:-1983}"
output=$(docker compose exec -T sco iris session IRIS -U SC <<'OS'
set sc=$system.OBJ.LoadDir("/home/irisowner/basketready/src/cls/RESTDocs","ck",.err,1)
if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) halt }
set sc=$system.OBJ.Load("/home/irisowner/basketready/src/cls/BasketReady/Install/Docs.cls","ck")
if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) halt }
set sc=##class(BasketReady.Install.Docs).Run("/home/irisowner/basketready")
if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) halt }
write !,"RESTDOCS_INSTALL_OK=1",!
halt
OS
)
printf '%s\n' "$output"
[[ "$output" == *"RESTDOCS_INSTALL_OK=1"* ]]
printf 'API explorer: http://127.0.0.1:%s/api/docs/?app=%%2Fapi%%2Fbasketready\n' "$BR_WEB_PORT"
