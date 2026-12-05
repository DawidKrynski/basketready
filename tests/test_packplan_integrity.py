"""Physical feasibility across native alternate recipes and warehouse locations."""
from copy import deepcopy
from datetime import date

import pytest

from test_packplan import fixture
from basketready.packplan import allocate, apply_action, plan, public_plan, recipes
from basketready.packpresentation import decision_page
from basketready.packprojection import buying_decisions, projection, rank_decisions
from basketready.packservice import graph, with_humidity


def alternate_case(quantity=3):
    data = fixture()
    data['orders'][0]['due'] = '2026-12-11'
    data['lots'][0]['quantity'] = 0
    data['bom'].append(dict(basket='P', component='X', qty=quantity,
                            alternate=True, substituteFor='C'))
    data['lots'].append(dict(data['lots'][0], uid='LX', component='X', quantity=8))
    return data


def substitute(data):
    return apply_action(data, dict(kind='substitute', component='C', replacement='X',
                                   baskets=['P']), '2026-12-11')


@pytest.mark.parametrize('quantity,packed,used', [(1, 4, 4), (3, 2, 6), (.5, 4, 2)])
def test_native_alternate_uses_its_own_quantity(quantity, packed, used):
    data = alternate_case(quantity)
    before = deepcopy(data)
    assert allocate(data, '2026-12-11', 0)['packed']['O-1'] == 0
    allocation = allocate(substitute(data), '2026-12-11', 0)
    assert allocation['packed']['O-1'] == packed
    assert sum(row['qty'] for row in allocation['picks']) == used
    assert allocation['stock']['LX'] == 8 - used
    assert data == before


def test_alternate_merges_with_existing_component_without_losing_either_ratio():
    data = alternate_case(3)
    data['bom'].append(dict(basket='P', component='X', qty=1))
    allocation = allocate(substitute(data), '2026-12-11', 0)
    assert allocation['packed']['O-1'] == 2
    assert sum(row['qty'] for row in allocation['picks']) == 8


def test_alternate_option_cost_and_recovery_use_replacement_units():
    data = alternate_case(3)
    result = plan(data, '2026-12-11')
    option = next(option for option in result['blockers'][0]['options']
                  if option['_action']['kind'] == 'substitute')
    assert option['savedBaskets'] == 2
    assert option['savedValue'] == 20
    assert option['costImpact'] == 1.2


def test_substitution_ratio_is_shared_by_waste_and_buying_projections():
    data = substitute(alternate_case(3))
    data['orders'][0].update(qty=2, due='2026-12-11')
    data['lots'][1].update(quantity=8, expiry='2027-01-03')
    data['unitCosts'] = {'X': 5}
    assert projection(data, '2026-12-11', '2027-01-31')['value'] == 10
    data['lots'][1]['quantity'] = 0
    data['inbound'] = [dict(uid='I', po='PO', component='X', qty=8,
                            eta='2026-12-11', unitCost=5)]
    buying = buying_decisions(data, '2026-12-11', '2027-01-31')[0]
    assert buying['lines'][0]['needed'] == 6
    assert buying['unneededValue'] == 10


def test_remote_surplus_cannot_hide_a_local_component_shortage():
    data = fixture()
    data['lots'][0].update(quantity=100, location='REMOTE')
    result = plan(data, '2026-12-11', with_options=False)
    assert result['totals']['basketsPackableNow'] == 0
    assert result['blockers'][0]['componentId'] == 'C'
    assert result['blockers'][0]['locationIds'] == ['LOC-WARE-001']
    assert result['blockers'][0]['valueAtRisk'] == 40
    component = result['baskets'][0]['components'][0]
    assert component['eligibleNow'] == 0
    assert component['locationIds'] == ['LOC-WARE-001']


def test_blocker_exposure_contains_only_locations_short_of_that_component():
    data = fixture()
    data['lots'][0].update(quantity=100, location='REMOTE')
    data['orders'].append(dict(data['orders'][0], uid='R-1', orderId='R', location='REMOTE'))
    data['bom'].append(dict(basket='P', component='MISSING', qty=1))
    result = plan(data, '2026-12-11', with_options=False)
    shortages = {row['componentId']: row for row in result['blockers']}
    assert shortages['C']['affectedOrders'] == 1
    assert shortages['C']['valueAtRisk'] == 40
    assert shortages['C']['locationIds'] == ['LOC-WARE-001']
    assert shortages['MISSING']['affectedOrders'] == 2
    assert shortages['MISSING']['locationIds'] == ['LOC-WARE-001', 'REMOTE']


def test_remote_holds_and_inbound_do_not_create_local_recovery_actions():
    data = fixture()
    data['lots'][0].update(quantity=100, location='REMOTE',
                           holds=[{'from': '2026-12-11', 'issueUid': 'REMOTE-HUMIDITY'}])
    data['inbound'] = [dict(uid='I', po='REMOTE-PO', component='C', qty=100,
                            eta='2026-12-30', location='REMOTE')]
    result = with_humidity(data, plan(data, '2026-12-11'))
    assert [row['type'] for row in result['blockers']] == ['shortage']
    blocker = result['blockers'][0]
    assert blocker['reason'] == 'component-shortage'
    assert all(option['_action']['kind'] == 'resequence' for option in blocker['options'])
    assert result['baskets'][0]['components'][0]['inboundInHorizon'] == 0


def test_local_stock_and_inbound_still_explain_and_recover_shortages():
    data = fixture()
    data['lots'][0].update(quantity=100, location='REMOTE')
    data['inbound'] = [dict(uid='I', po='LOCAL-PO', component='C', qty=8,
                            eta='2026-12-30', location='LOC-WARE-001')]
    data['assumptions'] = {'expediteFixed': 1, 'expeditePerUnit': 0}
    result = plan(data, '2026-12-11')
    blocker = result['blockers'][0]
    assert blocker['reason'] == 'late-inbound'
    recommendation = next(option for option in blocker['options'] if option['recommended'])
    assert recommendation['_action'] == {'kind': 'expedite', 'po': 'LOCAL-PO'}
    assert recommendation['savedBaskets'] == 4


def test_humidity_what_if_preserves_an_already_approved_alternate_ratio():
    data = substitute(alternate_case(3))
    data['lots'][1]['holds'] = [{'from': '2026-12-11', 'issueUid': 'H'}]
    result = with_humidity(data, plan(data, '2026-12-11'))
    blocker = next(row for row in result['blockers'] if row['issueUid'] == 'H')
    release = next(option for option in blocker['options'] if option['_action']['kind'] == 'release')
    assert release['savedBaskets'] == 2
    assert release['savedValue'] == 20


def test_recipe_order_does_not_change_substitution_or_duplicate_shared_requirements():
    data = alternate_case(3)
    data['bom'].append(dict(basket='P', component='X', qty=1))
    changed = substitute(data)
    reversed_rows = dict(changed, bom=list(reversed(changed['bom'])))
    assert recipes(changed) == recipes(reversed_rows)
    assert allocate(changed, date(2026, 12, 11), 0)['packed'] == \
        allocate(reversed_rows, date(2026, 12, 11), 0)['packed']


@pytest.mark.parametrize('hold', [
    {'from': '2026-12-01', 'to': '2026-12-10', 'issueUid': 'H'},
    {'from': '2026-12-19', 'issueUid': 'H'},
])
def test_humidity_issues_outside_the_plan_horizon_are_not_attached(hold):
    data = fixture()
    data['lots'][0]['holds'] = [hold]
    result = with_humidity(data, plan(data, '2026-12-11'))
    assert len(result['blockers']) == 1
    assert result['blockers'][0]['type'] == 'shortage'
    assert result['blockers'][0]['reason'] == 'component-shortage'


def test_shared_humidity_issue_releases_only_stock_in_affected_locations():
    data = fixture()
    data['lots'][0].update(quantity=2, holds=[{'from': '2026-12-11', 'issueUid': 'H'}])
    data['lots'].append(dict(data['lots'][0], uid='REMOTE-LOT', quantity=100, location='REMOTE'))
    result = with_humidity(data, plan(data, '2026-12-11'))
    blocker = next(row for row in result['blockers'] if row['issueUid'] == 'H')
    release = next(option for option in blocker['options'] if option['_action']['kind'] == 'release')
    assert release['_action']['lots'] == ['L']
    assert release['savedBaskets'] == 1
    assert release['costImpact'] == .04


def test_forecast_demand_keeps_its_warehouse_when_diagnosing_a_shortage():
    data = fixture()
    data['orders'] = []
    data['lots'][0].update(quantity=100, location='REMOTE')
    data['forecast'] = [dict(uid='F', basket='P', location='LOCAL',
                             start='2026-12-11', days=1, qty=4)]
    result = plan(data, '2026-12-11', with_options=False)
    assert result['totals']['basketsPackableNow'] == 0
    assert result['blockers'][0]['locationIds'] == ['LOCAL']
    assert result['_allocation']['remainingByLocation'] == {'C': {'REMOTE': 100}}


def test_dependency_graph_excludes_remote_receipts_and_unrelated_remote_orders():
    data = fixture()
    data['lots'][0].update(quantity=100, location='REMOTE')
    data['orders'].append(dict(data['orders'][0], uid='R-1', orderId='R', location='REMOTE'))
    data['bom'].append(dict(basket='P', component='MISSING', qty=1))
    data['inbound'] = [dict(uid=location, po=location, shipmentId=location, component='C',
                            qty=8, eta='2026-12-30', location=location)
                        for location in ('LOC-WARE-001', 'REMOTE')]
    result = plan(data, '2026-12-11', with_options=False)
    network = graph(data, result, 'C', '')
    nodes = {row['id']: row for row in network['nodes']}
    assert 'shipment:LOC-WARE-001' in nodes
    assert 'shipment:REMOTE' not in nodes
    assert 'order:R' not in nodes
    assert nodes['order:O']['value'] == network['valueAtRisk'] == 40
    blocker = next(row for row in result['blockers'] if row['componentId'] == 'C')
    assert [row['orderId'] for row in blocker['affectedOrderList']] == ['O']


def test_humidity_exposure_uses_event_locations_within_a_multi_location_shortage():
    data = fixture()
    data['lots'][0].update(holds=[{'from': '2026-12-11', 'issueUid': 'H'}])
    data['orders'].append(dict(data['orders'][0], uid='R-1', orderId='R', location='REMOTE'))
    result = with_humidity(data, plan(data, '2026-12-11'))
    shortage = next(row for row in result['blockers'] if row['type'] == 'shortage')
    assert shortage['locationIds'] == ['LOC-WARE-001', 'REMOTE']
    humidity = next(row for row in result['blockers'] if row['issueUid'] == 'H')
    assert humidity['locationIds'] == ['LOC-WARE-001']
    assert humidity['valueAtRisk'] == 40
    assert [row['orderId'] for row in humidity['affectedOrderList']] == ['O']


def test_shared_humidity_event_preserves_all_affected_locations_on_merge():
    data = fixture()
    data['lots'][0].update(holds=[{'from': '2026-12-11', 'issueUid': 'H'}])
    data['lots'].append(dict(data['lots'][0], uid='REMOTE-LOT', component='X', location='REMOTE'))
    data['orders'].append(dict(data['orders'][0], uid='R-1', orderId='R', basket='Q', location='REMOTE'))
    data['bom'].append(dict(basket='Q', component='X', qty=1))
    result = with_humidity(data, plan(data, '2026-12-11'))
    humidity = next(row for row in result['blockers'] if row['issueUid'] == 'H')
    assert humidity['relatedComponentIds'] == ['C', 'X']
    assert humidity['locationIds'] == ['LOC-WARE-001', 'REMOTE']
    assert humidity['affectedOrders'] == 2
    assert humidity['valueAtRisk'] == 80


def test_shared_expedite_decision_keeps_the_union_of_affected_locations():
    data = fixture()
    data['lots'] = []
    data['orders'][0].update(unitValue=100, orderValue=400)
    data['orders'].append(dict(data['orders'][0], uid='R-1', orderId='R', basket='Q', location='REMOTE'))
    data['bom'].append(dict(basket='Q', component='X', qty=1))
    data['inbound'] = [dict(uid=component, po='PO', component=component, qty=8,
                            eta='2026-12-30', location=location)
                        for component, location in [('C', 'LOC-WARE-001'), ('X', 'REMOTE')]]
    result = plan(data, '2026-12-11')
    rows = rank_decisions(data, result['blockers'], '2026-12-11')
    assert len(rows) == 1
    assert rows[0]['locationIds'] == ['LOC-WARE-001', 'REMOTE']
    assert rows[0]['componentLocations'] == {'C': ['LOC-WARE-001'], 'X': ['REMOTE']}
    assert rows[0]['_affectedLineIds'] == ['O-1', 'R-1']
    assert rows[0]['affectedOrders'] == 2
    assert rows[0]['valueAtRisk'] == 800


def test_shared_expedite_preserves_exact_exposure_beyond_detail_limit():
    data = fixture()
    data['lots'] = []
    data['orders'] = [dict(data['orders'][0], uid=f'L-{i:02}',
                           orderId='SAME' if i < 2 else f'O-{i:02}',
                           qty=1, unitValue=1000, orderValue=1000)
                      for i in range(52)]
    data['bom'].append(dict(basket='P', component='X', qty=1))
    data['inbound'] = [dict(uid=component, po='PO', component=component,
                            qty=104, eta='2026-12-30') for component in ('C', 'X')]
    result = plan(data, '2026-12-11')
    rows = rank_decisions(data, result['blockers'], '2026-12-11')
    assert len(rows) == 1
    blocker = rows[0]
    assert blocker['valueAtRisk'] == 52000
    assert blocker['affectedOrders'] == 51
    assert blocker['_affectedLineIds'] == [f'L-{i:02}' for i in range(52)]
    assert len(blocker['affectedOrderList']) == 50
    assert [r['lineId'] for r in blocker['affectedOrderList'][:2]] == ['L-00', 'L-01']
    result.update(decisions=rows, blockers=rows, decisionCounts={'total': 1})
    for response in (public_plan(result), decision_page(result)):
        assert '_affectedLines' not in response['decisions'][0]
        assert '_affectedLineIds' not in response['decisions'][0]
    assert len(blocker['_affectedLines']) == 52


def test_previous_planning_cache_is_recomputed_after_exposure_contract_change(monkeypatch):
    import json
    from basketready import packservice

    data = fixture()
    cached = plan(data, '2026-12-11')
    # Frozen version-6 fingerprint for this fixture before the exposure fix.
    cached.update(planVersion='3fbeca319456fb2d8904e439', oldExposure=True)
    saved = []
    monkeypatch.setattr(packservice, 'query', lambda *args: [(json.dumps(cached),)])
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: saved.append((args, kwargs)))
    result = packservice.evaluated(data, '2026-12-11', 7)
    assert 'oldExposure' not in result
    assert result['planVersion'] != cached['planVersion']
    assert len(saved) == 1
    assert saved[0][0] == ('BasketReady.Data.Scenario', 'plan-2026-12-11-7')


def test_filtered_inventory_limits_every_auxiliary_query_to_the_product(monkeypatch):
    import sqlite3
    from basketready import packdata

    connection = sqlite3.connect(':memory:')
    connection.executescript('''
        ATTACH DATABASE ':memory:' AS SC_Data;
        CREATE TABLE SC_Data.ProductInventory (
            uid TEXT, productId TEXT, quantity REAL, quantityReserved REAL,
            expirationDate TEXT, lotNumber TEXT, siteLocationId TEXT);
        CREATE TABLE SC_Data.PackLotZone (lotUid TEXT, zone TEXT);
        CREATE TABLE SC_Data.PackComponent (productId TEXT, humiditySensitive INTEGER);
        CREATE TABLE SC_Data.HumidityDay (
            uid TEXT, locationId TEXT, day TEXT, maxHumidityPct REAL, threshold REAL);
        CREATE TABLE SC_Data.Issue (impactedObjectId TEXT, uid TEXT, triggerObjectId TEXT);
        CREATE TABLE SC_Data.PackDisposition (lotUid TEXT, quantity REAL);
        INSERT INTO SC_Data.ProductInventory VALUES
            ('L1', 'C', 10, 2, '2027-02-01', 'B1', 'WARE'),
            ('L2', 'C', 12, 0, '2027-02-01', 'B2', 'WARE'),
            ('LX', 'X', 20, 0, '2027-02-01', 'BX', 'REMOTE');
        INSERT INTO SC_Data.PackLotZone VALUES ('L2', 'dry room'), ('LX', 'dock');
        INSERT INTO SC_Data.PackComponent VALUES ('C', 1), ('X', 0);
        INSERT INTO SC_Data.HumidityDay VALUES
            ('H1', 'WARE', '2026-12-11', 80, 70), ('H2', 'REMOTE', '2026-12-12', 80, 70);
        INSERT INTO SC_Data.Issue VALUES
            ('H1', 'I1', 'BR_HumidityHigh'), ('H2', 'I2', 'BR_HumidityHigh');
        INSERT INTO SC_Data.PackDisposition VALUES ('L1', 1), ('L1', 2), ('LX', 5);
    ''')
    calls = []

    def query(sql, *args):
        rows = list(connection.execute(sql, args))
        calls.append((sql, args, rows))
        return rows

    monkeypatch.setattr(packdata, 'query', query)
    try:
        lots = packdata.inventory('C')
        assert len(calls) == 6
        assert all(args == ('C',) for _, args, _ in calls)
        assert [len(rows) for _, _, rows in calls] == [2, 2, 1, 1, 1, 1]
        assert [lot['uid'] for lot in lots] == ['L1', 'L2']
        assert lots[0]['quantity'] == 7
        assert lots[0]['holds'] == [{'from': '2026-12-11', 'issueUid': 'I1'}]
        assert lots[1]['holds'] == []
        calls.clear()
        assert lots == [lot for lot in packdata.inventory() if lot['component'] == 'C']
        calls.clear()
        assert packdata.inventory("unknown' OR 1=1 --") == []
        assert len(calls) == 1
        assert calls[0][1] == ("unknown' OR 1=1 --",)
    finally:
        connection.close()
