from datetime import date
from pathlib import Path
import json
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/python"))
from basketready.logic import delivery, lot_list, humidity_days, normalize_weather, late_order, sensitive


def test_delivery_end_of_day_and_due_priority():
    assert delivery("2026-12-11 23:59:59", "2026-12-11", "2026-12-10")["onTime"] == "OnTime"
    assert delivery("2026-12-12 00:00:00", None, "2026-12-11")["daysLate"] == 1
    assert delivery(None, requested_order="2026-12-01")["onTime"] == "Open"
    assert delivery("2026-12-10", requested_shipment="2026-12-11")["onTime"] == "OnTime"
    assert delivery("2026-12-10")["onTime"] == "Unknown"
    assert delivery("2026-12-10", requested_order="2026-12-11")["daysLate"] is None


def lot(uid, expires, quantity=5, reserved=None, location="L"):
    return dict(uid=uid, lotNumber=uid, expirationDate=expires, quantity=quantity, reserved=reserved, locationId=location)


def test_fefo_boundary_null_reserved_tie_break_and_location():
    rows = [lot("z", "2027-01-02"), lot("a", "2027-01-02"), lot("day21", "2027-01-01"),
            lot("expired", "2026-12-10"), lot("today", "2026-12-11"),
            lot("reserved", "2026-12-15", reserved=5), lot("elsewhere", "2027-01-02", location="X")]
    result = lot_list(rows, "P", "2026-12-11", location="L")
    assert [r["uid"] for r in result if r["eligible"]] == ["a", "z"]
    reasons = {r["uid"]: r["reason"] for r in result}
    assert reasons["day21"] == reasons["today"] == "expires within 21 days"
    assert reasons["expired"] == "expired"
    assert reasons["reserved"] == "no available quantity"


def test_missing_expiration_and_overreserved_are_ineligible():
    result = lot_list([lot("none", None), lot("negative", "2028-01-01", reserved=6)], "P", date(2026, 12, 11))
    assert all(not row["eligible"] for row in result)


def test_replay_has_exactly_two_high_days_and_unique_hours():
    payload = json.loads((Path(__file__).resolve().parents[1] / "data/extensions/weather-replay.json").read_text())
    rows = normalize_weather(payload, "LOC-WARE-001")
    assert len(rows) == len({r["uid"] for r in rows}) == 18 * 24
    days = humidity_days(rows)
    assert len(days) == 18
    high = [d for d in days if d["maxHumidityPct"] >= 70]
    assert [d["day"] for d in high] == ["2026-12-14", "2026-12-15"]
    assert all(d["maxHumidityPct"] == 92 and d["hoursAboveThreshold"] == 24 for d in high)


@pytest.mark.parametrize("change", [
    {"relative_humidity_2m": [101]}, {"temperature_2m": [float("nan")]},
    {"time": ["2026-12-11T01:01"]}, {"time": []}, {"relative_humidity_2m": [None]},
])
def test_invalid_weather_rejected_before_ingest(change):
    hourly = {"time": ["2026-12-11T01:00"], "relative_humidity_2m": [70], "temperature_2m": [2]}
    hourly.update(change)
    with pytest.raises(ValueError):
        normalize_weather({"hourly": hourly}, "L")


def test_configurable_threshold_is_inclusive():
    assert humidity_days([dict(locationId="L", observedAt="2026-12-11T01:00", humidityPct=70)], 70)[0]["hoursAboveThreshold"] == 1


def test_late_sales_orders_uses_days_and_any_late_shipment():
    assert late_order("Open", "2026-12-10", [], "2026-12-11")
    assert not late_order("Open", "2026-12-11", [], "2026-12-11")
    assert late_order("Closed", "2026-12-10", ["2026-12-10 23:59:59", "2026-12-11"], "2026-12-11")
    assert not late_order("Closed", "2026-12-10", ["2026-12-10 23:59:59"], "2026-12-11")
    assert not late_order("Open", None, [], "2026-12-11")


def test_sensitivity_uses_explicit_component_configuration():
    import csv
    with (Path(__file__).resolve().parents[1] / "data/extensions/component-sensitivity.csv").open() as source:
        config = {row["productId"]: row["humiditySensitive"] == "1" for row in csv.DictReader(source)}
    for part in ("PART001", "PART003", "PART004", "PART005", "PART006", "PART015"):
        assert sensitive(part, config)
    assert not sensitive("PART009", config)
    assert sensitive("new-unclassified-component", config)

def test_fefo_keeps_timestamp_order_within_the_same_calendar_day():
    result = lot_list([lot("a", "2027-01-10 15:00:00"), lot("z", "2027-01-10 09:00:00")], "P", "2026-12-11")
    assert [r["uid"] for r in result] == ["z", "a"]


def test_duplicate_normalized_weather_timestamp_is_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        normalize_weather({"hourly": {"time": ["2026-12-11T01:00", "2026-12-11T01:00:00"],
            "relative_humidity_2m": [70, 80], "temperature_2m": [2, 3]}}, "L")


def test_source_namespaces_never_overlap():
    payload = {"hourly": {"time": ["2026-12-11T01:00"], "relative_humidity_2m": [70], "temperature_2m": [2]}}
    live = normalize_weather(payload, "L", "live")[0]
    replay = normalize_weather(payload, "L", "replay")[0]
    assert live["uid"] != replay["uid"]
    assert live["source"] == "live" and replay["source"] == "replay"


@pytest.mark.parametrize("value", [None, True, 101, float("inf")])
def test_invalid_live_values_keep_last_data_without_replay(value):
    from basketready.runtime import fetch_weather
    state = {}
    def forbidden_replay():
        pytest.fail("Live failure read replay")
    rows = fetch_weather("live", "L", lambda: {"hourly": {"time": ["2026-12-11T01:00"],
        "relative_humidity_2m": [value], "temperature_2m": [2]}}, forbidden_replay, state)
    assert rows == []
    assert json.loads(state["weatherStatus", "L", "live"])["stale"] is True


def test_partial_unknown_and_estimated_inventory_values():
    from basketready.logic import inventory_valuation
    partial = inventory_valuation([(2, 10), (3, None)])
    assert partial["stockValue"] is None and partial["knownStockValue"] == 10
    assert partial["valuation"] == "partial"
    assert inventory_valuation([(3, None)])["valuation"] == "unknown"
    estimated = inventory_valuation([(2, 10), (3, None)], 4)
    assert estimated["stockValue"] == 22 and estimated["valuation"] == "estimate"
