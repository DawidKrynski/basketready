"""Persisted source and cache boundaries must fail closed before side effects."""
from copy import deepcopy
from decimal import Decimal
import json

import pytest

from test_packplan import fixture
from test_runtime_edgecases import mock_snapshot
from basketready import packdata, packservice


@pytest.mark.parametrize('value', ['1e-1000', '-1e-1000', Decimal('1e-1000')])
def test_snapshot_quantity_underflow_cannot_disappear_as_zero(value):
    with pytest.raises(ValueError, match='supported range'):
        packdata.quantity(value)


def test_individual_negative_sales_shipments_cannot_hide_in_a_total(monkeypatch):
    mock_snapshot(monkeypatch, {
        'FROM SC_Data.SalesShipmentLine': [('LINE', 5), ('LINE', -1)],
    })
    with pytest.raises(ValueError, match='nonnegative'):
        packdata.snapshot('2026-12-14')


def test_split_sales_shipments_are_summed_once_per_order_line(monkeypatch):
    mock_snapshot(monkeypatch, {
        'FROM SC_Data.BOM': [('P', 'C', 1, False, None)],
        'FROM SC_Data.SalesShipmentLine': [('LINE', 2), ('LINE', 3)],
        'FROM SC_Data.SalesOrderLine l JOIN': [
            ('LINE', 'ORDER', 'P', 10, 100, 100, '2026-12-14', 'Customer')],
    })
    orders = packdata.snapshot('2026-12-14')['orders']
    assert len(orders) == 1 and orders[0]['qty'] == 5
    assert orders[0]['unitValue'] == 10


@pytest.mark.parametrize('collection', ['dispositions', 'received', 'shipped'])
def test_finite_source_rows_cannot_overflow_an_aggregate(monkeypatch, collection):
    rows = {
        'dispositions': {'FROM SC_Data.PackDisposition': [
            ('D1', 'L', 1e308, 'donate'), ('D2', 'L', 1e308, 'donate')]},
        'received': {'FROM SC_Data.SupplyShipmentLine': [
            (f'S{i}', 'LINE', 'PO', 'C', 1e308, 'SUP', '2026-12-10', None,
             None, None, None, f'SHIP{i}') for i in range(2)]},
        'shipped': {'FROM SC_Data.SalesShipmentLine': [('LINE', 1e308), ('LINE', 1e308)]},
    }
    mock_snapshot(monkeypatch, rows[collection])
    with pytest.raises(ValueError, match='finite'):
        packdata.snapshot('2026-12-14')


@pytest.mark.parametrize('payload', ['null', '[]', '1', '"release"', '{}', '{"kind":1}',
    '{"kind":"release"}', '{"kind":"substitute"}', '{"kind":"expedite"}',
    '{"kind":"postpone","po":"PO","arrival":"bad"}'])
def test_invalid_policy_records_fail_at_snapshot_boundary(monkeypatch, payload):
    mock_snapshot(monkeypatch, {'FROM BasketReady_Data.Policy': [('P-0', payload)]})
    with pytest.raises(ValueError):
        packdata.snapshot('2026-12-14')


@pytest.fixture
def cached_plan():
    data = fixture()
    data['assumptions'] = {'decisionMateriality': 0}
    return data, packservice.enrich(data, packservice.plan(data, '2026-12-14', 7))


@pytest.mark.parametrize('case', ['component', 'affected-order', 'action', 'unknown-action',
                                 'nan-nested', 'huge-nested', 'missing-through-count',
                                 'boolean-horizon', 'missing-option-metric', 'invalid-arrival',
                                 'invalid-prior-arrival', 'missing-line-ids', 'invalid-line-ids',
                                 'missing-exposure', 'invalid-locations', 'missing-component-locations'])
def test_nested_corrupt_plan_cache_is_recomputed(monkeypatch, cached_plan, case):
    data, complete = cached_plan
    cached = deepcopy(complete)
    option = cached['blockers'][0]['options'][0]
    if case == 'component':
        cached['baskets'][0]['components'] = [None]
    elif case == 'affected-order':
        cached['blockers'][0]['affectedOrderList'] = [None]
    elif case == 'action':
        option['_action'] = {'kind': 'release'}
    elif case == 'unknown-action':
        option['_action'] = {'kind': 'unrecognized'}
    elif case == 'nan-nested':
        cached['demand']['throughHorizon']['total'] = float('nan')
    elif case == 'huge-nested':
        cached['demand']['throughHorizon']['total'] = 10 ** 400
    elif case == 'missing-through-count':
        del cached['demand']['throughHorizon']['total']
    elif case == 'boolean-horizon':
        cached['horizonDays'] = True
    elif case in ('invalid-arrival', 'invalid-prior-arrival'):
        option['_action'] = dict(kind='postpone', po='PO', lineIds=[],
            arrival='invalid' if case == 'invalid-arrival' else '2027-01-01',
            notBefore={} if case == 'invalid-arrival' else {'I': []})
    elif case == 'missing-line-ids':
        del cached['blockers'][0]['_affectedLineIds']
    elif case == 'invalid-line-ids':
        cached['blockers'][0]['_affectedLineIds'] = [None]
    elif case == 'missing-exposure':
        del cached['blockers'][0]['_affectedLines']
    elif case == 'invalid-locations':
        cached['blockers'][0]['componentLocations'] = {'C': [None]}
    elif case == 'missing-component-locations':
        del cached['baskets'][0]['components'][0]['locationIds']
    else:
        del option['savedBaskets']
    calls = []
    monkeypatch.setattr(packservice, 'query', lambda *args: [(json.dumps(cached),)])
    monkeypatch.setattr(packservice, 'plan', lambda *args: calls.append('plan') or complete)
    monkeypatch.setattr(packservice, 'with_humidity', lambda data, result: result)
    monkeypatch.setattr(packservice, 'enrich', lambda data, result, options: result)
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: calls.append('save'))
    actual = packservice.evaluated(data, '2026-12-14', 7)
    assert calls == ['plan', 'save']
    assert actual == complete


def test_integer_cache_fields_do_not_accept_booleans():
    assert not packservice.matches_cache(True, int)


def test_deeply_nested_cache_is_recomputed(monkeypatch, cached_plan):
    data, complete = cached_plan
    monkeypatch.setattr(packservice, 'query', lambda *args: [('[' * 2000 + '0' + ']' * 2000,)])
    monkeypatch.setattr(packservice, 'plan', lambda *args: complete)
    monkeypatch.setattr(packservice, 'with_humidity', lambda data, result: result)
    monkeypatch.setattr(packservice, 'enrich', lambda data, result, options: result)
    saved = []
    monkeypatch.setattr(packservice, 'save', lambda *args, **kwargs: saved.append(kwargs))
    assert packservice.evaluated(data, '2026-12-14', 7) == complete
    assert len(saved) == 1


@pytest.mark.parametrize('field', ['offset', 'limit'])
def test_nonfinite_pagination_returns_400_before_state_access(monkeypatch, field):
    def forbidden(*args, **kwargs):
        pytest.fail('Invalid pagination read planning state')
    monkeypatch.setattr(packservice, 'locked', forbidden)
    assert packservice.dispatch('decisions', as_of='2026-12-14', **{field: float('inf')})[0] == 400


@pytest.mark.parametrize('baseline', ['null', '[]', '{}', '{"orders":[],"lots":[]}'])
def test_invalid_simulation_baseline_returns_safe_422(monkeypatch, baseline):
    monkeypatch.setattr(packservice, 'query', lambda *args: [(baseline,)])
    status, body = packservice.dispatch('simulate', as_of='2026-12-14')
    assert status == 422 and body['error'] == 'invalid-planning-data'
