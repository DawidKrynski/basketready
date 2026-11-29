Class RESTDocs.REST Extends %CSP.REST
{
Parameter CONTENTTYPE = "application/json";
XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/" Method="GET" Call="Index" />
<Route Url="/index.html" Method="GET" Call="Index" />
<Route Url="/apps" Method="GET" Call="Apps" />
<Route Url="/openapi.json" Method="GET" Call="Spec" />
<Route Url="/assets/:name" Method="GET" Call="Asset" />
</Routes>
}
ClassMethod Index() As %Status
{
    quit ..Asset("index.html")
}
ClassMethod Apps() As %Status
{
    do %response.SetHeader("Cache-Control","no-store")
    try { write ..Data("apps") } catch ex { do ..Failure() }
    quit 1
}
ClassMethod Spec() As %Status
{
    do %response.SetHeader("Cache-Control","no-store")
    try {
        set result=##class(%DynamicObject).%FromJSON(..Data("spec",$get(%request.Data("app",1))))
        if result.status=404 { set %response.Status="404 Not Found" }
        if result.status=422 { set %response.Status="422 Unprocessable Entity" }
        write result.body.%ToJSON()
    } catch ex { do ..Failure() }
    quit 1
}
ClassMethod Failure()
{
    set %response.Status="500 Internal Server Error"
    write "{""error"":""documentation-unavailable"",""message"":""Check RESTDocs installation and metadata permissions.""}"
}
ClassMethod Data(action As %String, app As %String = "") As %String [ Language = python ]
{
    import iris, json, sys
    root = str(iris.gref("^RESTDocs")["pythonDir"])
    if root not in sys.path:
        sys.path.insert(0, root)
    from restdocs.runtime import applications, spec
    return json.dumps(applications() if action == "apps" else spec(app))
}
ClassMethod Asset(name As %String) As %Status
{
    if '$listfind($listbuild("index.html","app.js","style.css","swagger-ui-bundle.js","swagger-ui.css"),name) {
        set %response.Status="404 Not Found"
        write "{""error"":""unknown-asset""}"
        quit 1
    }
    set extension=$piece(name,".",$length(name,"."))
    set %response.ContentType=$select(extension="html":"text/html",extension="css":"text/css",1:"application/javascript")
    do %response.SetHeader("Cache-Control","no-cache")
    do %response.SetHeader("X-Content-Type-Options","nosniff")
    set stream=##class(%Stream.FileCharacter).%New()
    set sc=stream.LinkToFile($get(^RESTDocs("pythonDir"))_"/restdocs/assets/"_name)
    if $system.Status.IsError(sc) { do ..Failure() quit 1 }
    do stream.OutputToDevice()
    quit 1
}
}
