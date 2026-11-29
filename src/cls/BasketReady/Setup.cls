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
        if '$data(^BasketReady("asOf")) { set ^BasketReady("asOf")=$zdateh("2026-12-14",3) }
        set sc=$system.OBJ.Load(appDir_"/src/cls/BasketReady/Install/System.cls","ck")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Install.System).Run()
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        do ..InitializePython()
        set sc=..Objects(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=$system.OBJ.LoadDir(appDir_"/src/cls","ck",.err,1)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        // An earlier installation may predate the marker; preserve its frozen baseline.
        if '$get(^BasketReady("demoLoaded")),..HasBaseline() { set ^BasketReady("demoLoaded")=1,^BasketReady("installed")=1 }
        if '$get(^BasketReady("demoLoaded")) {
            set sc=##class(BasketReady.Data.Loader).LoadDir(appDir_"/data/crunchco")
            if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
            set ^BasketReady("demoLoaded")=1
        }
        do ..Extensions(appDir)
        if '$get(^BasketReady("installed")) {
            set sc=##class(BasketReady.Install.Runtime).Run(appDir)
            if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
            set ^BasketReady("installed")=1
        } else {
            set sc=##class(BasketReady.Install.Runtime).Refresh()
            if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        }
        do ..WaitForWorkflows()
        do ..WarmSimulation()
        set sc=##class(BasketReady.Install.WebUI).Install(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=##class(BasketReady.Install.Docs).Run(appDir)
        if sc { set ^BasketReady("ready")=1 }
    } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("refreshLock")
    if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) }
    quit sc
}
ClassMethod WaitForWorkflows() [ Language = python ]
{
    import iris, time
    from basketready.runtime import query
    from basketready.packservice import checked, refresh
    deadline = time.monotonic() + 180
    while True:
        checked(iris.cls('BasketReady.Pack.Bridge').Pump())
        checked(iris.cls('SC.Core.Tasks.CheckIssueAnalysisStatus')._New().OnTask())
        waiting = query("SELECT uid,status FROM SC_Data.Issue WHERE processName='BasketReady.Process.BlockerAnalysis' AND status NOT IN ('workflow','closed')")
        if not waiting:
            refresh()
            return
        if time.monotonic() > deadline:
            raise RuntimeError('Decision workflows not ready: ' + str(waiting[:5]))
        time.sleep(.5)
}
ClassMethod WarmSimulation() [ Language = python ]
{
    import json
    from basketready.runtime import query
    from basketready.packservice import simulation_result
    rows = query("SELECT payload FROM BasketReady_Data.Scenario WHERE uid='initial'")
    if rows:
        baseline = json.loads(rows[0][0])
        for policy in ('none', 'recommended'):
            simulation_result(baseline, '2026-12-14', '2027-01-31', policy)
}
ClassMethod HasBaseline() As %Boolean [ Language = python ]
{
    from basketready.runtime import query
    return bool(query("SELECT uid FROM BasketReady_Data.Scenario WHERE uid='initial'"))
}
ClassMethod ResetDemo(appDir As %String = "") As %Status
{
    if appDir="" { set appDir=$get(^BasketReady("appDir")) }
    lock +^BasketReady("refreshLock"):120
    if '$test { quit $system.Status.Error(5001,"BasketReady refresh is busy") }
    lock +^BasketReady("packLock"):120
    if '$test { lock -^BasketReady("refreshLock") quit $system.Status.Error(5001,"BasketReady packing is busy") }
    try {
        set ^BasketReady("ready")=0
        do ..InitializePython()
        do ..ResetState()
        set sc=##class(BasketReady.Data.Loader).LoadDir(appDir_"/data/crunchco")
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set sc=..Run(appDir)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set ^BasketReady("ready")=0
        do ..ResetBaseline()
        do ..WarmSimulation()
        set ^BasketReady("ready")=1
    } catch ex { set sc=ex.AsStatus() }
    lock -^BasketReady("packLock")
    lock -^BasketReady("refreshLock")
    quit sc
}
ClassMethod InitializePython() [ Language = python ]
{
    import iris, sys
    path = str(iris.gref('^BasketReady')['appDir']) + '/src/python'
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.packbootstrap import reload_changed
    reload_changed()
}
ClassMethod ResetState() [ Language = python ]
{
    import iris, sys
    from datetime import date
    path = str(iris.gref('^BasketReady')['appDir']) + '/src/python'
    if path not in sys.path:
        sys.path.insert(0, path)
    from basketready.packservice import locked, checked, open_record
    from basketready.runtime import query
    with locked():
        if query("SELECT uid FROM BasketReady_Data.Decision WHERE state='pending'"):
            raise RuntimeError('Cannot reset while a decision is pending')
        iris.tstart()
        try:
            for uid, in query("SELECT uid FROM SC_Data.Issue WHERE processName='BasketReady.Process.BlockerAnalysis'"):
                issue = open_record('SC.Data.Issue', uid)
                for analysis_id, in query("SELECT ID FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? AND status NOT IN ('completed','failed','terminated')", issue._Id()):
                    analysis = iris.cls('SC.Core.Data.Internal.IssueAnalysis')._OpenId(analysis_id)
                    analysis.status = 'terminated'
                    analysis.statusMessage = 'Explicit demo reset; replaced by a new analysis'
                    checked(analysis._Save())
                issue.status = 'closed'
                issue.resolutionNote = 'Explicit demo reset'
                checked(issue._Save())
            for table in ('Reservation', 'Allocation', 'Decision', 'DecisionReceipt', 'Policy', 'Blocker'):
                if query('SELECT TOP 1 uid FROM BasketReady_Data.' + table):
                    iris.sql.exec('DELETE FROM BasketReady_Data.' + table)
            # Simulation caches are immutable and validated against the new baseline hash.
            iris.sql.exec("DELETE FROM BasketReady_Data.Scenario WHERE NOT (uid %STARTSWITH 'simulation-')")
            for table in ('PackDisposition', 'PackExpedite', 'PackLotZone'):
                if query('SELECT TOP 1 uid FROM SC_Data.' + table):
                    iris.sql.exec('DELETE FROM SC_Data.' + table)
            iris.sql.exec('UPDATE SC_Data.ProductInventory SET quantityReserved=0')
            # These operational columns are absent from the CSV loader mapping.
            iris.sql.exec('UPDATE SC_Data.PurchaseOrder SET changeOrderDate=NULL')
            iris.sql.exec('UPDATE SC_Data.PurchaseOrderLine SET requestedDeliveryDate=NULL')
            iris.gref('^BasketReady')['asOf'] = (date(2026, 12, 14) - date(1840, 12, 31)).days
            iris.tcommit()
        except Exception:
            iris.trollbackone()
            raise
}
ClassMethod ResetBaseline() [ Language = python ]
{
    import json
    from basketready.packservice import save
    from basketready.packdata import snapshot
    from basketready.runtime import today
    save('BasketReady.Data.Scenario', 'initial', payload=json.dumps(snapshot(today())))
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
