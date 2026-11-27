Class BasketReady.Cube.Inventory Extends %DeepSee.CubeDefinition
{
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="BRInventory" sourceClass="SC.Data.ProductInventory" namedFactNums="true" countMeasureName="%COUNT" bucketSize="8" defaultListing="rows">
<dimension name="expiration" hasAll="false" type="data"><hierarchy name="H1"><level name="status" sourceExpression="##class(BasketReady.Analytics).Expiration(%source.expirationDate)" factNumber="2" /></hierarchy></dimension><dimension name="product" hasAll="false" type="data"><hierarchy name="H1"><level name="id" sourceExpression="%source.productId" factNumber="3" /></hierarchy></dimension>
<measure name="quantity" sourceExpression="$select(%source.quantity&gt;0:%source.quantity,1:0)" aggregate="SUM" type="number" factNumber="1" />
<calculatedMember name="expiringPct" dimension="Measures" valueExpression="100 * ([Measures].[quantity],[expiration].[H1].[status].&amp;[Expiring]) / [Measures].[quantity]" formatString="0.00" />
<listing name="rows" listingType="table" fieldList="uid,productId,siteLocationId,quantity,expirationDate" />
</cube>
}
}
