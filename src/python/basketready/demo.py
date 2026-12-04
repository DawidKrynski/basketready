"""Synthetic, reproducible warehouse snapshots for demonstrations and load checks."""
from collections import defaultdict
from datetime import date, timedelta
import random

AS_OF = '2026-12-11'
HORIZON = 7
SCENARIOS = ('holiday-peak', 'supplier-outage', 'demand-spike', 'stockouts')
LOCATION = 'LOC-WARE-001'

_NAMES = {
    'PROD001': 'Classic Holiday Cookie Basket',
    'PROD002': 'Peppermint Lovers Basket',
    'PROD003': 'Chocolate Deluxe Basket',
    'PART001': 'Candy Canes (12 ct)', 'PART002': 'Peppermint Bark (8 oz)',
    'PART003': 'Butter Sugar Cookies (12 ct)', 'PART004': 'Gingerbread Cookies (10 ct)',
    'PART006': 'Shortbread Tin', 'PART007': 'Milk Chocolate Truffles (12 ct)',
    'PART008': 'Dark Chocolate Santas', 'PART009': 'Hot Cocoa Mix (6 pk)',
    'PART015': 'Chocolate Covered Pretzels (8 oz)', 'PART016': 'Gift Basket & Wrap Set',
}
_RECIPES = {
    'PROD001': [('PART003', 2), ('PART004', 1), ('PART006', 1), ('PART009', 1), ('PART016', 1)],
    'PROD002': [('PART001', 2), ('PART002', 1), ('PART009', 1), ('PART016', 1)],
    'PROD003': [('PART007', 2), ('PART008', 3), ('PART015', 1), ('PART002', 1), ('PART016', 1)],
}
_VALUES = {'PROD001': 36, 'PROD002': 32, 'PROD003': 55}
_CUSTOMERS = ('Northside Market', 'Pine Street Stores', 'Lakeside Grocery', 'Harbour Foods')


def _order(index, basket, quantity, due):
    return dict(uid=f'SOL-DEMO-{index:06}', orderId=f'SO-DEMO-{index:06}', basket=basket,
                qty=quantity, unitValue=_VALUES[basket], orderValue=quantity * _VALUES[basket],
                due=due, location=LOCATION, source='orders', customer=_CUSTOMERS[index % 4])


def _lot(uid, component, quantity, **extra):
    return dict(dict(uid=uid, component=component, quantity=quantity, reserved=0,
                     expiry='2027-03-01', lotNumber=uid, location=LOCATION,
                     zone='dry room', holds=[]), **extra)


def _receipt(uid, component, quantity, eta, delay=0, supplier='SUP-DEMO-BAKERY'):
    return dict(uid=uid, lineId=uid + '-LINE', po=uid + '-PO', component=component,
                qty=quantity, eta=eta, delay=delay, supplier=supplier,
                location=LOCATION, unitCost=2)


def _base():
    return dict(snapshotDate=AS_OF, demandHorizon='2026-12-18', names=dict(_NAMES),
                supplierNames={'SUP-DEMO-BAKERY': 'Golden Oven Bakery',
                               'SUP-DEMO-CHOCOLATE': 'Cocoa Ridge Chocolatiers',
                               'SUP-DEMO-WRAP': 'Ribbon & Box Packaging'},
                bom=[dict(basket=b, component=c, qty=q, alternate=False)
                     for b, rows in _RECIPES.items() for c, q in rows],
                orders=[_order(i, b, q, f'2026-12-{12+i:02}')
                        for i, (b, q) in enumerate(zip(_RECIPES, (120, 80, 60)), 1)],
                lots=[_lot('LOT-' + c, c, 3000) for c in sorted(_NAMES) if c.startswith('PART')],
                inbound=[], forecast=[], policies=[], allocations=[],
                unitCosts={c: 2 for c in _NAMES if c.startswith('PART')},
                basketValues=dict(_VALUES), assumptions={'decisionMateriality': 0})


def scenario(name):
    """Return a fresh snapshot; all quantities are EACH and all amounts are USD."""
    if name not in SCENARIOS:
        raise ValueError('unknown scenario: ' + str(name))
    data = _base()
    lots = {r['component']: r for r in data['lots']}
    if name == 'holiday-peak':
        data['orders'] = [_order(i, 'PROD001' if i < 6 else 'PROD002' if i < 9 else 'PROD003',
                                 80, (date.fromisoformat(AS_OF) + timedelta(days=i % 8)).isoformat())
                          for i in range(12)]
        lots['PART016'].update(quantity=720, reserved=20)
        data['inbound'] = [_receipt('WRAP-DEC14', 'PART016', 260, '2026-12-14', supplier='SUP-DEMO-WRAP')]
        narrative = 'Twelve store orders total 960 holiday baskets; packaging limits immediate packing to 700.'
        focus = 'Compare immediate readiness with the 260 wrap sets arriving December 14; reserved units stay untouched.'
        expected = dict(basketsDue=960, basketsPackableNow=700, basketsPackableInHorizon=960, valueAtRisk=0)
    elif name == 'supplier-outage':
        lots['PART004']['quantity'] = 20
        data['inbound'] = [_receipt('BAKERY-RESTART', 'PART004', 100, '2026-12-12', delay=10)]
        data['bom'].append(dict(basket='PROD001', component='PART006', qty=1,
                                alternate=True, substituteFor='PART004'))
        narrative = 'A bakery production stoppage delays 100 gingerbread packs until December 22.'
        focus = 'Only 20 cookie baskets can use current gingerbread. Review the shortbread alternate, including label acceptance.'
        expected = dict(basketsDue=260, basketsPackableNow=160, basketsPackableInHorizon=160, valueAtRisk=3600)
    elif name == 'demand-spike':
        data['orders'][2] = _order(3, 'PROD003', 300, '2026-12-15')
        lots['PART007']['quantity'] = 240
        data['inbound'] = [_receipt('CHOC-LATE', 'PART007', 360, '2026-12-20', supplier='SUP-DEMO-CHOCOLATE')]
        data['forecast'] = [dict(uid='FC-CHOC-BASE', basket='PROD003', location=LOCATION,
                                 start=AS_OF, days=8, qty=60)]
        narrative = 'A corporate promotion raises chocolate orders from the forecast 60 to 300 baskets.'
        focus = 'Booked orders consume the forecast without double counting. Expedite 360 truffle boxes only after supplier confirmation.'
        expected = dict(basketsDue=500, basketsPackableNow=320, basketsPackableInHorizon=320, valueAtRisk=9900)
    else:
        lots['PART016'].update(quantity=50, reserved=20)
        data['lots'].extend([
            _lot('WRAP-EXPIRED', 'PART016', 600, expiry='2026-12-10'),
            _lot('WRAP-DAY21', 'PART016', 400, expiry='2027-01-01'),
            _lot('WRAP-UNDATED', 'PART016', 200, expiry=None),
            _lot('WRAP-HELD', 'PART016', 70, zone='receiving', holds=[{'from': AS_OF}]),
            _lot('WRAP-REMOTE', 'PART016', 300, location='LOC-STORE-002'),
        ])
        narrative = 'Packaging exists in the ledger but is expired, short-dated, undated, held, reserved or at another site.'
        focus = 'Only 30 sets can be picked locally. Inspection may release 70; remote stock needs an actual transfer.'
        expected = dict(basketsDue=260, basketsPackableNow=30, basketsPackableInHorizon=30, valueAtRisk=9100)
    data['demo'] = dict(id=name, title=name.replace('-', ' ').title(), synthetic=True,
                        origin='Invented orders, stock and disruptions; product names and primary recipes follow CrunchCo.',
                        currency='USD', quantityUnit='EACH', asOf=AS_OF, horizonDays=HORIZON,
                        narrative=narrative, judgeFocus=focus, expectedTotals=expected)
    return data


def stress_snapshot(*, orders=1000, lots_per_component=8, seed=1729):
    """Build a seeded load case with fragmentation, reservations, holds and receipts.

    This is generated input, not a precomputed planner response. Orders are whole
    baskets; forecasting alone may yield fractional expected basket quantities.
    No wall clock, shared random state, file system or network is consulted.
    """
    for key, value, upper in (('orders', orders, 100000), ('lots_per_component', lots_per_component, 1000)):
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= upper:
            raise ValueError(f'{key} must be an integer from 1 to {upper}')
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed must be an integer')
    rng = random.Random(seed)
    data = _base()
    data['orders'] = []
    need = defaultdict(int)
    baskets = tuple(_RECIPES)
    for i in range(orders):
        basket, quantity = baskets[i % len(baskets)], rng.randint(8, 48)
        due = (date.fromisoformat(AS_OF) + timedelta(days=rng.randint(-2, HORIZON))).isoformat()
        data['orders'].append(_order(i, basket, quantity, due))
        for component, per in _RECIPES[basket]:
            need[component] += quantity * per
    data['lots'] = []
    for component in sorted(need):
        on_hand = max(1, need[component] * 3 // 4)
        share, remainder = divmod(on_hand, lots_per_component)
        for i in range(lots_per_component):
            quantity = share + (i < remainder)
            # Keep at least one usable lot, even in the smallest load case.
            held = i > 0 and i % 7 == 0
            expiry = '2027-01-01' if i > 0 and i % 11 == 0 else (
                date(2027, 1, 10) + timedelta(days=i % 30)).isoformat()
            data['lots'].append(_lot(f'LOAD-{component}-{i:04}', component, quantity,
                                    reserved=quantity // 20, expiry=expiry,
                                    holds=[{'from': AS_OF}] if held else []))
        data['inbound'].append(_receipt('LOAD-' + component, component,
                                        max(1, need[component] // 4), '2026-12-14', delay=rng.randrange(3)))
    for basket in baskets:
        booked = sum(r['qty'] for r in data['orders'] if r['basket'] == basket and r['due'] >= AS_OF)
        data['forecast'].append(dict(uid='LOAD-' + basket, basket=basket, location=LOCATION,
                                     start=AS_OF, days=HORIZON + 1, qty=booked + 32))
    data['demo'] = dict(id='seeded-load', synthetic=True, seed=seed, currency='USD',
                        quantityUnit='EACH', orders=orders, lotsPerComponent=lots_per_component)
    return data
