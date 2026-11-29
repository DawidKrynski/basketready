Class BasketReady.Install.IPM Extends %RegisteredObject
{
ClassMethod Run(appDir As %String) As %Status
{
    if $namespace'="SC" { quit $system.Status.Error(5001,"Install BasketReady in the SCO SC namespace") }
    if $tlevel { quit $system.Status.Error(5001,"Load BasketReady with -DNoTransaction=1; its CSV loader owns per-file transactions") }
    if '##class(%Dictionary.ClassDefinition).%ExistsId("SC.Data.ProductInventory") {
        quit $system.Status.Error(5001,"BasketReady requires Supply Chain Orchestrator, not plain IRIS")
    }
    set sc=$system.OBJ.Load(appDir_"/src/cls/BasketReady/Setup.cls","ck")
    if sc {
        for attempt=1:1:4 {
            set sc=##class(BasketReady.Setup).Run(appDir)
            if sc { quit }
            // SCO's startup tasks can briefly hold the shared revenue cube lock.
            if $system.Status.GetErrorText(sc)'["Unable to obtain the lock on cube" { quit }
            if attempt<4 { write !,"Cube busy; retrying setup in five seconds",! hang 5 }
        }
    }
    write !,"BASKETREADY_SETUP_OK=",$system.Status.IsOK(sc),!
    quit sc
}
}
