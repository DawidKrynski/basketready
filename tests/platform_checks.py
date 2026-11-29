"""Transactional adapter checks executed inside the disposable SCO stack."""
import json


def run():
    import iris
    from basketready.runtime import query, aggregate, select_weather_mode, weather_status, impact, checked
    from basketready.logic import normalize_weather
    raw_query = query
    query = lambda sql, *args: [tuple(row) for row in raw_query(sql, *args)]
    cls = iris.cls('BasketReady.Weather.Process')
    node = iris.gref('^BasketReady')
    def ingest(location, source, rh, threshold):
        payload = {'hourly': {'time': ['2026-12-11T01:00'], 'relative_humidity_2m': [rh], 'temperature_2m': [2]}}
        rows = normalize_weather(payload, location, source)
        checked(cls.Ingest(json.dumps(rows), threshold))
        return rows
    locations = ('BR-TEST-A', 'BR-TEST-B')
    try:
        ingest(locations[0], 'replay', 80, 70)
        ingest(locations[1], 'replay', 80, 85)
        aggregate()
        assert query('SELECT hoursAboveThreshold,threshold FROM SC_Data.HumidityDay WHERE locationId=?', locations[0]) == [(1, 70)]
        assert query('SELECT hoursAboveThreshold,threshold FROM SC_Data.HumidityDay WHERE locationId=?', locations[1]) == [(0, 85)]
        obsolete = iris.cls('SC.Data.Issue')._New()
        obsolete.uid = 'BR-TEST-ORPHAN'
        obsolete.triggerType = 'KPI'
        obsolete.triggerObjectId = 'BR_HumidityHigh'
        obsolete.impactedObjectType = 'HumidityDay'
        obsolete.impactedObjectId = 'HD-replay-BR-TEST-B-20261211'
        obsolete.description = 'Adapter orphan cleanup acceptance'
        obsolete.status = 'open'
        checked(obsolete._Save())
        iris.sql.exec('DELETE FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[1])
        aggregate()
        assert not query('SELECT uid FROM SC_Data.HumidityDay WHERE locationId=?', locations[1])
        assert query("SELECT status FROM SC_Data.Issue WHERE uid='BR-TEST-ORPHAN'") == [('closed',)]
        select_weather_mode('live', locations[0])
        assert not query('SELECT uid FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[0])
        live = ingest(locations[0], 'live', 45, 70)
        node['weatherStatus', locations[0], 'live'] = json.dumps({'stale': True, 'error': 'test outage'})
        status = weather_status(locations[0])
        assert status['stale'] and status['source'] == 'live' and status['observedAt'].startswith('2026-12-11')
        assert query('SELECT humidityPct FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[0]) == [(45,)]
        select_weather_mode('replay', locations[0])
        assert query('SELECT humidityPct FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[0]) == [(80,)]
        select_weather_mode('live', locations[0])
        assert query('SELECT humidityPct FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[0]) == [(45,)]
        # Validate duplicates before any writes, even if a producer bypasses Fetch.
        invalid = json.dumps(live + live)
        try:
            checked(cls.Ingest(invalid, 70))
        except RuntimeError:
            pass
        else:
            raise AssertionError('Duplicate batch was accepted')
        assert query('SELECT COUNT(*) FROM SC_Data.WarehouseWeather WHERE locationId=?', locations[0]) == [(1,)]
        exposure = impact('LOC-WARE-001')
        assert {'PART003', 'PART004', 'PART005', 'PART006', 'PART015'} <= {p['item'] for p in exposure['products']}
        assert exposure['valuation'] == 'estimate' and exposure['estimatedLots'] > 0
        print('PLATFORM_ADAPTERS_OK: thresholds, orphan cleanup, source isolation, stale data, duplicates, sensitivity, PO valuation', flush=True)
    finally:
        if query("SELECT uid FROM SC_Data.Issue WHERE uid='BR-TEST-ORPHAN'"):
            iris.sql.exec("DELETE FROM SC_Data.Issue WHERE uid='BR-TEST-ORPHAN'")
        for loc in locations:
            for table in ('SC_Data.WarehouseWeather', 'SC_Data.HumidityDay', 'BasketReady_Weather.History'):
                if query('SELECT TOP 1 uid FROM ' + table + ' WHERE locationId=?', loc):
                    iris.sql.exec('DELETE FROM ' + table + ' WHERE locationId=?', loc)
            for key in ('weatherMode', 'weatherStatus', 'humidityThreshold'):
                node.kill([key, loc])
