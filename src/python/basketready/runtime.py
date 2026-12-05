"""IRIS adapters. Business rules live in logic.py."""
from datetime import date, timedelta
from .logic import delivery, lot_list, late_order, day, humidity_days, sensitive, inventory_valuation


def query(sql, *args):
    import iris
    result = iris.sql.exec(sql, *args)
    return list(result)


def today():
    import iris
    return str(iris.cls("BasketReady.Clock").ISO())


_delivery_cache = (None, {})
_late_cache = (None, {})


def revision():
    import iris
    return (today(), str(iris.gref("^BasketReady")["cubeRevision"]))


def delivery_field(uid, field):
    global _delivery_cache
    key = revision()
    if _delivery_cache[0] != key:
        records = {}
        for row in query("""SELECT x.uid, u.name, s.actualTimeOfArrival, l.requestedDeliveryDate,
                    p.requestedDeliveryDate, s.requestedTimeOfArrival,
                    COALESCE(x.value, l.value), s.estimatedTimeOfArrival
              FROM SC_Data.SupplyShipmentLine x
              JOIN SC_Data.SupplyShipment s ON s.uid=x.supplyShipmentId
              LEFT JOIN SC_Data.Supplier u ON u.uid=s.supplierId
              LEFT JOIN SC_Data.PurchaseOrderLine l ON l.uid=x.purchaseOrderLineId
              LEFT JOIN SC_Data.PurchaseOrder p ON p.uid=x.purchaseOrderId"""):
            row_uid, supplier, actual, line_due, order_due, ship_due, value, eta = row
            record = delivery(actual, line_due, order_due, ship_due)
            record.update(supplier=supplier or "Unknown", month=str(actual or eta or ship_due or "")[:7], value=value)
            records[row_uid] = record
        _delivery_cache = (key, records)
    value = _delivery_cache[1].get(uid, {}).get(field)
    return value if value is not None else ""


def expiration(expiration_date):
    return "Unknown" if not expiration_date else ("Expiring" if (day(expiration_date) - day(today())).days <= 21 else "Good")


def late(uid):
    global _late_cache
    key = revision()
    if _late_cache[0] != key:
        shipments = {}
        for order, actual in query("""SELECT l.salesOrderId,s.actualShipDate FROM SC_Data.SalesShipmentLine l
                                   JOIN SC_Data.SalesShipment s ON s.uid=l.salesShipmentId"""):
            shipments.setdefault(order, []).append(actual)
        records = {}
        for order, status, committed, requested in query("SELECT uid,orderStatus,committedShipDate,requestedShipDate FROM SC_Data.SalesOrder"):
            records[order] = "Late" if late_order(status, committed or requested, shipments.get(order, []), today()) else "OnTime"
        _late_cache = (key, records)
    return _late_cache[1].get(uid, "OnTime")


def lots(item, as_of=None, min_days=21, location=None, next_only=False):
    if not item:
        return 400, {"message": "item is required"}
    try:
        supplied_date = today() if as_of in (None, '') else as_of
        as_of = date.fromisoformat(supplied_date).isoformat()
        if supplied_date != as_of:
            raise ValueError("Expected ISO calendar date")
        parsed_days = int(min_days)
        if str(parsed_days) != str(min_days) or not 0 <= parsed_days <= 3650:
            raise ValueError()
        min_days = parsed_days
    except (ValueError, TypeError, OverflowError):
        return 400, {"message": "asOf must be YYYY-MM-DD and minDays an integer between 0 and 3650"}
    if not query("SELECT uid FROM SC_Data.Product WHERE uid=?", item):
        return 400, {"message": f"Unknown item: {item}"}
    if location and not query("SELECT uid FROM SC_Data.Location WHERE uid=?", location):
        return 400, {"message": f"Unknown location: {location}"}
    from .packdata import inventory
    from .packplan import is_held, validate_policies
    import json
    try:
        stock = inventory(item)
        rows = [dict(uid=lot['uid'], lotNumber=lot['lotNumber'], locationId=lot['location'],
                     quantity=lot['quantity'], reserved=lot['reserved'], expirationDate=lot['expiry'])
                for lot in stock]
        entries = lot_list(rows, item, as_of, min_days, location)
        by_uid = {lot['uid']: lot for lot in stock}
        for entry in entries:
            if entry['available'] <= 0 and by_uid[entry['uid']]['dispositionQuantity'] > 0:
                entry['reason'] = 'no available quantity after recorded dispositions'
        eligible = [entry for entry in entries if entry['eligible']]
        if eligible:
            policies = [json.loads(row[0]) for row in query('SELECT payload FROM BasketReady_Data.Policy')]
            validate_policies(policies)
            releases = {p['lotUid'] for p in policies if p['kind'] == 'release'}
            stamp = day(as_of)
            for entry in eligible:
                if is_held(by_uid[entry['uid']], stamp, {}, releases=releases):
                    entry.update(eligible=False, reason='humidity hold')
    except ValueError:
        return 422, {"message": "Inventory data is invalid; correct the source records before retrying"}
    body = {"item": item, "asOf": as_of, "minDays": min_days}
    if not next_only:
        return 200, dict(body, lots=entries)
    picked = next((r for r in entries if r["eligible"]), None)
    skipped = []
    for row in entries:
        if row is picked:
            break
        skipped.append({k: row[k] for k in ("uid", "expirationDate", "reason")})
    if picked is None:
        return 404, dict(body, lot=None, skipped=skipped, message="No eligible lot with sufficient shelf life and available quantity")
    return 200, dict(body, lot={k: v for k, v in picked.items() if k not in ("eligible", "reason")}, skipped=skipped)


def weather_mode(location="LOC-WARE-001"):
    import iris
    return str(iris.gref("^BasketReady")["weatherMode", location] or "replay")


def weather_status(location="LOC-WARE-001"):
    """REST/UI contract; dates refer to the business clock, never the host clock."""
    import iris, json
    source = weather_mode(location)
    state = json.loads(str(iris.gref("^BasketReady")["weatherStatus", location, source] or "{}"))
    rows = query("""SELECT TOP 1 observedAt FROM SC_Data.WarehouseWeather
                    WHERE locationId=? AND source=? AND observedAt < DATEADD('dd',1,TO_DATE(?,'YYYY-MM-DD'))
                    ORDER BY observedAt DESC""", location, source, today())
    observed = str(rows[0][0]) if rows else None
    stale = bool(state.get("stale", source == "live") or not observed)
    if source == "live" and observed and day(observed) < day(today()):
        stale = True
    return dict(state, source=source, mode=source, observedAt=observed, stale=stale)


def aggregate(threshold=None, location=None):
    """Reconcile the active projection, preserving each warehouse's threshold."""
    import iris
    node = iris.gref("^BasketReady")
    if threshold is not None:
        threshold = float(threshold)
        if not 0 <= threshold <= 100:
            raise ValueError("Threshold must be between 0 and 100")
        if not location:
            raise ValueError("A threshold requires its location")
        node["humidityThreshold", location] = threshold
    locations = [location] if location else [r[0] for r in query(
        "SELECT locationId FROM SC_Data.WarehouseWeather UNION SELECT locationId FROM SC_Data.HumidityDay")]
    iris.tstart()
    try:
        for loc in locations:
            limit = node["humidityThreshold", loc]
            limit = float(limit) if limit not in (None, "") else 70.0
            rows = [dict(zip(("locationId", "observedAt", "humidityPct"), r)) for r in query(
                "SELECT locationId,observedAt,humidityPct FROM SC_Data.WarehouseWeather WHERE locationId=? AND source=?",
                loc, weather_mode(loc))]
            records = humidity_days(rows, limit)
            expected = set()
            for record in records:
                uid = f"HD-{weather_mode(loc)}-{loc}-{record['day'].replace('-', '')}"
                expected.add(uid)
                existing = query("SELECT ID FROM SC_Data.HumidityDay WHERE uid=?", uid)
                obj = iris.cls("SC.Data.HumidityDay")._OpenId(existing[0][0]) if existing else iris.cls("SC.Data.HumidityDay")._New()
                obj.uid = uid
                for key, value in record.items():
                    if key == "day":
                        value = (date.fromisoformat(value) - date(1840, 12, 31)).days
                    setattr(obj, key, value)
                checked(obj._Save())
            for uid, in query("SELECT uid FROM SC_Data.HumidityDay WHERE locationId=?", loc):
                if uid not in expected:
                    # SCO cannot reconcile an issue once its custom source row is gone.
                    for issue_id, in query("""SELECT ID FROM SC_Data.Issue WHERE
                            impactedObjectType='HumidityDay' AND impactedObjectId=?
                            AND triggerObjectId='BR_HumidityHigh' AND status<>'closed'""", uid):
                        issue = iris.cls("SC.Data.Issue")._OpenId(issue_id)
                        issue.status = "closed"
                        issue.resolutionType = "noLongerValid"
                        issue.resolutionNote = "Weather day is absent from the active source projection."
                        checked(issue._Save())
                    iris.sql.exec("DELETE FROM SC_Data.HumidityDay WHERE uid=?", uid)
        iris.tcommit()
    except Exception:
        iris.trollbackone()
        raise


def checked(status):
    import iris
    if iris.cls("%SYSTEM.Status").IsError(status):
        raise RuntimeError(str(iris.cls("%SYSTEM.Status").GetErrorText(status)))


def sensitivity():
    import csv, iris
    from pathlib import Path
    path = Path(str(iris.gref("^BasketReady")["appDir"])) / "data/extensions/component-sensitivity.csv"
    with path.open(newline="") as stream:
        return {row["productId"]: row["humiditySensitive"] == "1" for row in csv.DictReader(stream)}


def impact(location):
    import iris
    configured_rate = iris.gref("^BasketReady")["handlingCostPerUnit"]
    rate = float(configured_rate) if configured_rate not in (None, "") else 0.02
    config = sensitivity()
    costs = {uid: float(value) / float(qty) for uid, value, qty in query(
        """SELECT productId,SUM(value),SUM(quantity) FROM SC_Data.PurchaseOrderLine
           WHERE quantity>0 AND value IS NOT NULL AND value>=0 GROUP BY productId""")}
    products = {}
    for uid, name, qty, value in query("""
        SELECT p.uid,p.name,i.quantity,i.inventoryValue
        FROM SC_Data.ProductInventory i JOIN SC_Data.Product p ON p.uid=i.productId
        WHERE i.siteLocationId=? AND i.quantity>0""", location):
        if sensitive(uid, config):
            item = products.setdefault(uid, {"item": uid, "name": name, "quantity": 0, "lots": []})
            item["quantity"] += float(qty)
            item["lots"].append((qty, value))
    entries = []
    for uid, item in sorted(products.items()):
        item.update(inventory_valuation(item.pop("lots"), costs.get(uid)))
        entries.append(item)
    missing = sum(p["unvaluedLots"] for p in entries)
    estimated = sum(p["estimatedLots"] for p in entries)
    known_value = round(sum(p["knownStockValue"] for p in entries), 2)
    estimate = round(sum(p["estimatedStockValue"] for p in entries), 2)
    return {"products": entries, "quantity": sum(p["quantity"] for p in entries),
            "stockValue": None if missing else round(known_value + estimate, 2),
            "knownStockValue": known_value, "estimatedStockValue": estimate,
            "valuation": "partial" if missing and (known_value or estimate) else "unknown" if missing else "estimate" if estimated else "recorded",
            "unvaluedLots": missing, "estimatedLots": estimated,
            "valuationAssumption": "Missing lot values use component weighted PO cost: sum(value)/sum(quantity), excluding unpriced or nonpositive lines",
            "handlingEstimate": round(sum(p["quantity"] for p in entries) * rate, 2),
            "handlingAssumption": f"USD {rate:g} per on-hand unit; configurable demo estimate"}


def analysis(issue_id):
    uid = query("SELECT impactedObjectId FROM SC_Data.Issue WHERE uid=?", issue_id)[0][0]
    location, stamp, peak, threshold = query("SELECT locationId,day,maxHumidityPct,threshold FROM SC_Data.HumidityDay WHERE uid=?", uid)[0]
    if isinstance(stamp, int):
        stamp = (date(1840, 12, 31) + timedelta(days=stamp)).isoformat()
    affected = impact(location)
    value = "unknown (source inventoryValue is missing)" if affected["stockValue"] is None else f"USD {affected['stockValue']:.2f} ({affected['valuation']})"
    return {"severity": 3 if peak >= 90 else 2, "urgency": 3 if peak >= 90 else 2,
            "rootCause": f"{location} peak RH {peak}% on {stamp}, threshold {threshold}%. Weather is a storage-risk proxy; inspect indoor conditions.",
            "impact": (f"Sensitive stock: {affected['quantity']:g} units; value {value}. Products: "
                       + ", ".join(f"{p['item']}={p['quantity']:g}" for p in affected["products"]))[:512],
            "cost": affected["handlingEstimate"], "rate": affected["handlingAssumption"]}


def select_weather_mode(mode, location):
    """Switch the active SCO projection; retain both source histories durably."""
    import iris, json
    if mode not in ("live", "replay"):
        raise ValueError("Weather mode must be live or replay")
    if weather_mode(location) == mode:
        return
    iris.tstart()
    try:
        iris.gref("^BasketReady")["weatherMode", location] = mode
        if query("SELECT TOP 1 uid FROM SC_Data.WarehouseWeather WHERE locationId=?", location):
            iris.sql.exec("DELETE FROM SC_Data.WarehouseWeather WHERE locationId=?", location)
        for payload, in query("SELECT payload FROM BasketReady_Weather.History WHERE locationId=? AND source=?", location, mode):
            row = json.loads(payload)
            obj = iris.cls("SC.Data.WarehouseWeather")._New()
            for key, value in row.items():
                setattr(obj, key, value)
            checked(obj._Save())
        aggregate(location=location)
        iris.tcommit()
    except Exception:
        iris.trollbackone()
        raise


def archive_weather(rows):
    import iris, json
    for row in rows:
        found = query("SELECT ID FROM BasketReady_Weather.History WHERE uid=?", row["uid"])
        obj = iris.cls("BasketReady.Weather.History")._OpenId(found[0][0]) if found else iris.cls("BasketReady.Weather.History")._New()
        obj.uid, obj.locationId, obj.source = row["uid"], row["locationId"], row["source"]
        obj.payload = json.dumps(row)
        checked(obj._Save())


def fetch_weather(mode, location, live, replay, state):
    """A handled live transport/validation failure never reads the replay file."""
    import json
    from .logic import normalize_weather
    if mode not in ("live", "replay"):
        raise ValueError("Weather mode must be live or replay")
    try:
        payload = live() if mode == "live" else replay()
        rows = normalize_weather(payload, location, mode)
    except Exception as exc:
        state["weatherStatus", location, mode] = json.dumps({"stale": True, "error": str(exc)[:600]})
        if mode == "replay":
            raise
        return []
    state["weatherStatus", location, mode] = json.dumps({"stale": False, "hours": len(rows)})
    return rows


def migrate_weather():
    """Preserve pre-source-namespace observations while upgrading their projection."""
    import iris
    from .logic import normalize_weather
    aliases = {"Open-Meteo": "live", "synthetic replay, not measured weather": "replay"}
    rows = query("SELECT uid,locationId,observedAt,humidityPct,tempC,source FROM SC_Data.WarehouseWeather")
    iris.tstart()
    try:
        for uid, location, stamp, rh, temp, source in rows:
            source = aliases.get(source, source)
            normalized = normalize_weather({"hourly": {"time": [str(stamp)],
                "relative_humidity_2m": [float(rh)], "temperature_2m": [float(temp)]}}, location, source)[0]
            archive_weather([normalized])
            if uid != normalized["uid"] or source != weather_mode(location):
                iris.sql.exec("DELETE FROM SC_Data.WarehouseWeather WHERE uid=?", uid)
            if source == weather_mode(location) and uid != normalized["uid"]:
                found = query("SELECT ID FROM SC_Data.WarehouseWeather WHERE uid=?", normalized["uid"])
                obj = iris.cls("SC.Data.WarehouseWeather")._OpenId(found[0][0]) if found else iris.cls("SC.Data.WarehouseWeather")._New()
                for key, value in normalized.items():
                    setattr(obj, key, value)
                checked(obj._Save())
        aggregate()
        iris.tcommit()
    except Exception:
        iris.trollbackone()
        raise
