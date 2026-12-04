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
<Route Url="/v1/decisions" Method="GET" Call="Decisions" />
<Route Url="/v1/decisions/:uid" Method="GET" Call="Blocker" />
<Route Url="/v1/decisions/:uid/decide" Method="POST" Call="Decide" />
<Route Url="/v1/graph" Method="GET" Call="Graph" />
<Route Url="/v1/pick-list" Method="GET" Call="PickList" />
<Route Url="/v1/simulate" Method="GET" Call="Simulate" />
</Routes>
}
ClassMethod ReportHttpStatusCode(pHttpStatus, pSC As %Status = 1) As %Status
{
    set %response.Status=pHttpStatus,%response.ContentType="application/json"
    set body={"error":"request-error","message":"Unable to handle this request"}
    if +pHttpStatus=404 { set body.error="not-found",body.message="Unknown BasketReady route" }
    if +pHttpStatus=405 { set body.error="method-not-allowed",body.message="Method not allowed for this route" }
    write body.%ToJSON()
    quit 1
}
ClassMethod NextLot() As %Status
{
    quit ..Lots(1)
}
ClassMethod Lots(nextOnly As %Boolean = 0) As %Status
{
    if '$get(^BasketReady("ready")) {
        set %response.Status="503 Service Unavailable"
        write "{""error"":""setup-in-progress"",""message"":""BasketReady setup is in progress""}"
        quit 1
    }
    try {
        set result=##class(%DynamicObject).%FromJSON(..LotJSON($get(%request.Data("item",1)),$get(%request.Data("asOf",1)),$get(%request.Data("minDays",1),21),$get(%request.Data("location",1)),nextOnly))
        if result.status=400 { set %response.Status="400 Bad Request" }
        if result.status=404 { set %response.Status="404 Not Found" }
        if result.status=422 { set %response.Status="422 Unprocessable Entity" }
        write result.body.%ToJSON()
    } catch ex {
        set %response.Status="500 Internal Server Error"
        write "{""error"":""inventory-error"",""message"":""Unable to read inventory""}"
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
    status, body = lots(item, asOf or None, minDays, location or None, False)
    if status == 200:
        from basketready.runtime import query
        from basketready.packdata import quantity
        try:
            removed = {}
            for uid, value in query('SELECT lotUid,quantity FROM SC_Data.PackDisposition'):
                removed[uid] = quantity(removed.get(uid, 0) + quantity(value))
        except ValueError:
            status, body = 422, {'message': 'Recorded inventory dispositions must be finite and nonnegative'}
    if status == 200:
        for row in body['lots']:
            row['available'] = max(0, row['available'] - float(removed.get(row['uid'], 0)))
            if row['available'] <= 0:
                row['eligible'] = False
                row['reason'] = 'no available quantity after recorded dispositions'
        if nextOnly:
            rows = body.pop('lots')
            selected = next((r for r in rows if r['eligible']), None)
            skipped = []
            for row in rows:
                if row is selected:
                    break
                skipped.append({k: row[k] for k in ('uid', 'expirationDate', 'reason')})
            body.update(lot={k:v for k,v in selected.items() if k not in ('eligible', 'reason')} if selected else None, skipped=skipped)
            if selected is None:
                status = 404
                body['message'] = 'No eligible lot with sufficient shelf life and available quantity'
    if status >= 400:
        body.setdefault('error', 'not-found' if status == 404 else 'invalid-inventory-data' if status == 422 else 'invalid-parameters')
    body.update(snapshotDate=str(iris.cls('BasketReady.Clock').SnapshotISO()), planDate=body.get('asOf', asOf or str(iris.cls('BasketReady.Clock').ISO())))
    from basketready.packpresentation import display
    return json.dumps({"status": status, "body": display(body)})
}
ClassMethod Summary() As %Status
{
    if '$get(^BasketReady("ready")) {
        set %response.Status="503 Service Unavailable"
        write "{""error"":""setup-in-progress"",""message"":""BasketReady setup is in progress""}"
        quit 1
    }
    try {
        set result=##class(%DynamicObject).%FromJSON(..SummaryJSON($get(%request.Data("asOf",1))))
        if result.status'=200 { set %response.Status=result.status_" Bad Request" }
        write result.body.%ToJSON()
    } catch ex {
        set %response.Status="503 Service Unavailable"
        write "{""error"":""kpi-unavailable"",""message"":""KPI evaluation is temporarily unavailable""}"
    }
    quit 1
}
ClassMethod SummaryJSON(asOf As %String) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    import json
    from basketready.install import api, kpis
    from basketready.runtime import today, impact
    from basketready.packservice import parameters, APIError
    try:
        stamp, _ = parameters(asOf, '7')
        if stamp != today():
            raise APIError(400, 'unsupported-date', 'Summary cubes describe planDate ' + today() + '; use pack-plan for another asOf')
    except APIError as exc:
        return json.dumps(dict(status=exc.status, body=exc.body))
    values = {}
    for definition in kpis():
        name = definition["name"]
        dimension = {"BR_SupplierOnTime": "supplier", "BR_RevenueByProduct": "product"}.get(name)
        values[name] = api("/api/SC/scbi/v1/kpi/values/" + name + ("?expandDimension=" + dimension if dimension else ""))
    return json.dumps(dict(status=200, body={"asOf": today(), "planDate": today(), "snapshotDate": str(iris.cls("BasketReady.Clock").SnapshotISO()), "kpis": values, "humidityExposure": impact("LOC-WARE-001")}))
}
ClassMethod Decisions() As %Status { quit ..Pack("decisions") }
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
        set result=##class(%DynamicObject).%FromJSON(..PackJSON(endpoint,uid,$get(%request.Data("asOf",1)),$get(%request.Data("horizonDays",1),7),$get(%request.Data("componentId",1)),body,$get(%request.Data("from",1)),$get(%request.Data("to",1)),$get(%request.Data("policy",1),"none"),$get(%request.Data("type",1)),$get(%request.Data("offset",1),"0"),$get(%request.Data("limit",1),"10")))
        if result.status'=200 { set %response.Status=result.status_" "_$select(result.status=400:"Bad Request",result.status=404:"Not Found",result.status=409:"Conflict",result.status=422:"Unprocessable Entity",result.status=503:"Service Unavailable",1:"Error") }
        write result.body.%ToJSON()
    } catch ex {
        set %response.Status="500 Internal Server Error"
        write "{""error"":""packing-error"",""message"":""Unable to evaluate packing data""}"
        do ##class(Ens.Util.Log).LogError(..%ClassName(1),"Pack",ex.DisplayString())
    }
    quit 1
}
ClassMethod PackJSON(endpoint As %String, uid As %String, asOf As %String, horizon As %String, component As %String, body As %String, start As %String, end As %String, policy As %String, decisionType As %String, offset As %String = "0", limit As %String = "10") As %String [ Language = python ]
{
    import iris, sys, json
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.packbootstrap import reload_changed
    reload_changed()
    from basketready.packservice import dispatch
    status, payload = dispatch(endpoint, uid, asOf, horizon, component, body, start, end, policy, decisionType, offset, limit)
    if status == 200:
        payload.setdefault('snapshotDate', str(iris.cls('BasketReady.Clock').SnapshotISO()))
        payload.setdefault('planDate', asOf or str(iris.cls('BasketReady.Clock').ISO()))
    return json.dumps(dict(status=status, body=payload))
}
}
