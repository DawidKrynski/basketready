Class BasketReady.Weather.Source Extends %RegisteredObject
{
ClassMethod Fetch(mode As %String = "replay", location As %String = "LOC-WARE-001", fallback As %Boolean = 1) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    import json
    from pathlib import Path
    import iris
    from basketready.logic import normalize_weather
    if mode not in ("live", "replay"):
        raise ValueError("Weather Mode must be live or replay")
    payload = None
    if mode == "live":
        try:
            payload = json.loads(str(iris.cls("BasketReady.Weather.Source").Live(location)))
            # Validate the network response before accepting it.
            normalize_weather(payload, location)
            iris.gref("^BasketReady")["weatherLastFetch"] = json.dumps({"mode": "live", "status": "success", "hours": len(payload["hourly"]["time"])})
        except Exception as exc:
            iris.gref("^BasketReady")["weatherLastFetch"] = json.dumps({"mode": "live", "status": "replay fallback", "error": str(exc)[:600]})
            if not fallback:
                raise
    if payload is None:
        path = Path(str(iris.gref("^BasketReady")["appDir"])) / "data/extensions/weather-replay.json"
        payload = json.loads(path.read_text())
    return json.dumps(normalize_weather(payload, location))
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
ClassMethod Replay() As %Status
{
    set sc=##class(Ens.Director).CreateBusinessService("BasketReady.Weather.Service",.service)
    if $system.Status.IsError(sc) { quit sc }
    quit service.Poll("replay")
}
}
