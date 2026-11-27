Class BasketReady.Cube.SalesOrders Extends %DeepSee.CubeDefinition
{
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="BRSalesOrders" sourceClass="SC.Data.SalesOrder" namedFactNums="true" countMeasureName="%COUNT" bucketSize="8" defaultListing="rows">
<dimension name="timeliness" hasAll="false" type="data"><hierarchy name="H1"><level name="status" sourceExpression="##class(BasketReady.Analytics).Late(%source.uid)" factNumber="2" /></hierarchy></dimension>

<listing name="rows" listingType="table" fieldList="uid,orderStatus,committedShipDate,requestedShipDate,orderValue" />
</cube>
}
}
