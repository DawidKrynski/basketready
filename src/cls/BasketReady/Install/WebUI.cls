Class BasketReady.Install.WebUI Extends %RegisteredObject
{
/// Serve the prebuilt bundle. No Node runtime or generated files are needed in IRIS.
ClassMethod Install(appDir As %String) As %Status
{
    set path=appDir_"/web/static/"
    if '##class(%File).Exists(path_"index.html") {
        quit $system.Status.Error(5001,"Build the web/static bundle before installing the packing UI")
    }
    new $namespace
    set $namespace="%SYS"
    set p("NameSpace")="SC",p("Path")=path,p("Enabled")=1
    set p("AutheEnabled")=32,p("CSPZENEnabled")=1,p("Recurse")=1
    // Mode 3 enforces CSP authentication for HTML, JavaScript and CSS alike.
    set p("ServeFiles")=3,p("ServeFilesTimeout")=0,p("DispatchClass")=""
    if ##class(Security.Applications).Exists("/basketready") {
        set sc=##class(Security.Applications).Modify("/basketready",.p)
    } else {
        set sc=##class(Security.Applications).Create("/basketready",.p)
    }
    quit sc
}
}
