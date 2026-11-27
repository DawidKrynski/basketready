#!/bin/bash
# Runs inside the sco container after IRIS has started (iris-main --after).
# Loads the BasketReady classes into the SC namespace and runs the one-time setup.
set -e
APP=/home/irisowner/basketready
iris session IRIS -U SC <<OS
 set sc=\$system.OBJ.LoadDir("$APP/src/cls","ck",.err,1)
 if 'sc { do \$system.Status.DisplayError(sc) zhalt 1 }
 set sc=##class(BasketReady.Setup).Run("$APP")
 if 'sc { zhalt 1 }
 halt
OS
