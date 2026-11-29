Class BasketReady.Data.Scenario Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String;
Property payload As %String(MAXLEN = 3000000);
}
