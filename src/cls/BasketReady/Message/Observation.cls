Class BasketReady.Message.Observation Extends Ens.Request
{
Property uid As %String;
Property locationId As %String;
Property observedAt As %TimeStamp;
Property humidityPct As %Numeric;
Property tempC As %Numeric;
Property source As %String(MAXLEN = 160);
}
