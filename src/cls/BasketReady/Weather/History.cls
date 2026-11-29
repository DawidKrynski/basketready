Class BasketReady.Weather.History Extends %Persistent
{
Property uid As %String(MAXLEN = 160) [ Required ];
Property locationId As %String(MAXLEN = 160);
Property source As %String(VALUELIST = ",live,replay");
Property payload As %String(MAXLEN = 3000000);
Index uidIndex On uid [ Unique ];
}
