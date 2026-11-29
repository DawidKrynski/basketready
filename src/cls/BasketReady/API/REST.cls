Class BasketReady.API.REST Extends %CSP.REST
{
Parameter CONTENTTYPE = "application/json";
XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/v1/lots/next" Method="GET" Call="NextLot" />
<Route Url="/v1/lots" Method="GET" Call="Lots" />
<Route Url="/v1/summary" Method="GET" Call="Summary" />
<Route Url="/v1/pack-plan" Method="GET" Call="PackPlan" />
<Route Url="/v1/blockers/:uid" Method="GET" Call="Blocker" />
<Route Url="/v1/blockers/:uid/decide" Method="POST" Call="Decide" />
<Route Url="/v1/graph" Method="GET" Call="Graph" />
<Route Url="/v1/pick-list" Method="GET" Call="PickList" />
<Route Url="/v1/simulate" Method="GET" Call="Simulate" />
</Routes>
}
ClassMethod NextLot() As %Status
{
    quit ..Lots(1)
}
ClassMethod Lots(nextOnly As %Boolean = 0) As %Status
{
    if '$get(^BasketReady("ready")) {
        set %response.Status="503 Service Unavailable"
        write "{""message"":""BasketReady setup is in progress""}"
        quit 1
    }
    try {
        set result=##class(%DynamicObject).%FromJSON(..LotJSON($get(%request.Data("item",1)),$get(%request.Data("asOf",1)),$get(%request.Data("minDays",1),21),$get(%request.Data("location",1)),nextOnly))
        if result.status=400 { set %response.Status="400 Bad Request" }
        if result.status=404 { set %response.Status="404 Not Found" }
        write result.body.%ToJSON()
    } catch ex {
        set %response.Status="500 Internal Server Error"
        write "{""message"":""Unable to read inventory""}"
        do ##class(Ens.Util.Log).LogError(..%ClassName(1),"Lots",ex.DisplayString())
    }
    quit 1
}
ClassMethod LotJSON(item As %String, asOf As %String, minDays As %String, location As %String, nextOnly As %Boolean) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    import json
    from basketready.runtime import lots
    status, body = lots(item, asOf or None, minDays, location or None, bool(nextOnly))
    return json.dumps({"status": status, "body": body})
}
ClassMethod Summary() As %Status
{
    if '$get(^BasketReady("ready")) {
        set %response.Status="503 Service Unavailable"
        write "{""message"":""BasketReady setup is in progress""}"
        quit 1
    }
    try { write ..SummaryJSON() } catch ex {
        set %response.Status="503 Service Unavailable"
        write "{""message"":""KPI evaluation is temporarily unavailable""}"
    }
    quit 1
}
ClassMethod SummaryJSON() As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    import json
    from basketready.install import api, kpis
    from basketready.runtime import today, impact
    values = {}
    for definition in kpis():
        name = definition["name"]
        dimension = {"BR_SupplierOnTime": "supplier", "BR_RevenueByProduct": "product"}.get(name)
        values[name] = api("/api/SC/scbi/v1/kpi/values/" + name + ("?expandDimension=" + dimension if dimension else ""))
    return json.dumps({"asOf": today(), "kpis": values, "humidityExposure": impact("LOC-WARE-001")})
}
ClassMethod PackPlan() As %Status { quit ..Pack("plan") }
ClassMethod Blocker(uid As %String) As %Status { quit ..Pack("blocker",uid) }
ClassMethod Decide(uid As %String) As %Status { quit ..Pack("decide",uid) }
ClassMethod Graph() As %Status { quit ..Pack("graph",$get(%request.Data("issueUid",1))) }
ClassMethod PickList() As %Status { quit ..Pack("picks") }
ClassMethod Simulate() As %Status { quit ..Pack("simulate") }
ClassMethod Pack(endpoint As %String, uid As %String = "") As %Status
{
    if '$get(^BasketReady("ready")) {
        set %response.Status="503 Service Unavailable"
        write "{""error"":""setup-in-progress"",""message"":""BasketReady setup is in progress""}"
        quit 1
    }
    try {
        set body=""
        if endpoint="decide" { set body=%request.Content.Read(8192) }
        set result=##class(%DynamicObject).%FromJSON(..PackJSON(endpoint,uid,$get(%request.Data("asOf",1)),$get(%request.Data("horizonDays",1),7),$get(%request.Data("componentId",1)),body,$get(%request.Data("from",1)),$get(%request.Data("to",1)),$get(%request.Data("policy",1),"none")))
        if result.status'=200 { set %response.Status=result.status_" "_$select(result.status=400:"Bad Request",result.status=404:"Not Found",result.status=409:"Conflict",result.status=503:"Service Unavailable",1:"Error") }
        write result.body.%ToJSON()
    } catch ex {
        set %response.Status="500 Internal Server Error"
        write "{""error"":""packing-error"",""message"":""Unable to evaluate packing data""}"
        do ##class(Ens.Util.Log).LogError(..%ClassName(1),"Pack",ex.DisplayString())
    }
    quit 1
}
ClassMethod PackJSON(endpoint As %String, uid As %String, asOf As %String, horizon As %String, component As %String, body As %String, start As %String, end As %String, policy As %String) As %String [ Language = python ]
{
    import iris, sys, json
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.packservice import dispatch
    status, payload = dispatch(endpoint, uid, asOf, horizon, component, body, start, end, policy)
    return json.dumps(dict(status=status, body=payload))
}
}
