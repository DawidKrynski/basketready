#!/usr/bin/env bash
# Standalone SCO CE reproduction. Client dependencies: Bash 4+ and curl.
set -euo pipefail
: "${SCO_USERNAME:?Set SCO_USERNAME for the disposable SCO instance}"
: "${SCO_PASSWORD:?Set SCO_PASSWORD for the disposable SCO instance}"
BASE=${SCO_BASE_URL:-http://127.0.0.1:52784}
BASE=${BASE%/}
RUN="SCOCHECK${BASHPID}${RANDOM}"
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

helper() {
    # Built-in cube build and narrow analysis cleanup via documented Atelier APIs.
    # Business rows are always created through scdata REST.
    local source
    source=$(printf '%s\n' "Class SCOBug.$RUN Extends %RegisteredObject {" 'Parameter ReproUID = "'"$RUN"'";' '
ClassMethod Build(cube As %String) As %String [ SqlProc ]
{
 set ^SCOBug(..#ReproUID,"cube")=cube
 set sc=##class(%DeepSee.Utils).%BuildCube(cube,0,0)
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 quit "OK"
}
ClassMethod Tick() As %String [ SqlProc ]
{
 hang 1
 do ##class(SC.Core.Tasks.CheckIssueAnalysisStatus).%New().OnTask()
 do ##class(SC.Core.Tasks.CleanUpIssues).%New().OnTask()
 quit "OK"
}
ClassMethod Track(uid As %String) As %String [ SqlProc ]
{
 set i=##class(SC.Data.Issue).uidIndexOpen(uid)
 if $isobject(i) { set ^SCOBug(uid,"issueId")=i.%Id() }
 quit "OK"
}
ClassMethod Cleanup() As %String [ SqlProc ]
{' " set uid=\"$RUN\"" '
 set id=$get(^SCOBug(uid,"issueId"))
 if +id>0 {
 set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=?",id)
 while rs.%Next() {
 set a=##class(SC.Core.Data.Internal.IssueAnalysis).%OpenId(rs.%Get("ID"))
 if $isobject(a) {
 for n=1:1:a.scenarios.Count() { set s=a.scenarios.GetAt(n) if $isobject(s) { do s.%DeleteId(s.%Id()) } }
 do a.%DeleteId(a.%Id())
 }
 }
 }
 set cube=$get(^SCOBug(uid,"cube"))
 if cube=uid { do ##class(%DeepSee.Utils).%KillCube(cube) }
 if cube="ProductInventoryCube" { do ##class(%DeepSee.Utils).%BuildCube(cube,0,0) }
 set name=$get(^SCOBug(uid,"bp"))
 if $length(name) {
 set p=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
 for n=p.Items.Count():-1:1 { if p.Items.GetAt(n).Name=name { do p.Items.RemoveAt(n) } }
 set sc=p.%Save()
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 set items=##class(%SQL.Statement).%ExecDirect(,"SELECT ID FROM Ens_Config.Item WHERE Name=?",name)
 while items.%Next() { set sc=##class(Ens.Config.Item).%DeleteId(items.%Get("ID")) }
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 set sc=##class(Ens.Director).UpdateProduction(30)
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 }
 kill ^SCOBug(uid)
' '
 quit "OK"
}
ClassMethod Prune() As %String [ SqlProc ]
{
 set x=##class(%Dictionary.XDataDefinition).%OpenId("datamodelAPI.spec||OpenAPI")
 set j=##class(%DynamicObject).%FromJSON(x.Data)
 if j.definitions.%IsDefined(..#ReproUID) {
 do j.definitions.%Remove(..#ReproUID)
 do x.Data.Clear(),x.Data.Write(j.%ToJSON())
 set sc=x.%Save()
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 set sc=$system.OBJ.Compile("datamodelAPI.spec","ck")
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 }
 quit "OK"
}
ClassMethod SetupBP() As %String [ SqlProc ]
{
 set name="SCOBug."_..#ReproUID_"BP"
 set p=##class(Ens.Config.Production).%OpenId("SC.Core.BP.SCDefaultProduction")
 set i=##class(Ens.Config.Item).%New(),i.Name=name,i.ClassName=name,i.Enabled=1,i.PoolSize=1
 do p.Items.Insert(i)
 set sc=p.%Save()
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 set ^SCOBug(..#ReproUID,"bp")=name
 set sc=##class(Ens.Director).UpdateProduction(30)
 if $system.Status.IsError(sc) { quit $system.Status.GetErrorText(sc) }
 quit "OK"
}
}')
    # No cube-name-dependent mutation is hidden in Cleanup.
    HELPER=1
    install "SCOBug.$RUN" "$source"
}
build() { query "SELECT SCOBug.${RUN}_Build('$1') AS result"; contains '"result":"OK"'; }

record locations "{\"uid\":\"$RUN\",\"name\":\"Reproduction warehouse\",\"country\":\"US\"}"

record products "{\"uid\":\"$RUN\",\"name\":\"Reproduction product\",\"productCategory\":\"$RUN\"}"
record productinventories "{\"uid\":\"$RUN\",\"productId\":\"$RUN\",\"siteLocationId\":\"$RUN\",\"quantity\":3}"

helper
request PATCH "$DATA/productinventories/$RUN" '{"quantity":1,"expirationDate":"2000-01-01T00:00:00Z"}'; expect 200
REMOVE+=("$DATA/productinventories/${RUN}Second")
request POST "$DATA/productinventories" "{\"uid\":\"${RUN}Second\",\"productId\":\"$RUN\",\"siteLocationId\":\"$RUN\",\"quantity\":2,\"expirationDate\":\"2099-01-01T00:00:00Z\"}"; expect 201
build ProductInventoryCube

REMOVE+=("$BI/kpi/definitions/$RUN")
definition="{\"name\":\"$RUN\",\"label\":\"Reproduction\",\"type\":\"DeepSee\",\"baseObject\":\"ProductInventory\",\"status\":\"Active\",\"issueKpi\":false,\"deepseeKpiSpec\":{\"namespace\":\"SC\",\"cube\":\"ProductInventoryCube\",\"kpiMeasure\":\"totalQuantity\",\"valueType\":\"percentage\",\"kpiDimensions\":[{\"name\":\"product\",\"cubeDimension\":\"[productCategory].[H1].[productId]\"}]}}"

definition=${definition/\"valueType\":\"percentage\"/\"valueType\":\"percentage\",\"kpiConditions\":[\"[expirationStatus].[H1].[status].\&[Expired]\"]}
request POST "$BI/kpi/definitions" "$definition"; expect 200
printf 'B2 CONTROL: exact fraction 1/3, observe the percentage representation.\n'
request GET "$BI/kpi/values/$RUN?kpiFilter=(product,$RUN)"; show; expect 200; contains '"value":34'; contains '"rawValue":1,"baseValue":3'
definition=${definition/\"percentage\"/\"raw\"}
request PUT "$BI/kpi/definitions/$RUN" "$definition"; expect 200
printf 'B4 CONTROL: two inventory rows for one product; expect one expanded member.\n'
request GET "$BI/kpi/values/$RUN?expandDimension=product"; show; expect 200
needle="\"label\":\"$RUN\""; rest=$BODY; count=0
while [[ $rest == *"$needle"* ]]; do rest=${rest#*"$needle"}; (( count+=1 )); done
[[ $count == 1 ]]
printf 'B3 secondary CONTROL: unknown expansion is silently ignored.\n'
request GET "$BI/kpi/values/$RUN?expandDimension=Unknown&kpiFilter=(product,$RUN)"; show; expect 200
record issues "{\"uid\":\"$RUN\",\"description\":\"Control issue\",\"triggerType\":\"API\",\"impactedObjectType\":\"Location\",\"impactedObjectId\":\"$RUN\"}"
printf 'B5 duplicate CONTROL: a duplicate with all required fields returns a clear 400.\n'
request POST "$DATA/issues" "{\"uid\":\"$RUN\",\"description\":\"Control issue\",\"impactedObjectType\":\"Location\",\"impactedObjectId\":\"$RUN\"}"; show; expect 400; contains 'UID already exists'
printf 'D7 CONTROL: PUT to an absent issue is not upsert; missing body uid is rejected.\n'
request PUT "$DATA/issues/${RUN}Absent" "{\"uid\":\"${RUN}Absent\",\"description\":\"Absent\"}"; show; expect 404
request PUT "$DATA/issues/$RUN" '{"description":"Partial"}'; show; expect 400
request PATCH "$DATA/issues/$RUN" '{"description":"Partial"}'; expect 200; printf 'CONTROL PATCH: '; show
CUSTOM=1
request POST "$MODEL/objects" "{\"objectName\":\"$RUN\",\"description\":\"Control metric\",\"attributes\":[{\"name\":\"amount\",\"dataType\":\"Numeric\",\"required\":0,\"description\":\"Amount\"}]}"; expect 200
record "${RUN,,}s" "{\"uid\":\"$RUN\",\"amount\":7}"
request PUT "$DATA/${RUN,,}s/$RUN" '{"amount":8}'; show; expect 400
request PATCH "$DATA/${RUN,,}s/$RUN" '{"amount":8}'; expect 200
request DELETE "$DATA/${RUN,,}s/$RUN"; expect 200
request DELETE "$AT/doc/SC.Data.$RUN.cls"; expect 200
printf 'B10 CONTROL: direct class deletion, regenerate custom API, then inspect spec and route.\n'
request POST "$MODEL/updatecustomapi" '{}'; show; expect 200
request GET "$DATA/${RUN,,}s"; show; expect 404
request GET "$AT/doc/datamodelAPI.spec.cls"; expect 200
[[ $BODY != *"/${RUN,,}s"* ]]
contains "$RUN"
printf 'SPEC: deleted object schema name remains; deleted object collection path absent.\n'

printf "REPRODUCED CHECK\n"
