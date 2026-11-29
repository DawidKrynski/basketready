Class BasketReady.Setup Extends %RegisteredObject
{
ClassMethod Run(appDir As %String) As %Status
{
    lock +^BasketReady("refreshLock"):120
    if '$test { quit $system.Status.Error(5001,"BasketReady refresh is busy") }
    try {
        set ^BasketReady("ready")=0
        set ^BasketReady("appDir")=appDir
        if '$data(^BasketReady("handlingCostPerUnit")) { set ^BasketReady("handlingCostPerUnit")=0.02 }
        if '$data(^BasketReady("asOf")) { set ^BasketReady("asOf")=$zdateh("2026-12-11",3) }
        set sc=$system.OBJ.Load(appDir_"/src/cls/BasketReady/Install/System.cls","ck")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Install.System).Run()
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=..Objects(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=$system.OBJ.LoadDir(appDir_"/src/cls","ck",.err,1)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Data.Loader).LoadDir(appDir_"/data/crunchco")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        do ..Extensions(appDir)
        set sc=##class(BasketReady.Install.Runtime).Run(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Install.WebUI).Install(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Install.Docs).Run(appDir)
        if sc { set ^BasketReady("ready")=1 }
    } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("refreshLock")
    if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) }
    quit sc
}
ClassMethod Objects(appDir As %String) As %Status [ Language = python ]
{
    import sys
    from pathlib import Path
    python_dir = str(Path(appDir) / "src/python")
    if python_dir not in sys.path:
        sys.path.insert(0, python_dir)
    from basketready.install import create_objects
    create_objects()
    from basketready.extensions import create_objects as create_pack_objects
    create_pack_objects()
    return 1
}
ClassMethod Extensions(appDir As %String) [ Language = python ]
{
    from basketready.extensions import load
    load(str(appDir) + "/data/extensions")
}
}
