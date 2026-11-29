/// Native CSP login and session, with the prebuilt packing screen as its body.
Class BasketReady.Home Extends %CSP.Page
{
Parameter CSPURL = "/csp/pack/BasketReady.Home.cls";
ClassMethod OnPreHTTP() As %Boolean
{
    do %response.SetHeader("Cache-Control","no-store")
    quit 1
}
ClassMethod OnPage() As %Status
{
    quit ##class(BasketReady.Install.WebUI).Render()
}
}
