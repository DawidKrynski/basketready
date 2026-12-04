"""Bounded SQL reads of the native SCO model, normalized for the pure planner."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import json
import math
from .logic import day, delivery
from .runtime import query


def records(sql, fields, *args):
    return [dict(zip(fields.split(), row)) for row in query(sql, *args)]


def number(value):
    if isinstance(value, bool):
        raise ValueError('Numeric planning values must not be booleans')
    try:
        result = float(0 if value in (None, '') else value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('Numeric planning values must be finite numbers') from exc
    if not math.isfinite(result):
        raise ValueError('Numeric planning values must be finite')
    if result == 0 and value not in (None, '') and Decimal(str(value)) != 0:
        raise ValueError('Numeric planning value is below the supported range')
    return result


def quantity(value):
    result = number(value)
    if result < 0:
        raise ValueError('Planning quantities must be nonnegative')
    return result


def add_quantity(total, value):
    result = total + quantity(value)
    if not math.isfinite(result):
        raise ValueError('Combined planning quantities must be finite')
    return result


def snapshot(as_of):
    import iris
    snapshot_date = str(iris.cls('BasketReady.Clock').SnapshotISO())
    stamp = day(snapshot_date)
    names = dict(query('SELECT uid,name FROM SC_Data.Product'))
    bom = records('SELECT productId,itemId,quantity,isAlternate,substituteFor FROM SC_Data.BOM',
                  'basket component qty alternate substituteFor')
    for r in bom:
        r['qty'], r['alternate'] = quantity(r['qty']), bool(r['alternate'])
    basket_ids = {r['basket'] for r in bom}
    shipped = defaultdict(float)
    for line_id, qty in query('''SELECT l.salesOrderLineId,l.quantityShipped FROM SC_Data.SalesShipmentLine l
                           JOIN SC_Data.SalesShipment s ON s.uid=l.salesShipmentId
                           WHERE s.actualShipDate IS NOT NULL AND CAST(s.actualShipDate AS DATE)<=?''', snapshot_date):
        # Validate before aggregation so opposite signs cannot conceal bad rows.
        shipped[line_id] = add_quantity(shipped[line_id], qty)
    orders = records('''SELECT l.uid,o.uid,l.productId,l.quantity,l.value,o.orderValue,
                       COALESCE(l.requestedShipDate,o.requestedShipDate,o.committedShipDate),c.name
                       FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid=l.salesOrderId
                       LEFT JOIN SC_Data.Customer c ON c.uid=o.customerId
                       WHERE o.orderStatus='Open' AND (l.status IS NULL OR l.status NOT IN ('Closed','Cancelled'))''',
                     'uid orderId basket qty value orderValue due customer')
    orders = [r for r in orders if r['basket'] in basket_ids and r['due']]
    for r in orders:
        original = quantity(r['qty'])
        r['unitValue'] = number(r.pop('value')) / original if original else 0
        r['qty'] = max(0, original - quantity(shipped.get(r['uid'])))
        r['orderValue'] = number(r['orderValue'])
        r['due'] = day(r['due']).isoformat()
        r['location'] = 'LOC-WARE-001'
        r['source'] = 'orders'
    zones = dict(query('SELECT lotUid,zone FROM SC_Data.PackLotZone'))
    sensitive = {r[0] for r in query('SELECT productId FROM SC_Data.PackComponent WHERE humiditySensitive=1')}
    humidity = records('''SELECT h.uid,h.locationId,h.day FROM SC_Data.HumidityDay h
                          WHERE h.maxHumidityPct>=h.threshold''', 'uid location day')
    humidity_issues = dict(query("SELECT impactedObjectId,uid FROM SC_Data.Issue WHERE triggerObjectId='BR_HumidityHigh'"))
    holds = defaultdict(list)
    for r in humidity:
        dt = r['day']
        if isinstance(dt, int):
            from datetime import date
            dt = date(1840, 12, 31) + timedelta(days=dt)
        holds[r['location']].append(dict(from_=day(dt).isoformat(), issueUid=humidity_issues.get(r['uid'])))
    lots = records('''SELECT uid,productId,quantity,quantityReserved,expirationDate,lotNumber,siteLocationId
                      FROM SC_Data.ProductInventory''', 'uid component quantity reserved expiry lotNumber location')
    for r in lots:
        r['quantity'], r['reserved'] = quantity(r['quantity']), quantity(r['reserved'])
        r['expiry'] = str(r['expiry']) if r['expiry'] else None
        r['zone'] = zones.get(r['uid'], 'ambient')
        # Holds persist until inspection. Dry room lots are protected.
        r['holds'] = [dict(**{'from': h['from_']}, issueUid=h['issueUid']) for h in holds[r['location']]] if r['component'] in sensitive and r['zone'] != 'dry room' else []
    shipments = records('''SELECT x.uid,x.purchaseOrderLineId,x.purchaseOrderId,x.productId,x.quantityShipped,
                 s.supplierId,s.actualTimeOfArrival,s.estimatedTimeOfArrival,l.requestedDeliveryDate,
                 p.requestedDeliveryDate,s.requestedTimeOfArrival,s.uid
                 FROM SC_Data.SupplyShipmentLine x JOIN SC_Data.SupplyShipment s ON s.uid=x.supplyShipmentId
                 LEFT JOIN SC_Data.PurchaseOrderLine l ON l.uid=x.purchaseOrderLineId
                 LEFT JOIN SC_Data.PurchaseOrder p ON p.uid=x.purchaseOrderId''',
                 'uid lineId po component qty supplier actual eta lineDue orderDue shipDue shipmentId')
    received, pending, delays = defaultdict(float), defaultdict(list), defaultdict(list)
    for r in shipments:
        r['qty'] = quantity(r['qty'])
        if r['actual'] and day(r['actual']) <= stamp:
            received[r['lineId']] = add_quantity(received[r['lineId']], r['qty'])
            late = delivery(r['actual'], r['lineDue'], r['orderDue'], r['shipDue'])['daysLate']
            if late is not None:
                delays[r['supplier']].append(late)
        elif not r['actual']:
            pending[r['lineId']].append(r)
    delay = {supplier: sum(values) / len(values) for supplier, values in delays.items()}
    inbound = []
    po_lines = records('''SELECT l.uid,l.purchaseOrderId,l.productId,l.quantity,p.supplierId,
                         COALESCE(l.requestedDeliveryDate,p.requestedDeliveryDate),
                         COALESCE(l.shipToLocationId,p.shipToLocationId),l.value
                         FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid=l.purchaseOrderId
                         WHERE p.orderStatus='Open' AND (l.status IS NULL OR l.status NOT IN ('Closed','Cancelled'))''',
                      'uid po component qty supplier due location value')
    for r in po_lines:
        r['qty'] = quantity(r['qty'])
        r['received'] = received[r['uid']]
        r['unitCost'] = number(r['value']) / number(r['qty']) if number(r['qty']) else 0
        remaining = max(0, number(r['qty']) - received[r['uid']])
        r['remaining'] = remaining
        for s in sorted(pending[r['uid']], key=lambda x:x['uid']):
            qty = min(remaining, number(s['qty']))
            eta = s['eta'] or s['shipDue'] or r['due']
            if qty > 0 and eta:
                inbound.append(dict(uid=s['uid'], po=r['po'], lineId=r['uid'], component=r['component'], qty=qty, location=r['location'], unitCost=r['unitCost'],
                    eta=day(eta).isoformat(), delay=delay.get(r['supplier'], 0), supplier=r['supplier'], shipmentId=s['shipmentId']))
                remaining -= qty
        if remaining and r['due']:
            inbound.append(dict(uid=r['uid'], po=r['po'], lineId=r['uid'], component=r['component'], qty=remaining, location=r['location'], unitCost=r['unitCost'],
                eta=day(r['due']).isoformat(), delay=delay.get(r['supplier'], 0), supplier=r['supplier'], shipmentId=r['po']))
    policy_rows = query('SELECT uid,payload FROM BasketReady_Data.Policy')
    # Persisted P-N rows encode application order, including indexes above nine.
    def policy_order(row):
        uid = str(row[0])
        return (0, int(uid[2:])) if uid.startswith('P-') and uid[2:].isdigit() else (1, uid)
    policies = [json.loads(row[1]) for row in sorted(policy_rows, key=policy_order)]
    from .packplan import validate_policies
    validate_policies(policies)
    for po, arrival in query('SELECT purchaseOrderId,arrivalDate FROM SC_Data.PackExpedite WHERE expedited=1'):
        if isinstance(arrival, int):
            from datetime import date
            arrival = date(1840, 12, 31) + timedelta(days=arrival)
        policies.append(dict(kind='expedite', po=po, arrival=day(arrival).isoformat()))
    allocations = records('SELECT lineId,baskets,packDay FROM BasketReady_Data.Allocation', 'lineId baskets day')
    for r in allocations:
        r['baskets'] = number(r['baskets'])
    forecast = records('SELECT uid,productId,locationId,startDate,timeFrameDays,quantity FROM SC_Data.DemandPlan',
                       'uid basket location start days qty')
    for r in forecast:
        r['qty'], r['days'] = quantity(r['qty']), number(r['days'])
        r['start'] = day(r['start']).isoformat()
    unit_costs = {r[0]: number(r[1]) / number(r[2]) for r in query(
        'SELECT productId,SUM(value),SUM(quantity) FROM SC_Data.PurchaseOrderLine WHERE quantity>0 AND value IS NOT NULL GROUP BY productId') if number(r[2])}
    basket_values = {r[0]: number(r[1]) / number(r[2]) for r in query(
        'SELECT productId,SUM(value),SUM(quantity) FROM SC_Data.SalesOrderLine WHERE quantity>0 AND value IS NOT NULL GROUP BY productId') if number(r[2])}
    # A native custom record tracks units removed by promotion, donation or write-off.
    dispositions = records('SELECT uid,lotUid,quantity,disposition FROM SC_Data.PackDisposition', 'uid lotUid qty disposition')
    disposed = defaultdict(float)
    for row in dispositions:
        disposed[row['lotUid']] = add_quantity(disposed[row['lotUid']], row['qty'])
    for lot in lots:
        lot['quantity'] = max(lot['reserved'], lot['quantity'] - disposed[lot['uid']])
    return dict(snapshotDate=snapshot_date, demandHorizon='2027-01-31', forecast=forecast,
                unitCosts=unit_costs, basketValues=basket_values, poLines=po_lines, dispositions=dispositions,
                supplierNames=dict(query('SELECT uid,name FROM SC_Data.Supplier')), names=names, bom=bom, orders=orders, lots=lots, inbound=inbound, policies=policies,
                allocations=allocations, decisionVersions=[r[0] for r in query('SELECT uid FROM BasketReady_Data.DecisionReceipt')], assumptions={r[0]: number(r[1]) for r in query('SELECT uid,value FROM SC_Data.PackAssumption')})
