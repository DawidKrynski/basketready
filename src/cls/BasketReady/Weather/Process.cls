Class BasketReady.Weather.Process Extends Ens.BusinessProcess
{
Method OnRequest(pRequest As BasketReady.Message.WeatherBatch, Output pResponse As Ens.Response) As %Status
{
    set pResponse=##class(Ens.Response).%New()
    quit ..Ingest(pRequest.Payload,pRequest.Threshold)
}
ClassMethod Ingest(payload As %String, threshold As %Numeric = 70) As %Status
{
    try {
        set rows=##class(%DynamicArray).%FromJSON(payload)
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
        set sc=..Aggregate(threshold)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        tcommit
        set sc=1
    } catch ex {
        if $tlevel { trollback 1 }
        set sc=ex.AsStatus()
    }
    quit sc
}
ClassMethod Aggregate(threshold As %Numeric) As %Status [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.runtime import aggregate
    aggregate(threshold)
    return 1
}
}
