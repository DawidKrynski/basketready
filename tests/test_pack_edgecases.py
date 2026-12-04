"""Small, reproducible regressions for stock and forecast boundary conditions."""
from copy import deepcopy
import json

import pytest

from test_packplan import fixture
from basketready import packdemand, packplan
from basketready.packplan import allocate, apply_action, plan, recipes, version
from basketready.packprojection import buying_decisions, projection, waste_decisions


def test_remote_stock_cannot_hide_local_shortage():
    data = fixture()
    data['lots'][0]['location'] = 'REMOTE'
    result = plan(data, '2026-12-11', with_options=False)
    assert result['totals']['basketsPackableInHorizon'] == 0
    assert [b['componentId'] for b in result['blockers']] == ['C']
    assert result['blockers'][0]['valueAtRisk'] == 40
    assert result['_allocation']['remainingByLocation'] == {'C': {'REMOTE': 5}}
    assert result['baskets'][0]['components'][0]['eligibleNow'] == 0
    assert json.loads(json.dumps(result, allow_nan=False))['totals'] == result['totals']


def test_component_cards_only_count_order_locations():
    data = fixture()
    data['lots'][0]['quantity'] = 30
    data['lots'].append(dict(data['lots'][0], uid='REMOTE', location='REMOTE', quantity=300))
    data['inbound'] = [dict(uid='I', po='PO', component='C', qty=200,
                            eta='2026-12-15', delay=0, location='REMOTE')]
    component = plan(data, '2026-12-11', with_options=False)['baskets'][0]['components'][0]
    assert component['eligibleNow'] == 30
    assert component['inboundInHorizon'] == 0
    assert component['eligibleByLocation'] == [dict(locationId='LOC-WARE-001',
                                                   eligibleNow=30, inboundInHorizon=0)]


def test_location_shortage_only_names_affected_orders():
    data = fixture()
    data['lots'][0].update(location='REMOTE', quantity=100)
    data['orders'].append(dict(data['orders'][0], uid='REMOTE-1', orderId='REMOTE',
                               location='REMOTE', qty=100))
    data['bom'].append(dict(basket='P', component='X', qty=1))
    result = plan(data, '2026-12-11', with_options=False)
    blocker = next(b for b in result['blockers'] if b['componentId'] == 'C')
    assert blocker['affectedOrders'] == 2
    data['orders'][1]['qty'] = 1
    result = plan(data, '2026-12-11', with_options=False)
    blocker = next(b for b in result['blockers'] if b['componentId'] == 'C')
    assert [r['orderId'] for r in blocker['affectedOrderList']] == ['O']


@pytest.mark.parametrize('quantity', [0, -1, float('nan'), float('inf'), True])
def test_invalid_bom_fails_before_allocation(quantity):
    data = fixture()
    data['bom'][0]['qty'] = quantity
    with pytest.raises(ValueError, match='BOM quantities'):
        allocate(data, '2026-12-11', 7)


@pytest.mark.parametrize('collection,field', [
    ('lots', 'quantity'), ('lots', 'reserved'), ('orders', 'qty'),
    ('inbound', 'qty'), ('forecast', 'qty'), ('allocations', 'baskets'),
])
@pytest.mark.parametrize('value', [-1, float('nan'), float('inf'), True])
def test_invalid_quantities_cannot_create_or_poison_stock(collection, field, value):
    data = fixture()
    if not data.get(collection):
        data[collection] = [dict(uid='INVALID')]
    data[collection][0][field] = value
    with pytest.raises(ValueError, match='nonnegative finite'):
        allocate(data, '2026-12-11', 7)


@pytest.mark.parametrize('collection', ['orders', 'lots', 'inbound', 'forecast'])
def test_duplicate_ids_cannot_overwrite_allocation(collection):
    data = fixture()
    if not data.get(collection):
        data[collection] = [dict(uid='DUP', qty=1)]
    data[collection].append(deepcopy(data[collection][0]))
    with pytest.raises(ValueError, match='Duplicate'):
        allocate(data, '2026-12-11', 7)


def test_materialized_receipt_cannot_be_counted_as_pending_again():
    data = fixture()
    data['lots'][0]['uid'] = 'IN-I'
    data['inbound'] = [dict(uid='I', qty=1)]
    with pytest.raises(ValueError, match='collides'):
        allocate(data, '2026-12-11', 7)


@pytest.mark.parametrize('horizon', [-1, True, 1.5, '7'])
def test_invalid_horizon_fails_explicitly(horizon):
    with pytest.raises(ValueError, match='horizon'):
        plan(fixture(), '2026-12-11', horizon, with_options=False)


def test_fractional_bom_consumes_exact_whole_basket_capacity():
    data = fixture()
    data['bom'][0]['qty'] = .1
    data['lots'][0]['quantity'] = .3
    result = allocate(data, '2026-12-11', 7)
    assert result['packed'] == {'O-1': 3}
    assert sum(p['qty'] for p in result['picks']) == pytest.approx(.3)
    assert result['stock']['L'] == 0


def test_alternate_uses_its_own_quantity_and_merges_existing_ingredient():
    data = fixture()
    data['lots'][0].update(component='X', quantity=8)
    data['bom'] += [dict(basket='P', component='X', qty=1),
                    dict(basket='P', component='X', qty=3, alternate=True, substituteFor='C')]
    action = dict(kind='substitute', component='C', replacement='X', baskets=['P'])
    changed = apply_action(data, action, '2026-12-11')
    assert recipes(changed) == {'P': [('X', 4)]}
    result = allocate(changed, '2026-12-11', 7)
    assert result['packed'] == {'O-1': 2}
    assert sum(p['qty'] for p in result['picks']) == 8


def test_recipe_and_picks_are_independent_of_bom_row_order():
    data = fixture()
    data['bom'] = [dict(basket='P', component=c, qty=q)
                   for c, q in [('C', .1), ('X', 1), ('C', .2), ('C', .3)]]
    data['lots'].append(dict(data['lots'][0], uid='LX', component='X'))
    before = allocate(data, '2026-12-11', 7)
    data['bom'].reverse()
    assert allocate(data, '2026-12-11', 7) == before


def test_policy_precedence_is_part_of_plan_version():
    data = fixture()
    data['policies'] = [dict(kind='substitute', basket='P', component='C', replacement=c)
                        for c in ('X', 'Y')]
    original = version(data, '2026-12-11', 7)
    data['policies'].reverse()
    assert recipes(data) == {'P': [('X', 2)]}
    assert version(data, '2026-12-11', 7) != original
    changed = apply_action(data, dict(kind='substitute', basket='P', component='C',
                                     replacement='Z', baskets=['P']), '2026-12-11')
    assert changed['policies'] == [dict(kind='substitute', basket='P', component='C', replacement='Z')]


def test_ended_hold_allows_short_dated_recovery():
    data = fixture()
    data['orders'] = []
    data['lots'][0].update(expiry='2027-01-05', holds=[{'from': '2026-12-01', 'to': '2026-12-13'}])
    data['unitCosts'] = {'C': 2}
    options = waste_decisions(data, '2026-12-14', '2027-01-31',
                             projection(data, '2026-12-14', '2027-01-31'))[0]['options']
    assert options[1]['movedUnits'] == 5
    assert options[1]['savedValue'] == 5
    assert options[2]['savedValue'] > 0


def test_future_allocation_cannot_cancel_needed_purchase_today():
    data = fixture()
    data['orders'][0].update(qty=4, due='2026-12-20')
    data['lots'] = []
    data['inbound'] = [dict(uid='I', po='PO', component='C', qty=10,
                            eta='2026-12-15', delay=0, unitCost=2)]
    data['allocations'] = [dict(lineId='O-1', baskets=4, day='2026-12-21')]
    result = buying_decisions(data, '2026-12-14', '2027-01-31')[0]
    assert result['lines'][0]['needed'] == 8
    assert result['lines'][0]['unneeded'] == 2


def test_forecast_clips_expansion_to_requested_days(monkeypatch):
    data = fixture()
    data['orders'] = []
    data['forecast'] = [dict(uid='LONG', basket='P', location='LOC-WARE-001',
                             start='2020-01-01', days=1000000, qty=1000000)]
    calls = 0
    original = packdemand.timedelta

    def counted_delta(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(packdemand, 'timedelta', counted_delta)
    rows = packdemand.expand(data, '2026-12-11', '2026-12-17')
    assert len(rows) == 7 and sum(r['qty'] for r in rows) == 7
    assert calls <= 8


def test_forecast_order_index_avoids_bucket_times_order_scans(monkeypatch):
    data = fixture()
    data['orders'] = [dict(data['orders'][0], uid=f'O-{i}', qty=1) for i in range(500)]
    data['forecast'] = [dict(uid=f'F-{i}', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=7, qty=501) for i in range(50)]
    calls = 0
    original = packdemand.day

    def counted_day(value):
        nonlocal calls
        calls += 1
        return original(value)

    monkeypatch.setattr(packdemand, 'day', counted_day)
    rows = packdemand.expand(data, '2026-12-11', '2026-12-17')
    assert sum(r['qty'] for r in rows if r['source'] == 'forecast') == pytest.approx(50)
    assert calls <= 2 * len(data['orders']) + len(data['forecast']) + 2


def test_available_stock_is_summed_once_per_pool_not_per_order(monkeypatch):
    data = fixture()
    data['orders'] = [dict(data['orders'][0], uid=f'O-{i}', orderId=f'O-{i}', qty=1, due='2026-12-11')
                      for i in range(1000)]
    data['lots'] = [dict(data['lots'][0], uid=f'L-{i}', quantity=2) for i in range(1000)]
    count = 0

    def counted_sum(items):
        nonlocal count
        total = 0
        for value in items:
            count += 1
            total += value
        return total

    monkeypatch.setattr(packplan, 'sum', counted_sum, raising=False)
    result = allocate(data, '2026-12-11', 0)
    assert sum(result['packed'].values()) == 1000
    assert len(result['picks']) == 1000
    assert count <= 1000


@pytest.mark.parametrize('field', ['unitValue', 'orderValue'])
@pytest.mark.parametrize('value', [float('nan'), float('inf'), -1])
def test_invalid_order_values_never_reach_json(field, value):
    data = fixture()
    data['orders'][0][field] = value
    with pytest.raises(ValueError, match=field):
        plan(data, '2026-12-11', with_options=False)


@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf'), 1e300])
def test_invalid_inbound_delay_is_a_validation_error(value):
    data = fixture()
    data['inbound'] = [dict(uid='I', po='PO', component='C', qty=1,
                            eta='2026-12-15', delay=value)]
    with pytest.raises(ValueError, match='[Ii]nbound'):
        allocate(data, '2026-12-11', 7)


@pytest.mark.parametrize('field', ['unitCosts', 'basketValues', 'assumptions'])
def test_nonfinite_costs_and_assumptions_fail_validation(field):
    data = fixture()
    data[field] = {'handlingPerUnit' if field == 'assumptions' else 'C': float('nan')}
    with pytest.raises(ValueError, match=field):
        allocate(data, '2026-12-11', 7)


def test_forecast_cannot_share_a_real_order_identifier():
    data = fixture()
    data['orders'][0].update(uid='FC-COLLISION-2026-12-11', due='2026-12-11')
    data['forecast'] = [dict(uid='COLLISION', basket='OTHER', location='LOC-WARE-001',
                             start='2026-12-11', days=1, qty=10)]
    with pytest.raises(ValueError, match='Duplicate expanded demand'):
        allocate(data, '2026-12-11', 0)


@pytest.mark.parametrize('days', [1.5, True, float('inf'), float('nan'), 1e300])
def test_invalid_forecast_duration_is_a_validation_error(days):
    data = fixture()
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=days, qty=10)]
    with pytest.raises(ValueError, match='Forecast bucket'):
        allocate(data, '2026-12-11', 7)


def test_date_overflow_is_a_validation_error():
    with pytest.raises(ValueError, match='date range'):
        allocate(fixture(), '9999-12-31', 7)


def test_finite_input_with_overflowing_sales_value_is_rejected():
    data = fixture()
    data['orders'][0]['unitValue'] = 1e308
    with pytest.raises(ValueError, match='Monetary value'):
        plan(data, '2026-12-11', with_options=False)


def test_tiny_bom_does_not_create_stock_from_rounding_tolerance():
    data = fixture()
    data['bom'][0]['qty'] = 1e-10
    data['lots'] = []
    result = allocate(data, '2026-12-11', 7)
    assert result['packed'] == {'O-1': 0}
    assert result['picks'] == []
    assert plan(data, '2026-12-11', with_options=False)['blockers'][0]['componentId'] == 'C'


def test_tiny_bom_consumes_all_required_lots():
    data = fixture()
    data['bom'][0]['qty'] = 1e-10
    data['orders'][0]['qty'] = 1
    data['lots'][0]['quantity'] = 5e-11
    data['lots'].append(dict(data['lots'][0], uid='OTHER'))
    result = allocate(data, '2026-12-11', 7)
    assert result['packed'] == {'O-1': 1}
    assert len(result['picks']) == 2
    assert sum(r['qty'] for r in result['picks']) == 1e-10
    assert all(qty == 0 for qty in result['stock'].values())


def test_tiny_fractional_forecast_is_not_silently_discarded():
    data = fixture()
    data['orders'] = []
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-11', days=1, qty=1e-10)]
    result = allocate(data, '2026-12-11', 0)
    assert sum(result['packed'].values()) == 1e-10


def test_combined_finite_stock_cannot_overflow_json():
    data = fixture()
    data['lots'][0]['quantity'] = 1e308
    data['lots'].append(dict(data['lots'][0], uid='OTHER'))
    with pytest.raises(ValueError, match='Available stock'):
        allocate(data, '2026-12-11', 7)


def test_combined_finite_bom_cannot_overflow_capacity():
    data = fixture()
    data['bom'][0]['qty'] = 1e308
    data['bom'].append(dict(data['bom'][0]))
    with pytest.raises(ValueError, match='Combined BOM'):
        allocate(data, '2026-12-11', 7)


def test_shared_option_evaluation_is_cached_only_within_one_plan(monkeypatch):
    data = fixture()
    data['lots'] = []
    data['bom'] = [dict(basket='P', component=f'C-{i}', qty=1) for i in range(10)]
    before = deepcopy(data)
    calls = []
    original_allocate, original_options = packplan.allocate, packplan.options

    def counted_allocate(snapshot, start, horizon):
        calls.append(bool(snapshot.get('dailyProjection')))
        return original_allocate(snapshot, start, horizon)

    monkeypatch.setattr(packplan, 'allocate', counted_allocate)
    cached = plan(data, '2026-12-11')
    assert len(cached['blockers']) == 10
    assert calls.count(False) == 3  # baseline plus two distinct sequence actions
    assert calls.count(True) == 3  # separate complete-horizon baseline and actions
    assert data == before
    calls.clear()
    assert plan(data, '2026-12-11') == cached
    assert calls.count(False) == 3  # no state survives the preceding plan

    def uncached_options(snapshot, *args, **kwargs):
        return original_options(dict(snapshot, _optionCache={}), *args, **kwargs)

    monkeypatch.setattr(packplan, 'options', uncached_options)
    calls.clear()
    assert plan(data, '2026-12-11') == cached
    assert calls.count(False) == 21
    assert data == before
