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
    try { set sc=..DoRefresh() } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("refreshLock")
    quit sc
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
