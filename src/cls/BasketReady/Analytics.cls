Class BasketReady.Analytics Extends %RegisteredObject
{
ClassMethod Delivery(uid As %String, field As %String) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.runtime import delivery_field
    return delivery_field(uid, field)
}
ClassMethod Expiration(stamp As %String) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.runtime import expiration
    return expiration(stamp)
}
ClassMethod Late(uid As %String) As %String [ Language = python ]
{
    import iris, sys
    app_path = str(iris.gref("^BasketReady")["appDir"]) + "/src/python"
    if app_path not in sys.path:
        sys.path.insert(0, app_path)
    from basketready.runtime import late
    return late(uid)
}
ClassMethod Current(uid As %String, location As %String) As %String
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT TOP 1 uid FROM SC_Data.WarehouseWeather WHERE locationId=? AND observedAt < DATEADD('dd',1,TO_DATE(?,'YYYY-MM-DD')) ORDER BY observedAt DESC,uid",location,##class(BasketReady.Clock).ISO())
    if rs.%Next(),rs.%Get("uid")=uid { quit "Current" }
    quit "Past"
}
}
