from copy import deepcopy

import pytest

from test_packplan import fixture
from basketready.simulation import simulate


@pytest.mark.parametrize('policy', ['none', 'recommended'])
@pytest.mark.parametrize('ordered,expected', [(14, 0), (8, 3), (0, 7)])
def test_window_retains_later_sales_when_consuming_forecast(policy, ordered, expected):
    data = fixture()
    data['orders'][0].update(qty=ordered, due='2026-12-27')
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-14', days=14, qty=14)]
    data['lots'][0].update(quantity=100, expiry='2027-04-01')
    original = deepcopy(data)

    result = simulate(data, '2026-12-14', '2026-12-20', policy)

    assert result['totals']['basketsPacked'] == pytest.approx(expected)
    assert result['totals']['ordersShippedOnTime'] == 0
    assert result['totals']['ordersLate'] == 0
    assert result['totals']['valueShippedOnTime'] == 0
    assert result['totals']['valueLost'] == 0
    assert data == original


def test_later_sales_in_another_location_do_not_consume_local_forecast():
    data = fixture()
    data['orders'][0].update(qty=14, due='2026-12-27', location='OTHER')
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-14', days=14, qty=14)]
    data['lots'][0].update(quantity=100, expiry='2027-04-01')

    result = simulate(data, '2026-12-14', '2026-12-20', 'none')

    assert result['totals']['basketsPacked'] == 7


@pytest.mark.parametrize('policy', ['none', 'recommended'])
def test_order_with_later_open_line_never_earns_partial_shipment_revenue(policy):
    data = fixture()
    data['orders'][0].update(qty=2, due='2026-12-14', unitValue=10)
    data['orders'].append(dict(data['orders'][0], uid='O-2', qty=3,
                               due='2026-12-21', unitValue=20))
    data['orders'].append(dict(data['orders'][0], uid='F-1', orderId='FUTURE',
                               due='2026-12-25', qty=10, unitValue=50))
    data['lots'][0].update(quantity=100, expiry='2027-04-01')
    original = deepcopy(data)

    result = simulate(data, '2026-12-14', '2026-12-20', policy)

    assert result['totals']['basketsPacked'] == 2
    assert result['totals']['ordersShippedOnTime'] == 0
    assert result['totals']['valueShippedOnTime'] == 0
    assert result['totals']['ordersLate'] == 1
    assert result['totals']['valueLost'] == 80
    assert result['totals']['netValue'] == 0
    assert all(row['ordersLate'] == 0 for row in result['days'][:-1])
    assert result['days'][-1]['valueLost'] == 80
    assert data == original


def test_complete_multiline_order_counts_once_at_full_value():
    data = fixture()
    data['orders'][0].update(qty=2, due='2026-12-15', unitValue=10)
    data['orders'].append(dict(data['orders'][0], uid='O-2', qty=3, unitValue=20))
    data['lots'][0].update(quantity=100, expiry='2027-04-01')

    result = simulate(data, '2026-12-14', '2026-12-20', 'none')

    assert result['totals']['basketsPacked'] == 5
    assert result['totals']['ordersShippedOnTime'] == 1
    assert result['totals']['valueShippedOnTime'] == 80
    assert result['totals']['ordersLate'] == 0
    assert result['totals']['valueLost'] == 0
    assert result['days'][1]['valueShippedOnTime'] == 80


def test_zero_quantity_future_line_does_not_block_completed_order():
    data = fixture()
    data['orders'][0].update(qty=2, due='2026-12-14', unitValue=10)
    data['orders'].append(dict(data['orders'][0], uid='O-2', qty=0,
                               due='2026-12-21', unitValue=20))

    result = simulate(data, '2026-12-14', '2026-12-20', 'none')

    assert result['totals']['ordersShippedOnTime'] == 1
    assert result['totals']['valueShippedOnTime'] == 20
    assert result['totals']['ordersLate'] == 0


def test_complete_order_after_its_earliest_line_deadline_is_late():
    data = fixture()
    data['orders'][0].update(qty=2, due='2026-12-14', unitValue=10)
    data['orders'].append(dict(data['orders'][0], uid='O-2', qty=3,
                               due='2026-12-15', unitValue=20))
    data['lots'][0].update(quantity=100, expiry='2027-04-01')

    result = simulate(data, '2026-12-14', '2026-12-20', 'none')

    assert result['totals']['basketsPacked'] == 5
    assert result['totals']['ordersShippedOnTime'] == 0
    assert result['totals']['valueShippedOnTime'] == 0
    assert result['totals']['ordersLate'] == 1
    assert result['totals']['valueLost'] == 80
    assert result['days'][1]['valueLost'] == 80
