Class BasketReady.Cube.HumidityDay Extends %DeepSee.CubeDefinition
{
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="BRHumidityDay" sourceClass="SC.Data.HumidityDay" namedFactNums="true" countMeasureName="%COUNT" bucketSize="8" defaultListing="rows">
<dimension name="breach" hasAll="false" type="data"><hierarchy name="H1"><level name="status" sourceExpression="$select(%source.maxHumidityPct&gt;=%source.threshold:&quot;High&quot;,1:&quot;Normal&quot;)" factNumber="2" /></hierarchy></dimension><dimension name="location" hasAll="false" type="data"><hierarchy name="H1"><level name="id" sourceExpression="%source.locationId" factNumber="3" /></hierarchy></dimension><dimension name="day" hasAll="false" type="data"><hierarchy name="H1"><level name="date" sourceExpression="$zdate(%source.day,3)" factNumber="4" /></hierarchy></dimension>
<measure name="peak" sourceProperty="maxHumidityPct" aggregate="MAX" type="number" factNumber="1" />
<listing name="rows" listingType="table" fieldList="uid,locationId,day,maxHumidityPct,hoursAboveThreshold,threshold" />
</cube>
}
}
