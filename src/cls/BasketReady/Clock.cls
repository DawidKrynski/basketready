Class BasketReady.Clock Extends %RegisteredObject
{
ClassMethod Today() As %Date
{
    quit $get(^BasketReady("asOf"),$zdateh("2026-12-14",3))
}
ClassMethod SnapshotDate() As %Date
{
    quit $get(^BasketReady("snapshotDate"),$zdateh("2026-12-11",3))
}
ClassMethod SnapshotISO() As %String
{
    quit $zdate(..SnapshotDate(),3)
}
ClassMethod ISO() As %String
{
    quit $zdate(..Today(),3)
}
}
