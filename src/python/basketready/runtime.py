"""IRIS adapters. Business rules live in logic.py."""
from datetime import date, timedelta
from .logic import delivery, lot_list, late_order, day, humidity_days, sensitive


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
    if not query("SELECT uid FROM SC_Data.Product WHERE uid=?", item):
        return 400, {"message": f"Unknown item: {item}"}
    try:
        supplied_date = as_of or today()
        as_of = date.fromisoformat(supplied_date).isoformat()
        if supplied_date != as_of:
            raise ValueError("Expected ISO calendar date")
        min_days = int(min_days)
        if not 0 <= min_days <= 3650:
            raise ValueError()
    except (ValueError, TypeError, OverflowError):
        return 400, {"message": "asOf must be YYYY-MM-DD and minDays an integer between 0 and 3650"}
    if location and not query("SELECT uid FROM SC_Data.Location WHERE uid=?", location):
        return 400, {"message": f"Unknown location: {location}"}
    rows = [dict(zip(("uid", "lotNumber", "locationId", "quantity", "reserved", "expirationDate"), row))
            for row in query("""SELECT uid,lotNumber,siteLocationId,quantity,quantityReserved,expirationDate
                                FROM SC_Data.ProductInventory WHERE productId=?""", item)]
    entries = lot_list(rows, item, as_of, min_days, location)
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


def aggregate(threshold):
    import iris
    rows = [dict(zip(("locationId", "observedAt", "humidityPct"), r))
            for r in query("SELECT locationId,observedAt,humidityPct FROM SC_Data.WarehouseWeather")]
    for record in humidity_days(rows, float(threshold)):
        uid = f"HD-{record['locationId']}-{record['day'].replace('-', '')}"
        existing = query("SELECT ID FROM SC_Data.HumidityDay WHERE uid=?", uid)
        obj = iris.cls("SC.Data.HumidityDay")._OpenId(existing[0][0]) if existing else None
        if obj is None:
            obj = iris.cls("SC.Data.HumidityDay")._New()
        obj.uid = uid
        for key, value in record.items():
            # Custom SCO Date attributes use IRIS logical dates.
            if key == "day":
                value = (date.fromisoformat(value) - date(1840, 12, 31)).days
            setattr(obj, key, value)
        status = obj._Save()
        if iris.cls("%SYSTEM.Status").IsError(status):
            raise RuntimeError(str(iris.cls("%SYSTEM.Status").GetErrorText(status)))
    iris.gref("^BasketReady")["humidityThreshold"] = float(threshold)


def impact(location):
    import iris
    configured_rate = iris.gref("^BasketReady")["handlingCostPerUnit"]
    rate = float(configured_rate) if configured_rate not in (None, "") else 0.02
    entries = []
    unknown_value = False
    for uid, name, family, category, qty, value in query("""
        SELECT p.uid,p.name,p.productFamily,p.productCategory,SUM(i.quantity),SUM(i.inventoryValue)
        FROM SC_Data.ProductInventory i JOIN SC_Data.Product p ON p.uid=i.productId
        WHERE i.siteLocationId=? AND i.quantity>0
        GROUP BY p.uid,p.name,p.productFamily,p.productCategory""", location):
        if sensitive(family, category):
            entries.append({"item": uid, "name": name, "quantity": float(qty), "stockValue": None if value in (None, "") else float(value)})
            unknown_value |= value in (None, "")
    return {"products": entries, "quantity": sum(p["quantity"] for p in entries),
            "stockValue": None if unknown_value else sum(p["stockValue"] for p in entries),
            "handlingEstimate": round(sum(p["quantity"] for p in entries) * rate, 2),
            "handlingAssumption": f"USD {rate:g} per on-hand unit; configurable demo estimate"}


def analysis(issue_id):
    uid = query("SELECT impactedObjectId FROM SC_Data.Issue WHERE uid=?", issue_id)[0][0]
    location, stamp, peak, threshold = query("SELECT locationId,day,maxHumidityPct,threshold FROM SC_Data.HumidityDay WHERE uid=?", uid)[0]
    if isinstance(stamp, int):
        stamp = (date(1840, 12, 31) + timedelta(days=stamp)).isoformat()
    affected = impact(location)
    value = "unknown (source inventoryValue is missing)" if affected["stockValue"] is None else f"USD {affected['stockValue']:.2f}"
    return {"severity": 3 if peak >= 90 else 2, "urgency": 3 if peak >= 90 else 2,
            "rootCause": f"{location} peak RH {peak}% on {stamp}, threshold {threshold}%. Weather is a storage-risk proxy; inspect indoor conditions.",
            "impact": (f"Sensitive stock: {affected['quantity']:g} units; value {value}. Products: "
                       + ", ".join(f"{p['item']}={p['quantity']:g}" for p in affected["products"]))[:512],
            "cost": affected["handlingEstimate"], "rate": affected["handlingAssumption"]}
