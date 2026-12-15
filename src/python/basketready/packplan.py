"""Deterministic packing allocation. No database, clock, network or mutable globals."""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from fractions import Fraction
from hashlib import sha256
import json
import math
from .logic import day

DEFAULTS = dict(expediteFixed=75, expeditePerUnit=.15, substitutionPerUnit=.10,
                handlingPerUnit=.02, inboundShelfDays=90, expediteLeadDays=1,
                promotionRecovery=.50, donationDeduction=.10, disposalPerUnit=.02, decisionMateriality=250)


def money(value):
    finite_number(value, 'Monetary value')
    return round(value + 1e-9, 2)


def finite_number(value, name, nonnegative=False):
    try:
        valid = (not isinstance(value, bool) and isinstance(value, (int, float))
                 and math.isfinite(value) and (not nonnegative or value >= 0))
    except OverflowError:
        valid = False
    if not valid:
        qualifier = 'nonnegative finite' if nonnegative else 'finite'
        raise ValueError(f'{name} must be a {qualifier} number')
    return value


def shifted_day(value, days, name):
    try:
        return day(value) + timedelta(days=days)
    except OverflowError as exc:
        raise ValueError(f'{name} exceeds the supported date range') from exc


def quantity(value):
    """Use decimal input quantities exactly while allocating shared inventory."""
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        return int(value)
    return value if isinstance(value, Fraction) else Fraction(str(value))


def public_quantity(value, name='Quantity'):
    if isinstance(value, int) and abs(value) <= 2 ** 53:
        return value
    try:
        result = int(value) if value.denominator == 1 else float(value)
    except OverflowError as exc:
        raise ValueError(f'{name} exceeds the supported numeric range') from exc
    finite_number(result, name)
    if value and not result:
        raise ValueError(f'{name} is below the supported numeric range')
    return result


def quantity_sum(values):
    result = 0
    for value in values:
        result += quantity(value)
    return result


def version(data, as_of, horizon):
    # Policy precedence is significant; physical order of other SQL rows is not.
    canonical = {key: sorted(value, key=lambda r: json.dumps(r, sort_keys=True, default=str))
                 if isinstance(value, list) and key != 'policies' else value for key, value in data.items()}
    return sha256(json.dumps([8, canonical, str(as_of), horizon], sort_keys=True,
                             separators=(',', ':'), default=str).encode()).hexdigest()[:24]


def settings(data):
    values = dict(DEFAULTS, **data.get('assumptions', {}))
    for key, value in values.items():
        finite_number(value, f'assumptions.{key}', nonnegative=True)
    for key in ('inboundShelfDays', 'expediteLeadDays'):
        if values[key] != int(values[key]):
            raise ValueError(f'assumptions.{key} must be a whole number of days')
    return values


def demand(data, end):
    from .packdemand import expand
    return expand(data, data.get('_planStart', data.get('snapshotDate', '2026-12-11')), end)


def recipes(data):
    primary = defaultdict(lambda: defaultdict(list))
    alternate = defaultdict(list)
    replacements = {(p['basket'], p['component']): p['replacement']
                    for p in data.get('policies', []) if p['kind'] == 'substitute'}
    for row in data['bom']:
        finite_number(row['qty'], 'BOM quantities')
        if row['qty'] <= 0:
            raise ValueError('BOM quantities must be positive finite numbers')
        if not row.get('alternate'):
            primary[row['basket']][row['component']].append(row['qty'])
        else:
            alternate[(row['basket'], row.get('substituteFor'), row['component'])].append(row['qty'])
    result = defaultdict(lambda: defaultdict(list))
    for basket, components in primary.items():
        for component, quantities in sorted(components.items()):
            replacement = replacements.get((basket, component), component)
            result[basket][replacement].extend(alternate.get((basket, component, replacement), quantities))
    try:
        return {basket: [(component, public_quantity(quantity_sum(rows[component]), 'Combined BOM quantity'))
                         for component in sorted(rows)]
                for basket, rows in result.items()}
    except OverflowError as exc:
        raise ValueError('Combined BOM quantity exceeds the supported numeric range') from exc


def validate_policies(policies):
    required = {
        'release': ('lotUid',), 'substitute': ('basket', 'component', 'replacement'),
        'expedite': ('po', 'arrival'), 'postpone': ('po', 'arrival'),
        'resequence': (), 'waste-priority': ('component',), 'buy-reviewed': ('group',),
    }
    if not isinstance(policies, list):
        raise ValueError('Planning policies must be a list')
    for policy in policies:
        if not isinstance(policy, dict) or not isinstance(policy.get('kind'), str):
            raise ValueError('Planning policies must be objects with a kind string')
        kind = policy['kind']
        if kind not in required or any(not isinstance(policy.get(key), str) or not policy[key]
                                       for key in required[kind]):
            raise ValueError('Planning policy has an unsupported kind or missing fields')
        if kind in ('postpone', 'expedite'):
            from datetime import date
            try:
                if date.fromisoformat(policy['arrival']).isoformat() != policy['arrival']:
                    raise ValueError()
                prior = policy.get('notBefore', {})
                if not isinstance(prior, dict) or any(not isinstance(key, str) or not isinstance(value, str)
                        or date.fromisoformat(value).isoformat() != value for key, value in prior.items()):
                    raise ValueError()
            except (TypeError, ValueError) as exc:
                raise ValueError('Planning policy dates must be YYYY-MM-DD') from exc
            lines = policy.get('lineIds', [])
            if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
                raise ValueError('Planning policy lineIds must be strings')


def validate_quantities(data):
    """Reject corrupt quantities before they can create or overwrite stock."""
    if not isinstance(data, dict) or any(not isinstance(data.get(key), list) for key in ('lots', 'orders', 'bom')):
        raise ValueError('Planning data requires lots, orders and bom lists')
    validate_policies(data.get('policies', []))
    for collection, fields in (('lots', ('quantity', 'reserved')), ('orders', ('qty', 'unitValue', 'orderValue')),
                               ('inbound', ('qty', 'unitCost')), ('forecast', ('qty',)),
                               ('allocations', ('baskets',))):
        seen = set()
        for row in data.get(collection, []):
            if collection != 'allocations':
                uid = row['uid']
                if uid in seen:
                    raise ValueError(f'Duplicate {collection} identifier: {uid}')
                seen.add(uid)
            for field in fields:
                value = row.get(field, 0)
                finite_number(value, f'{collection}.{field}', nonnegative=True)
    for row in data.get('inbound', []):
        finite_number(row.get('delay', 0), 'inbound.delay')
    for field in ('unitCosts', 'basketValues'):
        for value in data.get(field, {}).values():
            finite_number(value, field, nonnegative=True)
    lot_ids = {row['uid'] for row in data['lots']}
    if any('IN-' + row['uid'] in lot_ids for row in data.get('inbound', [])):
        raise ValueError('Inbound identifier collides with existing inventory')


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
        delay = finite_number(row.get('delay', 0), 'inbound.delay')
        try:
            arrival = eta + timedelta(days=math.ceil(max(0, delay)))
        except OverflowError as exc:
            raise ValueError('Inbound arrival exceeds the supported date range') from exc
        if postponements:
            policy = postponements[-1]
            original = day(policy.get('notBefore', {}).get(row['uid'], arrival))
            arrival = max(day(policy['arrival']), original)
        if row['po'] in expedited:
            arrival = day(expedited[row['po']])
        # Outstanding receipts never become historical on-hand inventory.
        arrival = max(as_of, arrival)
        try:
            expiry = (arrival + timedelta(days=int(cfg['inboundShelfDays']))).isoformat()
        except OverflowError as exc:
            raise ValueError('Inbound expiration exceeds the supported date range') from exc
        result.append(dict(uid='IN-' + row['uid'], location=row.get('location', 'LOC-WARE-001'), po=row['po'], lineId=row.get('lineId', row['uid']), component=row['component'], quantity=row['qty'], reserved=0,
                           expiry=expiry,
                           arrival=arrival.isoformat(), zone='dock', lotNumber='Expected receipt', inbound=True))
    return result


def allocate(data, as_of, horizon):
    """Allocate whole baskets, FEFO by lot timestamp, with no partial BOM consumption."""
    if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 0:
        raise ValueError('Planning horizon must be a nonnegative integer')
    validate_quantities(data)
    start = day(as_of)
    try:
        end = start + timedelta(days=horizon)
    except OverflowError as exc:
        raise ValueError('Planning horizon exceeds the supported date range') from exc
    data = dict(data, _planStart=start.isoformat())
    releases = {p['lotUid'] for p in data.get('policies', []) if p['kind'] == 'release'}
    orders = demand(data, end)
    if len({r['uid'] for r in orders}) != len(orders):
        raise ValueError('Duplicate expanded demand identifier')
    by_recipe = recipes(data)
    exact_recipes = {basket: {component: quantity(per) for component, per in recipe}
                     for basket, recipe in by_recipe.items()}
    order_quantities = {row['uid']: quantity(row['qty']) for row in orders}
    high_value = any(p['kind'] == 'resequence' for p in data.get('policies', []))
    orders = sorted(orders, key=lambda r: (r.get('source') == 'forecast', ((-r['unitValue'], day(r['due']), r['uid']) if high_value else
                     (day(r['due']) >= start, day(r['due']), -r['orderValue'], r['orderId'], r['uid']))))
    lots = [dict(r, inbound=False, arrival=start.isoformat()) for r in data['lots']] + inbound_lots(data, start)
    lots.sort(key=lambda r: (str(r.get('expiry') or '9999'), r['uid']))
    stock = {r['uid']: max(0, quantity(r['quantity']) - quantity(r.get('reserved', 0))) for r in lots}
    by_component = defaultdict(list)
    for lot in lots:
        by_component[(lot['component'], lot.get('location', 'LOC-WARE-001'))].append(lot)
    committed = defaultdict(int)
    for c in data.get('allocations', []):
        if day(c['day']) <= start:
            committed[c['lineId']] += quantity(c['baskets'])
    priority_components = {p['component'] for p in data.get('policies', []) if p['kind'] == 'waste-priority'}
    release_days = {r['uid']: shifted_day(r['due'], -6 if any(c in priority_components for c, _ in by_recipe.get(r['basket'], [])) else 0,
                                         'Demand release date') for r in orders}
    packed = {r['uid']: min(order_quantities[r['uid']], quantity(committed[r['uid']])) for r in orders}
    now = dict(packed)
    picks, events = [], []
    remaining_pools = {}
    for offset in range(horizon + 1):
        stamp = start + timedelta(days=offset)
        pools = {component: [lot for lot in items if stock[lot['uid']] > 0
                  and day(lot['arrival']) <= stamp and not exclusion(lot, stamp, data, releases)]
                 for component, items in by_component.items()}
        available = {c: sum(stock[l['uid']] for l in items) for c, items in pools.items()}
        for value in available.values():
            public_quantity(value, 'Available stock')
        cursors = defaultdict(int)
        for order in orders:
            need = order_quantities[order['uid']] - packed[order['uid']]
            if need <= 0:
                continue
            if (order.get('source') == 'forecast' or data.get('dailyProjection')) and release_days[order['uid']] > stamp:
                continue
            recipe = by_recipe.get(order['basket'], [])
            if need <= 0 or not recipe:
                continue
            # Alternate recipes can merge two primary components into one.
            required = exact_recipes[order['basket']]
            location = order.get('location', 'LOC-WARE-001')
            local_available = {c: available.get((c, location), 0) for c in required}
            if order.get('source') == 'forecast':
                count = min([need] + [Fraction(local_available.get(c, 0), q) for c, q in required.items()])
            else:
                count = min([math.floor(need)] + [local_available.get(c, 0) // q
                                                  for c, q in required.items()])
            if count <= 0:
                continue
            for component, per in required.items():
                consume = count * per
                public_quantity(consume, 'Required component quantity')
                key = (component, location)
                available[key] = max(0, available[key] - consume)
                items = pools[key]
                while cursors[key] < len(items):
                    lot = items[cursors[key]]
                    qty = min(consume, stock[lot['uid']])
                    if qty <= 0:
                        cursors[key] += 1
                        continue
                    stock[lot['uid']] -= qty
                    consume -= qty
                    picks.append(dict(lotUid=lot['uid'], lotNumber=lot.get('lotNumber') or lot['uid'],
                                      componentId=component, qty=public_quantity(qty), zone=lot.get('zone', 'ambient'),
                                      basketProductId=order['basket'], salesOrderId=order['orderId'],
                                      salesOrderLineId=order['uid'], day=stamp.isoformat(), inbound=lot['inbound'], source=order.get('source', 'orders')))
                    if consume <= 0:
                        break
            packed[order['uid']] += count
            events.append(dict(lineId=order['uid'], baskets=public_quantity(quantity(count)), day=stamp.isoformat()))
        if offset == 0:
            now = dict(packed)
        remaining_pools = available
    remaining = defaultdict(int)
    local_remaining = defaultdict(dict)
    for (component, location), qty in remaining_pools.items():
        remaining[component] += qty
        local_remaining[component][location] = public_quantity(qty)
    stock = {key: public_quantity(value) for key, value in stock.items()}
    now = {key: public_quantity(value) for key, value in now.items()}
    packed = {key: public_quantity(value) for key, value in packed.items()}
    return dict(orders=orders, now=now, packed=packed, picks=picks, events=events, stock=stock, lots=lots,
                remaining={key: public_quantity(value, 'Remaining stock') for key, value in remaining.items()},
                remainingByLocation=dict(local_remaining), recipes=by_recipe)


def apply_action(data, action, as_of):
    result = deepcopy(data)
    policies = result.setdefault('policies', [])
    if action['kind'] == 'group':
        for child in action['actions']:
            result = apply_action(result, child, as_of)
        return result
    if action['kind'] == 'substitute':
        for basket in action['baskets']:
            policies[:] = [p for p in policies if not (p['kind'] == 'substitute'
                           and p['basket'] == basket and p['component'] == action['component'])]
            policies.append(dict(kind='substitute', basket=basket, component=action['component'], replacement=action['replacement']))
    elif action['kind'] == 'release':
        policies.extend(dict(kind='release', lotUid=uid) for uid in action['lots'])
    elif action['kind'] == 'expedite':
        arrival = shifted_day(as_of, int(settings(data)['expediteLeadDays']), 'Expedited arrival').isoformat()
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
    start = day(as_of)
    data = dict(data, _planStart=start.isoformat())
    releases = {p['lotUid'] for p in data.get('policies', []) if p['kind'] == 'release'}
    a = allocate(data, start, horizon)
    end = start + timedelta(days=horizon)
    t = totals(a)
    names = data.get('names', {})
    baskets, blocked = {}, defaultdict(list)
    basket_locations = defaultdict(set)
    for row in a['orders']:
        basket_locations[row['basket']].add(row.get('location', 'LOC-WARE-001'))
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
                blocked[c].append(dict(row, missing=missing, componentNeed=missing*q))
    local_needs = defaultdict(float)
    for component, rows in blocked.items():
        for row in rows:
            local_needs[(component, row.get('location', 'LOC-WARE-001'))] += row['componentNeed']
    blocked = {c: [r for r in rows if local_needs[(c, r.get('location', 'LOC-WARE-001'))]
               > a['remainingByLocation'].get(c, {}).get(r.get('location', 'LOC-WARE-001'), 0)]
               for c, rows in blocked.items()}
    blocked = {c: rows for c, rows in blocked.items() if rows}
    inbound = inbound_lots(data, start)
    inventory = defaultdict(lambda: dict(eligibleNow=0, inboundInHorizon=0, excluded=defaultdict(float)))
    for lot in data['lots']:
        entry = inventory[(lot['component'], lot.get('location', 'LOC-WARE-001'))]
        qty = max(0, lot['quantity'] - lot.get('reserved', 0))
        reason = exclusion(lot, start, data, releases)
        if reason:
            entry['excluded'][reason] += qty
        else:
            entry['eligibleNow'] += qty
    for lot in inbound:
        if day(lot['arrival']) <= end:
            inventory[(lot['component'], lot.get('location', 'LOC-WARE-001'))]['inboundInHorizon'] += lot['quantity']
    for b in baskets.values():
        b['valueAtRisk'] = money(b['valueAtRisk'])
        locations = basket_locations[b['productId']]
        for c, q in a['recipes'].get(b['productId'], []):
            excluded = defaultdict(float)
            locations = []
            for location in sorted(basket_locations[b['productId']]):
                entry = inventory[(c, location)]
                locations.append(dict(locationId=location, eligibleNow=entry['eligibleNow'],
                                      inboundInHorizon=entry['inboundInHorizon']))
                for reason, qty in entry['excluded'].items():
                    excluded[reason] += qty
            b['components'].append(dict(componentId=c, qtyPerBasket=q,
                eligibleNow=sum(entry['eligibleNow'] for entry in locations),
                inboundInHorizon=sum(entry['inboundInHorizon'] for entry in locations),
                locationIds=sorted(basket_locations[b['productId']]), eligibleByLocation=locations,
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
            affectedBaskets=affected, affectedOrders=len({r['orderId'] for r in rows if r.get('source') != 'forecast'}), locationIds=sorted(locations),
            componentLocations={component: sorted(locations)}, _affectedLineIds=sorted(r['uid'] for r in rows),
            _affectedLines=[dict(lineId=r['uid'], orderId=r['orderId'], source=r.get('source', 'orders'), value=r['missing'] * r['unitValue']) for r in rows],
            valueAtRisk=money(sum(r['missing'] * r['unitValue'] for r in rows)), options=[],
            rootCause=f"Insufficient eligible {component} at {', '.join(sorted(locations))} after shared FEFO allocation through {end}.",
            impact=f"{sum(r['missing'] for r in rows):,.0f} unfilled baskets use this component; overlaps other blockers.",
            affectedOrderList=[dict(lineId=r['uid'], orderId=r['orderId'], customer=r.get('customer', ''), basket=r['basket'],
                qty=r['missing'], requestedShipDate=r['due'], value=money(r['missing'] * r['unitValue']))
                for r in sorted((r for r in rows if r.get('source') != 'forecast'),
                                key=lambda r: (-r['missing']*r['unitValue'], r['uid']))[:50]])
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
    cache = data.get('_optionCache', {})
    current = cache.setdefault('current', {})
    evaluated = []
    for action, name, description, cost in candidates:
        key = json.dumps(action, sort_keys=True)
        if key not in current:
            current[key] = totals(allocate(apply_action(data, action, start), start, horizon))
        changed = current[key]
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
