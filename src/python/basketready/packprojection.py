"""Daily stock loss and conservative buying decisions over the known demand horizon."""
from collections import defaultdict
from datetime import timedelta
from copy import deepcopy
from hashlib import sha256
import math
from .logic import day
from .packdemand import expand, split
from .packplan import allocate, apply_action, inbound_lots, exclusion, is_held, settings, recipes, money, validate_quantities, shifted_day


def projection(data, start, end):
    start, end = day(start), day(end)
    if end < start:
        raise ValueError('Projection end must not precede its start')
    a = allocate(dict(data, dailyProjection=True), start, max(0, (end-start).days))
    waste = []
    for lot in a['lots']:
        if not lot.get('expiry'):
            continue
        unusable = shifted_day(lot['expiry'], -21, 'Inventory eligibility date')
        remaining = a['stock'][lot['uid']]
        if remaining > 1e-8 and unusable <= end:
            cost = data.get('unitCosts', {}).get(lot['component'])
            waste.append(dict(lotUid=lot['uid'], componentId=lot['component'], units=round(remaining, 6),
                              value=money(remaining * cost) if cost is not None else None,
                              unitCost=cost, unusableDate=unusable.isoformat(), expirationDate=str(lot['expiry'])[:10],
                              location=lot.get('location', 'LOC-WARE-001'), inbound=lot['inbound'],
                              expired=day(lot['expiry']) < start))
    return dict(lots=waste, units=round(sum(r['units'] for r in waste), 6),
                value=money(sum(r['value'] or 0 for r in waste)),
                unknownCostUnits=sum(r['units'] for r in waste if r['value'] is None), allocation=a)


def option(letter, name, description, action, saved=0, cost=0, **extra):
    return dict(option=letter, name=name, description=description, _action=action,
                savedValue=money(saved), costImpact=money(cost), netValue=money(saved-cost),
                savedBaskets=0, recommended=False, **extra)


def recommend(options):
    # Deferred cash is not profit. Prefer quantified net recovery, then cash benefit.
    best = max(options, key=lambda o:(o['netValue'], o.get('cashSaved', 0), o.get('cashDeferred', 0), -ord(o['option'])))
    best['recommended'] = True
    return options


def base_decision(uid, kind, title, value, component='', **extra):
    return dict(issueUid=uid, type=kind, status='open', title=title, componentId=component,
                affectedBaskets=[], affectedOrders=0, affectedOrderList=[], valueAtRisk=money(value), **extra)


def waste_decisions(data, start, end, baseline, with_options=True, only_component=None):
    cfg = settings(data)
    groups = defaultdict(list)
    for lot in baseline['lots']:
        if not lot['inbound']:
            groups[lot['componentId']].append(lot)
    _, protected_stock, _, _ = component_cover(data, start, end, protect_releasable=True)
    decisions = []
    for component, lots in sorted(groups.items()):
        if only_component and component != only_component:
            continue
        units, value = sum(r['units'] for r in lots), sum(r['value'] or 0 for r in lots)
        b = base_decision(f'BR-WST-{component}-{day(start):%Y%m%d}', 'waste',
                          f"{data.get('names', {}).get(component, component)}: {units:,.0f} units will expire unused",
                          value, component, units=round(units, 6), lots=lots,
                          rootCause=f'FEFO demand projection through {end}; day 21 is already ineligible for baskets.',
                          impact=f'{units:,.0f} units at weighted purchase cost USD {value:,.2f}. Recovery is an assumption, not a sale.')
        b['options'] = []
        if with_options:
            action = dict(kind='waste-priority', component=component)
            candidate_ids = {r['lotUid'] for r in lots}
            can_pull = any(l['uid'] in candidate_ids and not exclusion(l, day(start), data) for l in data['lots'])
            priority = projection(apply_action(data, action, start), start, end) if can_pull else baseline
            new_value = sum(r['value'] or 0 for r in priority['lots'])
            saved = max(0, baseline['value'] - new_value)
            recovered = max(0, units - sum(r['units'] for r in priority['lots'] if r['componentId'] == component and not r['inbound']))
            # Already expired or humidity-held food is never valued as a sale or donation.
            eligible = [r for r in lots if not r['expired'] and not next(
                (is_held(l, day(start), data)
                 for l in data['lots'] if l['uid'] == r['lotUid']), False)]
            # Preserve potential demand after an inspection or another shortage remedy.
            def movable(rows):
                result = []
                for row in rows:
                    qty = max(0, math.floor(min(row['units'], protected_stock.get(row['lotUid'], 0)) + 1e-8))
                    if qty:
                        result.append(dict(row, units=qty, value=money(qty * (row['unitCost'] or 0))))
                return result
            eligible = movable(eligible)
            disposable = movable(lots)
            eligible_value = sum(r['value'] or 0 for r in eligible)
            eligible_units = sum(r['units'] for r in eligible)
            moved = lambda rows, disposition: dict(kind='dispose', disposition=disposition,
                lots=[dict(lotUid=r['lotUid'], qty=r['units']) for r in rows])
            b['options'] = recommend([
                option('A', "Put it in this week's baskets first", 'Pull up to six days of basket demand forward; retain shelf-life and humidity checks.', action, saved, recoveredUnits=round(recovered, 6)),
                option('B', 'Offer to stores as a short-dated promotion', f"Assume {cfg['promotionRecovery']:.0%} of cost recovered on unexpired, unheld units; store acceptance required.", moved(eligible, 'promotion'), eligible_value * cfg['promotionRecovery'], eligible_units * cfg['handlingPerUnit'], movedUnits=eligible_units),
                option('C', 'Donate to the food bank', f"Assume {cfg['donationDeduction']:.0%} of cost plus USD {cfg['disposalPerUnit']:g}/unit avoided disposal; eligibility must be checked.", moved(eligible, 'donation'), eligible_value * cfg['donationDeduction'] + eligible_units * cfg['disposalPerUnit'], eligible_units * cfg['handlingPerUnit'], movedUnits=eligible_units),
                option('D', 'Write off', 'Remove remaining units from packing availability. No recovery assumed.', moved(disposable, 'write-off'), movedUnits=sum(r['units'] for r in disposable))])
            if sum(priority['allocation']['packed'].values()) + 1e-7 < sum(baseline['allocation']['packed'].values()):
                b['options'][0]['tradeOff'] = 'Pulling demand forward reduces total horizon baskets; manual choice only.'
                for o in b['options']:
                    o['recommended'] = False
                recommend(b['options'][1:])
            if max(o['netValue'] for o in b['options']) <= 0:
                for o in b['options']:
                    o['recommended'] = o['option'] == 'D'
        decisions.append(b)
    return decisions


def component_cover(data, start, end, protect_releasable=False):
    """Potential demand per ingredient, even while another ingredient is missing."""
    validate_quantities(data)
    start, end = day(start), day(end)
    if end < start:
        raise ValueError('Demand horizon end must not precede its start')
    requirements = defaultdict(lambda: defaultdict(float))
    by_recipe = recipes(data)
    committed = defaultdict(float)
    for row in data.get('allocations', []):
        if day(row['day']) <= start:
            committed[row['lineId']] += row['baskets']
    for row in expand(data, start, end):
        stamp = start if protect_releasable and row.get('source') != 'forecast' else max(start, day(row['due']))
        for component, per in by_recipe.get(row['basket'], []):
            requirements[stamp][(component, row.get('location', 'LOC-WARE-001'))] += max(0, row['qty']-committed[row['uid']]) * per
    inbound = inbound_lots(data, start)
    lots = [dict(l, inbound=False, arrival=start.isoformat()) for l in data['lots']] + inbound
    lots.sort(key=lambda l:(l['inbound'], l['arrival'], str(l.get('expiry') or '9999'), l['uid']))
    stock = {l['uid']: max(0, l['quantity'] - l.get('reserved', 0)) for l in lots}
    used, first_use = defaultdict(float), {}
    needs = defaultdict(float)
    for offset in range((end-start).days + 1):
        stamp = start + timedelta(days=offset)
        for key, qty in requirements[stamp].items():
            needs[key] += qty
        for lot in lots:
            key = (lot['component'], lot.get('location', 'LOC-WARE-001'))
            if needs[key] <= 0 or day(lot['arrival']) > stamp or exclusion(dict(lot, holds=[]) if protect_releasable else lot, stamp, data):
                continue
            take = min(stock[lot['uid']], needs[key])
            stock[lot['uid']] -= take
            needs[key] -= take
            used[lot['uid']] += take
            if take > 0:
                first_use.setdefault(lot['uid'], stamp)
    return inbound, stock, used, first_use


def buying_decisions(data, start, end, with_options=True):
    start, end = day(start), day(end)
    inbound, stock, used, first_use = component_cover(data, start, end)
    groups = defaultdict(list)
    source = {r['uid']: r for r in data.get('inbound', [])}
    for lot in inbound:
        original = source[lot['uid'][3:]]
        qty = lot['quantity']
        if qty <= 0:
            continue
        # A physical PO retains whole units, rounding demand up rather than away.
        need = min(qty, math.ceil(used[lot['uid']] - 1e-8))
        excess = max(0, qty - need)
        cost = original.get('unitCost', data.get('unitCosts', {}).get(lot['component'], 0))
        groups[(original.get('supplier', 'unknown'), lot['component'])].append(dict(
            purchaseOrderId=lot['po'], receiptId=original['uid'], lineId=lot['lineId'],
            componentId=lot['component'], quantity=qty, needed=need, unneeded=excess,
            unitCost=cost, unneededValue=money(excess*cost), arrival=lot['arrival'],
            neededDate=str(first_use[lot['uid']] if lot['uid'] in first_use else shifted_day(end, 1, 'Deferred arrival')),
            futureWasteAvoided=money(excess*cost) if shifted_day(lot['expiry'], -21, 'Inbound eligibility date') <= end else 0))
    reviewed = {p.get('group') for p in data.get('policies', []) if p['kind'] == 'buy-reviewed'}
    result = []
    for (supplier, component), lines in sorted(groups.items()):
        value = money(sum(r['unneededValue'] for r in lines))
        if value <= .001:
            continue
        lines.sort(key=lambda r:(r['arrival'], r['purchaseOrderId'], r['lineId'], r['receiptId']))
        uid = 'BR-BUY-' + sha256((supplier + ':' + component).encode()).hexdigest()[:16] + f'-{start:%Y%m%d}'
        by_po = defaultdict(list)
        for row in lines:
            by_po[row['purchaseOrderId']].append(row)
        reductions, postponements = [], []
        cash_deferred = 0
        for po, rows in sorted(by_po.items()):
            needed = defaultdict(float)
            for row in rows:
                needed[row['lineId']] += row['needed']
            needed_date = min(r['neededDate'] for r in rows)
            reductions.append(dict(kind='reduce', po=po, needed=dict(needed)))
            postponements.append(dict(kind='postpone', po=po, arrival=needed_date,
                lineIds=sorted(needed), notBefore={r['receiptId']:r['arrival'] for r in rows}))
            cash_deferred += sum(r['quantity']*r['unitCost'] for r in rows if r['arrival'] < needed_date)
        avoid = sum(r['futureWasteAvoided'] for r in lines)
        supplier_name = data.get('supplierNames', {}).get(supplier, supplier)
        component_name = data.get('names', {}).get(component, component)
        b = base_decision(uid, 'buying', f'{supplier_name}: reduce {component_name} purchases', value, component,
            supplierId=supplier, supplierName=supplier_name,
            purchaseOrderId=next(r['purchaseOrderId'] for r in lines if r['unneeded'] > 0),
            purchaseOrderIds=list(by_po), reviewed=uid in reviewed, lines=lines, unneededValue=value,
            rootCause=f'Eligible on-hand and earlier inbound cover demand through {end}; later demand is unknown.',
            impact=f'USD {value:,.2f} cancellable purchase cash across {len(by_po)} POs; expiry savings are not added.')
        b['options'] = []
        if with_options:
            b['options'] = recommend([
                option('A', 'Postpone each line to its first need',
                    f'Defer USD {cash_deferred:,.2f}; each PO uses its earliest component need, or the day after the horizon.',
                    dict(kind='group', actions=postponements), cashDeferred=money(cash_deferred), cashSaved=0, futureWasteAvoided=money(avoid)),
                option('B', f'Retain {sum(r["needed"] for r in lines):,.0f} units across {len(by_po)} POs',
                    f'Save USD {value:,.2f} by reducing every listed line; retained quantities cover known demand, with no cancellation fee.',
                    dict(kind='group', actions=reductions), value, cashSaved=value, cashDeferred=0, futureWasteAvoided=money(avoid)),
                option('C', 'Keep as is', 'Record review of this supplier and component; retain all listed lines.',
                    dict(kind='keep', group=uid), cashSaved=0, cashDeferred=0, futureWasteAvoided=0)])
        result.append(b)
    return result


def enrich(data, result, with_options=True):
    start = day(result['asOf'])
    end = max(start, day(data.get('demandHorizon', '2027-01-31')))
    watch = projection(data, start, end)
    waste = waste_decisions(data, start, end, watch, with_options)
    buying = buying_decisions(data, start, end, with_options)
    result['demand'] = split(data, start, start + timedelta(days=result['horizonDays']))
    result['demand']['throughHorizon'] = split(data, start, end)
    result['waste'] = {k:v for k,v in watch.items() if k != 'allocation'}
    result['decisions'] = rank_decisions(data, result['blockers'] + waste + buying, start)
    result['blockers'] = result['decisions']
    result['decisionCounts'] = {kind:sum(b['type'] == kind for b in result['decisions'])
                               for kind in ('shortage', 'waste', 'buying', 'humidity')}
    result['decisionCounts']['total'] = len(result['decisions'])
    # Three disjoint measures: existing inventory cost, excess purchase cash,
    # and real order sales lost to a missed due date. Never add them as one risk.
    on_hand = [r for r in watch['lots'] if not r['inbound']]
    allocation = watch['allocation']
    on_time = defaultdict(float)
    orders = {r['uid']:r for r in allocation['orders'] if r.get('source') != 'forecast'}
    for row in data.get('allocations', []):
        if row['lineId'] in orders and day(row['day']) <= day(orders[row['lineId']]['due']):
            on_time[row['lineId']] += row['baskets']
    for event in allocation['events']:
        if event['lineId'] in orders and day(event['day']) <= day(orders[event['lineId']]['due']):
            on_time[event['lineId']] += event['baskets']
    by_order = defaultdict(list)
    for row in orders.values():
        by_order[row['orderId']].append(row)
    at_risk = sum(sum(r['qty']*r['unitValue'] for r in rows) for rows in by_order.values()
                  if any(on_time[r['uid']] + 1e-8 < r['qty'] for r in rows))
    result['headline'] = dict(packReadyToday=result['totals']['basketsPackableNow'],
        basketsDueThisWeek=split(data, start, shifted_day(start, 6, 'Weekly demand horizon'))['total'],
        wasteValue=money(sum(r['value'] or 0 for r in on_hand)), wasteUnits=sum(r['units'] for r in on_hand),
        unneededPoValue=money(sum(b['unneededValue'] for b in buying)), valueAtRisk=money(at_risk))
    return result


def rank_decisions(data, decisions, start):
    """One recommendation per shared action; benefits are never summed on merge."""
    groups, merged = {}, []
    for b in decisions:
        if not b['options']:
            merged.append(b)
            continue
        recommended = next((o for o in b['options'] if o['recommended']), None)
        if recommended is None:
            continue
        action = recommended['_action']
        if b['type'] == 'shortage' and action['kind'] == 'expedite':
            key = action['po']
            if key in groups:
                first = groups[key]
                first['relatedComponentIds'].append(b['componentId'])
                first['affectedBaskets'] = sorted(set(first['affectedBaskets'] + b['affectedBaskets']))
                first['locationIds'] = sorted(set(first.get('locationIds', []) + b.get('locationIds', [])))
                for component, locations in b.get('componentLocations', {}).items():
                    first.setdefault('componentLocations', {})[component] = sorted(set(
                        first.get('componentLocations', {}).get(component, []) + locations))
                first['_affectedLineIds'] = sorted(set(first.get('_affectedLineIds', []) + b.get('_affectedLineIds', [])))
                if '_affectedLines' in first and '_affectedLines' in b:
                    exposure = {r['lineId']: r for r in first['_affectedLines'] + b['_affectedLines']}
                    first['_affectedLines'] = list(exposure.values())
                    first['affectedOrders'] = len({r['orderId'] for r in exposure.values() if r.get('source') != 'forecast'})
                    first['valueAtRisk'] = money(sum(r['value'] for r in exposure.values()))
                # All expedite scenarios already evaluate the whole shared plan.
                # Preserve distinct alternatives as choices, without duplicating the PO action.
                import json
                actions = {json.dumps(o['_action'], sort_keys=True) for o in first['options']}
                for o in b['options']:
                    signature = json.dumps(o['_action'], sort_keys=True)
                    if signature not in actions:
                        o = deepcopy(o)
                        o['recommended'] = False
                        first['options'].append(o)
                        actions.add(signature)
                affected = {r.get('lineId', (r['orderId'], r['basket'], r['requestedShipDate'])):r
                            for r in first['affectedOrderList'] + b['affectedOrderList']}
                first['affectedOrderList'] = sorted(affected.values(), key=lambda r: (-r['value'], r.get('lineId', r['orderId'])))[:50]
                if '_affectedLines' not in first:
                    first['affectedOrders'] = len({r['orderId'] for r in affected.values()})
                continue
            b['issueUid'] = f'BR-SHT-{key[:16]}-{day(start):%Y%m%d}'
            b['purchaseOrderId'] = key
            b['relatedComponentIds'] = [b['componentId']]
            groups[key] = b
        merged.append(b)
    visible = []
    for b in merged:
        if b.get('relatedComponentIds') and b['type'] == 'shortage':
            names = [data.get('names', {}).get(c, c) for c in sorted(b['relatedComponentIds'])]
            b['title'] = 'Expedite PO ' + b['purchaseOrderId'][:8] + ': ' + ', '.join(names)
        for i, o in enumerate(b['options']):
            o['option'] = chr(65+i)
            o['netValue'] = money(o['savedValue'] - o['costImpact'])
            if b['type'] == 'buying':
                o['why'] = f"Save USD {o.get('cashSaved', 0):,.2f} and defer USD {o.get('cashDeferred', 0):,.2f} across {len(b['purchaseOrderIds'])} POs while retaining {sum(r['needed'] for r in b['lines']):,.0f} needed units."
            elif b['type'] == 'waste':
                units = o.get('movedUnits', o.get('recoveredUnits', 0))
                o['why'] = f"Recover USD {o['savedValue']:,.2f} from {units:,.0f} unused units for USD {o['costImpact']:,.2f} handling, a net USD {o['netValue']:,.2f}."
            else:
                o['why'] = f"Recover USD {o['savedValue']:,.2f} in basket sales for USD {o['costImpact']:,.2f}, a net USD {o['netValue']:,.2f} and {o['savedBaskets']:,.0f} additional baskets."
        best = next((o for o in b['options'] if o['recommended']), None)
        if best is None:
            continue
        if b['type'] == 'buying' and best['netValue'] >= settings(data)['decisionMateriality']:
            from .simulation import preserves_baskets
            if not preserves_baskets(data, best['_action'], day(start), day(data.get('demandHorizon', '2027-01-31'))):
                best['recommended'] = False
                best['tradeOff'] = 'Reducing these lines lowers total horizon baskets; manual choice only.'
                best = b['options'][-1]
                best['recommended'] = True
        b['netValue'], b['why'] = best['netValue'], best['why']
        if not b.get('reviewed') and b['netValue'] >= settings(data)['decisionMateriality']:
            visible.append(b)
    visible.sort(key=lambda b:(-b['netValue'], b['issueUid']))
    for i, b in enumerate(visible, 1):
        b['rank'] = i
    return visible
