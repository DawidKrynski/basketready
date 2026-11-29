Class BasketReady.Data.Policy Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 256);
Property payload As %String(MAXLEN = 8000);
}
