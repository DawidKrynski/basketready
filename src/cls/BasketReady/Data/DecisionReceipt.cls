Class BasketReady.Data.DecisionReceipt Extends %Persistent
{
Index uidIndex On uid [ Unique ];
Property uid As %String(MAXLEN = 300);
Property optionNumber As %String;
Property result As %String(MAXLEN = 8000);
}
