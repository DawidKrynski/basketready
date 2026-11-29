Class BasketReady.Data.Allocation Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 256);
Property decisionUid As %String(MAXLEN = 256);
Property lineId As %String(MAXLEN = 256);
Property baskets As %Numeric;
Property packDay As %String;
}
