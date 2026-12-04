"""Offline boundary checks for request validation and normalized database snapshots."""
from contextlib import nullcontext
from decimal import Decimal
from pathlib import Path
import json
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready import logic, packdata, packservice, runtime


@pytest.mark.parametrize('horizon', [0, '0'])
def test_zero_horizon_keeps_same_day(horizon):
    assert packservice.parameters('2026-12-14', horizon) == ('2026-12-14', 0)


@pytest.mark.parametrize('horizon', [False, True, 1.5, '1.0', '01', '-1', '32', float('inf')])
def test_invalid_horizons_are_client_errors(horizon):
    with pytest.raises(packservice.APIError) as caught:
        packservice.parameters('2026-12-14', horizon)
    assert caught.value.status == 400


def test_horizon_cannot_overflow_calendar():
    with pytest.raises(packservice.APIError) as caught:
        packservice.parameters('9999-12-31', 1)
    assert caught.value.status == 400


@pytest.mark.parametrize('endpoint,kwargs,status', [
    ('missing', {}, 404),
    ('graph', {}, 400),
    ('decisions', {'decision_type': 'unknown'}, 400),
    ('decisions', {'offset': '-1'}, 400),
    ('decisions', {'limit': '101'}, 400),
    ('simulate', {'start': '2026-12-14', 'end': '2026-12-13'}, 400),
    ('simulate', {'policy': 'unknown'}, 400),
])
def test_invalid_requests_do_not_read_or_update_planning_state(monkeypatch, endpoint, kwargs, status):
    def forbidden(*args, **options):
        pytest.fail('Invalid request accessed planning state')
    for name in ('query', 'snapshot', 'locked', 'sync_issues'):
        monkeypatch.setattr(packservice, name, forbidden)
    actual, _ = packservice.dispatch(endpoint, as_of='2026-12-14', **kwargs)
    assert actual == status


def test_invalid_snapshot_returns_safe_structured_error(monkeypatch):
    monkeypatch.setattr(packservice, 'locked', nullcontext)
    def invalid(*args):
        raise ValueError('Internal source details')
    monkeypatch.setattr(packservice, 'snapshot', invalid)
    status, body = packservice.dispatch('plan', as_of='2026-12-14')
    assert status == 422 and body['error'] == 'invalid-planning-data'
    assert 'Internal source details' not in json.dumps(body)


@pytest.mark.parametrize('value', [float('nan'), float('inf'), '-Infinity', Decimal('NaN'), True, {}, []])
def test_snapshot_numbers_reject_nonfinite_or_nonnumeric_values(value):
    with pytest.raises(ValueError):
        packdata.number(value)
    with pytest.raises(ValueError):
        packservice.number_or_zero(value)


@pytest.mark.parametrize('value', [None, '', 0, '0', Decimal('0')])
def test_absent_numeric_values_keep_documented_zero_default(value):
    assert packdata.number(value) == 0


def inventory_row(**updates):
    row = dict(uid='L', lotNumber='LOT', locationId='WARE', quantity=5,
               reserved=0, expirationDate='2027-02-01')
    row.update(updates)
    return row


@pytest.mark.parametrize('field,value', [
    ('quantity', float('nan')), ('quantity', float('inf')),
    ('quantity', '1e1000'), ('quantity', -1), ('quantity', True),
    ('reserved', -1), ('reserved', float('nan')), ('reserved', 'bad'),
    ('quantity', '1e1000000'), ('reserved', '1e1000000'),
    ('quantity', '1e-1000'), ('reserved', '1e-1000'),
])
def test_fefo_rejects_inventory_that_could_invent_available_stock(field, value):
    row = inventory_row()
    row[field] = value
    with pytest.raises(ValueError):
        logic.lot_list([row], 'C', '2026-12-14')


def test_overreservation_exposes_zero_available_stock():
    row = inventory_row()
    row['reserved'] = 7
    actual = logic.lot_list([row], 'C', '2026-12-14')[0]
    assert actual['available'] == 0
    assert actual['reason'] == 'no available quantity' and not actual['eligible']


@pytest.mark.parametrize('quantity,reserved,expected', [('0.3', '0.1', .2), ('5e-324', 0, 5e-324)])
def test_fefo_preserves_representable_positive_inventory(quantity, reserved, expected):
    actual = logic.lot_list([inventory_row(quantity=quantity, reserved=reserved)], 'C', '2026-12-14')[0]
    assert actual['available'] == expected
    assert actual['eligible']
    json.dumps(actual, allow_nan=False)


@pytest.mark.parametrize('min_days', [True, False, 2.5, '2.5', '02', ' 2', float('inf')])
def test_fefo_rejects_noncanonical_min_days_before_query(monkeypatch, min_days):
    def forbidden(*args):
        pytest.fail('Invalid request queried inventory')
    monkeypatch.setattr(runtime, 'query', forbidden)
    status, _ = runtime.lots('C', '2026-12-14', min_days)
    assert status == 400


@pytest.mark.parametrize('quantity', [float('nan'), '1e1000000', '1e-1000'])
def test_fefo_invalid_inventory_is_not_serialized_as_nonfinite_json(monkeypatch, quantity):
    def query(sql, *args):
        if 'FROM SC_Data.Product ' in sql:
            return [('C',)]
        return [('L', 'LOT', 'WARE', quantity, 0, '2027-02-01')]
    monkeypatch.setattr(runtime, 'query', query)
    status, body = runtime.lots('C', '2026-12-14')
    assert status == 422
    json.dumps(body, allow_nan=False)


@pytest.mark.parametrize('threshold', [True, None, '70', float('nan'), float('inf'), 10**1000])
def test_invalid_humidity_threshold_has_consistent_validation(threshold):
    with pytest.raises(ValueError):
        logic.humidity_days([], threshold)


def mock_snapshot(monkeypatch, tables):
    clock = SimpleNamespace(SnapshotISO=lambda: '2026-12-11')
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: clock))
    def query(sql, *args):
        for marker, rows in tables.items():
            if marker in sql:
                return rows
        return []
    monkeypatch.setattr(packdata, 'query', query)


def test_supplier_delay_uses_documented_positive_late_receipts(monkeypatch):
    mock_snapshot(monkeypatch, {
        'FROM SC_Data.SupplyShipmentLine': [
            ('S1', 'OLD1', 'P1', 'C', 5, 'SUP', '2026-12-05', None, '2026-12-03', None, None, 'SHIP1'),
            ('S2', 'OLD2', 'P2', 'C', 5, 'SUP', '2026-12-03', None, '2026-12-03', None, None, 'SHIP2'),
            ('S3', 'OLD3', 'P3', 'C', 5, 'SUP', '2026-12-03', None, None, None, None, 'SHIP3'),
        ],
        'FROM SC_Data.PurchaseOrderLine l JOIN': [
            ('OPEN', 'PO', 'C', 10, 'SUP', '2026-12-15', 'WARE', 20),
        ],
    })
    result = packdata.snapshot('2026-12-14')
    assert result['inbound'][0]['delay'] == 2
    assert result['inbound'][0]['qty'] == 10


def test_policy_snapshot_restores_numeric_application_order(monkeypatch):
    ids = [10, 2, 1, 0, 11, 3, 9, 8, 7, 6, 5, 4]
    mock_snapshot(monkeypatch, {'FROM BasketReady_Data.Policy': [
        (f'P-{i}', json.dumps({'kind': 'resequence', 'index': i})) for i in ids
    ]})
    assert [row['index'] for row in packdata.snapshot('2026-12-14')['policies']] == list(range(12))


def test_disposition_projection_uses_one_pass_without_increasing_stock(monkeypatch):
    count = 1000
    mock_snapshot(monkeypatch, {
        'FROM SC_Data.ProductInventory': [
            (f'L{i}', 'C', 10, 2, '2027-02-01', f'LOT{i}', 'WARE') for i in range(count)
        ],
        'FROM SC_Data.PackDisposition': [
            (f'D{i}', f'L{i}', 5, 'donate') for i in range(count)
        ],
    })
    calls = 0
    original = packdata.number
    def counted(value):
        nonlocal calls
        calls += 1
        return original(value)
    monkeypatch.setattr(packdata, 'number', counted)
    result = packdata.snapshot('2026-12-14')
    assert len(result['lots']) == count
    assert all(row['quantity'] == 5 and row['reserved'] == 2 for row in result['lots'])
    assert calls == 3 * count


def test_negative_disposition_cannot_increase_inventory(monkeypatch):
    mock_snapshot(monkeypatch, {'FROM SC_Data.PackDisposition': [('D', 'L', -1, 'donate')]})
    with pytest.raises(ValueError, match='nonnegative'):
        packdata.snapshot('2026-12-14')


@pytest.mark.parametrize('actual', ['2026-12-10', None])
def test_negative_received_or_pending_shipment_cannot_expand_open_purchase(monkeypatch, actual):
    mock_snapshot(monkeypatch, {
        'FROM SC_Data.SupplyShipmentLine': [
            ('S', 'OPEN', 'PO', 'C', -5, 'SUP', actual, '2026-12-15', '2026-12-15', None, None, 'SHIP'),
        ],
        'FROM SC_Data.PurchaseOrderLine l JOIN': [
            ('OPEN', 'PO', 'C', 10, 'SUP', '2026-12-15', 'WARE', 20),
        ],
    })
    with pytest.raises(ValueError, match='nonnegative'):
        packdata.snapshot('2026-12-14')


def test_short_simulation_consumes_forecast_with_orders_in_entire_bucket():
    from basketready.simulation import simulate
    from test_packplan import fixture
    data = fixture()
    data['orders'][0].update(qty=10, due='2026-12-23')
    data['lots'][0]['quantity'] = 100
    data['forecast'] = [dict(uid='F', basket='P', location='LOC-WARE-001',
                             start='2026-12-14', days=10, qty=10)]
    result = simulate(data, '2026-12-14', '2026-12-15', 'none')
    assert result['totals']['basketsPacked'] == 0
    assert result['totals']['ordersLate'] == 0


def test_simulation_rejects_bad_demand_before_filtering_it_out():
    from basketready.simulation import simulate
    from test_packplan import fixture
    data = fixture()
    data['orders'][0]['qty'] = float('nan')
    with pytest.raises(ValueError):
        simulate(data, '2026-12-14', '2026-12-15', 'none')


def test_simulation_receipts_have_correct_individual_cost_and_are_not_repeated():
    from basketready.simulation import simulate
    from test_packplan import fixture
    data = fixture()
    data['orders'] = []
    data['lots'] = []
    data['inbound'] = [dict(uid=f'I{i}', po=f'PO{i}', component='C', qty=i + 1,
                            unitCost=2 + i, eta='2026-12-14') for i in range(50)]
    result = simulate(data, '2026-12-14', '2026-12-15', 'none')
    expected = sum((i + 1) * (i + 2) for i in range(50))
    assert result['totals']['poCash'] == expected
    assert result['days'][0]['poCash'] == expected
    assert result['days'][1]['poCash'] == 0


def test_simulation_books_ancient_expired_stock_once_without_calendar_underflow():
    from basketready.simulation import simulate
    from test_packplan import fixture
    data = fixture()
    data['lots'][0].update(expiry='0001-01-01', quantity=5, reserved=1)
    data['unitCosts'] = {'C': 2}
    result = simulate(data, '2026-12-14', '2026-12-15', 'none')
    assert result['totals']['wasteUnits'] == 4
    assert result['totals']['wasteValue'] == 8
    assert result['days'][1]['wasteUnits'] == 0
    assert result['totals']['basketsPacked'] == 0


@pytest.mark.parametrize('invalid_disposition', [None, -1, float('nan'), float('inf')])
def test_lot_json_preserves_invalid_inventory_status(monkeypatch, invalid_disposition):
    import textwrap
    source = (Path(__file__).resolve().parents[1] / 'src/cls/BasketReady/API/REST.cls').read_text()
    body = source.split('ClassMethod LotJSON(', 1)[1].split('\n{\n', 1)[1].split('\n}', 1)[0]
    namespace = {}
    exec('def lot_json(item, asOf, minDays, location, nextOnly):\n' + textwrap.indent(textwrap.dedent(body), '    '), namespace)
    clock = SimpleNamespace(SnapshotISO=lambda: '2026-12-11', ISO=lambda: '2026-12-14')
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: clock,
        gref=lambda name: {'appDir': str(Path(__file__).resolve().parents[1])}))
    if invalid_disposition is None:
        monkeypatch.setattr(runtime, 'lots', lambda *args: (422, {'message': 'Invalid source inventory'}))
        def forbidden(*args):
            pytest.fail('Invalid inventory triggered an additional projection')
        monkeypatch.setattr(runtime, 'query', forbidden)
    else:
        monkeypatch.setattr(runtime, 'lots', lambda *args: (200, {'lots': [{'uid': 'L', 'available': 10}]}))
        monkeypatch.setattr(runtime, 'query', lambda *args: [('L', invalid_disposition)])
    actual = json.loads(namespace['lot_json']('C', '2026-12-14', '21', '', False))
    assert actual['status'] == 422 and actual['body']['error'] == 'invalid-inventory-data'
    assert 'if result.status=422 { set %response.Status="422 Unprocessable Entity" }' in source
    assert 'result.status=422:"Unprocessable Entity"' in source


@pytest.mark.parametrize('bad_field', ['quantity', 'bom', 'assumptions'])
def test_matching_cache_cannot_bypass_current_source_validation(monkeypatch, bad_field):
    from basketready.packplan import version
    from test_packplan import fixture
    data = fixture()
    if bad_field == 'quantity':
        data['lots'][0]['quantity'] = float('nan')
    elif bad_field == 'bom':
        data['bom'][0]['qty'] = 0
    else:
        data['assumptions'] = {'inboundShelfDays': -1}
    cached = json.dumps({'planVersion': version(data, '2026-12-14', 7), 'blockers': []})
    monkeypatch.setattr(packservice, 'query', lambda *args: [(cached,)])
    with pytest.raises(ValueError):
        packservice.evaluated(data, '2026-12-14', 7)


@pytest.mark.parametrize('cached', ['{', 'null', '[]', '{}', '{"planVersion":"old-format","blockers":[]}'])
def test_missing_invalid_or_stale_cached_plan_is_recomputed(monkeypatch, cached):
    from basketready.packplan import version
    from test_packplan import fixture
    data = fixture()
    current = {'planVersion': version(data, '2026-12-14', 7), 'blockers': []}
    calls = []
    monkeypatch.setattr(packservice, 'query', lambda *args: [(cached,)])
    monkeypatch.setattr(packservice, 'plan', lambda *args: calls.append('plan') or current)
    monkeypatch.setattr(packservice, 'with_humidity', lambda data, result: result)
    monkeypatch.setattr(packservice, 'enrich', lambda data, result, options: result)
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: calls.append('save'))
    assert packservice.evaluated(data, '2026-12-14', 7) == current
    assert calls == ['plan', 'save']


@pytest.mark.parametrize('state', ['receipt', 'applied', 'pending'])
def test_identical_decision_retry_does_not_repeat_source_reads_or_writes(monkeypatch, state):
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace())
    monkeypatch.setattr(packservice, 'locked', nullcontext)
    stored = {'issueUid': 'I', 'option': 'A', 'status': 'closed', 'replayed': False}
    record = SimpleNamespace(optionNumber='A', planVersion='v', state=state, result=json.dumps(stored))
    reads = []
    def open_record(cls, uid):
        reads.append((cls, uid))
        if cls.endswith('DecisionReceipt'):
            return record if state == 'receipt' else None
        return record
    monkeypatch.setattr(packservice, 'open_record', open_record)
    def forbidden(*args, **kwargs):
        pytest.fail('A retry repeated planning or mutation')
    for name in ('query', 'snapshot', 'evaluated', 'save', 'update_scenarios'):
        monkeypatch.setattr(packservice, name, forbidden)
    for _ in range(2):
        result = packservice.prepare('I', {'option': 'A', 'planVersion': 'v'}, '2026-12-14', 7)
        assert result == (None if state == 'pending' else dict(stored, replayed=True))
    assert reads.count(('BasketReady.Data.DecisionReceipt', 'I-v')) == 2


def test_busy_native_lock_returns_retryable_status_without_reading_snapshot(monkeypatch):
    calls = []
    bridge = SimpleNamespace(Acquire=lambda: 0, Release=lambda: calls.append('release'))
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: bridge))
    def forbidden(*args):
        pytest.fail('Busy lock allowed an unprotected snapshot')
    monkeypatch.setattr(packservice, 'snapshot', forbidden)
    status, body = packservice.dispatch('plan', as_of='2026-12-14')
    assert status == 503 and body['error'] == 'busy'
    assert calls == []


def test_successfully_acquired_lock_is_released_when_validation_fails(monkeypatch):
    calls = []
    bridge = SimpleNamespace(Acquire=lambda: 1, Release=lambda: calls.append('release'))
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: bridge))
    def invalid(*args):
        raise ValueError('Invalid source')
    monkeypatch.setattr(packservice, 'snapshot', invalid)
    assert packservice.dispatch('plan', as_of='2026-12-14')[0] == 422
    assert calls == ['release']


def test_concurrent_pending_decision_is_rejected_before_transaction(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('A second decision started mutation')
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(tstart=forbidden))
    monkeypatch.setattr(packservice, 'locked', nullcontext)
    issue = SimpleNamespace(status='workflow', _Id=lambda: 1)
    monkeypatch.setattr(packservice, 'open_record', lambda cls, uid: issue if cls == 'SC.Data.Issue' else None)
    def query(sql, *args):
        if 'FROM BasketReady_Data.Blocker' in sql:
            return [('2026-12-14', 7)]
        if 'FROM SC_Core_Data_Internal.IssueAnalysis' in sql:
            return [(2,)]
        if "state='pending'" in sql:
            return [('OTHER',)]
        pytest.fail('Unexpected query')
    monkeypatch.setattr(packservice, 'query', query)
    monkeypatch.setattr(packservice, 'snapshot', lambda *args: {})
    monkeypatch.setattr(packservice, 'evaluated', lambda *args: {'planVersion': 'v', 'blockers': [
        {'issueUid': 'I', 'options': [{'option': 'A', '_action': {'kind': 'none'}}]},
    ]})
    monkeypatch.setattr(packservice, 'save', forbidden)
    with pytest.raises(packservice.APIError) as caught:
        packservice.prepare('I', {'option': 'A', 'planVersion': 'v'}, '2026-12-14', 7)
    assert caught.value.status == 409 and caught.value.body['error'] == 'decision-in-progress'


@pytest.mark.parametrize('name', ['holiday-peak', 'supplier-outage', 'demand-spike', 'stockouts'])
def test_complete_warm_plan_cache_reuses_all_scenario_projections(monkeypatch, name):
    from basketready.demo import AS_OF, HORIZON, scenario
    data = scenario(name)
    result = packservice.enrich(data, packservice.with_humidity(data, packservice.plan(data, AS_OF, HORIZON)))
    encoded = json.dumps(result)
    monkeypatch.setattr(packservice, 'query', lambda *args: [(encoded,)])
    def forbidden(*args, **kwargs):
        pytest.fail('A complete warm cache was recalculated')
    monkeypatch.setattr(packservice, 'plan', forbidden)
    monkeypatch.setattr(packservice, 'enrich', forbidden)
    monkeypatch.setattr(packservice, 'save', forbidden)
    assert packservice.evaluated(data, AS_OF, HORIZON) == json.loads(encoded)


@pytest.mark.parametrize('path', [
    ('minimal',),
    ('totals',), ('totals', 'basketsDue'), ('headline',), ('decisionCounts',), ('baskets',),
    ('_allocation',), ('_allocation', 'picks'), ('_allocation', 'orders'), ('_allocation', 'packed'),
    ('_allocation', 'packed', 'O-1'), ('_allocation', 'picks', 0, 'lotUid'),
    ('blockers', 0, 'options'), ('blockers', 0, 'options', 0, '_action'),
])
def test_matching_truncated_plan_cache_is_recomputed(monkeypatch, path):
    from test_packplan import fixture
    data = fixture()
    data['assumptions'] = {'decisionMateriality': 0}
    complete = packservice.enrich(data, packservice.plan(data, '2026-12-14', 7))
    cached = json.loads(json.dumps(complete))
    if path == ('minimal',):
        cached = {'planVersion': complete['planVersion'], 'blockers': []}
    else:
        node = cached
        for key in path[:-1]:
            node = node[key]
        del node[path[-1]]
    calls = []
    monkeypatch.setattr(packservice, 'query', lambda *args: [(json.dumps(cached),)])
    monkeypatch.setattr(packservice, 'plan', lambda *args: calls.append('plan') or complete)
    monkeypatch.setattr(packservice, 'with_humidity', lambda data, result: result)
    monkeypatch.setattr(packservice, 'enrich', lambda data, result, options: result)
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: calls.append('save'))
    assert packservice.evaluated(data, '2026-12-14', 7) == complete
    assert calls == ['plan', 'save']


@pytest.mark.parametrize('case', ['invalid-json', 'null', 'missing-version', 'stale-version',
                                 'missing-result', 'empty-result', 'missing-total', 'missing-day'])
def test_corrupt_simulation_cache_is_rebuilt(monkeypatch, case):
    from basketready import simulation
    from basketready.packplan import version
    from test_packplan import fixture
    data = fixture()
    actual = simulation.simulate(data, '2026-12-14', '2026-12-15', 'none')
    cached = {'inputVersion': version(data, '2026-12-14', 1), 'result': json.loads(json.dumps(actual))}
    if case == 'missing-version':
        del cached['inputVersion']
    elif case == 'stale-version':
        cached['inputVersion'] = 'old-format'
    elif case == 'missing-result':
        del cached['result']
    elif case == 'empty-result':
        cached['result'] = {}
    elif case == 'missing-total':
        del cached['result']['totals']['netValue']
    elif case == 'missing-day':
        cached['result']['days'].pop()
    encoded = '{' if case == 'invalid-json' else 'null' if case == 'null' else json.dumps(cached)
    calls = []
    monkeypatch.setattr(packservice, 'query', lambda *args: [(encoded,)])
    monkeypatch.setattr(simulation, 'simulate', lambda *args: calls.append('simulate') or actual)
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: calls.append('save'))
    assert packservice.simulation_result(data, '2026-12-14', '2026-12-15', 'none') == actual
    assert calls == ['simulate', 'save']


def test_complete_simulation_cache_is_reused(monkeypatch):
    from basketready import simulation
    from basketready.packplan import version
    from test_packplan import fixture
    data = fixture()
    result = simulation.simulate(data, '2026-12-14', '2026-12-15', 'none')
    encoded = json.dumps({'inputVersion': version(data, '2026-12-14', 1), 'result': result})
    monkeypatch.setattr(packservice, 'query', lambda *args: [(encoded,)])
    def forbidden(*args, **kwargs):
        pytest.fail('A complete warm simulation was recalculated')
    monkeypatch.setattr(simulation, 'simulate', forbidden)
    monkeypatch.setattr(packservice, 'save', forbidden)
    assert packservice.simulation_result(data, '2026-12-14', '2026-12-15', 'none') == result
