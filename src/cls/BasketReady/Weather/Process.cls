Class BasketReady.Weather.Process Extends Ens.BusinessProcess
{
Method OnRequest(pRequest As BasketReady.Message.WeatherBatch, Output pResponse As Ens.Response) As %Status
{
    set pResponse=##class(Ens.Response).%New()
    quit ..Ingest(pRequest.Payload,pRequest.Threshold)
}
ClassMethod Ingest(payload As %String, threshold As %Numeric = 70) As %Status
{
    lock +^BasketReady("weatherLock"):30
    if '$test { quit $system.Status.Error(5001,"Weather ingestion is busy") }
    try {
        set rows=##class(%DynamicArray).%FromJSON(payload)
        set sc=..Validate(payload,threshold)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        tstart
        for i=0:1:rows.%Size()-1 {
            set row=rows.%Get(i),observation=##class(BasketReady.Message.Observation).%New()
            set observation.uid=row.uid,observation.locationId=row.locationId,observation.observedAt=row.observedAt
            set observation.humidityPct=row.humidityPct,observation.tempC=row.tempC,observation.source=row.source
            set target=##class(SC.Data.WarehouseWeather).uidIndexOpen(row.uid)
            if '$isobject(target) { set target=##class(SC.Data.WarehouseWeather).%New() }
            set sc=##class(BasketReady.DTL.WeatherObservation).Transform(observation,.target)
            if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
            set sc=target.%Save()
            if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        }
        set sc=..Finish(payload,threshold)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        tcommit
        set sc=1
    } catch ex {
        if $tlevel { trollback 1 }
        set sc=ex.AsStatus()
    }
    lock -^BasketReady("weatherLock")
    quit sc
}
ClassMethod Aggregate(threshold As %Numeric = "", location As %String = "") As %Status [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.runtime import aggregate
    aggregate(None if threshold == "" else threshold, location or None)
    return 1
}
ClassMethod Validate(payload As %String, threshold As %Numeric) As %Status [ Language = python ]
{
    import iris, sys, json
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.runtime import weather_mode
    from basketready.logic import normalize_weather
    rows = json.loads(payload)
    if not 0 <= float(threshold) <= 100:
        raise ValueError("Threshold must be between 0 and 100")
    seen = set()
    for row in rows:
        normalized = normalize_weather({"hourly": {"time": [row["observedAt"]], "relative_humidity_2m": [row["humidityPct"]], "temperature_2m": [row["tempC"]]}}, row["locationId"], row["source"])[0]
        if normalized["uid"] != row["uid"] or row["uid"] in seen:
            raise ValueError("Invalid or duplicate weather uid")
        if row["source"] != weather_mode(row["locationId"]):
            raise ValueError("Weather batch belongs to inactive source")
        seen.add(row["uid"])
    return 1
}
ClassMethod Finish(payload As %String, threshold As %Numeric) As %Status [ Language = python ]
{
    import json
    from basketready.runtime import archive_weather, aggregate
    rows = json.loads(payload)
    archive_weather(rows)
    for location in sorted({r["locationId"] for r in rows}):
        aggregate(threshold, location)
    return 1
}

}
