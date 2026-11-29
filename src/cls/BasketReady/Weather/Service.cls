Class BasketReady.Weather.Service Extends Ens.BusinessService
{
Parameter ADAPTER = "Ens.InboundAdapter";
Parameter SETTINGS = "Threshold:Basic,LocationId:Basic";
Property Threshold As %Numeric [ InitialExpression = 70 ];
Property LocationId As %String [ InitialExpression = "LOC-WARE-001" ];

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    if '$get(^BasketReady("ready")) { quit 1 }
    set sc=..Poll()
    if $system.Status.IsError(sc) { quit sc }
    quit ##class(BasketReady.Install.Runtime).Refresh()
}
Method Poll() As %Status
{
    try {
        set request=##class(BasketReady.Message.WeatherBatch).%New()
        set request.Payload=##class(BasketReady.Weather.Source).Fetch(##class(BasketReady.Weather.Source).Mode(..LocationId),..LocationId)
        set sc=1
        if request.Payload'="[]" {
            set request.Threshold=..Threshold
            set sc=..SendRequestSync("BasketReady.Weather.Process",request,.response,120)
        }
    } catch ex { set sc=ex.AsStatus() }
    quit sc
}
}
