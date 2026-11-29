/// Call after the RESTDocs package has been compiled by Setup.
Class BasketReady.Install.Docs Extends %RegisteredObject
{
ClassMethod Run(appDir As %String = "") As %Status
{
    if appDir="" { set appDir=$get(^BasketReady("appDir")) }
    quit ##class(RESTDocs.Installer).Run(appDir_"/src/python","/api/docs")
}
}
