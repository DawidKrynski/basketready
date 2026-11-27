#!/bin/bash
# Bootstrap custom SCO objects before compiling classes that depend on them.
set -euo pipefail
APP=/home/irisowner/basketready
output=$(iris session IRIS -U SC <<OS
 set sc=\$system.OBJ.Load("$APP/src/cls/BasketReady/Setup.cls","ck")
 if sc { set sc=##class(BasketReady.Setup).Run("$APP") }
 write !,"BASKETREADY_SETUP_OK=",\$system.Status.IsOK(sc),!
 halt
OS
)
printf '%s\n' "$output"
[[ "$output" == *"BASKETREADY_SETUP_OK=1"* ]]
