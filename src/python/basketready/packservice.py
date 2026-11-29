"""Application API, native issues, and transactional workflow decisions."""
from copy import deepcopy
from datetime import date
import json
from .runtime import today, query
from .packdata import snapshot
from .packplan import plan, public_plan


class APIError(Exception):
    def __init__(self, status, error, message, **extra):
        self.status, self.body = status, dict(error=error, message=message, **extra)


def parameters(as_of, horizon):
    as_of = as_of or today()
    try:
        if date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError()
        n = int(horizon or 7)
        if str(n) != str(horizon or 7) or not 0 <= n <= 31:
            raise ValueError()
    except (TypeError, ValueError):
        raise APIError(400, 'invalid-parameters', 'asOf must be YYYY-MM-DD; horizonDays an integer from 0 to 31')
    return as_of, n


def clean_blocker(b):
    b = deepcopy(b)
    for o in b['options']:
        o.pop('_action', None)
    return b


def graph(data, result, component, uid):
    b = next((b for b in result['blockers'] if b['issueUid'] == uid or b['componentId'] == component), None)
    if not b:
        raise APIError(404, 'not-found', 'No current blocker for this component or issue')
    component = b['componentId']
    nodes = {component: dict(id=component, type='component', label=data['names'].get(component, component), value=b['valueAtRisk'])}
    edges = []
    for r in data['inbound']:
        if r['component'] == component:
            key = 'shipment:' + r['shipmentId']
            if key not in nodes:
                nodes[key] = dict(id=key, type='shipment', label=r['shipmentId'], value=r['qty'])
                edges.append(dict(**{'from':key}, to=component, label='inbound'))
    for basket in b['affectedBaskets']:
        nodes[basket] = dict(id=basket, type='basket', label=data['names'].get(basket, basket), value=0)
        edges.append(dict(**{'from':component}, to=basket, label='required'))
    # Group all affected lines by order before taking the top 20.
    grouped = {}
    for r in result['_allocation']['orders']:
        missing = r['qty'] - result['_allocation']['packed'][r['uid']]
        if missing <= 0 or r['basket'] not in b['affectedBaskets']:
            continue
        entry = grouped.setdefault(r['orderId'], dict(value=0, baskets=set()))
        entry['value'] += missing * r['unitValue']; entry['baskets'].add(r['basket'])
    rows = sorted(grouped.items(), key=lambda kv:(-kv[1]['value'], kv[0]))
    for oid, r in rows[:20]:
        key = 'order:' + oid
        nodes[key] = dict(id=key, type='order', label=oid, value=round(r['value'],2))
        for basket in sorted(r['baskets']):
            edges.append(dict(**{'from':basket}, to=key, label='unfilled'))
        edges.append(dict(**{'from':key}, to='value', label='at risk'))
    if len(rows) > 20:
        nodes['more'] = dict(id='more', type='order', label=f'{len(rows)-20} more', value=round(sum(r['value'] for _,r in rows[20:]),2))
        for basket in sorted({b for _,r in rows[20:] for b in r['baskets']}):
            edges.append(dict(**{'from':basket}, to='more', label='unfilled'))
        edges.append(dict(**{'from':'more'}, to='value', label='at risk'))
    nodes['value'] = dict(id='value', type='value', label='Revenue at risk', value=b['valueAtRisk'])
    return dict(nodes=list(nodes.values()), edges=edges, valueAtRisk=b['valueAtRisk'])


def pick_list(data, result):
    lines = [dict(r, componentName=data['names'].get(r['componentId'], r['componentId']))
             for r in result['_allocation']['picks'] if r['day'] == result['asOf'] and not r['inbound']]
    for payload, in query('SELECT payload FROM BasketReady_Data.Reservation'):
        r = json.loads(payload)
        if r['day'] == result['asOf']:
            lines.append(dict(r, componentName=data['names'].get(r['componentId'], r['componentId'])))
    for r in lines:
        r.pop('day', None); r.pop('inbound', None)
    lines.sort(key=lambda r:(r['zone'], r['componentId'], r['lotUid'], r['salesOrderLineId']))
    return dict(lines=lines, planVersion=result['planVersion'])


def dispatch(endpoint, uid='', as_of='', horizon='7', component='', body='', start='', end='', policy='none'):
    try:
        as_of, horizon = parameters(as_of, horizon)
        if endpoint == 'simulate':
            from .simulation import simulate
            start = start or as_of
            end = end or '2026-12-24'
            try:
                if date.fromisoformat(start).isoformat() != start or date.fromisoformat(end).isoformat() != end:
                    raise ValueError()
                if start < '2026-12-11' or end > '2026-12-24':
                    raise ValueError()
                stored = query("SELECT payload FROM BasketReady_Data.Scenario WHERE uid='initial'")
                if not stored:
                    raise APIError(503, 'baseline-not-ready', 'Simulation baseline has not been installed')
                return 200, simulate(json.loads(stored[0][0]), start, end, policy)
            except (ValueError, TypeError):
                raise APIError(400, 'invalid-parameters', 'Simulation requires 2026-12-11 <= from <= to <= 2026-12-24 and policy none or recommended')
        if endpoint == 'decide':
            return 200, decide(uid, body, as_of, horizon)
        with locked():
            data = snapshot(as_of)
            result = plan(data, as_of, horizon)
            if endpoint == 'plan':
                sync_issues(data, result)
            else:
                with_humidity(data, result)
                states = dict(query('SELECT uid,status FROM SC_Data.Issue'))
                for blocker in result['blockers']:
                    blocker['status'] = states.get(blocker['issueUid'], 'open')
        if endpoint == 'plan':
            return 200, public_plan(result)
        if endpoint == 'blocker':
            found = next((b for b in result['blockers'] if b['issueUid'] == uid), None)
            if not found:
                raise APIError(404, 'not-found', 'No current blocker with this issue uid')
            return 200, clean_blocker(found)
        if endpoint == 'graph':
            if not component and not uid:
                raise APIError(400, 'invalid-parameters', 'componentId or issueUid is required')
            return 200, graph(data, result, component, uid)
        if endpoint == 'picks':
            return 200, pick_list(data, result)
        raise APIError(404, 'not-found', 'Unknown endpoint')
    except APIError as exc:
        return exc.status, exc.body


def checked(status):
    import iris
    if iris.cls('%SYSTEM.Status').IsError(status):
        raise RuntimeError(str(iris.cls('%SYSTEM.Status').GetErrorText(status)))


def open_record(cls, uid):
    import iris
    package, name = cls.rsplit('.', 1)
    rows = query('SELECT ID FROM ' + package.replace('.', '_') + '.' + name + ' WHERE uid=?', uid)
    return iris.cls(cls)._OpenId(rows[0][0]) if rows else None


def save(cls, uid, **values):
    import iris
    obj = open_record(cls, uid)
    if obj is None:
        obj = iris.cls(cls)._New()
        obj.uid = uid
    for key, value in values.items():
        setattr(obj, key, value)
    checked(obj._Save())
    return obj


def locked():
    from contextlib import contextmanager
    @contextmanager
    def lock():
        import iris
        if not iris.cls('BasketReady.Pack.Bridge').Acquire():
            raise APIError(503, 'busy', 'Packing state is being updated; retry shortly')
        try:
            yield
        finally:
            iris.cls('BasketReady.Pack.Bridge').Release()
    return lock()


def with_humidity(data, result):
    """Reuse the native daily humidity issues; component blockers remain deterministic."""
    from .packplan import options
    from .logic import day
    from datetime import timedelta
    reused = {}
    for blocker in list(result['blockers']):
        for lot in data['lots']:
            if lot['component'] != blocker['componentId']:
                continue
            for h in lot.get('holds', []):
                if not h.get('issueUid') or day(h['from']) > day(result['asOf']) + timedelta(days=result['horizonDays']):
                    continue
                reused.setdefault(h['issueUid'], []).append(blocker)
    released = {p['lotUid'] for p in data['policies'] if p['kind'] == 'release'}
    for uid, blockers in reused.items():
        components = sorted({b['componentId'] for b in blockers})
        held = [l for l in data['lots'] if l['component'] in components and l['uid'] not in released and any(h.get('issueUid') == uid for h in l.get('holds', []))]
        if not held:
            continue
        b = deepcopy(blockers[0]); b['issueUid'] = uid; b['type'] = 'humidity-hold'
        b['title'] = 'Inspect moisture-sensitive lots in exposed zones'
        b['rootCause'] = 'Native daily humidity alert affects dock and ambient lots. Outdoor weather is an inspection proxy.'
        b['relatedComponentIds'] = components
        affected = []
        for row in result['_allocation']['orders']:
            missing = row['qty'] - result['_allocation']['packed'][row['uid']]
            if missing > 0 and any(c in components for c, _ in result['_allocation']['recipes'][row['basket']]):
                affected.append(dict(orderId=row['orderId'], customer=row.get('customer', ''), basket=row['basket'],
                    qty=missing, requestedShipDate=row['due'], value=round(missing*row['unitValue'], 2)))
        b['affectedBaskets'] = sorted({r['basket'] for r in affected})
        b['affectedOrders'] = len({r['orderId'] for r in affected})
        b['valueAtRisk'] = round(sum(r['value'] for r in affected), 2)
        b['affectedOrderList'] = sorted(affected, key=lambda r:(-r['value'], r['orderId'], r['basket']))[:50]
        b['impact'] = f"{sum(r['qty'] for r in affected):g} unfilled baskets exposed to this humidity event; overlaps component blockers."
        # The full shared plan is evaluated for each action; overlapping risks are not additive.
        b['options'] = options(dict(data, bom=[r for r in data['bom'] if not r.get('alternate')]), b,
                               day(result['asOf']), result['horizonDays'], result['totals'], held, [])
        b['options'] = [o for o in b['options'] if o['_action']['kind'] in ('release','resequence')][:2]
        for i,o in enumerate(b['options']):
            o['option'] = chr(65+i); o['recommended'] = i == 0
        result['blockers'].append(b)
    return result


def update_scenarios(issue, blocker):
    import iris
    rows = query('SELECT TOP 1 ID FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? ORDER BY runSequence DESC', issue._Id())
    if not rows:
        return
    analysis = iris.cls('SC.Core.Data.Internal.IssueAnalysis')._OpenId(rows[0][0])
    if analysis.status != 'workflow':
        return
    analysis.scenarios.Clear()
    for o in blocker['options']:
        scenario = iris.cls('SC.Core.Data.Internal.ActionScenario')._New()
        for field, value in dict(optionNumber=o['option'], optionName=o['name'], description=o['description'],
                                 costImpact=o['costImpact'], feasibility=1, recommended=int(o['recommended']),
                                 supportingData=json.dumps(dict(savedValue=o['savedValue'], savedBaskets=o['savedBaskets']))).items():
            setattr(scenario, field, value)
        analysis.scenarios.Insert(scenario)
    analysis.rootCauseAnalysis = blocker['rootCause'][:512]
    analysis.impactAnalysis = blocker['impact'][:512]
    checked(analysis._Save())


def sync_issues(data, result):
    import iris
    from .install import api
    with_humidity(data, result)
    existing = {r[0]: r[1] for r in query('SELECT uid,status FROM SC_Data.Issue')}
    active = set()
    for b in result['blockers']:
        uid = b['issueUid']; active.add(uid)
        decision = query('SELECT state FROM BasketReady_Data.Decision WHERE uid=?', uid)
        if decision and decision[0][0] == 'pending':
            b['status'] = existing.get(uid, 'closed')
            continue
        old = query('SELECT planVersion FROM BasketReady_Data.Blocker WHERE uid=?', uid)
        save('BasketReady.Data.Blocker', uid, payload=json.dumps(b), planVersion=result['planVersion'],
             asOf=result['asOf'], horizon=result['horizonDays'])
        issue = open_record('SC.Data.Issue', uid)
        is_new = issue is None
        rerun = False
        if is_new:
            issue = iris.cls('SC.Data.Issue')._New()
            issue.uid = uid
            issue.triggerType = 'API'; issue.triggerObjectId = 'BasketReadyPack'
            issue.impactedObjectType = 'Product'; issue.impactedObjectId = b['componentId']
            issue.source = 'BasketReady'
        elif issue.processName != 'BasketReady.Process.BlockerAnalysis':
            rerun = True
        if issue.status in ('closed', 'workflow action error'):
            issue.status = 'open'; rerun = True
        issue.description = b['title'][:128]
        issue.processName = 'BasketReady.Process.BlockerAnalysis'
        issue.issueCategory = b['type']; issue.severity = 2; issue.urgency = 2
        issue.issueData = json.dumps(dict(valueAtRisk=b['valueAtRisk'], affectedBaskets=b['affectedBaskets']), separators=(',', ':'))
        checked(issue._Save())
        if rerun:
            api('/api/SC/scbi/v1/runissueanalysis/' + uid, {'processName': issue.processName})
        elif old and old[0][0] != result['planVersion']:
            update_scenarios(issue, b)
        b['status'] = str(issue.status)
    # Only close issues managed by this evaluator, and only for this business date.
    for uid, payload in query('SELECT uid,payload FROM BasketReady_Data.Blocker WHERE asOf=?', result['asOf']):
        if uid in active or existing.get(uid) == 'closed':
            continue
        pending = query("SELECT uid FROM BasketReady_Data.Decision WHERE uid=? AND state='pending'", uid)
        if not pending:
            issue = open_record('SC.Data.Issue', uid)
            if issue is not None:
                issue.status = 'closed'; issue.resolutionType = 'noLongerValid'
                issue.resolutionNote = 'No longer limits baskets in the current shared packing horizon.'
                checked(issue._Save())
    # Queue native analysis only for new issues; the framework owns workflow status.
    if any(b['status'] == 'open' for b in result['blockers']):
        checked(iris.cls('SC.Core.Tasks.AnalyzeAllNewIssues')._New().OnTask())
    return result


def refresh():
    with locked():
        as_of = today()
        data = snapshot(as_of)
        return sync_issues(data, plan(data, as_of, 7))


def prepare(uid, payload, as_of, horizon, native=False):
    import iris
    if not isinstance(payload, dict) or not isinstance(payload.get('option'), str) or not isinstance(payload.get('planVersion'), str):
        raise APIError(400, 'invalid-body', 'option and planVersion strings are required')
    if not isinstance(payload.get('comment', ''), str) or len(payload.get('comment', '')) > 512:
        raise APIError(400, 'invalid-body', 'comment must be a string of at most 512 characters')
    with locked():
        receipt = open_record('BasketReady.Data.DecisionReceipt', uid + '-' + payload['planVersion'])
        if receipt is not None and receipt.optionNumber == payload['option']:
            return dict(json.loads(receipt.result), replayed=True)
        old = open_record('BasketReady.Data.Decision', uid)
        if old is not None and old.optionNumber == payload['option'] and old.planVersion == payload['planVersion']:
            if old.state == 'applied':
                return dict(json.loads(old.result), replayed=True)
            if old.state == 'pending':
                return None
        cached = query('SELECT asOf,horizon FROM BasketReady_Data.Blocker WHERE uid=?', uid)
        if not cached:
            raise APIError(404, 'not-found', 'Unknown blocker issue')
        as_of, horizon = cached[0]
        horizon = int(horizon)
        data = snapshot(as_of)
        result = with_humidity(data, plan(data, as_of, horizon))
        if payload['planVersion'] != result['planVersion']:
            raise APIError(409, 'stale-plan', 'Reload the current plan before deciding', currentPlanVersion=result['planVersion'])
        b = next((b for b in result['blockers'] if b['issueUid'] == uid), None)
        if not b:
            raise APIError(409, 'stale-plan', 'This issue no longer limits the plan', currentPlanVersion=result['planVersion'])
        option = next((o for o in b['options'] if o['option'] == payload['option']), None)
        if not option:
            raise APIError(400, 'invalid-option', 'The issue does not offer this option')
        issue = open_record('SC.Data.Issue', uid)
        if issue is None:
            raise APIError(404, 'not-found', 'Unknown native issue')
        if issue.status != ('workflow action triggered' if native else 'workflow'):
            raise APIError(409, 'workflow-not-ready', 'Native analysis is not awaiting a decision')
        if query("SELECT uid FROM BasketReady_Data.Decision WHERE state='pending'"):
            raise APIError(409, 'decision-in-progress', 'Another packing decision is being applied')
        iris.tstart()
        try:
            update_scenarios(issue, b)
            save('BasketReady.Data.Decision', uid, optionNumber=payload['option'], planVersion=result['planVersion'],
                 state='pending', comment=payload.get('comment', ''), payload=json.dumps(dict(action=option['_action'],
                    asOf=as_of, horizon=horizon)), result='')
            iris.tcommit()
        except Exception:
            iris.trollbackone(); raise
    return None


def decide(uid, body, as_of, horizon):
    import time
    from .install import api
    try:
        payload = json.loads(body)
    except (ValueError, TypeError):
        raise APIError(400, 'invalid-json', 'Expected a JSON object')
    replay = prepare(uid, payload, as_of, horizon)
    if replay:
        return replay
    native = api('/api/SC/scdata/v1/issues/' + uid)
    if native['status'] == 'workflow':
        try:
            api('/api/SC/scbi/v1/completeissueworkflow/' + uid,
                dict(selectedOption=payload['option'], comment=payload.get('comment', '')))
        except Exception:
            # Keep the durable pending request: a network timeout may be ambiguous.
            raise APIError(503, 'workflow-submit-pending', 'Retry this exact decision to reconcile the native workflow')
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        rows = query('SELECT state,result FROM BasketReady_Data.Decision WHERE uid=?', uid)
        if rows and rows[0][0] == 'applied':
            return json.loads(rows[0][1])
        if rows and rows[0][0] == 'failed':
            raise APIError(409, 'stale-plan', 'Inputs changed before the native workflow applied; reload the plan')
        time.sleep(.1)
    raise APIError(503, 'decision-pending', 'Native workflow is still applying; retry the identical decision')


def apply_decision(uid, option_number):
    import iris
    from .packplan import apply_action, version
    with locked():
        decision = open_record('BasketReady.Data.Decision', uid)
        if decision is None:
            # Direct native workflow users get the same guarded decision path.
            cached = query('SELECT planVersion,asOf,horizon FROM BasketReady_Data.Blocker WHERE uid=?', uid)[0]
            prepare(uid, dict(option=option_number, planVersion=cached[0]), cached[1], int(cached[2]), native=True)
            decision = open_record('BasketReady.Data.Decision', uid)
        if decision.state == 'applied':
            return
        request = json.loads(decision.payload)
        data = snapshot(request['asOf'])
        if decision.planVersion != version(data, request['asOf'], request['horizon']) or decision.optionNumber != option_number:
            decision.state = 'failed'; checked(decision._Save())
            checked(iris.cls('SC.Core.Util.IssueUtil').WorkflowActionStatus(uid, 0))
            return
        changed = apply_action(data, request['action'], request['asOf'])
        changed_plan = plan(changed, request['asOf'], request['horizon'], with_options=False)
        iris.tstart()
        try:
            action = request['action']
            if action['kind'] == 'expedite':
                p = next(p for p in changed['policies'] if p['kind'] == 'expedite' and p['po'] == action['po'])
                save('SC.Data.PackExpedite', 'E-' + action['po'], purchaseOrderId=action['po'], expedited=1,
                     arrivalDate=(date.fromisoformat(p['arrival']) - date(1840,12,31)).days)
            else:
                # Rewrite only application-owned planning policies, within the transaction.
                if query('SELECT TOP 1 uid FROM BasketReady_Data.Policy'):
                    iris.sql.exec('DELETE FROM BasketReady_Data.Policy')
                for i,p in enumerate(p for p in changed['policies'] if p['kind'] != 'expedite'):
                    save('BasketReady.Data.Policy', 'P-' + str(i), payload=json.dumps(p))
                if action['kind'] == 'release':
                    for lot in action['lots']:
                        zones = query('SELECT uid FROM SC_Data.PackLotZone WHERE lotUid=?', lot)
                        from hashlib import sha256
                        zone_uid = zones[0][0] if zones else 'Z-' + sha256(lot.encode()).hexdigest()[:40]
                        save('SC.Data.PackLotZone', zone_uid, lotUid=lot, zone='dry room')
            count = 0
            action_key = uid + '-' + str(decision.planVersion)
            for r in changed_plan['_allocation']['picks']:
                if r['inbound'] or r['day'] != request['asOf']:
                    continue
                lot = open_record('SC.Data.ProductInventory', r['lotUid'])
                if number_or_zero(lot.quantity) - number_or_zero(lot.quantityReserved) + 1e-9 < r['qty']:
                    raise RuntimeError('Inventory changed while reserving')
                lot.quantityReserved = number_or_zero(lot.quantityReserved) + r['qty']
                checked(lot._Save())
                save('BasketReady.Data.Reservation', f'{action_key}-{count}', decisionUid=action_key, lotUid=r['lotUid'],
                     lineId=r['salesOrderLineId'], quantity=r['qty'], payload=json.dumps(r))
                count += 1
            for i,e in enumerate(changed_plan['_allocation']['events']):
                if e['day'] == request['asOf']:
                    save('BasketReady.Data.Allocation', f'{action_key}-{i}', decisionUid=action_key, lineId=e['lineId'],
                         baskets=e['baskets'], packDay=e['day'])
            receipt_uid = uid + '-' + str(decision.planVersion)
            save('BasketReady.Data.DecisionReceipt', receipt_uid, optionNumber=option_number, result='')
            new_data = snapshot(request['asOf'])
            new_plan = plan(new_data, request['asOf'], request['horizon'], with_options=False)
            result = dict(issueUid=uid, option=option_number, status='closed', reservations=count,
                          pickListLines=len(pick_list(new_data, new_plan)['lines']), planVersion=new_plan['planVersion'], replayed=False)
            checked(iris.cls('SC.Core.Util.IssueUtil').WorkflowActionStatus(uid, 1))
            save('BasketReady.Data.DecisionReceipt', receipt_uid, optionNumber=option_number, result=json.dumps(result))
            decision.state = 'applied'; decision.result = json.dumps(result)
            checked(decision._Save())
            iris.tcommit()
        except Exception:
            import traceback
            error = traceback.format_exc()
            iris.trollbackone()
            decision = open_record('BasketReady.Data.Decision', uid)
            decision.state = 'failed'; decision.result = json.dumps(dict(error=error)); checked(decision._Save())
            checked(iris.cls('SC.Core.Util.IssueUtil').WorkflowActionStatus(uid, 0))
            raise


def number_or_zero(value):
    return float(value or 0)
