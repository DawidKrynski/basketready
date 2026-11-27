Class BasketReady.DTL.WeatherObservation Extends Ens.DataTransformDTL [ DependsOn = (BasketReady.Message.Observation, SC.Data.WarehouseWeather) ]
{
Parameter IGNOREMISSINGSOURCE = 1;
XData DTL [ XMLNamespace = "http://www.intersystems.com/dtl" ]
{
<transform sourceClass="BasketReady.Message.Observation" targetClass="SC.Data.WarehouseWeather" create="existing" language="objectscript">
<assign value="source.uid" property="target.uid" action="set" />
<assign value="source.locationId" property="target.locationId" action="set" />
<assign value="source.observedAt" property="target.observedAt" action="set" />
<assign value="source.humidityPct" property="target.humidityPct" action="set" />
<assign value="source.tempC" property="target.tempC" action="set" />
<assign value="source.source" property="target.source" action="set" />
</transform>
}
}
