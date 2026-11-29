Class RESTDocs.Demo.Nested Extends %CSP.REST
{
Parameter CONTENTTYPE = "application/json";
XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/echo/:value" Method="GET" Call="Echo" />
</Routes>
}
/// Echo a value through a nested dispatch class, without any structured tags.
ClassMethod Echo(value As %String) As %Status
{
    set result={}
    set result.value=value
    write result.%ToJSON()
    quit 1
}
}
