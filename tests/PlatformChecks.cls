Class BasketReady.Test.PlatformChecks Extends %RegisteredObject
{
ClassMethod Run() As %Status
{
    lock +^BasketReady("refreshLock"):30
    if '$test { quit 0 }
    lock +^BasketReady("weatherLock"):30
    if '$test { lock -^BasketReady("refreshLock") quit 0 }
    try { set sc=..Checks() } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("weatherLock")
    lock -^BasketReady("refreshLock")
    quit sc
}
ClassMethod Checks() As %Status [ Language = python ]
{
    import iris, sys
    sys.path.insert(0, str(iris.gref("^BasketReady")["appDir"]) + "/src/python")
    path = "/home/irisowner/basketready/tests"
    if path not in sys.path:
        sys.path.insert(0, path)
    from platform_checks import run
    try:
        run()
    except Exception:
        import traceback
        print(traceback.format_exc(), flush=True)
        return 0
    return 1
}
}
