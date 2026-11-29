/// Read enabled REST web applications from the current namespace.
Class RESTDocs.Catalog Extends %RegisteredObject
{
ClassMethod JSON() As %String
{
    set ns=$namespace
    new $namespace
    set $namespace="%SYS"
    set rows=[]
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT Name, DispatchClass, Resource FROM Security.Applications WHERE NameSpace=? AND Enabled=1 AND DispatchClass IS NOT NULL ORDER BY Name",ns)
    if rs.%SQLCODE<0 { throw ##class(%Exception.General).%New("Cannot read web application registry") }
    while rs.%Next() {
        set resource=rs.%Get("Resource")
        if resource'="",'$system.Security.Check(resource,"U") { continue }
        set row={}
        set row.path=rs.%Get("Name"),row.dispatchClass=rs.%Get("DispatchClass")
        do rows.%Push(row)
    }
    quit rows.%ToJSON()
}
}
