Class BasketReady.Clock Extends %RegisteredObject
{
ClassMethod Today() As %Date
{
    quit $get(^BasketReady("asOf"),+$horolog)
}
ClassMethod ISO() As %String
{
    quit $zdate(..Today(),3)
}
}
