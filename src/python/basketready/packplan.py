"""Deterministic packing allocation. No database, clock, network or mutable globals."""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
import json
import math
from .logic import day

DEFAULTS = dict(expediteFixed=75, expeditePerUnit=.15, substitutionPerUnit=.10,
                handlingPerUnit=.02, inboundShelfDays=90, expediteLeadDays=1,
                promotionRecovery=.50, donationDeduction=.10, disposalPerUnit=.02, decisionMateriality=250)


def money(value):
    return round(value + 1e-9, 2)


def version(data, as_of, horizon):
    # Lists originate from SQL but their physical row order is not an input.
    canonical = {key: sorted(value, key=lambda r: json.dumps(r, sort_keys=True, default=str))
                 if isinstance(value, list) else value for key, value in data.items()}
    return sha256(json.dumps([7, canonical, str(as_of), horizon], sort_keys=True,
                             separators=(',', ':'), default=str).encode()).hexdigest()[:24]


def settings(data):
    return dict(DEFAULTS, **data.get('assumptions', {}))


def demand(data, end):
    from .packdemand import expand
    return expand(data, data.get('_planStart', data.get('snapshotDate', '2026-12-11')), end)


def recipes(data):
    primary = defaultdict(lambda: defaultdict(float))
    alternates = defaultdict(float)
    for row in data['bom']:
        if row.get('alternate'):
            alternates[row['basket'], row.get('substituteFor'), row['component']] += row['qty']
        else:
            primary[row['basket']][row['component']] += row['qty']
    replacements = {(p['basket'], p['component']): p['replacement']
                    for p in data.get('policies', []) if p['kind'] == 'substitute'}
    result = {}
    for basket, components in primary.items():
        required = defaultdict(float)
        for component, quantity in components.items():
            replacement = replacements.get((basket, component), component)
            # Native alternates describe units per basket, not a one-for-one swap.
            quantity = alternates.get((basket, component, replacement), quantity)
            required[replacement] += quantity
        result[basket] = sorted(required.items())
    return result


def is_held(lot, stamp, data, releases=None):
    if not lot.get('holds'):
        return False
    if releases is None:
        releases = {p['lotUid'] for p in data.get('policies', []) if p['kind'] == 'release'}
    return lot['uid'] not in releases and any(day(h['from']) <= stamp
               and (not h.get('to') or stamp <= day(h['to'])) for h in lot.get('holds', []))


def exclusion(lot, stamp, data, releases=None):
    if lot.get('removed'):
        return 'removed by decision'
    if not lot.get('expiry'):
        return 'unknown expiration date'
    days = (day(lot['expiry']) - stamp).days
    if days < 0:
        return 'expired'
    if days <= 21:
        return 'expires within 21 days'
    if is_held(lot, stamp, data, releases):
        return 'humidity hold'
    return None


def inbound_lots(data, as_of):
    cfg = settings(data)
    result = []
    expedited = {p['po']: p['arrival'] for p in data.get('policies', []) if p['kind'] == 'expedite'}
    for row in data.get('inbound', []):
        eta = day(row['eta'])
        postponements = [p for p in data.get('policies', []) if p['kind'] == 'postpone' and p['po'] == row['po'] and (not p.get('lineIds') or row.get('lineId', row['uid']) in p['lineIds'])]
        arrival = eta + timedelta(days=math.ceil(max(0, row.get('delay', 0))))
        if postponements:
            policy = postponements[-1]
            original = day(policy.get('notBefore', {}).get(row['uid'], arrival))
            arrival = max(day(policy['arrival']), original)
        if row['po'] in expedited:
            arrival = day(expedited[row['po']])
        # Outstanding receipts never become historical on-hand inventory.
        arrival = max(as_of, arrival)
        result.append(dict(uid='IN-' + row['uid'], location=row.get('location', 'LOC-WARE-001'), po=row['po'], lineId=row.get('lineId', row['uid']), component=row['component'], quantity=row['qty'], reserved=0,
                           expiry=(arrival + timedelta(days=int(cfg['inboundShelfDays']))).isoformat(),
                           arrival=arrival.isoformat(), zone='dock', lotNumber='Expected receipt', inbound=True))
    return result


def allocate(data, as_of, horizon):
    """Allocate whole baskets, FEFO by lot timestamp, with no partial BOM consumption."""
    start = day(as_of)
    end = start + timedelta(days=horizon)
    data = dict(data, _planStart=start.isoformat())
    releases = {p['lotUid'] for p in data.get('policies', []) if p['kind'] == 'release'}
    orders = demand(data, end)
    by_recipe = recipes(data)
    high_value = any(p['kind'] == 'resequence' for p in data.get('policies', []))
    orders = sorted(orders, key=lambda r: (r.get('source') == 'forecast', ((-r['unitValue'], day(r['due']), r['uid']) if high_value else
                     (day(r['due']) >= start, day(r['due']), -r['orderValue'], r['orderId'], r['uid']))))
    lots = [dict(r, inbound=False, arrival=start.isoformat()) for r in data['lots']] + inbound_lots(data, start)
    lots.sort(key=lambda r: (str(r.get('expiry') or '9999'), r['uid']))
    stock = {r['uid']: max(0, r['quantity'] - r.get('reserved', 0)) for r in lots}
    by_component = defaultdict(list)
    for lot in lots:
        by_component[lot['component']].append(lot)
    committed = defaultdict(float)
    for c in data.get('allocations', []):
        if day(c['day']) <= start:
            committed[c['lineId']] += c['baskets']
    priority_components = {p['component'] for p in data.get('policies', []) if p['kind'] == 'waste-priority'}
    release_days = {r['uid']: day(r['due']) - timedelta(days=6 if any(c in priority_components for c, _ in by_recipe.get(r['basket'], [])) else 0) for r in orders}
    packed = {r['uid']: min(r['qty'], committed[r['uid']]) for r in orders}
    now = dict(packed)
    picks, events = [], []
    remaining_pools, remaining_by_location = {}, {}
    for offset in range(horizon + 1):
        stamp = start + timedelta(days=offset)
        pools = {component: [lot for lot in items if stock[lot['uid']] > 0
                  and day(lot['arrival']) <= stamp and not exclusion(lot, stamp, data, releases)]
                 for component, items in by_component.items()}
        available = {c: sum(stock[l['uid']] for l in items) for c, items in pools.items()}
        for order in orders:
            need = order['qty'] - packed[order['uid']]
            if need <= 1e-9:
                continue
            if (order.get('source') == 'forecast' or data.get('dailyProjection')) and release_days[order['uid']] > stamp:
                continue
            recipe = by_recipe.get(order['basket'], [])
            if need <= 0 or not recipe:
                continue
            # Alternate recipes can merge two primary components into one.
            required = defaultdict(float)
            for component, per in recipe:
                required[component] += per
            local_pools = {c: [l for l in pools.get(c, []) if l.get('location', 'LOC-WARE-001') == order.get('location', 'LOC-WARE-001')] for c in required}
            local_available = {c: sum(stock[l['uid']] for l in ls) for c, ls in local_pools.items()}
            if order.get('source') == 'forecast':
                count = min([need] + [local_available.get(c, 0) / q for c, q in required.items()])
            else:
                count = min([int(need + 1e-9)] + [int((local_available.get(c, 0) + 1e-9) // q) for c, q in required.items()])
            if count <= 0:
                continue
            for component, per in required.items():
                consume = count * per
                available[component] -= consume
                for lot in local_pools[component]:
                    qty = min(consume, stock[lot['uid']])
                    if qty <= 0:
                        continue
                    stock[lot['uid']] -= qty
                    consume -= qty
                    picks.append(dict(lotUid=lot['uid'], lotNumber=lot.get('lotNumber') or lot['uid'],
                                      componentId=component, qty=qty, zone=lot.get('zone', 'ambient'),
                                      basketProductId=order['basket'], salesOrderId=order['orderId'],
                                      salesOrderLineId=order['uid'], day=stamp.isoformat(), inbound=lot['inbound'], source=order.get('source', 'orders')))
                    if consume <= 1e-9:
                        break
            packed[order['uid']] += count
            events.append(dict(lineId=order['uid'], baskets=count, day=stamp.isoformat()))
        if offset == 0:
            now = dict(packed)
        remaining_pools = available
        if offset == horizon:
            for component, items in pools.items():
                locations = defaultdict(float)
                for lot in items:
                    locations[lot.get('location', 'LOC-WARE-001')] += stock[lot['uid']]
                remaining_by_location[component] = dict(locations)
    return dict(orders=orders, now=now, packed=packed, picks=picks, events=events, stock=stock, lots=lots,
                remaining=remaining_pools, remainingByLocation=remaining_by_location, recipes=by_recipe)


def apply_action(data, action, as_of):
    result = deepcopy(data)
    policies = result.setdefault('policies', [])
    if action['kind'] == 'group':
        for child in action['actions']:
            result = apply_action(result, child, as_of)
        return result
    if action['kind'] == 'substitute':
        for basket in action['baskets']:
            policies.append(dict(kind='substitute', basket=basket, component=action['component'], replacement=action['replacement']))
    elif action['kind'] == 'release':
        policies.extend(dict(kind='release', lotUid=uid) for uid in action['lots'])
    elif action['kind'] == 'expedite':
        arrival = (day(as_of) + timedelta(days=int(settings(data)['expediteLeadDays']))).isoformat()
        policies[:] = [p for p in policies if not (p['kind'] == 'expedite' and p['po'] == action['po'])]
        policies.append(dict(kind='expedite', po=action['po'], arrival=arrival))
    elif action['kind'] == 'resequence':
        policies[:] = [p for p in policies if p['kind'] != 'resequence']
        if action.get('priority') != 'due':
            policies.append(dict(kind='resequence'))
    elif action['kind'] == 'waste-priority':
        policies.append(dict(kind='waste-priority', component=action['component']))
    elif action['kind'] == 'dispose':
        quantities = {r['lotUid']: r['qty'] for r in action['lots']}
        for lot in result['lots']:
            lot['quantity'] = max(lot.get('reserved', 0), lot['quantity'] - quantities.get(lot['uid'], 0))
    elif action['kind'] == 'postpone':
        policies[:] = [p for p in policies if not (p['kind'] == 'postpone' and p['po'] == action['po'] and p.get('lineIds') == action.get('lineIds'))]
        policies.append(dict(kind='postpone', po=action['po'], arrival=action['arrival'], notBefore=action.get('notBefore', {}), lineIds=action.get('lineIds', [])))
    elif action['kind'] == 'reduce':
        needed = dict(action['needed'])
        for row in sorted(result['inbound'], key=lambda r:(r['eta'], r['uid'])):
            key = row.get('lineId', row['uid'])
            if row['po'] == action['po'] and key in needed:
                qty = min(row['qty'], needed[key])
                needed[key] -= qty
                row['qty'] = qty
    elif action['kind'] == 'keep':
        policies.append(dict(kind='buy-reviewed', group=action['group']))
    return result


def totals(allocation):
    orders, now, packed = (allocation[k] for k in ('orders', 'now', 'packed'))
    by_order = defaultdict(list)
    for row in orders:
        if row.get('source') != 'forecast':
            by_order[row['orderId']].append(row)
    return dict(ordersDue=len(by_order),
                ordersPackable=sum(all(packed[r['uid']] >= r['qty'] for r in rows) for rows in by_order.values()),
                basketsDue=sum(r['qty'] for r in orders), basketsPackableNow=sum(now.values()),
                basketsPackableInHorizon=sum(packed.values()),
                valueDue=money(sum(r['qty'] * r['unitValue'] for r in orders)),
                valueAtRisk=money(sum((r['qty'] - packed[r['uid']]) * r['unitValue'] for r in orders)))


def plan(data, as_of, horizon=7, with_options=True):
    start, end = day(as_of), day(as_of) + timedelta(days=horizon)
    data = dict(data, _planStart=start.isoformat())
    releases = {p['lotUid'] for p in data.get('policies', []) if p['kind'] == 'release'}
    a = allocate(data, start, horizon)
    t = totals(a)
    names = data.get('names', {})
    baskets, blocked_by_location = {}, defaultdict(list)
    basket_locations = defaultdict(set)
    for row in a['orders']:
        location = row.get('location', 'LOC-WARE-001')
        basket_locations[row['basket']].add(location)
        basket = baskets.setdefault(row['basket'], dict(productId=row['basket'], name=names.get(row['basket'], row['basket']),
            basketsDue=0, packableNow=0, packableInHorizon=0, shortfall=0, valueAtRisk=0, bottleneck=None, components=[]))
        basket['basketsDue'] += row['qty']
        basket['packableNow'] += a['now'][row['uid']]
        basket['packableInHorizon'] += a['packed'][row['uid']]
        missing = row['qty'] - a['packed'][row['uid']]
        basket['shortfall'] += missing
        basket['valueAtRisk'] += missing * row['unitValue']
        if missing:
            required = defaultdict(float)
            for c, q in a['recipes'].get(row['basket'], []):
                required[c] += q
            for c, q in required.items():
                blocked_by_location[c, location].append(dict(row, missing=missing, componentNeed=missing*q))
    blocked = defaultdict(list)
    for (component, location), rows in blocked_by_location.items():
        if sum(r['componentNeed'] for r in rows) > a['remainingByLocation'].get(component, {}).get(location, 0) + 1e-9:
            blocked[component].extend(rows)
    inbound = inbound_lots(data, start)
    for b in baskets.values():
        b['valueAtRisk'] = money(b['valueAtRisk'])
        locations = basket_locations[b['productId']]
        for c, q in a['recipes'].get(b['productId'], []):
            excluded = defaultdict(float)
            eligible = 0
            for lot in data['lots']:
                if lot['component'] != c or lot.get('location', 'LOC-WARE-001') not in locations:
                    continue
                qty = max(0, lot['quantity'] - lot.get('reserved', 0))
                reason = exclusion(lot, start, data, releases)
                if reason:
                    excluded[reason] += qty
                else:
                    eligible += qty
            b['components'].append(dict(componentId=c, qtyPerBasket=q, eligibleNow=eligible, locationIds=sorted(locations),
                inboundInHorizon=sum(l['quantity'] for l in inbound if l['component'] == c
                                     and l.get('location', 'LOC-WARE-001') in locations and day(l['arrival']) <= end),
                excluded=[dict(reason=k, qty=v) for k, v in sorted(excluded.items())]))
    data['_optionCache'] = {}
    blockers = []
    for component, rows in sorted(blocked.items()):
        locations = {r.get('location', 'LOC-WARE-001') for r in rows}
        held = [l for l in data['lots'] if l['component'] == component and l['quantity'] > l.get('reserved', 0)
                and l.get('location', 'LOC-WARE-001') in locations
                and any(is_held(l, start + timedelta(days=d), data, releases) for d in range(horizon + 1))]
        relevant_inbound = [r for r in data.get('inbound', []) if r['component'] == component and r['qty'] > 0
                            and r.get('location', 'LOC-WARE-001') in locations]
        reason = 'humidity-hold' if held else ('late-inbound' if relevant_inbound else 'component-shortage')
        affected = sorted({r['basket'] for r in rows})
        blocker = dict(issueUid=f'BR-BLK-{component}-{start:%Y%m%d}', status='open', type='shortage', reason=reason,
            title=f"{names.get(component, component)} short for {len(affected)} basket types", componentId=component,
            affectedBaskets=affected, affectedOrders=len({r['orderId'] for r in rows}), locationIds=sorted(locations),
            componentLocations={component: sorted(locations)}, _affectedLineIds=sorted(r['uid'] for r in rows),
            _affectedLines=[dict(lineId=r['uid'], orderId=r['orderId'], value=r['missing'] * r['unitValue']) for r in rows],
            valueAtRisk=money(sum(r['missing'] * r['unitValue'] for r in rows)), options=[],
            rootCause=f"Insufficient eligible {component} at {', '.join(sorted(locations))} after shared FEFO allocation through {end}.",
            impact=f"{sum(r['missing'] for r in rows):,.0f} unfilled baskets use this component; overlaps other blockers.",
            affectedOrderList=[dict(lineId=r['uid'], orderId=r['orderId'], customer=r.get('customer', ''), basket=r['basket'],
                qty=r['missing'], requestedShipDate=r['due'], value=money(r['missing'] * r['unitValue']))
                for r in sorted(rows, key=lambda r: (-r['missing']*r['unitValue'], r['uid']))[:50]])
        for b in affected:
            if baskets[b]['bottleneck'] is None:
                baskets[b]['bottleneck'] = dict(componentId=component, name=names.get(component, component),
                                              reason=reason, detail=blocker['rootCause'])
        if with_options:
            blocker['options'] = options(data, blocker, start, horizon, t, held, relevant_inbound)
        blockers.append(blocker)
    blockers.sort(key=lambda b: (-b['valueAtRisk'], b['componentId']))
    result = dict(asOf=start.isoformat(), planDate=start.isoformat(), snapshotDate=data.get('snapshotDate', '2026-12-11'),
                  horizonDays=horizon, planVersion=version({k:v for k,v in data.items() if not k.startswith('_')}, start, horizon), totals=t,
                  baskets=sorted(baskets.values(), key=lambda b:b['productId']), blockers=blockers, _allocation=a)
    return result


def options(data, blocker, start, horizon, baseline, held, inbound, allow_substitutions=True):
    cfg, component = settings(data), blocker['componentId']
    candidates = []
    already = {p['po'] for p in data.get('policies', []) if p['kind'] == 'expedite'}
    for po in sorted({r['po'] for r in inbound} - already):
        units = sum(r['qty'] for r in data['inbound'] if r['po'] == po)
        candidates.append((dict(kind='expedite', po=po), 'Expedite PO ' + po[:8],
            'Request next-day receipt of remaining PO units; supplier confirmation required.',
            cfg['expediteFixed'] + units * cfg['expeditePerUnit']))
    alternatives = defaultdict(lambda: defaultdict(float))
    for r in data['bom']:
        if allow_substitutions and r.get('alternate') and r.get('substituteFor') == component and r['basket'] in blocker['affectedBaskets']:
            alternatives[r['component']][r['basket']] += r['qty']
    for replacement, quantities in alternatives.items():
        units = sum(r['qty'] * quantities[r['basket']] for r in demand(data, start + timedelta(days=horizon))
                    if r['basket'] in quantities)
        candidates.append((dict(kind='substitute', component=component, replacement=replacement, baskets=sorted(quantities)),
            'Substitute with ' + data.get('names', {}).get(replacement, replacement),
            'Approve the native BOM alternate at its own units per basket; inspect labels and customer acceptance.',
            units * cfg['substitutionPerUnit']))
    if held:
        candidates.append((dict(kind='release', lots=[l['uid'] for l in held]), 'Inspect and release humidity holds',
            'Confirm indoor inspection passed and move these lots to the dry room.',
            sum(l['quantity'] - l.get('reserved', 0) for l in held) * cfg['handlingPerUnit']))
    candidates.append((dict(kind='resequence'), 'Re-sequence to higher value orders',
                       'Prioritize unit sales value across the horizon; some earlier orders may lose allocation.', 0))
    candidates.append((dict(kind='resequence', priority='due'), 'Keep due-date packing sequence',
                       'Retain the due-date sequence; no additional stock or recovery is assumed.', 0))
    evaluated = []
    for action, name, description, cost in candidates:
        changed = totals(allocate(apply_action(data, action, start), start, horizon))
        evaluated.append(dict(name=name[:64], description=description, costImpact=money(cost),
            savedValue=money(baseline['valueAtRisk'] - changed['valueAtRisk']),
            savedBaskets=changed['basketsPackableInHorizon'] - baseline['basketsPackableInHorizon'],
            recommended=False, _action=action))
    # At most one expedite choice, the best PO by net recovered revenue.
    evaluated.sort(key=lambda o: (-(o['savedValue'] - o['costImpact']), o['name']))
    selected, kinds = [], set()
    for option in evaluated:
        kind = option['_action']['kind'] + option['_action'].get('priority', '')
        if kind in kinds:
            continue
        selected.append(option)
        kinds.add(kind)
        if len(selected) == 3:
            break
    # A local revenue improvement can displace more baskets later in the horizon.
    future_end = max(start + timedelta(days=horizon), day(data.get('demandHorizon', '2027-01-31')))
    future_days = (future_end-start).days
    cache = data.get('_optionCache', {})
    if 'futureBase' not in cache:
        cache['futureBase'] = sum(allocate(dict(data, dailyProjection=True), start, future_days)['packed'].values())
    future_base = cache['futureBase']
    safe = []
    for option in selected:
        key = json.dumps(option['_action'], sort_keys=True)
        if key not in cache:
            future = allocate(dict(apply_action(data, option['_action'], start), dailyProjection=True), start, future_days)
            cache[key] = sum(future['packed'].values()) - future_base
        delta = cache[key]
        option['horizonBasketChange'] = delta
        if delta >= -1e-7:
            safe.append(option)
        else:
            option['tradeOff'] = f'Packs {abs(delta):,.0f} fewer expected baskets through {future_end}; manual choice only.'
    if not safe:
        keep = next(o for o in evaluated if o['_action'] == dict(kind='resequence', priority='due'))
        selected[-1] = keep
        safe = [keep]
    best = max(safe, key=lambda o:o['savedValue']-o['costImpact'])
    for i, option in enumerate(selected):
        option['option'] = chr(65 + i)
        option['recommended'] = option is best
    return selected


def public_plan(result):
    from .packpresentation import display
    result = deepcopy(result)
    for key in list(result):
        if key.startswith('_'):
            result.pop(key)
    decisions = result.get('decisions', result.get('blockers', []))
    result['decisions'] = decisions[:10]
    result['blockers'] = result['decisions']
    for blocker in result['decisions']:
        for key in list(blocker):
            if key.startswith('_'):
                blocker.pop(key)
        for key in ('rootCause', 'impact', 'affectedOrderList'):
            blocker.pop(key, None)
        for option in blocker['options']:
            option.pop('_action', None)
    return display(result)
