#!/usr/bin/env bash
# Standalone SCO CE reproduction. Client dependencies: Bash 4+ and curl.
set -euo pipefail
: "${SCO_USERNAME:?Set SCO_USERNAME for the disposable SCO instance}"
: "${SCO_PASSWORD:?Set SCO_PASSWORD for the disposable SCO instance}"
BASE=${SCO_BASE_URL:-http://127.0.0.1:52784}
BASE=${BASE%/}
RUN="SCOD3${BASHPID}${RANDOM}"
DATA=/api/SC/scdata/v1
BI=/api/SC/scbi/v1
MODEL=/api/SC/scmodel/v1
AT=/api/atelier/v1/SC
HTTP= BODY= ENCODED=
declare -a REMOVE=()
HELPER=0
CUBE=0
CUSTOM=0
BP=0
# Escape strings with Bash builtins; no jq, Python, Docker, or local files required.
json_string() {
    ENCODED=${1//\\/\\\\}; ENCODED=${ENCODED//\"/\\\"}
    ENCODED=${ENCODED//$'\n'/\\n}; ENCODED=${ENCODED//$'\r'/\\r}
    ENCODED=${ENCODED//$'\t'/\\t}
    ENCODED="\"$ENCODED\""
}
request() {
    local method=$1 path=$2 result
    local -a args=(--silent --show-error --globoff --connect-timeout 10 --max-time 120
        --user "$SCO_USERNAME:$SCO_PASSWORD" --header 'Content-Type: application/json'
        --request "$method" --write-out $'\n%{http_code}')
    if (( $# == 3 )); then args+=(--data-binary "$3"); fi
    HTTP=000; BODY=
    result=$(curl "${args[@]}" "$BASE$path") || return
    HTTP=${result##*$'\n'}; BODY=${result%$'\n'*}
}
show() { printf 'ACTUAL HTTP %s\n%s\n' "$HTTP" "$BODY"; }
expect() {
    if [[ $HTTP != "$1" ]]; then show >&2; printf 'Unexpected status (wanted %s)\n' "$1" >&2; return 1; fi
}
contains() { [[ $BODY == *"$1"* ]] || { show >&2; printf 'Missing expected marker: %s\n' "$1" >&2; return 1; }; }
query() {
    json_string "$1"; request POST "$AT/action/query" "{\"query\":$ENCODED}"; expect 200
    contains '"errors":[]'
}
install() {
    local name=$1 source=$2
    local line content= sep=
    while IFS= read -r line; do
        json_string "$line"; content+="$sep$ENCODED"; sep=,
    done <<< "$source"
    request PUT "$AT/doc/$name.cls?ignoreConflict=1" "{\"enc\":false,\"content\":[$content]}"
    [[ $HTTP == 200 || $HTTP == 201 ]] || { show; return 1; }
    request POST "$AT/action/compile" "[\"$name.cls\"]"
    expect 200; contains '"errors":[]'
}
record() {
    local path=$1 payload=$2
    REMOVE+=("$DATA/$path/$RUN")
    request POST "$DATA/$path" "$payload"; expect 201
}
cleanup() {
    local rc=$? bad=0 path
    trap - EXIT
    set +e
    for (( n=${#REMOVE[@]}-1; n>=0; n-- )); do
        path=${REMOVE[n]}
        request DELETE "$path"
        [[ $HTTP == 200 || $HTTP == 404 ]] || { printf 'Cleanup failed: %s\n' "$path" >&2; bad=1; }
    done
    if (( HELPER )); then
        query "SELECT SCOBug.${RUN}_Cleanup() AS result" || bad=1
        [[ $BODY == *'"result":"OK"'* ]] || { show >&2; bad=1; }
    fi
    if (( BP )); then
        request DELETE "$AT/doc/SCOBug.${RUN}BP.cls"; [[ $HTTP == 200 || $HTTP == 404 ]] || bad=1
    fi
    if (( CUBE )); then
        request DELETE "$AT/doc/SCOBug.${RUN}Cube.cls"; [[ $HTTP == 200 || $HTTP == 404 ]] || bad=1
    fi
    if (( CUSTOM )); then
        request DELETE "$AT/doc/SC.Data.${RUN}.cls"; [[ $HTTP == 200 || $HTTP == 404 ]] || bad=1
        request POST "$MODEL/updatecustomapi" '{}'; [[ $HTTP == 200 ]] || bad=1
        if (( HELPER )); then
            query "SELECT SCOBug.${RUN}_Prune() AS result" || bad=1
            [[ $BODY == *'"result":"OK"'* ]] || { show >&2; bad=1; }
        fi
    fi
    if (( HELPER )); then
        request DELETE "$AT/doc/SCOBug.$RUN.cls"; [[ $HTTP == 200 || $HTTP == 404 ]] || bad=1
    fi
    if (( bad )); then printf 'CLEANUP FAILED\n' >&2; exit 1; fi
    printf 'CLEANUP OK (owned fixtures removed)\n'
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf 'RUN %s\n' "$RUN"

REMOVE+=("$BI/kpi/definitions/$RUN")
definition="{\"name\":\"$RUN\",\"label\":\"Reproduction\",\"type\":\"DeepSee\",\"baseObject\":\"ProductInventory\",\"status\":\"Active\",\"issueKpi\":false,\"deepseeKpiSpec\":{\"namespace\":\"SC\",\"cube\":\"ProductInventoryCube\",\"kpiMeasure\":\"totalQuantity\",\"valueType\":\"raw\",\"kpiDimensions\":[{\"name\":\"product\",\"cubeDimension\":\"[productCategory].[H1].[productId]\"}]}}"

printf 'EXPECTED: resolutionService from the KPI reference is accepted.\n'
definition=${definition/\"issueKpi\":false/\"issueKpi\":false,\"resolutionService\":\"ReproductionProcess\"}
request POST "$BI/kpi/definitions" "$definition"; show; expect 400; contains 'Invalid JSON input'
definition=${definition/\"resolutionService\"/\"analysisService\"}
request POST "$BI/kpi/definitions" "$definition"; expect 200
printf 'CONTROL analysisService accepted: '; show

printf "REPRODUCED D3\n"
