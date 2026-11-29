from copy import deepcopy
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready.packplan import allocate, plan, apply_action, version, public_plan


def fixture():
    return dict(names={'P':'Basket','C':'Cookie'}, orders=[dict(uid='O-1',orderId='O',basket='P',qty=4,
        unitValue=10,orderValue=40,due='2026-12-12')],
        bom=[dict(basket='P',component='C',qty=2,alternate=False)],
        lots=[dict(uid='L',component='C',quantity=5,reserved=0,expiry='2027-02-01',zone='dock',holds=[])],
        inbound=[], policies=[], allocations=[])


def test_whole_baskets_and_no_input_mutation():
    d=fixture(); before=deepcopy(d)
    p=plan(d,'2026-12-11')
    assert p['totals']['basketsPackableNow']==2
    assert p['totals']['valueAtRisk']==20
    assert sum(x['qty'] for x in p['_allocation']['picks'])==4
    assert d==before


def test_shared_component_is_not_double_counted_and_overdue_wins():
    d=fixture();d['orders'].append(dict(d['orders'][0],uid='X-1',orderId='X',due='2026-12-10',basket='Q'))
    d['bom'].append(dict(basket='Q',component='C',qty=1))
    a=allocate(d,'2026-12-11',7)
    assert a['packed']=={'X-1':4,'O-1':0}
    assert sum(r['qty'] for r in a['picks'])==4


@pytest.mark.parametrize('expiry,expected', [('2026-12-10',0),('2026-12-11',0),('2027-01-01',0),('2027-01-02',2),(None,0)])
def test_expiration_boundary(expiry,expected):
    d=fixture();d['lots'][0]['expiry']=expiry
    assert plan(d,'2026-12-11')['totals']['basketsPackableNow']==expected


def test_fefo_uses_timestamp_and_never_partial_bom():
    d=fixture();d['lots'] += [dict(d['lots'][0],uid='earlier',quantity=2,expiry='2027-01-05 05:00:00')]
    d['lots'][0]['expiry']='2027-01-05 07:00:00'
    d['orders'][0]['due']='2026-12-11'
    p=allocate(d,'2026-12-11',0)
    assert [r['lotUid'] for r in p['picks']]==['earlier','L']
    d['bom'].append(dict(basket='P',component='X',qty=1))
    assert not allocate(d,'2026-12-11',0)['picks']


def test_risk_adjusted_inbound_inclusive_horizon_and_overdue():
    d=fixture();d['lots']=[]
    d['inbound']=[dict(uid='I',po='PO',component='C',qty=8,eta='2026-12-15',delay=3)]
    assert plan(d,'2026-12-11',6)['totals']['basketsPackableInHorizon']==0
    assert plan(d,'2026-12-11',7)['totals']['basketsPackableInHorizon']==4
    d['inbound'][0]['delay']=-5
    assert plan(d,'2026-12-11',3)['totals']['basketsPackableInHorizon']==0


def test_expiring_lot_does_not_wait_for_missing_component():
    d=fixture();d['lots'][0]['expiry']='2027-01-02'
    d['bom'].append(dict(basket='P',component='X',qty=1))
    d['inbound']=[dict(uid='I',po='PO',component='X',qty=10,eta='2026-12-12',delay=0)]
    assert plan(d,'2026-12-11')['totals']['basketsPackableInHorizon']==0


def test_hold_and_release_have_honest_saved_value():
    d=fixture();d['lots'][0]['holds']=[{'from':'2026-12-10'}]
    p=plan(d,'2026-12-11')
    assert p['totals']['basketsPackableNow']==0
    assert p['blockers'][0]['type']=='shortage'
    opt=next(o for o in p['blockers'][0]['options'] if o['_action']['kind']=='release')
    assert opt['savedBaskets']==2 and opt['savedValue']==20 and opt['costImpact']==.1
    assert plan(apply_action(d,opt['_action'],'2026-12-11'),'2026-12-11')['totals']['valueAtRisk']==20


def test_future_hold_does_not_retroactively_block_today():
    d=fixture();d['lots'][0]['holds']=[{'from':'2026-12-14'}]
    assert plan(d,'2026-12-11')['totals']['basketsPackableNow']==2
    assert plan(d,'2026-12-14')['totals']['basketsPackableNow']==0


def test_reservations_credit_committed_baskets_without_double_use():
    d=fixture();d['lots'][0]['reserved']=4;d['allocations']=[dict(lineId='O-1',baskets=2,day='2026-12-11')]
    p=plan(d,'2026-12-11')
    assert p['totals']['basketsPackableNow']==2 and not p['_allocation']['picks']


def test_native_alternate_is_only_enabled_by_decision_and_shared_supply_is_conserved():
    d=fixture();d['bom'].append(dict(basket='P',component='X',qty=2,alternate=True,substituteFor='C'))
    d['lots'].append(dict(d['lots'][0],uid='LX',component='X',quantity=8))
    p=plan(d,'2026-12-11');o=next(o for o in p['blockers'][0]['options'] if o['_action']['kind']=='substitute')
    assert o['savedBaskets']==2
    assert plan(apply_action(d,o['_action'],'2026-12-11'),'2026-12-11')['totals']['basketsPackableNow']==4


def test_version_stable_order_and_changes_for_each_input():
    d=fixture();v=version(d,'2026-12-11',7)
    assert version(deepcopy(d),'2026-12-11',7)==v
    for field in ('reserved','quantity'):
        c=deepcopy(d);c['lots'][0][field]+=1
        assert version(c,'2026-12-11',7)!=v
    assert version(d,'2026-12-12',7)!=v
    assert version(d,'2026-12-11',8)!=v
    c=deepcopy(d);c['assumptions']={'handlingPerUnit':.5}
    assert version(c,'2026-12-11',7)!=v


def test_public_response_hides_internal_actions():
    p=public_plan(plan(fixture(),'2026-12-11'))
    assert '_allocation' not in p
    assert all('_action' not in o for b in p['blockers'] for o in b['options'])


def test_simulation_conserves_supply_and_is_deterministic():
    from basketready.simulation import simulate
    d=fixture();d['orders'][0]['due']='2026-12-12';d['lots'][0]['quantity']=4
    a=simulate(d,'2026-12-11','2026-12-24','none')
    assert a==simulate(d,'2026-12-11','2026-12-24','none')
    assert a['totals']['basketsPacked']==2
    assert a['totals']['ordersLate']==1 and a['totals']['valueLost']==40
    assert d['lots'][0]['quantity']==4


def test_simulation_receipt_is_consumed_once_and_recommendations_cost_money():
    from basketready.simulation import simulate
    d=fixture();d['lots']=[];d['orders'][0]['due']='2026-12-12'
    d['inbound']=[dict(uid='I',po='PO',component='C',qty=8,eta='2026-12-25',delay=0)]
    d['assumptions']={'expediteFixed':1,'expeditePerUnit':0,'decisionMateriality':0}
    none=simulate(d,'2026-12-11','2026-12-24','none')
    yes=simulate(d,'2026-12-11','2026-12-24','recommended')
    assert none['totals']['basketsPacked']==0
    assert yes['totals']['basketsPacked']==4
    assert yes['totals']['ordersShippedOnTime']==1
    assert yes['totals']['decisionCost']==1
    assert yes['totals']['netValue']==39


def test_completed_decision_receipt_changes_version_even_for_zero_effect_action():
    d=fixture();v=version(d,'2026-12-11',7)
    d['decisionVersions']=['BR-BLK-C-20261211-'+v]
    assert version(d,'2026-12-11',7)!=v


def test_alternate_merging_components_sums_both_requirements():
    d=fixture();d['lots'][0]['quantity']=0
    d['lots'].append(dict(d['lots'][0],uid='LX',component='X',quantity=8))
    d['bom'].append(dict(basket='P',component='X',qty=2))
    d=apply_action(d,dict(kind='substitute',component='C',replacement='X',baskets=['P']),'2026-12-11')
    a=allocate(d,'2026-12-11',7)
    assert a['packed']['O-1']==2
    assert sum(p['qty'] for p in a['picks'])==8


def test_resequence_reports_displaced_value_instead_of_inventing_savings():
    d=fixture();d['orders'].append(dict(d['orders'][0],uid='X-1',orderId='X',basket='Q',unitValue=11,orderValue=44))
    d['bom'].append(dict(basket='Q',component='C',qty=5))
    p=plan(d,'2026-12-11')
    for b in p['blockers']:
        assert max(o['savedValue']-o['costImpact'] for o in b['options'])==next(o['savedValue']-o['costImpact'] for o in b['options'] if o['recommended'])


def test_same_due_date_prefers_higher_order_value_with_stable_tie_break():
    d=fixture();d['orders'].append(dict(d['orders'][0],uid='X-1',orderId='X',orderValue=100))
    a=allocate(d,'2026-12-11',7)
    assert a['packed']=={'X-1':2,'O-1':0}


def test_blockers_cover_aggregate_remaining_demand_even_with_a_few_units_left():
    d=fixture();d['lots'][0]['quantity']=3
    d['bom'].append(dict(basket='P',component='X',qty=1))
    # No X means no basket can be packed; C is also short for all four baskets.
    p=plan(d,'2026-12-11')
    assert {b['componentId'] for b in p['blockers']}=={'C','X'}


def test_reused_humidity_issue_combines_components_without_double_counting_orders():
    from basketready.packservice import with_humidity
    d=fixture();d['lots'][0]['holds']=[{'from':'2026-12-11','issueUid':'H'}]
    d['lots'].append(dict(d['lots'][0],uid='LX',component='X'))
    d['bom'].append(dict(basket='P',component='X',qty=1))
    p=with_humidity(d,plan(d,'2026-12-11'))
    h=next(b for b in p['blockers'] if b['issueUid']=='H')
    assert h['relatedComponentIds']==['C','X']
    assert h['affectedOrders']==1 and h['valueAtRisk']==40
    assert h['options'][0]['savedBaskets']==2
    assert h['options'][0]['savedValue']==20
