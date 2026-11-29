"""Deterministic replay of a frozen pre-decision snapshot; never writes to SCO."""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from .logic import day
from .packplan import plan, allocate, apply_action, inbound_lots, money


def simulate(baseline, start, end, policy):
    start, end = day(start), day(end)
    if policy not in ('none','recommended') or start > end or (end-start).days > 31:
        raise ValueError('policy must be none or recommended and range must be ordered, at most 32 days')
    data = deepcopy(baseline)
    data['orders'] = [r for r in data['orders'] if r.get('due') and day(r['due']) <= end and r['qty'] > 0]
    # Baseline is captured before the first decision. Replay consumes supply itself.
    data['allocations'] = []
    original = deepcopy(data['orders'])
    order_lines = defaultdict(list)
    for row in original:
        order_lines[row['orderId']].append(row)
    done = set()
    days, decisions = [], []
    for offset in range((end-start).days+1):
        stamp = start + timedelta(days=offset)
        horizon = min(7, (end-stamp).days)
        if policy == 'recommended':
            # Re-evaluate after each decision; never add overlapping option savings.
            seen = set()
            for _ in range(16):
                p = plan(data, stamp, horizon)
                candidates = [o for b in p['blockers'] for o in b['options']
                              if o['recommended'] and o['savedValue'] > o['costImpact']]
                candidates.sort(key=lambda o: (-(o['savedValue']-o['costImpact']), o['name']))
                if not candidates:
                    break
                o = candidates[0]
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
        for lot in arrivals:
            if lot['uid'][3:] in arrived:
                lot['holds'] = []
                data['lots'].append(lot)
        data['inbound'] = [r for r in data['inbound'] if r['uid'] not in arrived]
        allocation = allocate(data, stamp, horizon)
        events = [e for e in allocation['events'] if e['day'] == stamp.isoformat()]
        used = defaultdict(float)
        for r in allocation['picks']:
            if r['day'] == stamp.isoformat():
                used[r['lotUid']] += r['qty']
        for lot in data['lots']:
            lot['quantity'] -= used[lot['uid']]
        by_line = {r['uid']:r for r in data['orders']}
        for e in events:
            by_line[e['lineId']]['qty'] -= e['baskets']
        row = dict(date=stamp.isoformat(), basketsPacked=sum(e['baskets'] for e in events),
                   ordersShippedOnTime=0, ordersLate=0, valueShippedOnTime=0, valueLost=0)
        for oid, lines in order_lines.items():
            if oid in done:
                continue
            complete = all(by_line[l['uid']]['qty'] <= 0 for l in lines)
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
        days.append(row)
    totals = {k: money(sum(r[k] for r in days)) if k.startswith('value') else sum(r[k] for r in days)
              for k in days[0] if k != 'date'}
    totals['decisionCost'] = money(sum(d['cost'] for d in decisions))
    totals['netValue'] = money(totals['valueShippedOnTime'] - totals['decisionCost'])
    return dict(policy=policy, days=days, totals=totals)
