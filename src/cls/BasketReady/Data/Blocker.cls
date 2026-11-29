Class BasketReady.Data.Blocker Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 256);
Property payload As %String(MAXLEN = 1000000);
Property planVersion As %String;
Property asOf As %String;
Property horizon As %Integer;
}
