Class BasketReady.Setup Extends %RegisteredObject
{

ClassMethod Run(appDir As %String) As %Status
{
    // Disable forced password changes for the local demo only.
    new $namespace
    set $namespace="%SYS"
    for user="SuperUser","_SYSTEM" {
        kill properties
        set properties("ChangePassword")=0
        set sc=##class(Security.Users).Modify(user,.properties)
        if $system.Status.IsError(sc) {
            do $system.Status.DisplayError(sc)
            quit
        }
    }
    if $system.Status.IsError(sc) { quit sc }
    set $namespace="SC"
    set sc=##class(BasketReady.Data.Loader).LoadDir(appDir_"/data/crunchco")
    if $system.Status.IsError(sc) { do $system.Status.DisplayError(sc) }
    quit sc
}

}
