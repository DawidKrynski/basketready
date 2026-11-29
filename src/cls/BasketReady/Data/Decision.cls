Class BasketReady.Data.Decision Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 256);
Property optionNumber As %String;
Property planVersion As %String;
Property state As %String;
Property payload As %String(MAXLEN = 1000000);
Property result As %String(MAXLEN = 8000);
Property comment As %String(MAXLEN = 512);
}
