"""Daily stock loss and conservative buying decisions over the known demand horizon."""
from collections import defaultdict
from datetime import timedelta
from .logic import day
from .packdemand import expand, split
from .packplan import allocate, apply_action, inbound_lots, exclusion, settings, recipes, money


def projection(data, start, end):
    start, end = day(start), day(end)
    a = allocate(dict(data, dailyProjection=True), start, max(0, (end-start).days))
    waste = []
    for lot in a['lots']:
        if not lot.get('expiry'):
            continue
        unusable = day(lot['expiry']) - timedelta(days=21)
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
    decisions = []
    for component, lots in sorted(groups.items()):
        if only_component and component != only_component:
            continue
        units, value = sum(r['units'] for r in lots), sum(r['value'] or 0 for r in lots)
        b = base_decision(f'BR-WST-{component}-{day(start):%Y%m%d}', 'waste',
                          f"{data.get('names', {}).get(component, component)}: {units:,.0f} units will expire unused",
                          value, component, units=round(units, 6), lots=lots,
                          rootCause=f'FEFO demand projection through {end}; day 21 is already ineligible for baskets.',
                          impact=f'{units:,.2f} units at weighted purchase cost USD {value:,.2f}. Recovery is an assumption, not a sale.')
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
                (any(day(h['from']) <= day(start) for h in l.get('holds', [])) and
                 not any(p['kind'] == 'release' and p['lotUid'] == l['uid'] for p in data.get('policies', []))
                 for l in data['lots'] if l['uid'] == r['lotUid']), False)]
            eligible_value = sum(r['value'] or 0 for r in eligible)
            eligible_units = sum(r['units'] for r in eligible)
            moved = lambda rows, disposition: dict(kind='dispose', disposition=disposition,
                lots=[dict(lotUid=r['lotUid'], qty=r['units']) for r in rows])
            b['options'] = recommend([
                option('A', "Put it in this week's baskets first", 'Pull up to six days of basket demand forward; retain shelf-life and humidity checks.', action, saved, recoveredUnits=round(recovered, 6)),
                option('B', 'Offer to stores as a short-dated promotion', f"Assume {cfg['promotionRecovery']:.0%} of cost recovered on unexpired, unheld units; store acceptance required.", moved(eligible, 'promotion'), eligible_value * cfg['promotionRecovery'], eligible_units * cfg['handlingPerUnit'], movedUnits=eligible_units),
                option('C', 'Donate to the food bank', f"Assume {cfg['donationDeduction']:.0%} of cost plus USD {cfg['disposalPerUnit']:g}/unit avoided disposal; eligibility must be checked.", moved(eligible, 'donation'), eligible_value * cfg['donationDeduction'] + eligible_units * cfg['disposalPerUnit'], eligible_units * cfg['handlingPerUnit'], movedUnits=eligible_units),
                option('D', 'Write off', 'Remove remaining units from packing availability. No recovery assumed.', moved(lots, 'write-off'), movedUnits=units)])
            if max(o['netValue'] for o in b['options']) <= 0:
                for o in b['options']:
                    o['recommended'] = o['option'] == 'D'
        decisions.append(b)
    return decisions


def buying_decisions(data, start, end, with_options=True):
    """Cover potential component demand even if another ingredient prevents a basket.

    Inventory is consumed before inbound, then earlier receipts before later ones.
    This avoids cancelling stock just because another component is currently short.
    """
    start, end = day(start), day(end)
    requirements = defaultdict(lambda: defaultdict(float))
    by_recipe = recipes(data)
    committed = defaultdict(float)
    for row in data.get('allocations', []):
        committed[row['lineId']] += row['baskets']
    for row in expand(data, start, end):
        stamp = max(start, day(row['due']))
        for component, per in by_recipe.get(row['basket'], []):
            requirements[stamp][(component, row.get('location', 'LOC-WARE-001'))] += max(0, row['qty']-committed[row['uid']]) * per
    inbound = inbound_lots(data, start)
    lots = [dict(l, inbound=False, arrival=start.isoformat()) for l in data['lots']] + inbound
    lots.sort(key=lambda l:(l['inbound'], l['arrival'], str(l.get('expiry') or '9999'), l['uid']))
    stock = {l['uid']: max(0, l['quantity'] - l.get('reserved', 0)) for l in lots}
    used, first_use = defaultdict(float), {}
    for stamp, needs in sorted(requirements.items()):
        for lot in lots:
            key = (lot['component'], lot.get('location', 'LOC-WARE-001'))
            if needs[key] <= 0 or day(lot['arrival']) > stamp or exclusion(lot, stamp, data):
                continue
            take = min(stock[lot['uid']], needs[key])
            stock[lot['uid']] -= take
            needs[key] -= take
            used[lot['uid']] += take
            if take > 0:
                first_use.setdefault(lot['uid'], stamp)
    by_po = defaultdict(list)
    source = {r['uid']: r for r in data.get('inbound', [])}
    for lot in inbound:
        original = source[lot['uid'][3:]]
        qty = lot['quantity']
        if qty <= 0:
            continue
        need = min(qty, used[lot['uid']])
        excess = max(0, qty - need)
        cost = original.get('unitCost', data.get('unitCosts', {}).get(lot['component'], 0))
        by_po[lot['po']].append(dict(lineId=lot['lineId'], componentId=lot['component'], quantity=qty,
            needed=need, unneeded=excess, unitCost=cost, unneededValue=money(excess*cost),
            arrival=lot['arrival'], neededDate=str(first_use.get(lot['uid'], end + timedelta(days=1))),
            futureWasteAvoided=money(excess*cost) if day(lot['expiry'])-timedelta(days=21) <= end else 0))
    reviewed = {p['po'] for p in data.get('policies', []) if p['kind'] == 'buy-reviewed'}
    result = []
    for po, lines in sorted(by_po.items()):
        value = money(sum(r['unneededValue'] for r in lines))
        if value <= .001:
            continue
        needed = defaultdict(float)
        for r in lines:
            needed[r['lineId']] += r['needed']
        # Earliest actual requirement protects the needed part of a mixed PO.
        needed_date = min(r['neededDate'] for r in lines)
        avoid = sum(r['futureWasteAvoided'] for r in lines)
        cash_deferred = sum(r['quantity']*r['unitCost'] for r in lines if day(r['arrival']) < day(needed_date))
        b = base_decision(f'BR-BUY-{po[:12]}-{start:%Y%m%d}', 'buying',
                          f'PO {po[:8]}: USD {value:,.2f} not needed in known demand', value,
                          purchaseOrderId=po, reviewed=po in reviewed, lines=lines, unneededValue=value,
                          rootCause=f'Eligible on-hand and earlier inbound cover demand through {end}. Later demand is unknown.',
                          impact=f'USD {value:,.2f} cancellable purchase cash; USD {avoid:,.2f} projected expiry loss avoided. These overlap, do not add.')
        b['options'] = []
        if with_options:
            b['options'] = recommend([
                option('A', 'Postpone delivery to ' + needed_date, f'USD {cash_deferred:,.2f} cash deferred; USD {avoid:,.2f} expiry loss avoided. First known need, or day after horizon. Supplier acceptance required.', dict(kind='postpone', po=po, arrival=needed_date, notBefore={l['uid'][3:]: l['arrival'] for l in inbound if l['po'] == po}), cashDeferred=money(cash_deferred), cashSaved=0, futureWasteAvoided=money(avoid)),
                option('B', f'Reduce quantity to {sum(needed.values()):,.2f}', f'USD {value:,.2f} cash saved; USD {avoid:,.2f} expiry loss avoided (overlap). Amend native lines and order value. No cancellation fee assumed.', dict(kind='reduce', po=po, needed=dict(needed)), value, cashSaved=value, cashDeferred=0, futureWasteAvoided=money(avoid)),
                option('C', 'Keep as is', 'Record review and retain current purchase quantities and delivery dates.', dict(kind='keep', po=po), cashSaved=0, cashDeferred=0, futureWasteAvoided=0)])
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
    result['decisions'] = result['blockers']
    result['decisions'].extend(waste + buying)
    result['decisions'].sort(key=lambda b:(-b['valueAtRisk'], b['issueUid']))
    result['headline'] = dict(packReadyToday=round(result['totals']['basketsPackableNow'], 6),
        basketsDueThisWeek=split(data, start, start + timedelta(days=6))['total'],
        wasteValue=watch['value'], wasteUnits=watch['units'],
        unneededPoValue=money(sum(b['unneededValue'] for b in buying)),
        valueAtRisk=money(result['totals']['valueAtRisk'] + watch['value']))
    return result
