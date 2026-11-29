from copy import deepcopy
from datetime import date
import pytest
from test_packplan import fixture
from basketready.packdemand import expand, split
from basketready.packplan import allocate, apply_action, inbound_lots
from basketready.packprojection import projection, waste_decisions


def test_forecast_consumes_orders_in_same_product_location_bucket_and_spreads_evenly():
    d = fixture()
    d['orders'][0].update(qty=4, due='2026-12-15', location='L')
    d['forecast'] = [dict(uid='F', basket='P', location='L', start='2026-12-14', days=7, qty=18)]
    rows = expand(d, '2026-12-14', '2026-12-20')
    assert [r['qty'] for r in rows if r['source'] == 'forecast'] == [2]*7
    assert split(d, '2026-12-14', '2026-12-20')['total'] == 18
    d['orders'][0]['location'] = 'OTHER'
    assert split(d, '2026-12-14', '2026-12-20')['forecastNet'] == 18
    d['orders'][0].update(location='L', qty=30)
    assert split(d, '2026-12-14', '2026-12-20')['forecastNet'] == 0


def test_real_orders_outrank_forecast_and_inbound_due_today_is_available():
    d = fixture()
    d['lots'] = []
    d['orders'][0].update(qty=4, due='2026-12-16')
    d['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001', start='2026-12-14', days=1, qty=8)]
    d['inbound'] = [dict(uid='I', po='PO', component='C', qty=10, eta='2026-12-12', delay=2)]
    a = allocate(d, '2026-12-14', 7)
    assert a['now']['O-1'] == 4
    assert sum(a['now'].values()) == 5
    assert sum(p['qty'] for p in a['picks']) == 10


def test_hand_computed_fefo_waste_and_strict_day_21_boundary():
    d = fixture()
    d['orders'][0].update(qty=2, due='2026-12-14')
    d['lots'][0].update(quantity=10, expiry='2027-01-05')
    d['unitCosts'] = {'C': 3}
    before = deepcopy(d)
    p = projection(d, '2026-12-14', '2027-01-31')
    assert p['units'] == 6 and p['value'] == 18
    assert p['lots'][0]['unusableDate'] == '2026-12-15'
    d['orders'][0]['due'] = '2026-12-15'
    assert projection(d, '2026-12-14', '2027-01-31')['value'] == 30
    assert before['lots'] == d['lots']


def test_priority_can_pull_this_weeks_demand_before_lot_becomes_unusable():
    d = fixture()
    d['orders'][0].update(qty=2, due='2026-12-17')
    d['lots'][0].update(quantity=10, expiry='2027-01-05')
    d['unitCosts'] = {'C': 3}
    p = projection(d, '2026-12-14', '2027-01-31')
    options = waste_decisions(d, '2026-12-14', '2027-01-31', p)[0]['options']
    a = options[0]
    assert a['recoveredUnits'] == 4 and a['savedValue'] == 12
    assert projection(apply_action(d, a['_action'], '2026-12-14'), '2026-12-14', '2027-01-31')['value'] == 18


def test_promotion_donation_writeoff_have_explicit_costs_and_remove_only_unused_units():
    d = fixture()
    d['orders'][0].update(qty=2, due='2026-12-14')
    d['lots'][0].update(quantity=10, expiry='2027-01-05')
    d['unitCosts'] = {'C': 3}
    p = projection(d, '2026-12-14', '2027-01-31')
    opts = waste_decisions(d, '2026-12-14', '2027-01-31', p)[0]['options']
    assert opts[1]['savedValue'] == 9 and opts[1]['costImpact'] == .12
    assert opts[2]['savedValue'] == 1.92 and opts[2]['costImpact'] == .12
    assert opts[3]['savedValue'] == 0
    after = apply_action(d, opts[1]['_action'], '2026-12-14')
    assert after['lots'][0]['quantity'] == 4
    assert projection(after, '2026-12-14', '2027-01-31')['value'] == 0


@pytest.mark.parametrize('expired,held', [(True, False), (False, True)])
def test_no_sale_or_donation_recovery_for_expired_or_held_food(expired, held):
    d = fixture()
    d['lots'][0]['expiry'] = '2026-12-13' if expired else '2027-01-05'
    d['lots'][0]['holds'] = [{'from':'2026-12-14'}] if held else []
    d['unitCosts'] = {'C': 3}
    p = projection(d, '2026-12-14', '2027-01-31')
    opts = waste_decisions(d, '2026-12-14', '2027-01-31', p)[0]['options']
    assert opts[1]['savedValue'] == opts[2]['savedValue'] == 0
    assert opts[3]['recommended']


def test_future_good_stock_is_not_called_waste_and_reservations_are_excluded():
    d = fixture()
    d['orders'] = []
    d['lots'][0].update(quantity=10, reserved=3, expiry='2027-04-01')
    assert projection(d, '2026-12-14', '2027-01-31')['units'] == 0
    d['lots'][0]['expiry'] = '2027-01-01'
    assert projection(d, '2026-12-14', '2027-01-31')['units'] == 7


def test_waste_protects_stock_when_other_component_can_arrive_or_hold_can_release():
    d = fixture()
    d['orders'][0].update(qty=2, due='2026-12-16')
    d['lots'][0].update(quantity=10, expiry='2027-01-10')
    d['bom'].append(dict(basket='P', component='X', qty=1))
    d['unitCosts'] = {'C':3}
    p = projection(d, '2026-12-14', '2027-01-31')
    assert p['units'] == 10
    opts = waste_decisions(d, '2026-12-14', '2027-01-31', p)[0]['options']
    assert opts[1]['movedUnits'] == 6  # four units protected despite missing X
    d = apply_action(d, opts[1]['_action'], '2026-12-14')
    d['lots'].append(dict(d['lots'][0], uid='LX', component='X', quantity=2))
    assert projection(d, '2026-12-14', '2027-01-31')['allocation']['packed']['O-1'] == 2


def test_physical_disposal_floors_fractional_unused_stock():
    d = fixture()
    d['orders'] = []
    d['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001', start='2026-12-14', days=3, qty=1)]
    d['lots'][0].update(quantity=10, expiry='2027-01-06')
    d['unitCosts'] = {'C':3}
    opts = waste_decisions(d, '2026-12-14', '2027-01-31', projection(d, '2026-12-14', '2027-01-31'))[0]['options']
    assert opts[1]['movedUnits'] == 8
