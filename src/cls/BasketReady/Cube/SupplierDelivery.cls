Class BasketReady.Cube.SupplierDelivery Extends %DeepSee.CubeDefinition
{
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="BRSupplierDelivery" sourceClass="SC.Data.SupplyShipmentLine" namedFactNums="true" countMeasureName="%COUNT" bucketSize="8" defaultListing="rows">
<dimension name="supplier" hasAll="false" type="data"><hierarchy name="H1"><level name="name" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;supplier&quot;)" factNumber="2" /></hierarchy></dimension>
<dimension name="deliveryMonth" hasAll="false" type="data"><hierarchy name="H1"><level name="month" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;month&quot;)" factNumber="3" /></hierarchy></dimension>
<dimension name="status" hasAll="false" type="data"><hierarchy name="H1"><level name="value" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;status&quot;)" factNumber="4" /></hierarchy></dimension>
<dimension name="onTime" hasAll="false" type="data"><hierarchy name="H1"><level name="value" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;onTime&quot;)" factNumber="5" /></hierarchy></dimension>
<measure name="averageDaysLate" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;daysLate&quot;)" aggregate="AVG" type="number" factNumber="1" />
<measure name="totalValue" sourceExpression="##class(BasketReady.Analytics).Delivery(%source.uid,&quot;value&quot;)" aggregate="SUM" type="number" factNumber="2" />
<calculatedMember name="onTimePct" dimension="Measures" valueExpression="100 * ([Measures].[%COUNT],[onTime].[H1].[value].&amp;[OnTime]) / ([Measures].[%COUNT],[status].[H1].[value].&amp;[Delivered])" formatString="0.00" />
<listing name="rows" listingType="table" fieldList="uid,supplyShipmentId,purchaseOrderId,productId,quantityShipped" />
</cube>
}
}
