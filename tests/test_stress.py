"""Seeded conservation checks and an independent unit-at-a-time packing oracle."""
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/python'))
from basketready.demo import AS_OF, HORIZON, SCENARIOS, scenario, stress_snapshot
from basketready.packplan import allocate, plan, public_plan


def assert_conservation(data, allocation):
    lots = {row['uid']: row for row in allocation['lots']}
    orders = {row['uid']: row for row in allocation['orders']}
    consumed = defaultdict(float)
    by_event = defaultdict(lambda: defaultdict(float))
    committed = defaultdict(float)
    for row in data.get('allocations', []):
        if row['day'] <= AS_OF:
            committed[row['lineId']] += row['baskets']
    events = defaultdict(float)
    for pick in allocation['picks']:
        lot = lots[pick['lotUid']]
        order = orders[pick['salesOrderLineId']]
        stamp = date.fromisoformat(pick['day'])
        assert pick['qty'] > 0
        assert lot['component'] == pick['componentId']
        assert lot.get('location', 'LOC-WARE-001') == order.get('location', 'LOC-WARE-001')
        assert lot['arrival'] <= pick['day']
        assert (date.fromisoformat(lot['expiry'][:10]) - stamp).days > 21
        released = any(p['kind'] == 'release' and p['lotUid'] == lot['uid']
                       for p in data.get('policies', []))
        assert released or not any(h['from'] <= pick['day'] and
                                   (not h.get('to') or pick['day'] <= h['to'])
                                   for h in lot.get('holds', []))
        consumed[lot['uid']] += pick['qty']
        by_event[pick['salesOrderLineId'], pick['day']][pick['componentId']] += pick['qty']
    for uid, lot in lots.items():
        available = max(0, lot['quantity'] - lot.get('reserved', 0))
        assert allocation['stock'][uid] >= -1e-8
        assert consumed[uid] <= available + 1e-8
        assert allocation['stock'][uid] + consumed[uid] == pytest.approx(available, abs=1e-7)
    for event in allocation['events']:
        order = orders[event['lineId']]
        assert event['baskets'] > 0
        if order.get('source') != 'forecast':
            assert event['baskets'] == int(event['baskets'])
        required = defaultdict(float)
        for component, per_basket in allocation['recipes'][order['basket']]:
            required[component] += per_basket * event['baskets']
        assert dict(by_event[event['lineId'], event['day']]) == pytest.approx(dict(required))
        events[event['lineId']] += event['baskets']
    assert set(by_event) == {(e['lineId'], e['day']) for e in allocation['events']}
    for uid, order in orders.items():
        assert 0 <= allocation['now'][uid] <= allocation['packed'][uid] + 1e-8
        assert allocation['packed'][uid] <= order['qty'] + 1e-8
        assert allocation['packed'][uid] == pytest.approx(
            min(order['qty'], committed[uid]) + events[uid])


@pytest.mark.parametrize('name', SCENARIOS)
def test_scenario_conservation_and_input_immutability(name):
    data = scenario(name)
    before = deepcopy(data)
    result = allocate(data, AS_OF, HORIZON)
    assert_conservation(data, result)
    assert data == before


@pytest.mark.parametrize('name', SCENARIOS)
def test_public_choices_are_independent_of_physical_row_order(name):
    data = scenario(name)
    expected = public_plan(plan(data, AS_OF, HORIZON))
    rng = random.Random(1729)
    for key in ('orders', 'lots', 'bom', 'forecast', 'inbound'):
        rng.shuffle(data[key])
    assert public_plan(plan(data, AS_OF, HORIZON)) == expected


@pytest.mark.parametrize('seed', [7, 1729, 8675309])
def test_thousand_order_stock_conservation_and_row_order_independence(seed):
    data = stress_snapshot(orders=1000, lots_per_component=12, seed=seed)
    original = deepcopy(data)
    baseline = allocate(data, AS_OF, HORIZON)
    assert_conservation(data, baseline)
    rng = random.Random(seed)
    # Policies are deliberately excluded: their sequence is business input.
    for key in ('lots', 'orders', 'inbound', 'forecast', 'bom'):
        rng.shuffle(data[key])
    shuffled = allocate(data, AS_OF, HORIZON)
    assert shuffled['packed'] == baseline['packed']
    assert shuffled['stock'] == pytest.approx(baseline['stock'])
    assert_conservation(data, shuffled)
    assert allocate(original, AS_OF, HORIZON) == baseline


def tiny_case(seed):
    rng = random.Random(seed)
    start = date.fromisoformat(AS_OF)
    data = dict(snapshotDate=AS_OF, orders=[], lots=[], inbound=[], allocations=[],
                policies=[], forecast=[], dailyProjection=True, bom=[
                    dict(basket='P', component='C', qty=2),
                    dict(basket='P', component='X', qty=1)])
    for index in range(12):
        qty = rng.randint(1, 5)
        data['orders'].append(dict(uid=f'LINE-{index:02}', orderId=f'ORDER-{index:02}',
            basket='P', qty=qty, unitValue=10, orderValue=qty * 10,
            due=(start + timedelta(days=rng.randint(-2, 6))).isoformat(),
            location=rng.choice(['WEST', 'EAST'])))
    for component in ('C', 'X'):
        for index in range(6):
            qty = rng.randint(2, 12)
            data['lots'].append(dict(uid=f'{component}-{index}', component=component,
                quantity=qty, reserved=rng.randint(0, qty),
                expiry=(start + timedelta(days=rng.randint(20, 32))).isoformat(),
                location=rng.choice(['WEST', 'EAST']),
                holds=[dict(**{'from': '2026-12-13'}, to='2026-12-14')] if index == 0 else []))
        data['inbound'].append(dict(uid=f'RECEIPT-{component}', po=f'PO-{component}',
            component=component, qty=15, eta='2026-12-13', delay=1, location='WEST'))
    return data


def unit_oracle(data, horizon):
    """Try one basket at a time; never use the production pool/ratio arithmetic."""
    start = date.fromisoformat(AS_OF)
    lots = deepcopy(data['lots'])
    for lot in lots:
        lot['arrival'] = AS_OF
    for row in data['inbound']:
        arrival = date.fromisoformat(row['eta']) + timedelta(days=row['delay'])
        lots.append(dict(uid='IN-' + row['uid'], component=row['component'],
            quantity=row['qty'], reserved=0, location=row['location'], holds=[],
            arrival=arrival.isoformat(), expiry=(arrival + timedelta(days=90)).isoformat()))
    lots.sort(key=lambda row: (row['expiry'], row['uid']))
    stock = {row['uid']: row['quantity'] - row['reserved'] for row in lots}
    ordered = sorted(data['orders'], key=lambda row: (
        row['due'] >= AS_OF, row['due'], -row['orderValue'], row['orderId'], row['uid']))
    packed = {row['uid']: 0 for row in ordered}
    for offset in range(horizon + 1):
        stamp = start + timedelta(days=offset)
        for order in ordered:
            if order['due'] > stamp.isoformat():
                continue
            while packed[order['uid']] < order['qty']:
                trial = dict(stock)
                possible = True
                for component, units in [('C', 2), ('X', 1)]:
                    for _ in range(units):
                        candidates = [lot for lot in lots if lot['component'] == component
                            and lot['location'] == order['location'] and trial[lot['uid']] >= 1
                            and lot['arrival'] <= stamp.isoformat()
                            and (date.fromisoformat(lot['expiry']) - stamp).days > 21
                            and not any(h['from'] <= stamp.isoformat() <= h['to']
                                        for h in lot['holds'])]
                        if not candidates:
                            possible = False
                            break
                        trial[candidates[0]['uid']] -= 1
                    if not possible:
                        break
                if not possible:
                    break
                stock = trial
                packed[order['uid']] += 1
    return packed, stock


@pytest.mark.parametrize('seed', range(20))
def test_random_small_warehouses_match_unit_oracle(seed):
    data = tiny_case(seed)
    expected, remaining = unit_oracle(data, 6)
    actual = allocate(data, AS_OF, 6)
    assert actual['packed'] == expected
    assert actual['stock'] == remaining
    assert_conservation(data, actual)


def test_results_are_stable_across_process_hash_seeds():
    code = '''import hashlib, json
from basketready.demo import AS_OF, HORIZON, SCENARIOS, scenario
from basketready.packplan import plan, public_plan
rows = [public_plan(plan(scenario(name), AS_OF, HORIZON)) for name in SCENARIOS]
print(hashlib.sha256(json.dumps(rows, sort_keys=True, allow_nan=False).encode()).hexdigest())
'''
    digests = []
    for seed in ('0', '1', '77'):
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONDONTWRITEBYTECODE='1',
                   PYTHONPATH=str(ROOT / 'src/python'))
        result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                                text=True, capture_output=True, timeout=30, check=True)
        digests.append(result.stdout.strip())
    assert len(set(digests)) == 1
    assert len(digests[0]) == 64
