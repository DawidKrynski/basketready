Class BasketReady.Weather.Source Extends %RegisteredObject
{
ClassMethod Fetch(mode As %String = "replay", location As %String = "LOC-WARE-001", fallback As %Boolean = 1) As %String [ Language = python ]
{
    import iris, sys, json
    from pathlib import Path
    app_dir = str(iris.gref("^BasketReady")["appDir"])
    if app_dir + "/src/python" not in sys.path:
        sys.path.insert(0, app_dir + "/src/python")
    from basketready.runtime import fetch_weather
    rows = fetch_weather(mode, location,
        lambda: json.loads(str(iris.cls("BasketReady.Weather.Source").Live(location))),
        lambda: json.loads((Path(app_dir) / "data/extensions/weather-replay.json").read_text()),
        iris.gref("^BasketReady"))
    return json.dumps(rows)
}
ClassMethod Live(location As %String) As %String
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT latitude,longitude FROM SC_Data.Location WHERE uid=?",location)
    if 'rs.%Next() { throw ##class(%Exception.General).%New("Warehouse coordinates not found") }
    set request=##class(%Net.HttpRequest).%New()
    set request.Server="api.open-meteo.com",request.Https=1,request.SSLConfiguration="BasketReadyHTTPS",request.Timeout=30
    set path="/v1/forecast?latitude="_rs.%Get("latitude")_"&longitude="_rs.%Get("longitude")_"&hourly=relative_humidity_2m,temperature_2m&past_days=1&forecast_days=3&timezone=UTC"
    set sc=request.Get(path)
    if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
    if request.HttpResponse.StatusCode'=200 { throw ##class(%Exception.General).%New("Open-Meteo HTTP "_request.HttpResponse.StatusCode) }
    quit request.HttpResponse.Data.Read(3000000)
}
ClassMethod Poll() As %Status
{
    set sc=##class(Ens.Director).CreateBusinessService("BasketReady.Weather.Service",.service)
    if $system.Status.IsError(sc) { quit sc }
    quit service.Poll()
}
ClassMethod Replay() As %Status
{
    // Compatibility entry point: the configured mode always wins.
    quit ..Poll()
}
ClassMethod Mode(location As %String = "LOC-WARE-001") As %String
{
    quit $get(^BasketReady("weatherMode",location),"replay")
}
ClassMethod Configure(mode As %String, location As %String = "LOC-WARE-001") As %Status
{
    lock +^BasketReady("refreshLock"):30
    if '$test { quit $system.Status.Error(5001,"Weather configuration is busy") }
    lock +^BasketReady("weatherLock"):30
    if '$test { lock -^BasketReady("refreshLock") quit $system.Status.Error(5001,"Weather ingestion is busy") }
    try {
        set sc=..SelectMode(mode,location)
        if sc,$get(^BasketReady("ready")) { set sc=##class(BasketReady.Install.Runtime).Refresh() }
    } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("weatherLock")
    lock -^BasketReady("refreshLock")
    quit sc
}
ClassMethod SelectMode(mode As %String, location As %String) As %Status [ Language = python ]
{
    import iris, sys
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.runtime import select_weather_mode
    select_weather_mode(mode, location)
    return 1
}
ClassMethod Status(location As %String = "LOC-WARE-001") As %String [ Language = python ]
{
    import iris, sys, json
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.runtime import weather_status
    return json.dumps(weather_status(location))
}

}
