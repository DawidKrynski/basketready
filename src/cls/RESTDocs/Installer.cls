/// Idempotent installation in the current namespace. No application role grants.
Class RESTDocs.Installer Extends %RegisteredObject
{
ClassMethod Run(pythonDir As %String, docsPath As %String = "/api/docs", resource As %String = "%Development") As %Status
{
    try {
        set pythonDir=..Check(pythonDir)
        set sc=..Application(docsPath,"RESTDocs.REST",resource)
        if $system.Status.IsError(sc) { throw ##class(%Exception.StatusException).CreateFromStatus(sc) }
        set ^RESTDocs("pythonDir")=pythonDir
        set ^RESTDocs("docsPath")=docsPath
        set sc=1
    } catch ex { set sc=ex.AsStatus() }
    quit sc
}
ClassMethod Check(pythonDir As %String) As %String [ Language = python ]
{
    import sys
    if pythonDir not in sys.path:
        sys.path.insert(0, pythonDir)
    from restdocs.runtime import check_install
    return check_install(pythonDir)
}
ClassMethod Application(path As %String, dispatch As %String, resource As %String = "%Development") As %Status
{
    if $extract(path)'="/"!(path["..")!($extract(path,2)="/")!($length(path)<2) { quit $system.Status.Error(5001,"Invalid application path") }
    set ns=$namespace
    new $namespace
    set $namespace="%SYS"
    if ##class(Security.Applications).Exists(path) {
        set sc=##class(Security.Applications).Get(path,.existing)
        if $system.Status.IsError(sc) { quit sc }
        if existing("NameSpace")'=ns!(existing("DispatchClass")'=dispatch) { quit $system.Status.Error(5001,"Application path belongs to another dispatch class or namespace") }
    }
    set p("NameSpace")=ns,p("DispatchClass")=dispatch,p("AutheEnabled")=32
    set p("Enabled")=1,p("Recurse")=1,p("Resource")=resource
    if ##class(Security.Applications).Exists(path) { quit ##class(Security.Applications).Modify(path,.p) }
    quit ##class(Security.Applications).Create(path,.p)
}
}
