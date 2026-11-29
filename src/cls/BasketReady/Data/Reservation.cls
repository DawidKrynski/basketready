Class BasketReady.Data.Reservation Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 256);
Property decisionUid As %String(MAXLEN = 256);
Property lotUid As %String(MAXLEN = 256);
Property lineId As %String(MAXLEN = 256);
Property quantity As %Numeric;
Property payload As %String(MAXLEN = 4000);
}
