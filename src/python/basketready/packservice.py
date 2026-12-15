"""Application API, native issues, and transactional workflow decisions."""
from copy import deepcopy
from datetime import date, timedelta
import json
import math
from .runtime import today, query
from .packdata import snapshot
from .packplan import plan, public_plan
from .packprojection import enrich
from .packpresentation import display, decision_page


def matches_cache(value, schema):
    """Check required cache fields before exposing a persisted projection."""
    if isinstance(schema, dict):
        return isinstance(value, dict) and all(key in value and matches_cache(value[key], rule)
                                               for key, rule in schema.items())
    if isinstance(schema, list):
        return isinstance(value, list) and all(matches_cache(row, schema[0]) for row in value)
    if schema == (int, float):
        try:
            return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        except OverflowError:
            return False
    if schema == (int, float, type(None)):
        return value is None or matches_cache(value, (int, float))
    if schema is int:
        return type(value) is int
    return isinstance(value, schema)


def finite_cache_tree(value):
    """Optional nested fields must also be safe to display and serialize."""
    pending = [value]
    while pending:
        row = pending.pop()
        if isinstance(row, dict):
            pending.extend(row.values())
        elif isinstance(row, list):
            pending.extend(row)
        elif isinstance(row, (int, float)) and not isinstance(row, bool):
            if not matches_cache(row, (int, float)):
                return False
    return True


def valid_cached_action(action):
    if not isinstance(action, dict) or not isinstance(action.get('kind'), str):
        return False
    kind = action['kind']
    schemas = {
        'expedite': dict(po=str),
        'substitute': dict(component=str, replacement=str, baskets=[str]),
        'release': dict(lots=[str]),
        'resequence': {},
        'waste-priority': dict(component=str),
        'dispose': dict(disposition=str, lots=[dict(lotUid=str, qty=(int, float))]),
        'postpone': dict(po=str, arrival=str, lineIds=[str], notBefore=dict),
        'reduce': dict(po=str, needed=dict),
        'keep': dict(group=str),
        'group': dict(actions=list),
    }
    if kind not in schemas or not matches_cache(action, schemas[kind]):
        return False
    if kind == 'group':
        return all(valid_cached_action(child) for child in action['actions'])
    if kind == 'reduce':
        return all(matches_cache(qty, (int, float)) and qty >= 0 for qty in action['needed'].values())
    if kind == 'dispose':
        return (action['disposition'] in ('promotion', 'donation', 'write-off')
                and all(row['qty'] >= 0 for row in action['lots']))
    if kind == 'resequence':
        return action.get('priority', 'due') == 'due'
    if kind == 'postpone':
        from .packplan import validate_policies
        try:
            validate_policies([action])
        except ValueError:
            return False
    return True


def valid_plan_cache(value, fingerprint, as_of, horizon):
    number = (int, float)
    demand = dict(openOrders=number, forecastGross=number, forecastConsumed=number,
                  forecastNet=number, total=number, horizonEnd=str)
    component = dict(componentId=str, qtyPerBasket=number, eligibleNow=number,
        inboundInHorizon=number, locationIds=[str], eligibleByLocation=[dict(locationId=str, eligibleNow=number,
            inboundInHorizon=number)], excluded=[dict(reason=str, qty=number)])
    waste_lot = dict(lotUid=str, componentId=str, units=number, value=(int, float, type(None)),
        unitCost=(int, float, type(None)), unusableDate=str, expirationDate=str,
        location=str, inbound=bool, expired=bool)
    schema = dict(asOf=str, planDate=str, snapshotDate=str, horizonDays=int, planVersion=str,
        totals={key: number for key in ('ordersDue', 'ordersPackable', 'basketsDue', 'basketsPackableNow',
                                      'basketsPackableInHorizon', 'valueDue', 'valueAtRisk')},
        baskets=[dict(productId=str, name=str, basketsDue=number, packableNow=number,
                      packableInHorizon=number, shortfall=number, valueAtRisk=number, components=[component])],
        blockers=[dict(issueUid=str, type=str, status=str, title=str, componentId=str,
            affectedBaskets=[str], affectedOrders=number, valueAtRisk=number, rootCause=str, impact=str,
            affectedOrderList=[dict(orderId=str, basket=str, qty=number, requestedShipDate=str, value=number)],
            options=[dict(option=str, name=str, description=str, savedBaskets=number, netValue=number,
                costImpact=number, savedValue=number, recommended=bool, _action=dict(kind=str))])],
        decisionCounts={key: number for key in ('shortage', 'waste', 'buying', 'humidity', 'total')},
        headline={key: number for key in ('packReadyToday', 'basketsDueThisWeek', 'wasteValue',
                                        'wasteUnits', 'unneededPoValue', 'valueAtRisk')},
        demand=dict(demand, throughHorizon=demand),
        waste=dict(lots=[waste_lot], units=number, value=number, unknownCostUnits=number),
        _allocation=dict(orders=[dict(uid=str, orderId=str, basket=str, qty=number, unitValue=number, due=str)],
            now=dict, packed=dict, stock=dict, lots=list, recipes=dict, remaining=dict, remainingByLocation=dict,
            events=[dict(lineId=str, baskets=number, day=str)],
            picks=[dict(lotUid=str, lotNumber=str, componentId=str, qty=number, zone=str,
                basketProductId=str, salesOrderId=str, salesOrderLineId=str, day=str, inbound=bool)]))
    if not matches_cache(value, schema) or not finite_cache_tree(value):
        return False
    # Graphs and shared-decision exposure need the merged location/line contract.
    for blocker in value['blockers']:
        if blocker['type'] not in ('shortage', 'humidity'):
            continue
        if not matches_cache(blocker, dict(locationIds=[str], componentLocations=dict,
            _affectedLineIds=[str], _affectedLines=[dict(lineId=str, orderId=str, source=str, value=number)],
            affectedOrderList=[dict(lineId=str)])):
            return False
        if blocker['type'] == 'humidity' and not isinstance(blocker.get('alertDate'), str):
            return False
        if not all(isinstance(component, str) and matches_cache(locations, [str])
                   for component, locations in blocker['componentLocations'].items()):
            return False
    allocation = value['_allocation']
    return (value['planVersion'] == fingerprint and value['asOf'] == as_of
            and value['planDate'] == as_of and value['horizonDays'] == horizon
            and all(valid_cached_action(option['_action'])
                    for blocker in value['blockers'] for option in blocker['options'])
            and all(matches_cache(allocation['packed'].get(row['uid']), number)
                    and matches_cache(allocation['now'].get(row['uid']), number)
                    for row in allocation['orders']))


def valid_simulation_cache(value, start, end, policy):
    number = (int, float)
    metrics = {key: number for key in ('basketsPacked', 'ordersShippedOnTime', 'ordersLate',
        'valueShippedOnTime', 'valueLost', 'wasteValue', 'wasteUnits', 'poCash', 'poCashSaved',
        'poCashDeferred', 'recoveryValue', 'dispositionCostValue')}
    if not matches_cache(value, dict(snapshotDate=str, planDate=str, policy=str,
        days=[dict(metrics, date=str)], totals=dict(metrics, decisionCost=number, netValue=number))) or not finite_cache_tree(value):
        return False
    expected = [(date.fromisoformat(start) + timedelta(days=i)).isoformat()
                for i in range((date.fromisoformat(end) - date.fromisoformat(start)).days + 1)]
    return value['planDate'] == start and value['policy'] == policy and [row['date'] for row in value['days']] == expected


def evaluated(data, as_of, horizon, with_options=True):
    from .packplan import version, validate_quantities, recipes, settings
    # A cached projection never makes invalid current source data acceptable.
    validate_quantities(data)
    recipes(data)
    settings(data)
    key = 'plan-' + str(as_of) + '-' + str(horizon)
    fingerprint = version(data, as_of, horizon)
    cached = query('SELECT payload FROM BasketReady_Data.Scenario WHERE uid=?', key) if with_options else []
    if cached:
        try:
            previous = json.loads(cached[0][0])
            valid = valid_plan_cache(previous, fingerprint, str(as_of), horizon)
        except (ValueError, TypeError, RecursionError):
            valid = False
        if valid:
            previous['decisions'] = previous['blockers']
            return previous
    result = with_humidity(data, plan(data, as_of, horizon, with_options))
    result = enrich(data, result, with_options)
    if with_options:
        save('BasketReady.Data.Scenario', key, payload=json.dumps(result, allow_nan=False))
    return result


class APIError(Exception):
    def __init__(self, status, error, message, **extra):
        self.status, self.body = status, dict(error=error, message=message, **extra)


def parameters(as_of, horizon):
    as_of = today() if as_of in (None, '') else as_of
    horizon = 7 if horizon in (None, '') else horizon
    try:
        if date.fromisoformat(as_of).isoformat() != as_of:
            raise ValueError()
        n = int(horizon)
        if str(n) != str(horizon) or not 0 <= n <= 31:
            raise ValueError()
        date.fromisoformat(as_of) + timedelta(days=n)
    except (TypeError, ValueError, OverflowError):
        raise APIError(400, 'invalid-parameters', 'asOf must be YYYY-MM-DD; horizonDays an integer from 0 to 31')
    return as_of, n


def clean_blocker(b):
    b = deepcopy({key: value for key, value in b.items() if not key.startswith('_')})
    for o in b['options']:
        o.pop('_action', None)
    return display(b)


def graph(data, result, component, uid):
    b = next((b for b in result['blockers'] if (b['issueUid'] == uid if uid else
              component in b.get('relatedComponentIds', [b['componentId']]))), None)
    if not b:
        raise APIError(404, 'not-found', 'No current blocker for this component or issue')
    if b['type'] in ('waste', 'buying'):
        key = b.get('purchaseOrderId') or b['componentId']
        nodes = [dict(id=key, type='shipment' if b['type'] == 'buying' else 'component', label=b['title'], value=b['valueAtRisk']),
                 dict(id='value', type='value', label='Cost exposure', value=b['valueAtRisk'])]
        return dict(nodes=nodes, edges=[dict(**{'from':key}, to='value', label=b['type'])], valueAtRisk=b['valueAtRisk'])
    components = b.get('relatedComponentIds', [b['componentId']])
    locations = b.get('componentLocations', {
        c: b.get('locationIds', ['LOC-WARE-001']) for c in components})
    nodes = {c: dict(id=c, type='component', label=data['names'].get(c, c), value=0)
             for c in components}
    edges = []
    receipt_edges = set()
    for r in data['inbound']:
        component = r['component']
        if (component in locations and r.get('location', 'LOC-WARE-001') in locations[component]
                and r['qty'] > 0):
            key = 'shipment:' + r['shipmentId']
            node = nodes.setdefault(key, dict(id=key, type='shipment', label=r['shipmentId'], value=0))
            node['value'] += r['qty']
            if (key, component) not in receipt_edges:
                edges.append(dict(**{'from':key}, to=component, label='inbound'))
                receipt_edges.add((key, component))
    for basket in b['affectedBaskets']:
        nodes[basket] = dict(id=basket, type='basket', label=data['names'].get(basket, basket), value=0)
    # Group all affected lines by order before taking the top 20.
    grouped = {}
    required_edges = set()
    affected_lines = set(b['_affectedLineIds'])
    for r in result['_allocation']['orders']:
        missing = r['qty'] - result['_allocation']['packed'][r['uid']]
        if missing <= 0 or r['uid'] not in affected_lines:
            continue
        label = 'Forecast ' + r['due'] if r.get('source') == 'forecast' else r['orderId']
        entry = grouped.setdefault(r['orderId'], dict(value=0, baskets=set(), label=label))
        entry['value'] += missing * r['unitValue']; entry['baskets'].add(r['basket'])
        nodes[r['basket']]['value'] += missing * r['unitValue']
        for component, _ in result['_allocation']['recipes'].get(r['basket'], []):
            if component in locations and r.get('location', 'LOC-WARE-001') in locations[component]:
                nodes[component]['value'] += missing * r['unitValue']
                required_edges.add((component, r['basket']))
    edges.extend(dict(**{'from': component}, to=basket, label='required')
                 for component, basket in sorted(required_edges))
    for node in nodes.values():
        if node['type'] in ('component', 'basket'):
            node['value'] = round(node['value'], 2)
    rows = sorted(grouped.items(), key=lambda kv:(-kv[1]['value'], kv[0]))
    for oid, r in rows[:20]:
        key = 'order:' + oid
        nodes[key] = dict(id=key, type='order', label=r['label'], value=round(r['value'],2))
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
             for r in result['_allocation']['picks'] if r['day'] == result['asOf'] and not r['inbound'] and r.get('source') != 'forecast']
    for payload, in query('SELECT payload FROM BasketReady_Data.Reservation'):
        r = json.loads(payload)
        if r['day'] == result['asOf']:
            lines.append(dict(r, componentName=data['names'].get(r['componentId'], r['componentId'])))
    for r in lines:
        r.pop('day', None); r.pop('inbound', None)
    lines.sort(key=lambda r:(r['zone'], r['componentId'], r['lotUid'], r['salesOrderLineId']))
    return dict(lines=lines, planVersion=result['planVersion'])


def dispatch(endpoint, uid='', as_of='', horizon='7', component='', body='', start='', end='', policy='none', decision_type='', offset='0', limit='10'):
    try:
        if endpoint not in ('plan', 'decisions', 'blocker', 'graph', 'picks', 'decide', 'simulate'):
            raise APIError(404, 'not-found', 'Unknown endpoint')
        as_of, horizon = parameters(as_of, horizon)
        if endpoint == 'graph' and not component and not uid:
            raise APIError(400, 'invalid-parameters', 'componentId or issueUid is required')
        if endpoint == 'decisions':
            if decision_type and decision_type not in ('shortage', 'waste', 'buying', 'humidity'):
                raise APIError(400, 'invalid-type', 'type must be shortage, waste, buying or humidity')
            try:
                if str(int(offset)) != str(offset) or str(int(limit)) != str(limit) or int(offset) < 0 or not 1 <= int(limit) <= 100:
                    raise ValueError()
                offset, limit = int(offset), int(limit)
            except (ValueError, TypeError, OverflowError):
                raise APIError(400, 'invalid-parameters', 'offset must be a nonnegative integer; limit must be 1..100')
        if endpoint == 'simulate':
            start = start or as_of
            end = end or '2027-01-31'
            try:
                if date.fromisoformat(start).isoformat() != start or date.fromisoformat(end).isoformat() != end:
                    raise ValueError()
                if start < '2026-12-14' or end > '2027-01-31':
                    raise ValueError()
                if policy not in ('none', 'recommended') or start > end:
                    raise ValueError()
                stored = query("SELECT payload FROM BasketReady_Data.Scenario WHERE uid='initial'")
                if not stored:
                    raise APIError(503, 'baseline-not-ready', 'Simulation baseline has not been installed')
            except (ValueError, TypeError):
                raise APIError(400, 'invalid-parameters', 'Simulation requires 2026-12-14 <= from <= to <= 2027-01-31 and policy none or recommended')
            return 200, display(simulation_result(json.loads(stored[0][0]), start, end, policy))
        if endpoint == 'decide':
            return 200, decide(uid, body, as_of, horizon)
        with locked():
            data = snapshot(as_of)
            result = evaluated(data, as_of, horizon)
            if endpoint in ('plan', 'decisions'):
                sync_issues(data, result)
            else:
                states = dict(query('SELECT uid,status FROM SC_Data.Issue'))
                for blocker in result['blockers']:
                    blocker['status'] = states.get(blocker['issueUid'], 'open')
        if endpoint == 'plan':
            return 200, public_plan(result)
        if endpoint == 'decisions':
            return 200, decision_page(result, decision_type, offset, limit)
        if endpoint == 'blocker':
            found = next((b for b in result['blockers'] if b['issueUid'] == uid), None)
            if not found:
                raise APIError(404, 'not-found', 'No current blocker with this issue uid')
            return 200, clean_blocker(found)
        if endpoint == 'graph':
            return 200, graph(data, result, component, uid)
        if endpoint == 'picks':
            return 200, display(pick_list(data, result))
        raise APIError(404, 'not-found', 'Unknown endpoint')
    except APIError as exc:
        return exc.status, exc.body
    except ValueError:
        return 422, dict(error='invalid-planning-data', message='Planning data is invalid; correct the source records before retrying')



def simulation_result(baseline, start, end, policy):
    from .simulation import simulate
    from .packplan import version, validate_quantities, recipes, settings
    validate_quantities(baseline)
    recipes(baseline)
    settings(baseline)
    key = 'simulation-' + policy + '-' + start + '-' + end
    fingerprint = version(baseline, start, (date.fromisoformat(end)-date.fromisoformat(start)).days)
    rows = query('SELECT payload FROM BasketReady_Data.Scenario WHERE uid=?', key)
    if rows:
        try:
            cached = json.loads(rows[0][0])
            valid = (isinstance(cached, dict) and cached.get('inputVersion') == fingerprint
                     and valid_simulation_cache(cached.get('result'), start, end, policy))
        except (ValueError, TypeError, RecursionError):
            valid = False
        if valid:
            return cached['result']
    result = simulate(baseline, start, end, policy)
    save('BasketReady.Data.Scenario', key, payload=json.dumps(dict(inputVersion=fingerprint, result=result), allow_nan=False))
    return result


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
    start = day(result['asOf'])
    end = start + timedelta(days=result['horizonDays'])
    released = {p['lotUid'] for p in data['policies'] if p['kind'] == 'release'}
    def active(hold):
        return day(hold['from']) <= end and (not hold.get('to') or day(hold['to']) >= start)
    reused = {}
    for blocker in list(result['blockers']):
        for lot in data['lots']:
            if (lot['component'] != blocker['componentId'] or lot['uid'] in released
                    or lot['quantity'] <= lot.get('reserved', 0)
                    or lot.get('location', 'LOC-WARE-001') not in blocker['locationIds']):
                continue
            for h in lot.get('holds', []):
                if not h.get('issueUid') or not active(h):
                    continue
                reused.setdefault(h['issueUid'], []).append(blocker)
    for uid, blockers in reused.items():
        components = sorted({b['componentId'] for b in blockers})
        affected_locations = {(b['componentId'], location) for b in blockers for location in b['locationIds']}
        held = [l for l in data['lots'] if (l['component'], l.get('location', 'LOC-WARE-001')) in affected_locations
                and l['uid'] not in released and l['quantity'] > l.get('reserved', 0)
                and any(h.get('issueUid') == uid and active(h) for h in l.get('holds', []))]
        if not held:
            continue
        affected_locations = {(lot['component'], lot.get('location', 'LOC-WARE-001')) for lot in held}
        b = deepcopy(blockers[0]); b['issueUid'] = uid; b['type'] = 'humidity'
        b['alertDate'] = min(day(h['from']) for lot in held for h in lot['holds']
                             if h.get('issueUid') == uid and active(h)).isoformat()
        b['title'] = 'Inspect moisture-sensitive lots in exposed zones'
        b['rootCause'] = 'Native daily humidity alert affects dock and ambient lots. Outdoor weather is an inspection proxy.'
        b['relatedComponentIds'] = components
        b['locationIds'] = sorted({location for _, location in affected_locations})
        b['componentLocations'] = {c: sorted(location for component, location in affected_locations
                                              if component == c) for c in components}
        blocked_lines = {line for blocker in blockers for line in blocker['_affectedLineIds']}
        affected = []
        for row in result['_allocation']['orders']:
            missing = row['qty'] - result['_allocation']['packed'][row['uid']]
            if missing > 0 and row['uid'] in blocked_lines and any((c, row.get('location', 'LOC-WARE-001')) in affected_locations
                                   for c, _ in result['_allocation']['recipes'][row['basket']]):
                affected.append(dict(lineId=row['uid'], orderId=row['orderId'], source=row.get('source', 'orders'), customer=row.get('customer', ''), basket=row['basket'],
                    qty=missing, requestedShipDate=row['due'], value=missing*row['unitValue']))
        b['_affectedLineIds'] = sorted(r['lineId'] for r in affected)
        b['_affectedLines'] = [{k: r[k] for k in ('lineId', 'orderId', 'source', 'value')} for r in affected]
        b['affectedBaskets'] = sorted({r['basket'] for r in affected})
        sales = [r for r in affected if r['source'] != 'forecast']
        b['affectedOrders'] = len({r['orderId'] for r in sales})
        b['valueAtRisk'] = round(sum(r['value'] for r in affected), 2)
        b['affectedOrderList'] = sorted(sales, key=lambda r:(-r['value'], r['orderId'], r['basket']))[:50]
        b['impact'] = f"{sum(r['qty'] for r in affected):,.0f} unfilled baskets exposed to this humidity event; overlaps component blockers."
        # The full shared plan is evaluated for each action; overlapping risks are not additive.
        b['options'] = options(data, b, start, result['horizonDays'], result['totals'], held, [],
                               allow_substitutions=False)
        b['options'] = [o for o in b['options'] if o['_action']['kind'] in ('release','resequence')][:2]
        for i,o in enumerate(b['options']):
            o['option'] = chr(65+i)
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
                                 supportingData=json.dumps({k:display(o)[k] for k in ('savedValue', 'savedBaskets', 'netValue', 'cashSaved', 'cashDeferred', 'futureWasteAvoided', 'movedUnits', 'recoveredUnits') if k in o})).items():
            setattr(scenario, field, value)
        analysis.scenarios.Insert(scenario)
    analysis.recommendation = blocker.get('why', '')[:512]
    analysis.rootCauseAnalysis = blocker['rootCause'][:512]
    analysis.impactAnalysis = blocker['impact'][:512]
    checked(analysis._Save())


def sync_issues(data, result):
    import iris
    from .install import api
    existing = {r[0]: r[1] for r in query('SELECT uid,status FROM SC_Data.Issue')}
    active = set()
    for b in result['blockers']:
        uid = b['issueUid']; active.add(uid)
        decision = query('SELECT state FROM BasketReady_Data.Decision WHERE uid=?', uid)
        if decision and decision[0][0] == 'pending':
            b['status'] = existing.get(uid, 'closed')
            continue
        old = query('SELECT planVersion FROM BasketReady_Data.Blocker WHERE uid=?', uid)
        if not old or old[0][0] != result['planVersion']:
            save('BasketReady.Data.Blocker', uid, payload=json.dumps(dict(b, options=[dict(display(o), _action=o['_action']) for o in b['options']])), planVersion=result['planVersion'],
                 asOf=result['asOf'], horizon=result['horizonDays'])
        issue = open_record('SC.Data.Issue', uid)
        is_new = issue is None
        rerun = False
        if is_new:
            issue = iris.cls('SC.Data.Issue')._New()
            issue.uid = uid
            issue.triggerType = 'API'; issue.triggerObjectId = 'BasketReadyPack'
            issue.impactedObjectType = 'PurchaseOrder' if b.get('purchaseOrderId') else 'Product'
            issue.impactedObjectId = b.get('purchaseOrderId') or b['componentId']
            issue.source = 'BasketReady'
        elif issue.processName != 'BasketReady.Process.BlockerAnalysis':
            rerun = True
        if b.get('purchaseOrderId') and (issue.impactedObjectType != 'PurchaseOrder' or issue.impactedObjectId != b['purchaseOrderId']):
            issue.impactedObjectType = 'PurchaseOrder'
            issue.impactedObjectId = b['purchaseOrderId']
            checked(issue._Save())
        if b.get('reviewed') and issue is not None:
            b['status'] = 'closed'
            continue
        if issue.status in ('closed', 'workflow action error'):
            issue.status = 'open'; rerun = True
        issue.description = b['title'][:128]
        issue.processName = 'BasketReady.Process.BlockerAnalysis'
        issue.issueCategory = b['type']; issue.severity = 2; issue.urgency = 2
        issue.issueData = json.dumps(dict(valueAtRisk=b['valueAtRisk'], affectedBaskets=b['affectedBaskets']), separators=(',', ':'))
        if is_new or rerun or not old or old[0][0] != result['planVersion']:
            checked(issue._Save())
        dirty = iris.gref('^BasketReady')['scenarioDirty', uid]
        if rerun:
            latest = query('SELECT TOP 1 status FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? ORDER BY runSequence DESC', issue._Id())
            running = latest and latest[0][0] not in ('workflow', 'completed', 'failed', 'terminated')
            if running:
                # A reset or fast recurrence can race the asynchronous analysis worker.
                # Reuse that worker, then refresh its scenarios once it reaches workflow.
                iris.gref('^BasketReady')['scenarioDirty', uid] = 1
            else:
                api('/api/SC/scbi/v1/runissueanalysis/' + uid, {'processName': issue.processName})
        elif (old and old[0][0] != result['planVersion']) or dirty:
            update_scenarios(issue, b)
            if issue.status == 'workflow':
                iris.gref('^BasketReady')['scenarioDirty', uid] = 0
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
        return sync_issues(data, evaluated(data, as_of, 7))


def completed_workflow(uid, option, analysis_id, triggered=False):
    """Accept native completion only for the exact analysis and selected option."""
    issues = query('SELECT ID,status,resolutionType FROM SC_Data.Issue WHERE uid=?', uid)
    rows = query('SELECT TOP 1 ID,actionTaken,resolution,workflowId FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? ORDER BY runSequence DESC', issues[0][0]) if issues else []
    return bool(issues and ((triggered and issues[0][1] == 'workflow action triggered')
                or (not triggered and issues[0][1] == 'closed' and issues[0][2] == 'bpl'))
                and rows and str(rows[0][0]) == str(analysis_id) and rows[0][1] == option
                and rows[0][2] == 'workflowAction' and rows[0][3])


def acknowledge_workflow(uid, option, analysis_id):
    import iris, time
    # The resumed BPL can arrive before completeissueworkflow commits its status.
    deadline = time.monotonic() + 3
    while True:
        if completed_workflow(uid, option, analysis_id):
            return
        issue = open_record('SC.Data.Issue', uid)
        checked(issue._Reload())
        status = iris.cls('SC.Core.Util.IssueUtil').WorkflowActionStatus(uid, 1)
        if completed_workflow(uid, option, analysis_id):
            return
        try:
            checked(status)
            return
        except RuntimeError as exc:
            if 'is not in Workflow action triggered status' in str(exc) and completed_workflow(uid, option, analysis_id, triggered=True):
                # SCO 1.7.3 can reject this transition even while SQL confirms the
                # exact triggered workflow. Complete that native Issue directly;
                # never use this fallback for another analysis, option or closure.
                checked(issue._Reload())
                issue.status = 'closed'
                issue.resolutionType = 'bpl'
                issue.resolutionNote = 'Applied native workflow option ' + option
                checked(issue._Save())
                return
            if time.monotonic() >= deadline:
                states = query('SELECT status,resolutionType FROM SC_Data.Issue WHERE uid=?', uid)
                raise RuntimeError('Native workflow acknowledgement timed out: ' + str(states))
            time.sleep(.05)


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
        result = evaluated(data, as_of, horizon)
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
        latest = query('SELECT TOP 1 ID FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? ORDER BY runSequence DESC', issue._Id())
        analysis_id = latest[0][0] if latest else None
        if issue.status != ('workflow action triggered' if native else 'workflow') and not (native and completed_workflow(uid, payload['option'], analysis_id)):
            raise APIError(409, 'workflow-not-ready', 'Native analysis is not awaiting a decision')
        if query("SELECT uid FROM BasketReady_Data.Decision WHERE state='pending'"):
            raise APIError(409, 'decision-in-progress', 'Another packing decision is being applied')
        iris.tstart()
        try:
            update_scenarios(issue, b)
            save('BasketReady.Data.Decision', uid, optionNumber=payload['option'], planVersion=result['planVersion'],
                 state='pending', comment=payload.get('comment', ''), payload=json.dumps(dict(action=option['_action'],
                    asOf=as_of, horizon=horizon, analysisId=str(analysis_id))), result='')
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


def apply_decision(uid, option_number, analysis_id=''):
    import iris
    from .packplan import apply_action, version
    with locked():
        decision = open_record('BasketReady.Data.Decision', uid)
        cached = query('SELECT planVersion,asOf,horizon FROM BasketReady_Data.Blocker WHERE uid=?', uid)[0]
        issue = open_record('SC.Data.Issue', uid)
        latest = query('SELECT TOP 1 ID FROM SC_Core_Data_Internal.IssueAnalysis WHERE issueId=? ORDER BY runSequence DESC', issue._Id())
        if analysis_id and (not latest or str(latest[0][0]) != str(analysis_id)):
            return  # A terminated older BPL must not act on a replacement workflow.
        if decision is None or (decision.state == 'applied' and decision.planVersion != cached[0]):
            # Direct native workflow users get the same guarded decision path, including reopened issues.
            prepare(uid, dict(option=option_number, planVersion=cached[0]), cached[1], int(cached[2]), native=True)
            decision = open_record('BasketReady.Data.Decision', uid)
        if decision.state == 'applied':
            return
        request = json.loads(decision.payload)
        if analysis_id and str(request.get('analysisId')) != str(analysis_id):
            return
        data = snapshot(request['asOf'])
        if decision.planVersion != version(data, request['asOf'], request['horizon']) or decision.optionNumber != option_number:
            decision.state = 'failed'; checked(decision._Save())
            checked(iris.cls('SC.Core.Util.IssueUtil').WorkflowActionStatus(uid, 0))
            return
        changed = apply_action(data, request['action'], request['asOf'])
        changed_plan = plan(changed, request['asOf'], request['horizon'], with_options=False)
        iris.tstart()
        try:
            # SCO can synchronize a completed workflow task while we calculate.
            # Acknowledge it before the slow projection, in the same transaction
            # as every native effect and the durable receipt.
            acknowledge_workflow(uid, option_number, request.get('analysisId'))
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
            persist_operational_action(uid, action, data, request['asOf'])
            count = 0
            action_key = uid + '-' + str(decision.planVersion)
            reserve = action['kind'] in ('expedite', 'release', 'substitute', 'resequence')
            expected_lines = {r['salesOrderLineId'] for r in changed_plan['_allocation']['picks'] if r['inbound'] and r['day'] == request['asOf']}
            for r in changed_plan['_allocation']['picks']:
                if not reserve or r.get('source') == 'forecast' or r['salesOrderLineId'] in expected_lines or r['inbound'] or r['day'] != request['asOf']:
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
                if reserve and not e['lineId'].startswith('FC-') and e['lineId'] not in expected_lines and e['day'] == request['asOf']:
                    save('BasketReady.Data.Allocation', f'{action_key}-{i}', decisionUid=action_key, lineId=e['lineId'],
                         baskets=e['baskets'], packDay=e['day'])
            receipt_uid = uid + '-' + str(decision.planVersion)
            save('BasketReady.Data.DecisionReceipt', receipt_uid, optionNumber=option_number, result='')
            new_data = snapshot(request['asOf'])
            new_plan = evaluated(new_data, request['asOf'], request['horizon'])
            result = dict(snapshotDate=new_data['snapshotDate'], planDate=request['asOf'],
                          issueUid=uid, option=option_number, status='closed', reservations=count,
                          pickListLines=len(pick_list(new_data, new_plan)['lines']), planVersion=new_plan['planVersion'], replayed=False)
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
    from .packdata import number
    return number(value)


def persist_operational_action(uid, action, data, as_of):
    """Called inside the decision transaction. Native rows and receipt commit together."""
    import iris
    kind = action['kind']
    if kind == 'group':
        for child in action['actions']:
            persist_operational_action(uid, child, data, as_of)
        return
    if kind == 'dispose':
        from hashlib import sha256
        for row in action['lots']:
            lot = open_record('SC.Data.ProductInventory', row['lotUid'])
            prior = sum(float(r[0]) for r in query('SELECT quantity FROM SC_Data.PackDisposition WHERE lotUid=?', row['lotUid']))
            available = number_or_zero(lot.quantity) - number_or_zero(lot.quantityReserved) - prior
            if row['qty'] > available + 1e-5:
                raise RuntimeError('Disposition exceeds unreserved inventory')
            record_uid = 'D-' + sha256((uid + row['lotUid'] + str(prior)).encode()).hexdigest()[:40]
            save('SC.Data.PackDisposition', record_uid, lotUid=row['lotUid'], quantity=row['qty'],
                 disposition=action['disposition'], decisionUid=uid)
    if kind not in ('postpone', 'reduce'):
        return
    po = open_record('SC.Data.PurchaseOrder', action['po'])
    po.changeOrderDate = as_of + ' 00:00:00'
    if kind == 'postpone':
        for line_id in action.get('lineIds', []):
            line = open_record('SC.Data.PurchaseOrderLine', line_id)
            original = next(r for r in data['poLines'] if r['uid'] == line_id)
            # Preserve later requested dates and unrelated components on the PO.
            line.requestedDeliveryDate = max(str(original['due'])[:10], action['arrival']) + ' 00:00:00'
            checked(line._Save())
        dates = query("SELECT COALESCE(requestedDeliveryDate,?) FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId=? AND (status IS NULL OR status NOT IN ('Closed','Cancelled'))", po.requestedDeliveryDate, action['po'])
        if dates:
            po.requestedDeliveryDate = min(str(r[0]) for r in dates)
    else:
        for line_id, needed in action['needed'].items():
            line = open_record('SC.Data.PurchaseOrderLine', line_id)
            original = next(r for r in data['poLines'] if r['uid'] == line_id)
            line.quantity = original['received'] + needed
            line.value = round(float(line.quantity) * original['unitCost'], 2)
            if needed <= 1e-8:
                line.status = 'Closed'
            checked(line._Save())
        po.orderValue = sum(number_or_zero(r[0]) for r in query('SELECT value FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId=?', action['po']))
        if not query("SELECT uid FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId=? AND (status IS NULL OR status NOT IN ('Closed','Cancelled'))", action['po']):
            po.orderStatus = 'Closed'
    checked(po._Save())
