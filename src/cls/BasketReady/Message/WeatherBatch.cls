Class BasketReady.Message.WeatherBatch Extends Ens.Request
{
Property Payload As %String(MAXLEN = 3000000);
Property Threshold As %Numeric [ InitialExpression = 70 ];
}
