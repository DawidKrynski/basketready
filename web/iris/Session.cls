/// Inherit the current API routes and business logic, retaining the browser session.
Class BasketReady.API.Session Extends BasketReady.API.REST
{
Parameter UseSession = 1;
/// Require an explicit same-origin script request for session-authenticated writes.
ClassMethod OnPreDispatch(pUrl As %String, pMethod As %String, ByRef pContinue As %Boolean) As %Status
{
    set sc=##super(pUrl,pMethod,.pContinue)
    if $system.Status.IsError(sc) { quit sc }
    if pMethod="POST",$get(%request.CgiEnvs("HTTP_X_BASKETREADY_REQUEST"))'="1" {
        set pContinue=0,%response.Status="403 Forbidden"
        write "{""error"":""request-header-required"",""message"":""Refresh the packing screen before deciding""}"
    }
    quit 1
}
}
