Class BasketReady.Install.Runtime Extends %RegisteredObject
{
ClassMethod Run(appDir As %String) As %Status [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.install import install
    install(appDir)
    return 1
}
ClassMethod Refresh() As %Status
{
    lock +^BasketReady("refreshLock"):30
    if '$test { quit 1 }
    lock +^BasketReady("weatherLock"):30
    if '$test { lock -^BasketReady("refreshLock") quit $system.Status.Error(5001,"Weather ingestion is busy") }
    lock +^BasketReady("packLock"):30
    if '$test {
        lock -^BasketReady("weatherLock")
        lock -^BasketReady("refreshLock")
        quit $system.Status.Error(5001,"Packing state is busy")
    }
    try { set sc=..DoRefresh() } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("packLock")
    lock -^BasketReady("weatherLock")
    lock -^BasketReady("refreshLock")
    quit sc
}
ClassMethod AcquireRead() As %Boolean
{
    lock +^BasketReady("refreshLock"):30
    if '$test { quit 0 }
    if '$get(^BasketReady("ready")) { lock -^BasketReady("refreshLock") quit 0 }
    quit 1
}
ClassMethod ReleaseRead()
{
    lock -^BasketReady("refreshLock")
}
ClassMethod DoRefresh() As %Status [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.install import refresh
    refresh()
    return 1
}
}
