"""Display boundary: whole quantities, cents, and explicitly named expectations."""
from copy import deepcopy
import math

QUANTITIES = set('openOrders forecastGross forecastConsumed forecastNet total packReadyToday basketsDueThisWeek wasteUnits units unknownCostUnits basketsDue basketsPackableNow basketsPackableInHorizon packableNow packableInHorizon shortfall qty quantity available reserved needed unneeded eligibleNow inboundInHorizon qtyPerBasket savedBaskets movedUnits recoveredUnits basketsPacked horizonBasketChange'.split())


def display(value):
    if isinstance(value, list):
        return [display(v) for v in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            if key in QUANTITIES:
                # Display counts are nearest whole expectations, not physical picks.
                result[key] = math.floor(item + .5)
                if abs(item - round(item)) > 1e-8:
                    result['expected' + key[0].upper() + key[1:]] = round(item, 6)
            else:
                result[key] = round(item, 2) if isinstance(item, float) else item
        else:
            result[key] = display(item)
    return result


def decision_page(result, kind='', offset=0, limit=10):
    rows = [b for b in result['decisions'] if not kind or b['type'] == kind]
    items = deepcopy(rows[offset:offset+limit])
    for b in items:
        for key in list(b):
            if key.startswith('_'):
                b.pop(key)
        for o in b['options']:
            o.pop('_action', None)
    return display(dict(snapshotDate=result['snapshotDate'], planDate=result['planDate'],
        planVersion=result['planVersion'], decisions=items, total=len(rows), offset=offset,
        limit=limit, nextOffset=offset+limit if offset+limit < len(rows) else None,
        decisionCounts=result['decisionCounts']))
