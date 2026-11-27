Class BasketReady.Cube.Weather Extends %DeepSee.CubeDefinition
{
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="BRWeather" sourceClass="SC.Data.WarehouseWeather" namedFactNums="true" countMeasureName="%COUNT" bucketSize="8" defaultListing="rows">
<dimension name="current" hasAll="false" type="data"><hierarchy name="H1"><level name="status" sourceExpression="##class(BasketReady.Analytics).Current(%source.uid,%source.locationId)" factNumber="2" /></hierarchy></dimension><dimension name="location" hasAll="false" type="data"><hierarchy name="H1"><level name="id" sourceExpression="%source.locationId" factNumber="3" /></hierarchy></dimension>
<measure name="humidity" sourceProperty="humidityPct" aggregate="MAX" type="number" factNumber="1" />
<listing name="rows" listingType="table" fieldList="uid,locationId,observedAt,humidityPct,tempC,source" />
</cube>
}
}
