"""Native decision acceptance, SQL cross-checks, and repeatable scenario evidence."""
from collections import Counter
from pathlib import Path
import json
import os
import time


def verify_engine(call, sql, scalar, run_os):
    root = '/api/basketready/v1/'
    started = time.monotonic()
    p = call(root + 'pack-plan')
    elapsed = time.monotonic() - started
    assert elapsed < 2, elapsed
    assert p['planVersion'] == call(root+'pack-plan')['planVersion']
    assert p['snapshotDate'] == '2026-12-11' and p['planDate'] == '2026-12-14'
    assert p['decisions'] == p['blockers']
    assert abs(p['demand']['total'] - p['totals']['basketsDue']) < .00001
    assert abs(p['headline']['wasteValue'] - sum(r['value'] or 0 for r in p['waste']['lots'])) < .02
    assert abs(p['totals']['valueAtRisk'] - sum(b['valueAtRisk'] for b in p['baskets'])) < .03
    assert scalar('SELECT COUNT(*) FROM SC_Data.PackLotZone') == 120
    for suffix in ('pack-plan?asOf=wrong','pack-plan?horizonDays=-1','pack-plan?horizonDays=32',
                   'pack-plan?horizonDays=1.5','graph','simulate?policy=wrong','simulate?from=2026-12-13',
                   'simulate?from=2026-12-20&to=2026-12-11','decisions?type=invalid'):
        error = call(root+suffix, expected=400)
        assert error['error'] and error['message']
    assert call(root+'decisions/missing', expected=404)['error']
    assert call(root+'blockers/missing/decide', {'option':'A','planVersion':p['planVersion']}, expected=404)['error']
    for kind in ('shortage','waste','buying','humidity'):
        filtered = call(root+'decisions?type='+kind)
        assert all(b['type'] == kind for b in filtered['decisions'])
        top = [b for b in p['decisions'] if b['type'] == kind][:5]
        print('Top '+kind+': '+json.dumps([dict(uid=b['issueUid'],title=b['title'],value=b['valueAtRisk'],options=b['options']) for b in top]))
        for b in top:
            detail = call(root+'decisions/'+b['issueUid'])
            assert detail['rootCause'] and detail['impact']
            assert len(b['options']) == (4 if kind == 'waste' else 2 if kind == 'humidity' else 3)
            native = call('/api/SC/scdata/v1/issues/'+b['issueUid'])
            assert native['status'] == 'workflow', native
            assert native['impactedObjectType'] == ('PurchaseOrder' if kind == 'buying' else 'HumidityDay' if kind == 'humidity' else 'Product')
            scenarios = {o['optionNumber']:o for o in native['latestAnalysis']['scenarios']}
            assert set(scenarios) == {o['option'] for o in b['options']}
            for o in b['options']:
                supporting = scenarios[o['option']]['supportingData']
                supporting = json.loads(supporting) if isinstance(supporting,str) else supporting
                assert supporting['savedValue'] == o['savedValue']
                assert scenarios[o['option']]['costImpact'] == o['costImpact']
                if kind == 'buying':
                    assert supporting['cashSaved'] == o['cashSaved']
                    assert supporting['cashDeferred'] == o['cashDeferred']
    print('Headline: '+json.dumps(p['headline'])+'; decisions '+str(Counter(b['type'] for b in p['decisions']))+f'; plan {elapsed:.3f}s')
    simulations = {}
    for policy in ('none','recommended'):
        started = time.monotonic()
        r = call(root+'simulate?policy='+policy)
        assert len(r['days']) == 49
        assert all(abs(sum(d[k] for d in r['days'])-r['totals'][k]) < .6 for k in r['days'][0] if k != 'date')
        simulations[policy] = r
        print('Simulation '+policy+': '+json.dumps(r['totals'])+f'; {time.monotonic()-started:.3f}s')
    assert simulations['recommended']['totals']['poCash'] < simulations['none']['totals']['poCash']
    assert simulations['recommended']['totals']['netValue'] > simulations['none']['totals']['netValue']
    # Exercise real workflow, native record side effect, replay and stale guards for each family.
    for kind in ('waste','buying','humidity','shortage'):
        current = call(root+'pack-plan')
        candidates = [b for b in current['decisions'] if b['type'] == kind and b['status'] == 'workflow']
        if not candidates:
            print('No remaining '+kind+' decision after preceding actions.')
            continue
        b = candidates[0]
        o = next(o for o in b['options'] if o['recommended'])
        path = root+'decisions/'+b['issueUid']+'/decide'
        request = dict(option=o['option'], planVersion=current['planVersion'], comment='Runtime acceptance of recommended option.')
        assert call(path,dict(request,option='Z'),expected=400)['error'] == 'invalid-option'
        assert call(path,dict(request,planVersion='old'),expected=409)['error'] == 'stale-plan'
        before = scalar('SELECT COUNT(*) FROM SC_Data.PackDisposition')
        response = call(path, request)
        assert response['status'] == 'closed' and not response['replayed']
        replay = call(root+'blockers/'+b['issueUid']+'/decide', request)
        assert replay == dict(response,replayed=True)
        if kind == 'waste' and o['option'] in ('B','C','D'):
            assert scalar('SELECT COUNT(*) FROM SC_Data.PackDisposition') > before
        if kind == 'buying' and o['option'] == 'B':
            rows = sql("SELECT changeOrderDate FROM SC_Data.PurchaseOrder WHERE uid='"+b['purchaseOrderId']+"'")
            assert rows[0]['changeOrderDate'].startswith('2026-12-14')
            needs = {}
            for line in b['lines']:
                needs[line['lineId']] = needs.get(line['lineId'], 0) + line['needed']
            for line_id, needed in needs.items():
                actual = scalar("SELECT quantity FROM SC_Data.PurchaseOrderLine WHERE uid='"+line_id+"'")
                received = scalar("SELECT COALESCE(SUM(l.quantityShipped),0) FROM SC_Data.SupplyShipmentLine l JOIN SC_Data.SupplyShipment s ON s.uid=l.supplyShipmentId WHERE l.purchaseOrderLineId='"+line_id+"' AND CAST(s.actualTimeOfArrival AS DATE)<=TO_DATE('2026-12-11','YYYY-MM-DD')")
                assert abs(actual - received - needed) < .00001
        assert not sql('SELECT uid FROM SC_Data.ProductInventory WHERE quantityReserved>quantity')
        assert not sql("SELECT uid FROM BasketReady_Data.Reservation WHERE lineId %STARTSWITH 'FC-'")
        assert not sql('SELECT r.uid FROM BasketReady_Data.Reservation r LEFT JOIN SC_Data.ProductInventory i ON i.uid=r.lotUid WHERE i.uid IS NULL')
        print('Applied '+kind+': '+json.dumps(response))
    after = call(root+'pack-plan')
    assert after['planVersion'] != p['planVersion']
    print('After native decisions: '+json.dumps(after['headline']))
    # Re-running setup preserves actual content, not only row counts.
    def operational():
        return {table:sql('SELECT * FROM '+table) for table in ('SC_Data.ProductInventory','SC_Data.PurchaseOrder','SC_Data.PurchaseOrderLine',
                'SC_Data.PackDisposition','BasketReady_Data.Reservation','BasketReady_Data.Allocation','BasketReady_Data.DecisionReceipt','BasketReady_Data.Policy')}
    before = operational()
    run_os('set sc=##class(BasketReady.Setup).Run("/home/irisowner/basketready")\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
    assert operational() == before
    assert call(root+'pack-plan')['planVersion'] == after['planVersion']
    # Frozen initial scenario stays unchanged by native decisions.
    assert call(root+'simulate?policy=none') == simulations['none']
    print('Setup preserved operational row contents and the frozen simulation baseline.')


def verify_other_options(call, sql, scalar, run_os):
    """Opt-in mutations on the dedicated demo: exercise remaining native actions."""
    root = '/api/basketready/v1/'
    for kind, letter in (('waste','A'), ('waste','C'), ('waste','D'), ('buying','A'), ('buying','C')):
        deadline = time.monotonic() + 90
        while True:
            p = call(root+'pack-plan')
            chosen = next((b for b in p['decisions'] if b['type'] == kind and b['status'] == 'workflow'
                           and (kind != 'buying' or not b.get('reviewed'))), None)
            if chosen:
                break
            assert time.monotonic() < deadline, 'No workflow ready for ' + kind
            run_os('set sc=##class(BasketReady.Pack.Bridge).Pump()\nset sc=##class(SC.Core.Tasks.CheckIssueAnalysisStatus).%New().OnTask()\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
            time.sleep(.5)
        before = scalar('SELECT COUNT(*) FROM SC_Data.PackDisposition')
        r = call(root+'decisions/'+chosen['issueUid']+'/decide', dict(option=letter,planVersion=p['planVersion']))
        assert r['status'] == 'closed'
        if kind == 'waste' and letter in ('C','D'):
            assert scalar('SELECT COUNT(*) FROM SC_Data.PackDisposition') > before
        if kind == 'buying' and letter == 'A':
            row = sql("SELECT requestedDeliveryDate,changeOrderDate FROM SC_Data.PurchaseOrder WHERE uid='"+chosen['purchaseOrderId']+"'")[0]
            option = next(o for o in chosen['options'] if o['option'] == letter)
            assert row['requestedDeliveryDate'].startswith(option['name'].rsplit(' ',1)[1])
            assert row['changeOrderDate'].startswith('2026-12-14')
        if kind == 'buying' and letter == 'C':
            b = next(b for b in call(root+'pack-plan')['decisions'] if b['issueUid'] == chosen['issueUid'])
            assert b['reviewed'] and b['status'] == 'closed' and b['unneededValue'] > 0
        print('Verified additional native option', kind, letter, chosen['issueUid'])
    run_os('set sc=##class(BasketReady.Setup).ResetDemo()\nwrite !,"SMOKE_OK=",$system.Status.IsOK(sc),!')
    assert scalar('SELECT COUNT(*) FROM SC_Data.PackDisposition') == 0
    assert scalar('SELECT COUNT(*) FROM BasketReady_Data.DecisionReceipt') == 0
    assert scalar('SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory') == 0
    assert scalar('SELECT COUNT(*) FROM SC_Data.PurchaseOrder WHERE changeOrderDate IS NOT NULL') == 0
    assert scalar('SELECT COUNT(*) FROM SC_Data.PurchaseOrderLine WHERE requestedDeliveryDate IS NOT NULL') == 0
    assert scalar("SELECT SUM(l.value) FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder p ON p.uid=l.purchaseOrderId WHERE p.orderStatus='Open'") == 465955
    print('Explicit ResetDemo restored fixtures, removed decisions/reservations, and replaced the frozen baseline.')
