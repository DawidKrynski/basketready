Class BasketReady.Weather.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "Ens.InboundAdapter";
Parameter SETTINGS = "Mode:Basic,Threshold:Basic,LocationId:Basic";
Property Mode As %String(VALUELIST = ",live,replay") [ InitialExpression = "replay" ];
Property Threshold As %Numeric [ InitialExpression = 70 ];
Property LocationId As %String [ InitialExpression = "LOC-WARE-001" ];

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    if '$get(^BasketReady("ready")) { quit 1 }
    set sc=..Poll(..Mode)
    if $system.Status.IsError(sc) { quit sc }
    quit ##class(BasketReady.Install.Runtime).Refresh()
}
Method Poll(mode As %String) As %Status
{
    try {
        set request=##class(BasketReady.Message.WeatherBatch).%New()
        set request.Payload=##class(BasketReady.Weather.Source).Fetch(mode,..LocationId)
        set request.Threshold=..Threshold
        set sc=..SendRequestSync("BasketReady.Weather.Process",request,.response,120)
    } catch ex { set sc=ex.AsStatus() }
    quit sc
}
}
