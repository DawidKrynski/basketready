Class BasketReady.Pack.Bridge Extends %RegisteredObject
{
ClassMethod Pump() As %Status
{
    set sc=##class(Ens.Director).CreateBusinessService("Queue Issue Analysis",.service)
    if $system.Status.IsError(sc) { quit sc }
    quit service.ProcessInput("")
}
ClassMethod Acquire() As %Boolean
{
    lock +^BasketReady("packLock"):10
    quit $test
}
ClassMethod Release()
{
    lock -^BasketReady("packLock")
}
ClassMethod Refresh() As %Status [ Language = python ]
{
    import sys, iris
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.packbootstrap import reload_changed
    reload_changed()
    from basketready.packservice import refresh
    refresh()
    return 1
}
ClassMethod Details(uid As %String) As %String [ Language = python ]
{
    import sys, iris
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.packbootstrap import reload_changed
    reload_changed()
    from basketready.runtime import query
    return query("SELECT payload FROM BasketReady_Data.Blocker WHERE uid=?", uid)[0][0]
}
ClassMethod Apply(uid As %String, option As %String, analysisId As %String = "") As %Status [ Language = python ]
{
    import sys, iris
    path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.packbootstrap import reload_changed
    reload_changed()
    from basketready.packservice import apply_decision
    apply_decision(uid, option, analysisId)
    return 1
}
}
