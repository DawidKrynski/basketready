"""Business rules independent of the IRIS runtime."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import math


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def delivery(actual, requested_line=None, requested_order=None, requested_shipment=None):
    due = next((day(v) for v in (requested_line, requested_order, requested_shipment) if v), None)
    if not actual:
        return {"status": "InTransit", "onTime": "Open", "daysLate": None}
    arrived = day(actual)
    late = (arrived - due).days if due else None
    return {"status": "Delivered", "onTime": "Unknown" if late is None else ("Late" if late > 0 else "OnTime"),
            "daysLate": late if late is not None and late > 0 else None}


def lot_list(rows, item, as_of, min_days=21, location=None):
    """The minimum shelf life is exclusive: day 21 still expires within 21 days."""
    as_of = day(as_of)
    result = []
    for row in rows:
        if location and row["locationId"] != location:
            continue
        try:
            quantity = Decimal(str(row["quantity"] if row["quantity"] not in (None, "") else 0))
            reserved = Decimal(str(row.get("reserved") if row.get("reserved") not in (None, "") else 0))
            if not quantity.is_finite() or not reserved.is_finite() or quantity < 0 or reserved < 0:
                raise ValueError("Inventory quantities and reservations must be finite and nonnegative")
            for value in (quantity, reserved):
                serialized = float(value)
                if not math.isfinite(serialized) or (value != 0 and serialized == 0):
                    raise ValueError("Inventory quantity exceeds the supported numeric range")
            available = max(Decimal(0), quantity - reserved)
            serialized = float(available)
            if not math.isfinite(serialized) or (quantity > reserved and serialized == 0):
                raise ValueError("Available inventory quantity exceeds the supported numeric range")
        except InvalidOperation as exc:
            raise ValueError("Inventory quantities and reservations must be numeric") from exc
        expires = day(row["expirationDate"]) if row["expirationDate"] else None
        days_left = (expires - as_of).days if expires else None
        reason = ("no available quantity" if available <= 0 else
                  "unknown expiration date" if expires is None else
                  "expired" if days_left < 0 else
                  f"expires within {min_days} days" if days_left <= min_days else None)
        result.append({"uid": row["uid"], "lotNumber": row["lotNumber"], "locationId": row["locationId"],
                       "available": float(available), "expirationDate": expires.isoformat() if expires else None,
                       "daysLeft": days_left, "eligible": reason is None, "reason": reason,
                       "_expirationOrder": datetime.fromisoformat(str(row["expirationDate"])).isoformat() if expires else "9999-12-31"})
    result.sort(key=lambda row: (row["_expirationOrder"], row["uid"]))
    for row in result:
        row.pop("_expirationOrder")
    return result


def normalize_weather(payload, location, source=None):
    """Validate Open-Meteo or replay hourly arrays before any database mutation."""
    source = source or payload.get("source", "live")
    if source not in ("live", "replay"):
        raise ValueError("Weather source must be live or replay")
    hourly = payload["hourly"]
    times, humidity, temperature = (hourly[k] for k in ("time", "relative_humidity_2m", "temperature_2m"))
    if not times or not len(times) == len(humidity) == len(temperature):
        raise ValueError("Weather hourly arrays must have the same nonzero length")
    rows, seen = [], set()
    for stamp, rh, temp in zip(times, humidity, temperature):
        dt = datetime.fromisoformat(stamp)
        if dt.minute or dt.second or dt.microsecond or dt.tzinfo:
            raise ValueError("Weather times must be whole UTC hours without an offset")
        if dt in seen:
            raise ValueError("Duplicate weather hour")
        seen.add(dt)
        if isinstance(rh, bool) or not isinstance(rh, (int, float)) or not math.isfinite(rh) or not 0 <= rh <= 100:
            raise ValueError("Humidity must be between 0 and 100")
        if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not math.isfinite(temp):
            raise ValueError("Temperature must be finite")
        rows.append({"uid": f"WW-{source}-{location}-{dt:%Y%m%d%H}", "locationId": location,
                     "observedAt": dt.isoformat(sep=" ", timespec="seconds"),
                     "humidityPct": rh, "tempC": temp, "source": source})
    return rows


def humidity_days(rows, threshold=70):
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 <= threshold <= 100:
        raise ValueError("Threshold must be between 0 and 100")
    groups = {}
    for row in rows:
        key = (row["locationId"], day(row["observedAt"]).isoformat())
        group = groups.setdefault(key, {"locationId": key[0], "day": key[1], "maxHumidityPct": 0,
                                        "hoursAboveThreshold": 0, "threshold": threshold})
        group["maxHumidityPct"] = max(group["maxHumidityPct"], row["humidityPct"])
        group["hoursAboveThreshold"] += int(row["humidityPct"] >= threshold)
    return list(groups.values())


def late_order(status, due, actual_ship_dates, as_of):
    if not due:
        return False
    due = day(due)
    return ((str(status).lower() == "open" and due < day(as_of))
            or any(day(actual) > due for actual in actual_ship_dates if actual))


def sensitive(component, configuration):
    """Missing components are conservatively sensitive until explicitly classified."""
    return configuration.get(component, True)


def inventory_valuation(lots, unit_cost=None):
    """Preserve known lot values; estimate missing values from weighted PO costs."""
    known = estimated = 0.0
    missing = estimated_lots = 0
    for quantity, value in lots:
        if value not in (None, ""):
            known += float(value)
        elif unit_cost is not None:
            estimated += float(quantity) * unit_cost
            estimated_lots += 1
        else:
            missing += 1
    return {"stockValue": None if missing else round(known + estimated, 2),
            "knownStockValue": round(known, 2), "estimatedStockValue": round(estimated, 2),
            "valuation": "partial" if missing and (known or estimated) else
                         "unknown" if missing else "estimate" if estimated_lots else "recorded",
            "unvaluedLots": missing, "estimatedLots": estimated_lots}
