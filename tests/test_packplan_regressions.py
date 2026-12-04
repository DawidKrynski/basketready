"""Regressions for numerical conservation and location-specific decisions."""
from datetime import date
import math

import pytest

from test_packplan import fixture
from basketready.packdemand import expand, split
from basketready.packplan import allocate, apply_action, plan
from basketready.packprojection import buying_decisions, component_cover, enrich, projection


def test_fragmented_fractional_stock_packs_its_full_capacity():
    data = fixture()
    data['orders'][0].update(due='2026-12-11', qty=1)
    data['bom'][0]['qty'] = 1
    data['lots'] = [dict(data['lots'][0], uid=f'L-{i}', quantity=.1) for i in range(10)]
    result = allocate(data, '2026-12-11', 0)
    assert result['packed'] == {'O-1': 1}
    assert math.fsum(p['qty'] for p in result['picks']) == 1
    assert all(qty == 0 for qty in result['stock'].values())


@pytest.mark.parametrize('stock, per_basket', [(1e16, 1), (2 ** 52, 1), (1e17, 3),
                                             (math.nextafter(2 ** 52, -math.inf), 1),
                                             (2 ** 51 - .25, 1), (2 ** 53 + 1, 1)])
def test_whole_basket_rounding_never_invents_large_units(stock, per_basket):
    data = fixture()
    data['orders'][0].update(due='2026-12-11', qty=stock + 100)
    data['bom'][0]['qty'] = per_basket
    data['lots'][0]['quantity'] = stock
    result = allocate(data, '2026-12-11', 0)
    assert result['packed']['O-1'] == int(stock) // per_basket


def test_large_integer_forecast_consumption_preserves_single_units():
    data = fixture()
    data['orders'][0].update(qty=2 ** 53 + 1, due='2026-12-11')
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=1, qty=2 ** 53 + 2)]
    rows = expand(data, '2026-12-11', '2026-12-11')
    assert [r['qty'] for r in rows if r['source'] == 'forecast'] == [1]


def test_large_forecast_overlap_does_not_overflow_before_division():
    data = fixture()
    data['orders'] = []
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=7, qty=1e308)]
    assert split(data, '2026-12-11', '2026-12-17')['forecastGross'] == 1e308


def test_large_shortage_is_not_hidden_by_one_float_step():
    data = fixture()
    data['orders'][0].update(qty=1e16 + 2, due='2026-12-11')
    data['bom'][0]['qty'] = 1
    data['bom'].append(dict(basket='P', component='X', qty=1))
    data['lots'][0]['quantity'] = 1e16
    result = plan(data, '2026-12-11', 0, with_options=False)
    assert {b['componentId'] for b in result['blockers']} == {'C', 'X'}


def test_forecast_range_does_not_lose_small_order_after_large_earlier_order():
    data = fixture()
    data['orders'] = [dict(data['orders'][0], uid='OLD', qty=1e16, due='2026-12-10'),
                      dict(data['orders'][0], uid='CURRENT', qty=1, due='2026-12-11')]
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=1, qty=1)]
    assert all(r['source'] != 'forecast' for r in expand(data, '2026-12-11', '2026-12-11'))
    result = split(data, '2026-12-11', '2026-12-11')
    assert result['forecastConsumed'] == 1
    assert result['forecastNet'] == 0


def test_forecast_index_range_matches_direct_sum_at_all_boundaries():
    data = fixture()
    data['orders'] = [dict(data['orders'][0], uid=f'O-{i}', qty=qty,
                          due=f'2026-12-{11 + i:02}')
                      for i, qty in enumerate([1e16, .1, .2, 1, 2, 1e15, .3])]
    from basketready.packdemand import consumption_index, range_quantity
    dates, tree = consumption_index(data)['P', 'LOC-WARE-001']
    for first in range(10, 19):
        for last in range(first, 19):
            expected = math.fsum(r['qty'] for r in data['orders']
                                 if f'2026-12-{first:02}' <= r['due'] <= f'2026-12-{last:02}')
            assert range_quantity(dates, tree, date(2026, 12, first), date(2026, 12, last)) == pytest.approx(expected)


@pytest.mark.parametrize('collection, field', [('lots', 'quantity'), ('orders', 'qty'), ('bom', 'qty')])
def test_unbounded_integer_quantities_are_validation_errors(collection, field):
    data = fixture()
    data[collection][0][field] = 10 ** 1000
    with pytest.raises(ValueError, match='finite'):
        allocate(data, '2026-12-11', 1)


def test_unbounded_integer_duration_is_a_validation_error():
    data = fixture()
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=10 ** 1000, qty=1)]
    with pytest.raises(ValueError, match='Forecast bucket'):
        expand(data, '2026-12-11', '2026-12-12')


def test_remote_hold_cannot_explain_or_release_a_local_shortage():
    data = fixture()
    data['lots'][0].update(location='REMOTE', holds=[{'from': '2026-12-11'}])
    blocker = plan(data, '2026-12-11')['blockers'][0]
    assert blocker['reason'] == 'component-shortage'
    assert all(o['_action']['kind'] != 'release' for o in blocker['options'])


def test_remote_receipt_cannot_explain_or_expedite_a_local_shortage():
    data = fixture()
    data['lots'] = []
    data['inbound'] = [dict(uid='I', po='PO', component='C', qty=8,
                            eta='2026-12-25', delay=0, location='REMOTE')]
    blocker = plan(data, '2026-12-11')['blockers'][0]
    assert blocker['reason'] == 'component-shortage'
    assert all(o['_action']['kind'] != 'expedite' for o in blocker['options'])


def test_cross_location_remaining_stock_cannot_overflow():
    data = fixture()
    data['orders'] = []
    data['lots'][0].update(quantity=1e308, location='WEST')
    data['lots'].append(dict(data['lots'][0], uid='EAST', location='EAST'))
    with pytest.raises(ValueError, match='Remaining stock'):
        allocate(data, '2026-12-11', 0)


@pytest.mark.parametrize('operation', [projection, component_cover, buying_decisions])
def test_reverse_projection_range_is_rejected(operation):
    with pytest.raises(ValueError, match='end must not precede'):
        operation(fixture(), '2026-12-12', '2026-12-11')


def test_unsupported_eligibility_date_is_a_validation_error():
    data = fixture()
    data['lots'][0]['expiry'] = '0001-01-01'
    with pytest.raises(ValueError, match='Inventory eligibility date'):
        projection(data, '2026-12-11', '2026-12-11')


def test_unsupported_expedite_date_is_a_validation_error():
    with pytest.raises(ValueError, match='Expedited arrival'):
        apply_action(fixture(), dict(kind='expedite', po='PO'), '9999-12-31')


def test_unsupported_week_horizon_is_a_validation_error():
    data = fixture()
    data['lots'] = []
    data['orders'] = []
    result = plan(data, '9999-12-31', 0, with_options=False)
    with pytest.raises(ValueError, match='Weekly demand horizon'):
        enrich(data, result, with_options=False)


def test_underflowed_component_quantity_cannot_pack_without_picks():
    data = fixture()
    data['orders'] = []
    data['bom'][0]['qty'] = 5e-324
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=1, qty=1e-10)]
    with pytest.raises(ValueError, match='below the supported numeric range'):
        allocate(data, '2026-12-11', 0)
