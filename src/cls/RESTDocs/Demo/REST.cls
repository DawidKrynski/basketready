/// A small API demonstrating optional annotations and automatic route discovery.
Class RESTDocs.Demo.REST Extends %CSP.REST
{
Parameter CONTENTTYPE = "application/json";
XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/ping" Method="GET" Call="Ping" />
<Route Url="/items/:id" Method="GET" Call="Item" />
<Map Prefix="/v1" Forward="RESTDocs.Demo.Nested" />
</Routes>
}
/// Check the authenticated connection.
/// @tag Demo
/// @response 200 {"ok":true}
ClassMethod Ping() As %Status
{
    write "{""ok"":true}"
    quit 1
}
/// Read an item by its numeric identifier.
/// This demonstration echoes the supplied business date; it does not choose a date.
/// @tag Demo
/// @query asOf date Business date supplied by the caller
/// @response 200 {"id":7,"asOf":"2026-12-11"}
ClassMethod Item(id As %Integer) As %Status
{
    set result={}
    set result.id=+id,result.asOf=$get(%request.Data("asOf",1))
    write result.%ToJSON()
    quit 1
}
}
