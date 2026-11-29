#!/bin/bash
# Bootstrap custom SCO objects before compiling classes that depend on them.
set -euo pipefail
APP=/home/irisowner/basketready
if [[ "${BR_INSTALL_MODE:-docker}" == ipm ]]; then
    echo 'BasketReady bootstrap deferred: run scripts/install-ipm.sh, then zpm load in SC.'
    exit 0
fi
if [[ "${BR_INSTALL_MODE:-docker}" != docker ]]; then
    echo 'BR_INSTALL_MODE must be docker or ipm.' >&2
    exit 1
fi
output=$(iris session IRIS -U SC <<OS
 set sc=\$system.OBJ.Load("$APP/src/cls/BasketReady/Install/IPM.cls","ck")
 if sc { set sc=##class(BasketReady.Install.IPM).Run("$APP") }
 if 'sc { write !,"BASKETREADY_SETUP_OK=0",! }
 halt
OS
)
printf '%s\n' "$output"
if [[ "$output" != *"BASKETREADY_SETUP_OK=1"* ]]; then
    echo 'BasketReady setup failed. Inspect docker compose logs sco webgateway.' >&2
    echo 'For HTTP 401, check the configured SCO account and forced password change.' >&2
    exit 1
fi
