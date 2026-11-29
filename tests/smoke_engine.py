"""Native packing acceptance; called by smoke.py, never substitutes database fixtures."""
import json
import time


def verify_engine(call, sql, scalar, run_os):
    root = '/api/basketready/v1/'
    started = time.monotonic()
    p = call(root + 'pack-plan')
    elapsed = time.monotonic() - started
    assert elapsed < 2, elapsed
    assert p['planVersion'] == call(root + 'pack-plan')['planVersion']
    totals = p['totals']
    assert totals['basketsPackableNow'] <= totals['basketsPackableInHorizon'] <= totals['basketsDue']
    assert totals['basketsDue'] == sum(b['basketsDue'] for b in p['baskets'])
    assert abs(totals['valueAtRisk'] - sum(b['valueAtRisk'] for b in p['baskets'])) < .01
    assert scalar('SELECT COUNT(*) FROM SC_Data.PackLotZone') == 120
    assert scalar('SELECT COUNT(*) FROM SC_Data.PackComponent') == 16
    assert scalar('SELECT COUNT(*) FROM SC_Data.BOM WHERE isAlternate=1') == 3
    for suffix in ('pack-plan?asOf=wrong','pack-plan?horizonDays=-1','pack-plan?horizonDays=32',
                   'pack-plan?horizonDays=1.5','graph','simulate?policy=wrong','simulate?from=2026-12-25',
                   'simulate?from=2026-12-20&to=2026-12-11'):
        assert call(root + suffix, expected=400)['error']
    assert call(root+'blockers/missing', expected=404)['error']
    assert call(root+'blockers/missing/decide', {'option':'A','planVersion':p['planVersion']}, expected=404)['error']
    assert call(root+'pick-list')['planVersion'] == p['planVersion']
    for b in p['blockers']:
        detail = call(root+'blockers/'+b['issueUid'])
        assert detail['rootCause'] and detail['impact']
        assert len(detail['affectedOrderList']) <= 50
        assert 2 <= len(b['options']) <= 3
        graph = call(root+'graph?issueUid='+b['issueUid'])
        ids = {n['id'] for n in graph['nodes']}
        assert all(e['from'] in ids and e['to'] in ids for e in graph['edges'])
        native = call('/api/SC/scdata/v1/issues/'+b['issueUid'])
        assert native['status'] == b['status'] == 'workflow', native
        assert native['latestAnalysis']['processName'] == 'BasketReady.Process.BlockerAnalysis'
        native_options = {o['optionNumber']:o for o in native['latestAnalysis']['scenarios']}
        for o in b['options']:
            saved = native_options[o['option']]['supportingData']
            saved = json.loads(saved) if isinstance(saved,str) else saved
            assert saved['savedValue'] == o['savedValue'], (b,o,native_options)
            assert saved['savedBaskets'] == o['savedBaskets']
            assert native_options[o['option']]['costImpact'] == o['costImpact']
    simulations = {}
    for policy in ('none','recommended'):
        r = call(root+'simulate?policy='+policy)
        assert len(r['days']) == 14
        assert r == call(root+'simulate?policy='+policy)
        for k in ('basketsPacked','ordersShippedOnTime','ordersLate','valueShippedOnTime','valueLost'):
            assert abs(sum(d[k] for d in r['days'])-r['totals'][k]) < .01
        simulations[policy] = r
        print('Simulation '+policy+': '+json.dumps(r['totals'],sort_keys=True))
    assert simulations['recommended']['totals']['netValue'] > simulations['none']['totals']['netValue']
    print(f'Packing before decision: {json.dumps(totals,sort_keys=True)}; GET /pack-plan {elapsed:.3f}s')
    if not p['blockers']:
        # A previous acceptance run already applied the recommended recovery.
        assert scalar("SELECT COUNT(*) FROM BasketReady_Data.Decision WHERE state='applied'") > 0
        print('Packing recovery already applied; fresh decision checks require a clean demo install.')
        return
    chosen = p['blockers'][0]
    uid = chosen['issueUid']
    opt = next(o for o in chosen['options'] if o['recommended'])
    path = root+'blockers/'+uid+'/decide'
    request = dict(option=opt['option'],planVersion=p['planVersion'],comment='Acceptance: inspected lots and approved handling.')
    assert call(path, dict(request,option='Z'), expected=400)['error']=='invalid-option'
    assert call(path, dict(request,planVersion='old'), expected=409)['error']=='stale-plan'
    response = call(path, request)
    assert response['status']=='closed' and not response['replayed']
    assert response['reservations'] > 0
    count = scalar('SELECT COUNT(*) FROM BasketReady_Data.Reservation')
    reserved = scalar('SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory')
    replay = call(path, request)
    assert replay == dict(response,replayed=True)
    assert call(path, dict(request,planVersion='old'), expected=409)['error']=='stale-plan'
    assert scalar('SELECT COUNT(*) FROM BasketReady_Data.Reservation')==count
    assert scalar('SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory')==reserved
    assert abs(reserved-scalar('SELECT SUM(quantity) FROM BasketReady_Data.Reservation')) < .000001
    assert not sql('SELECT uid FROM SC_Data.ProductInventory WHERE quantityReserved>quantity')
    after=call(root+'pack-plan')
    assert after['totals']['valueAtRisk'] < totals['valueAtRisk']
    assert after['totals']['basketsPackableInHorizon'] > totals['basketsPackableInHorizon']
    assert after['planVersion'] == response['planVersion']
    native=call('/api/SC/scdata/v1/issues/'+uid)
    assert native['status']=='closed' and native['latestAnalysis']['actionTaken']==opt['option']
    assert all(call('/api/SC/scdata/v1/issues/'+b['issueUid'])['status']=='closed' for b in p['blockers'])
    picks=call(root+'pick-list')
    assert len(picks['lines'])==response['pickListLines']
    assert picks['lines']==sorted(picks['lines'],key=lambda r:(r['zone'],r['componentId'],r['lotUid'],r['salesOrderLineId']))
    for policy in simulations:
        assert call(root+'simulate?policy='+policy)==simulations[policy]
    # Repeated setup preserves applied actions, reservations, and the frozen baseline.
    run_os('set sc=##class(BasketReady.Setup).Run("/home/irisowner/basketready")\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
    assert call(root+'pack-plan')['planVersion']==after['planVersion']
    assert scalar('SELECT COUNT(*) FROM BasketReady_Data.Reservation')==count
    print('Packing decision: '+json.dumps(response,sort_keys=True))
    print('Packing after decision: '+json.dumps(after['totals'],sort_keys=True))
    import os
    if os.environ.get('BR_VERIFY_REOPEN') == '1':
        verify_reopen(call, sql, scalar, run_os, uid, request, response)


def verify_reopen(call, sql, scalar, run_os, uid, original_request, original_response):
    """Optional destructive demo check; recreate this test stack afterwards."""
    line = sql("SELECT TOP 1 l.uid FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid=l.salesOrderId WHERE o.orderStatus='Open' AND l.productId='PROD002' AND o.requestedShipDate<TO_DATE('2026-12-19','YYYY-MM-DD')")[0]['uid']
    assert all(c.isalnum() or c == '-' for c in line)
    before_ids = {r['uid'] for r in sql('SELECT uid FROM BasketReady_Data.Reservation')}
    run_os('set r=##class(%SQL.Statement).%ExecDirect(,"UPDATE SC_Data.SalesOrderLine SET quantity=quantity+10000,value=value+349900 WHERE uid=?","'+line+'")\nwrite !,"SMOKE_OK=",(r.%SQLCODE=0),!')
    root='/api/basketready/v1/'
    p=call(root+'pack-plan')
    assert any(b['issueUid']==uid for b in p['blockers'])
    deadline=time.monotonic()+90
    while call('/api/SC/scdata/v1/issues/'+uid)['status'] != 'workflow':
        run_os('set sc=##class(BasketReady.Pack.Bridge).Pump()\nset sc=##class(SC.Core.Tasks.CheckIssueAnalysisStatus).%New().OnTask()\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
        assert time.monotonic()<deadline
        time.sleep(.5)
    p=call(root+'pack-plan')
    b=next(b for b in p['blockers'] if b['issueUid']==uid)
    option=next(o for o in b['options'] if o['name']=='Keep due-date packing sequence')
    second=call(root+'blockers/'+uid+'/decide',dict(option=option['option'],planVersion=p['planVersion']))
    assert second['status']=='closed' and second['planVersion']!=original_response['planVersion']
    assert before_ids <= {r['uid'] for r in sql('SELECT uid FROM BasketReady_Data.Reservation')}
    assert abs(scalar('SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory')-scalar('SELECT SUM(quantity) FROM BasketReady_Data.Reservation'))<.000001
    replay=call(root+'blockers/'+uid+'/decide',original_request)
    assert replay==dict(original_response,replayed=True)
    print('Reopened same component issue, committed a second decision, preserved reservations and replayed the first receipt.')
