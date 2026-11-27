Class BasketReady.Task.Refresh Extends %SYS.Task.Definition
{
Parameter TaskName = "BasketReady Refresh";
Method OnTask() As %Status
{
    if '$get(^BasketReady("ready")) { quit 1 }
    try { set sc=##class(BasketReady.Install.Runtime).Refresh() } catch ex { set sc=ex.AsStatus() }
    quit sc
}
}
