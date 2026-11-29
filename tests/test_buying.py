from test_packplan import fixture
from basketready.packprojection import buying_decisions
from basketready.packplan import apply_action


def case():
    d = fixture()
    d['orders'][0].update(qty=5, due='2026-12-20')
    d['lots'][0].update(quantity=6, expiry='2027-04-01')
    d['unitCosts'] = {'C': 2}
    d['inbound'] = [dict(uid='I', lineId='LINE', po='PO', component='C', qty=10,
                         eta='2026-12-15', delay=0, unitCost=2)]
    return d


def test_hand_computed_cover_and_cash_reduction():
    d = case()
    b = buying_decisions(d, '2026-12-14', '2027-01-31')[0]
    assert b['lines'][0]['needed'] == 4
    assert b['lines'][0]['unneeded'] == 6
    assert b['unneededValue'] == 12
    a, reduce, keep = b['options']
    assert a['cashDeferred'] == 20 and a['_action']['arrival'] == '2026-12-20'
    assert reduce['cashSaved'] == 12 and reduce['recommended']
    assert reduce['futureWasteAvoided'] == 0  # expires outside known demand
    assert keep['savedValue'] == 0
    after = apply_action(d, reduce['_action'], '2026-12-14')
    assert after['inbound'][0]['qty'] == 4
    assert buying_decisions(after, '2026-12-14', '2027-01-31') == []


def test_earlier_inbound_is_used_before_later_po_and_held_stock_cannot_cover():
    d = case()
    d['inbound'].append(dict(d['inbound'][0], uid='I2', lineId='LINE2', po='PO2', eta='2026-12-19'))
    decisions = buying_decisions(d, '2026-12-14', '2027-01-31')
    assert {b['purchaseOrderId']:b['unneededValue'] for b in decisions} == {'PO':12, 'PO2':20}
    d['lots'][0]['holds'] = [{'from':'2026-12-14'}]
    assert {b['purchaseOrderId']:b['unneededValue'] for b in buying_decisions(d, '2026-12-14', '2027-01-31')} == {'PO2':20}


def test_missing_other_ingredient_does_not_cancel_required_component():
    d = case()
    d['bom'].append(dict(basket='P', component='X', qty=1))
    assert buying_decisions(d, '2026-12-14', '2027-01-31')[0]['lines'][0]['needed'] == 4


def test_short_life_inbound_reports_only_loss_inside_known_horizon():
    d = case()
    d['assumptions'] = {'inboundShelfDays':30}
    assert buying_decisions(d, '2026-12-14', '2027-01-31')[0]['options'][1]['futureWasteAvoided'] == 12


def test_forecast_increases_needed_quantity_without_double_counting_sales():
    d = case()
    d['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001', start='2026-12-14', days=7, qty=7)]
    b = buying_decisions(d, '2026-12-14', '2027-01-31')[0]
    assert abs(b['lines'][0]['needed'] - 8) < 1e-8
    assert b['unneededValue'] == 4


def test_postpone_never_moves_needed_portion_past_first_use_and_keep_is_recorded():
    d = case()
    b = buying_decisions(d, '2026-12-14', '2027-01-31')[0]
    assert b['options'][0]['_action']['arrival'] == '2026-12-20'
    assert buying_decisions(apply_action(d, b['options'][2]['_action'], '2026-12-14'), '2026-12-14', '2027-01-31')[0]['reviewed']


def test_postponing_a_mixed_po_does_not_advance_its_later_receipt():
    from datetime import date
    from basketready.packplan import inbound_lots
    d = case()
    d['inbound'].append(dict(d['inbound'][0], uid='I2', lineId='LINE2', eta='2026-12-22'))
    b = buying_decisions(d, '2026-12-14', '2027-01-31')[0]
    changed = apply_action(d, b['options'][0]['_action'], '2026-12-14')
    arrivals = {r['uid']:r['arrival'] for r in inbound_lots(changed, date(2026,12,14))}
    assert arrivals == {'IN-I':'2026-12-20', 'IN-I2':'2026-12-22'}
