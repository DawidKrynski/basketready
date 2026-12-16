Class BasketReady.Install.WebUI Extends %RegisteredObject
{
/// Called only after native CSP password authentication by BasketReady.Home.
ClassMethod Render() As %Status
{
    set stream=##class(%Stream.FileBinary).%New()
    set sc=stream.LinkToFile($get(^BasketReady("appDir"))_"/web/static/index.html")
    if $system.Status.IsError(sc) { quit sc }
    while 'stream.AtEnd { write stream.Read(32000) }
    quit 1
}
ClassMethod Install(appDir As %String) As %Status
{
    if '##class(%File).Exists(appDir_"/web/static/index.html") {
        quit $system.Status.Error(5001,"Build the web/static bundle before installing the packing UI")
    }
    if ('##class(%File).Exists(appDir_"/web/entry/index.html"))!('##class(%File).Exists(appDir_"/web/iris/Home.cls"))!('##class(%File).Exists(appDir_"/web/iris/Session.cls")) {
        quit $system.Status.Error(5001,"Packing UI requires web/entry/index.html and both web/iris classes")
    }
    set sc=$system.OBJ.LoadDir(appDir_"/web/iris","ck",.errors)
    if $system.Status.IsError(sc) { quit sc }
    new $namespace
    set $namespace="%SYS"
    set p("NameSpace")="SC",p("Enabled")=1,p("AutheEnabled")=32
    set p("CSPZENEnabled")=1,p("Recurse")=1,p("ServeFiles")=0
    set p("CookiePath")="/csp/pack/",p("GroupById")="",p("UseCookies")=2
    // Public entry contains only a fixed redirect, never application data.
    set p("DispatchClass")="",p("Path")=appDir_"/web/entry/",p("ServeFiles")=1,p("AutheEnabled")=64
    if ##class(Security.Applications).Exists("/basketready") { set sc=##class(Security.Applications).Modify("/basketready",.p) } else { set sc=##class(Security.Applications).Create("/basketready",.p) }
    if $system.Status.IsError(sc) { quit sc }
    // Preserve the platform's resource and application-role policy for UI and API.
    if ##class(Security.Applications).Get("/api/basketready",.api) {
        set p("Resource")=$get(api("Resource")),p("MatchRoles")=$get(api("MatchRoles"))
    }
    set p("AutheEnabled")=32,p("DispatchClass")="",p("Path")=appDir_"/web/static/",p("ServeFiles")=3,p("LoginPage")=""
    if ##class(Security.Applications).Exists("/csp/pack") { set sc=##class(Security.Applications).Modify("/csp/pack",.p) } else { set sc=##class(Security.Applications).Create("/csp/pack",.p) }
    if $system.Status.IsError(sc) { quit sc }
    set p("DispatchClass")="BasketReady.API.Session",p("ServeFiles")=0
    if ##class(Security.Applications).Exists("/csp/pack/api") {
        set sc=##class(Security.Applications).Modify("/csp/pack/api",.p)
    } else {
        set sc=##class(Security.Applications).Create("/csp/pack/api",.p)
    }
    quit sc
}
}
