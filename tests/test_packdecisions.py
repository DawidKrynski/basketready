from copy import deepcopy
from test_packplan import fixture
from basketready.packplan import plan, public_plan
from basketready.packprojection import enrich, rank_decisions
from basketready.packpresentation import display, decision_page


def test_same_po_shortages_are_one_action_without_doubled_benefit():
    d = fixture()
    d['lots'] = []
    d['orders'][0].update(unitValue=100, orderValue=400)
    d['bom'].append(dict(basket='P', component='X', qty=1))
    d['inbound'] = [dict(uid='I', po='PO', component='C', qty=8, eta='2026-12-30'),
                    dict(uid='IX', po='PO', component='X', qty=4, eta='2026-12-30')]
    p = plan(d, '2026-12-14')
    assert len(p['blockers']) == 2
    options = [next(o for o in b['options'] if o['recommended']) for b in p['blockers']]
    rows = rank_decisions(d, p['blockers'], '2026-12-14')
    assert len(rows) == 1 and rows[0]['relatedComponentIds'] == ['C','X']
    assert rows[0]['netValue'] == options[0]['savedValue'] - options[0]['costImpact']
    assert len([o for o in rows[0]['options'] if o['recommended']]) == 1
    assert rows[0]['why'] and '400.00' in rows[0]['why']


def test_headline_exposures_do_not_add_inventory_purchase_and_sales():
    d = fixture()
    d['lots'][0].update(quantity=10, expiry='2026-12-20')
    d['unitCosts'] = {'C':3}
    d['inbound'] = [dict(uid='I', po='PO', component='C', qty=20, unitCost=3, eta='2026-12-30')]
    d['assumptions'] = {'inboundShelfDays':30}
    p = enrich(d, plan(d, '2026-12-14'))
    assert p['headline']['wasteValue'] == 30  # on hand only
    assert p['waste']['value'] > 30  # inbound losses explicitly outside headline waste
    assert p['headline']['unneededPoValue'] == 36
    assert p['headline']['valueAtRisk'] == 40  # late real order, no added inventory cost


def test_quantity_display_expected_values_and_cents_leave_inputs_unchanged():
    raw = {'basketsPacked':12.3, 'valueLost':10.123456, 'unitCost':1.2345, 'units':3.7}
    before = deepcopy(raw)
    assert display(raw) == {'basketsPacked':12, 'expectedBasketsPacked':12.3, 'valueLost':10.12,
                            'unitCost':1.23, 'units':4, 'expectedUnits':3.7}
    assert raw == before


def test_rank_materiality_top_ten_and_pages_cover_all_decisions_once():
    template = dict(issueUid='B', type='waste', title='Waste', componentId='C', options=[
        dict(option='A', name='Recover', _action={'kind':'none'}, recommended=True,
             savedValue=1000, costImpact=0, movedUnits=100, savedBaskets=0)])
    rows = []
    for i in range(15):
        b = deepcopy(template); b['issueUid'] = str(i); b['options'][0]['savedValue'] = i*100
        rows.append(b)
    rows = rank_decisions(fixture(), rows, '2026-12-14')
    assert len(rows) == 12 and rows[0]['netValue'] == 1400 and rows[-1]['netValue'] == 300
    assert [b['rank'] for b in rows] == list(range(1,13))
    result = dict(decisions=rows, blockers=rows, decisionCounts={'waste':12,'total':12},
                  snapshotDate='2026-12-11', planDate='2026-12-14', planVersion='v')
    public = public_plan(result)
    assert len(public['decisions']) == 10 and public['blockers'] == public['decisions']
    first, second = decision_page(result), decision_page(result, offset=10)
    assert first['nextOffset'] == 10 and second['nextOffset'] is None
    assert [b['rank'] for b in first['decisions']+second['decisions']] == list(range(1,13))
    assert '_action' not in first['decisions'][0]['options'][0]


def test_recommended_simulation_preserves_forecast_and_real_baskets_after_waste_and_buying():
    from basketready.simulation import simulate
    d = fixture()
    d['orders'][0].update(qty=2, due='2026-12-16', unitValue=100, orderValue=200)
    d['lots'][0].update(quantity=30, expiry='2027-01-09')
    d['bom'].append(dict(basket='P', component='X', qty=1))
    d['inbound'] = [dict(uid='IX', lineId='LX', po='POX', component='X', qty=10, unitCost=2, eta='2026-12-20'),
                    dict(uid='IC', lineId='LC', po='POC', component='C', qty=20, unitCost=3, eta='2026-12-18')]
    d['unitCosts'] = {'C':3,'X':2}
    d['basketValues'] = {'P':100}
    d['forecast'] = [dict(uid='F',basket='P',location='LOC-WARE-001',start='2026-12-14',days=14,qty=12)]
    d['assumptions'] = {'decisionMateriality':0, 'expediteFixed':1, 'expeditePerUnit':0}
    none = simulate(d, '2026-12-14', '2026-12-27', 'none')
    yes = simulate(d, '2026-12-14', '2026-12-27', 'recommended')
    assert yes['totals']['basketsPacked'] + 1e-7 >= none['totals']['basketsPacked']
    assert yes['totals']['wasteValue'] < none['totals']['wasteValue']


def test_late_demand_is_carried_forward_before_cancelling_a_po():
    from basketready.packprojection import buying_decisions
    d = fixture()
    d['lots'] = []
    d['inbound'] = [dict(uid='I',po='PO',component='C',qty=10,eta='2026-12-20',unitCost=3)]
    b = buying_decisions(d, '2026-12-14', '2027-01-31')[0]
    assert b['lines'][0]['needed'] == 8
    assert b['unneededValue'] == 6


def test_native_completed_workflow_requires_matching_analysis_and_action(monkeypatch):
    from types import SimpleNamespace
    from basketready import packservice
    issue = SimpleNamespace(status='closed', resolutionType='bpl', _Id=lambda:1)
    row = [42, 'B', 'workflowAction', '790']
    monkeypatch.setattr(packservice, 'open_record', lambda *a:issue)
    monkeypatch.setattr(packservice, 'query', lambda sql,*a:[[1,issue.status,issue.resolutionType]] if 'SELECT ID,status' in sql else [row])
    assert packservice.completed_workflow('I', 'B', '42')
    assert not packservice.completed_workflow('I', 'A', '42')
    assert not packservice.completed_workflow('I', 'B', '41')
    issue.resolutionType = 'manual'
    assert not packservice.completed_workflow('I', 'B', '42')
    issue.resolutionType = 'bpl'
    row[3] = ''
    assert not packservice.completed_workflow('I', 'B', '42')


def test_native_acknowledgement_handles_synchronizer_race_without_hiding_other_errors(monkeypatch):
    import sys
    from types import SimpleNamespace
    from basketready import packservice
    checks = iter([False, True])
    monkeypatch.setattr(packservice, 'completed_workflow', lambda *a,**kw:next(checks))
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda c:SimpleNamespace(WorkflowActionStatus=lambda *a:'already closed')))
    monkeypatch.setattr(packservice, 'open_record', lambda *a:SimpleNamespace(_Reload=lambda:1))
    def fail(status):
        if status != 1:
            raise RuntimeError(status)
    monkeypatch.setattr(packservice, 'checked', fail)
    packservice.acknowledge_workflow('I', 'B', '42')
    monkeypatch.setattr(packservice, 'completed_workflow', lambda *a,**kw:False)
    import pytest
    ticks = iter([0, 4])
    import time
    monkeypatch.setattr(time, 'monotonic', lambda:next(ticks))
    monkeypatch.setattr(packservice, 'query', lambda *a:[['closed','manual']])
    with pytest.raises(RuntimeError, match='timed out'):
        packservice.acknowledge_workflow('I', 'B', '42')


def test_native_status_fallback_only_completes_verified_triggered_workflow(monkeypatch):
    import sys
    from types import SimpleNamespace
    from basketready import packservice
    saved = []
    issue = SimpleNamespace(status='workflow action triggered', _Reload=lambda:1,
                            _Save=lambda:saved.append(issue.status) or 1)
    monkeypatch.setattr(packservice, 'completed_workflow', lambda *a,**kw:kw.get('triggered', False))
    monkeypatch.setattr(packservice, 'open_record', lambda *a:issue)
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda c:SimpleNamespace(WorkflowActionStatus=lambda *a:'refused')))
    def check(status):
        if status != 1:
            raise RuntimeError('Issue is not in Workflow action triggered status')
    monkeypatch.setattr(packservice, 'checked', check)
    packservice.acknowledge_workflow('I', 'B', '42')
    assert saved == ['closed'] and issue.resolutionType == 'bpl'


def multi_location_decision():
    data = fixture()
    lot = data['lots'][0]
    data['lots'] = [dict(lot, uid='remote-C', quantity=100, location='REMOTE'),
                    dict(lot, uid='local-Z', component='Z', quantity=100)]
    data['bom'] += [dict(basket='P', component='Z', qty=1),
                    dict(basket='Q', component='X', qty=1)]
    data['orders'][0].update(unitValue=100, orderValue=400)
    data['orders'] += [dict(data['orders'][0], uid='R-1', orderId='R', basket='Q', location='REMOTE'),
                       dict(data['orders'][0], uid='EXTRA', orderId='EXTRA', location='REMOTE')]
    data['inbound'] = [
        dict(uid='IC', po='PO', shipmentId='SC', component='C', qty=8, eta='2026-12-30'),
        dict(uid='IX', po='PO', shipmentId='SX', component='X', qty=4, eta='2026-12-30', location='REMOTE'),
        dict(uid='extra', po='EXTRA', shipmentId='UNRELATED', component='C', qty=50,
             eta='2026-12-30', location='REMOTE')]
    result = plan(data, '2026-12-11')
    result['blockers'] = rank_decisions(data, result['blockers'], '2026-12-11')
    return data, result


def test_merged_graph_preserves_component_locations_and_exact_order_lines():
    from basketready.packservice import graph
    data, result = multi_location_decision()
    network = graph(data, result, '', result['blockers'][0]['issueUid'])
    nodes = {row['id']: row for row in network['nodes']}
    assert 'order:EXTRA' not in nodes
    assert 'shipment:UNRELATED' not in nodes
    assert {'C', 'X', 'shipment:SC', 'shipment:SX'} <= nodes.keys()
    assert nodes['C']['value'] == nodes['X']['value'] == 400
    assert nodes['P']['value'] == nodes['Q']['value'] == 400
    assert sum(row['value'] for row in nodes.values() if row['type'] == 'order') == 800
    assert network['valueAtRisk'] == 800
    required = {(edge['from'], edge['to']) for edge in network['edges'] if edge['label'] == 'required'}
    assert required == {('C', 'P'), ('X', 'Q')}


def test_graph_adds_all_relevant_lines_of_a_shared_shipment_once():
    from basketready.packservice import graph
    data, result = multi_location_decision()
    data['inbound'][1]['shipmentId'] = 'SC'
    data['inbound'].append(dict(data['inbound'][0], uid='IC-2', qty=3))
    result = plan(data, '2026-12-11')
    result['blockers'] = rank_decisions(data, result['blockers'], '2026-12-11')
    network = graph(data, result, '', result['blockers'][0]['issueUid'])
    shipments = [row for row in network['nodes'] if row['type'] == 'shipment']
    assert shipments == [dict(id='shipment:SC', type='shipment', label='SC', value=15)]
    edges = [edge for edge in network['edges'] if edge['label'] == 'inbound']
    assert {(edge['from'], edge['to']) for edge in edges} == {('shipment:SC', 'C'), ('shipment:SC', 'X')}
    assert len(edges) == 2


def test_humidity_graph_includes_every_held_component_without_crossing_locations():
    from basketready.packservice import graph, with_humidity
    data, _ = multi_location_decision()
    template = data['lots'][0]
    data['lots'] += [dict(template, uid='held-C', quantity=8, location='LOC-WARE-001',
                          holds=[{'from': '2026-12-11', 'issueUid': 'H'}]),
                     dict(template, uid='held-X', component='X', quantity=4, location='REMOTE',
                          holds=[{'from': '2026-12-11', 'issueUid': 'H'}])]
    result = with_humidity(data, plan(data, '2026-12-11'))
    humidity = next(row for row in result['blockers'] if row['issueUid'] == 'H')
    assert humidity['componentLocations'] == {'C': ['LOC-WARE-001'], 'X': ['REMOTE']}
    assert humidity['_affectedLineIds'] == ['O-1', 'R-1']
    network = graph(data, result, '', 'H')
    ids = {row['id'] for row in network['nodes']}
    assert {'C', 'X', 'order:O', 'order:R', 'shipment:SC', 'shipment:SX'} <= ids
    assert not {'order:EXTRA', 'shipment:UNRELATED'} & ids


def test_blocker_detail_hides_internal_line_index_without_mutation():
    from basketready.packservice import clean_blocker
    _, result = multi_location_decision()
    blocker = result['blockers'][0]
    public = clean_blocker(blocker)
    assert '_affectedLines' not in public
    assert '_affectedLineIds' not in public
    assert '_affectedLines' in blocker
    assert all('_action' not in option for option in public['options'])


def test_graph_lookup_accepts_every_component_of_a_merged_decision():
    from basketready.packservice import graph
    data, result = multi_location_decision()
    expected = graph(data, result, '', result['blockers'][0]['issueUid'])
    for component in ('C', 'X'):
        assert graph(data, result, component, '') == expected


def test_graph_explicit_issue_selector_cannot_match_an_unrelated_component():
    import pytest
    from basketready.packservice import APIError, graph
    data, result = multi_location_decision()
    with pytest.raises(APIError) as error:
        graph(data, result, 'C', 'UNKNOWN')
    assert error.value.status == 404


def test_forecast_contributes_to_shortfall_but_never_to_store_order_counts():
    from basketready.packservice import with_humidity
    data = fixture()
    data['lots'][0]['holds'] = [{'from': '2026-12-11', 'issueUid': 'H1'},
                               {'from': '2026-12-12', 'issueUid': 'H2'}]
    data['orders'].append(dict(data['orders'][0], uid='D', orderId='DEMAND', source='forecast', qty=6))
    result = with_humidity(data, plan(data, '2026-12-11'))
    assert {b['alertDate'] for b in result['blockers'] if b['type'] == 'humidity'} == {'2026-12-11', '2026-12-12'}
    for blocker in result['blockers']:
        assert blocker['affectedOrders'] == 1
        assert [r['orderId'] for r in blocker['affectedOrderList']] == ['O']
        assert blocker['valueAtRisk'] == 100
