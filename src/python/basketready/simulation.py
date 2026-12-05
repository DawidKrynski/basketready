"""Deterministic replay of a frozen pre-decision snapshot; never writes to SCO."""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from .logic import day
from .packplan import plan, allocate, apply_action, inbound_lots, money, settings, validate_quantities


def simulate(baseline, start, end, policy):
    start, end = day(start), day(end)
    if policy not in ('none','recommended') or start > end or (end-start).days > 90:
        raise ValueError('policy must be none or recommended and range must be ordered, at most 91 days')
    validate_quantities(baseline)
    data = deepcopy(baseline)
    # Keep every open line for order completion, including lines after this window.
    order_lines = defaultdict(list)
    for row in data['orders']:
        if row.get('source') != 'forecast' and row.get('due') and row['qty'] > 0:
            order_lines[row['orderId']].append(row)
    order_lines = {uid: rows for uid, rows in order_lines.items()
                   if any(day(row['due']) <= end for row in rows)}
    from .packdemand import expand
    from .packprojection import projection, waste_decisions, buying_decisions
    # Expand before truncating: later sales still consume their forecast bucket.
    data['orders'] = expand(data, start, end)
    data['forecastExpanded'] = True
    data['forecast'] = []
    data['demandHorizon'] = end.isoformat()
    data['dailyProjection'] = True
    economic = dict(wasteValue=0, wasteUnits=0, poCash=0, poCashSaved=0, poCashDeferred=0,
                    recoveryValue=0, dispositionCostValue=0)
    # Baseline is captured before the first decision. Replay consumes supply itself.
    data['allocations'] = []
    done = set()
    days, decisions = [], []
    for offset in range((end-start).days+1):
        stamp = start + timedelta(days=offset)
        horizon = min(7, (end-stamp).days)
        daily_economic = dict(wasteValue=0, wasteUnits=0, poCash=0, poCashSaved=0, poCashDeferred=0,
                              recoveryValue=0, dispositionCostValue=0)
        if policy == 'recommended' and offset == 0:
            watch = projection(data, stamp, end)
            initial = waste_decisions(data, stamp, end, watch) + buying_decisions(data, stamp, end)
            initial.sort(key=lambda b: -max(o['netValue'] for o in b['options']))
            for b in initial:
                # Recompute every decision against the result of preceding decisions.
                current = (waste_decisions(data, stamp, end, projection(data, stamp, end), only_component=b['componentId'])
                           if b['type'] == 'waste' else buying_decisions(data, stamp, end))
                b = next((x for x in current if x['issueUid'] == b['issueUid']), None)
                if not b:
                    continue
                o = next(x for x in b['options'] if x['recommended'])
                if o['netValue'] < settings(data)['decisionMateriality']:
                    continue
                action = o['_action']
                if not preserves_baskets(data, action, stamp, end):
                    continue
                if action['kind'] == 'dispose':
                    lot_cost = {l['uid']: data.get('unitCosts', {}).get(l['component'], 0) for l in data['lots']}
                    cost_value = sum(r['qty']*lot_cost[r['lotUid']] for r in action['lots'])
                    if action['disposition'] == 'write-off':
                        daily_economic['wasteValue'] += cost_value
                        daily_economic['wasteUnits'] += sum(r['qty'] for r in action['lots'])
                    else:
                        daily_economic['dispositionCostValue'] += cost_value
                        daily_economic['recoveryValue'] += o['savedValue']
                daily_economic['poCashSaved'] += o.get('cashSaved', 0)
                daily_economic['poCashDeferred'] += o.get('cashDeferred', 0)
                data = apply_action(data, action, stamp)
                decisions.append(dict(date=stamp.isoformat(), action=o['name'], cost=o['costImpact']))
        if policy == 'recommended':
            # Re-evaluate after each decision; never add overlapping option savings.
            seen = set()
            for _ in range(16):
                p = plan(data, stamp, horizon)
                candidates = [o for b in p['blockers'] for o in b['options']
                              if o['recommended'] and o['savedValue'] > o['costImpact'] and o['savedValue'] - o['costImpact'] >= settings(data)['decisionMateriality']]
                candidates.sort(key=lambda o: (-(o['savedValue']-o['costImpact']), o['name']))
                if not candidates:
                    break
                o = next((o for o in candidates if preserves_baskets(data, o['_action'], stamp, end)), None)
                if o is None:
                    break
                import json
                key = json.dumps(o['_action'], sort_keys=True)
                if key in seen:
                    break
                seen.add(key)
                data = apply_action(data, o['_action'], stamp)
                decisions.append(dict(date=stamp.isoformat(), action=o['name'], cost=o['costImpact']))
        # Materialize expected receipts once; their quantity cannot be replayed tomorrow.
        arrivals = inbound_lots(data, stamp)
        arrived = {r['uid'][3:] for r in arrivals if day(r['arrival']) <= stamp}
        inbound_by_uid = {r['uid']: r for r in data['inbound']}
        for lot in arrivals:
            if lot['uid'][3:] in arrived:
                lot['holds'] = []
                original_inbound = inbound_by_uid[lot['uid'][3:]]
                daily_economic['poCash'] += lot['quantity'] * original_inbound.get('unitCost', data.get('unitCosts', {}).get(lot['component'], 0))
                data['lots'].append(lot)
        data['inbound'] = [r for r in data['inbound'] if r['uid'] not in arrived]
        # Once a lot crosses the strict basket shelf-life boundary, book the loss once.
        for lot in data['lots']:
            if lot.get('expiry') and (day(lot['expiry']) - stamp).days <= 21:
                unused = max(0, lot['quantity'] - lot.get('reserved', 0))
                daily_economic['wasteUnits'] += unused
                daily_economic['wasteValue'] += unused * data.get('unitCosts', {}).get(lot['component'], 0)
                lot['quantity'] -= unused
        allocation = allocate(data, stamp, horizon)
        events = [e for e in allocation['events'] if e['day'] == stamp.isoformat()]
        used = defaultdict(float)
        for r in allocation['picks']:
            if r['day'] == stamp.isoformat():
                used[r['lotUid']] += r['qty']
        for lot in data['lots']:
            lot['quantity'] = max(0, lot['quantity'] - used[lot['uid']])
        by_line = {r['uid']:r for r in data['orders']}
        for e in events:
            by_line[e['lineId']]['qty'] = max(0, by_line[e['lineId']]['qty'] - e['baskets'])
        row = dict(date=stamp.isoformat(), basketsPacked=sum(e['baskets'] for e in events),
                   ordersShippedOnTime=0, ordersLate=0, valueShippedOnTime=0, valueLost=0)
        for oid, lines in order_lines.items():
            if oid in done:
                continue
            complete = all(by_line.get(l['uid'], l)['qty'] <= 0 for l in lines)
            terminal = stamp == end
            if not complete and not terminal:
                continue
            value = sum(l['qty']*l['unitValue'] for l in lines)
            if complete and stamp <= min(day(l['due']) for l in lines):
                row['ordersShippedOnTime'] += 1; row['valueShippedOnTime'] += value
            else:
                row['ordersLate'] += 1; row['valueLost'] += value
            done.add(oid)
        row['valueShippedOnTime'], row['valueLost'] = money(row['valueShippedOnTime']), money(row['valueLost'])
        for key, value in daily_economic.items():
            economic[key] += value
            row[key] = money(value)
        days.append(row)
    totals = {k: money(sum(r[k] for r in days)) if k.startswith('value') else sum(r[k] for r in days)
              for k in days[0] if k != 'date'}
    totals['decisionCost'] = money(sum(d['cost'] for d in decisions))
    totals.update({k: money(v) for k,v in economic.items()})
    totals['netValue'] = money(totals['valueShippedOnTime'] + totals['recoveryValue'] - totals['decisionCost'] - totals['wasteValue'] - totals['dispositionCostValue'])
    return dict(snapshotDate=baseline.get('snapshotDate', '2026-12-11'), planDate=start.isoformat(), policy=policy, days=days, totals=totals)


def preserves_baskets(data, action, start, end):
    """Compare the complete remaining horizon, not only next week's sales value."""
    horizon = max(0, (day(end) - day(start)).days)
    before = allocate(dict(data, dailyProjection=True), start, horizon)
    after = allocate(dict(apply_action(data, action, start), dailyProjection=True), start, horizon)
    return sum(after['packed'].values()) + 1e-7 >= sum(before['packed'].values())
