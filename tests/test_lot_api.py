"""Inventory API and planner must agree on physical, safe-to-pack supply."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/python'))
from basketready import packdata, runtime
from basketready.packplan import allocate


@pytest.fixture
def warehouse(monkeypatch):
    state = dict(
        lots=[('EARLY', 'C', 10, 0, '2027-01-10', 'E', 'WARE'),
              ('DRY', 'C', 10, 0, '2027-01-11', 'D', 'WARE')],
        zones=[('DRY', 'dry room')], sensitive=[('C', 1)],
        humidity=[('H', 'WARE', '2026-12-11')],
        issues=[('H', 'ISSUE')], dispositions=[], policies=[], calls=[])

    def query(sql, *args):
        state['calls'].append((sql, args))
        if sql == 'SELECT uid FROM SC_Data.Product WHERE uid=?':
            return [(args[0],)] if args[0] == 'C' else []
        if sql == 'SELECT uid FROM SC_Data.Location WHERE uid=?':
            return [(args[0],)] if args[0] in ('WARE', 'REMOTE') else []
        if sql.startswith('SELECT uid,productId,quantity,quantityReserved,expirationDate,lotNumber,siteLocationId'):
            fields = ('uid', 'productId', 'quantity', 'quantityReserved',
                      'expirationDate', 'lotNumber', 'siteLocationId')
            columns = sql.split('SELECT ', 1)[1].split('FROM', 1)[0].strip().split(',')
            rows = [dict(zip(fields, r)) for r in state['lots'] if not args or r[1] == args[0]]
            return [tuple(row[c.strip()] for c in columns) for row in rows]
        for table, field in [('PackLotZone', 'zones'), ('PackComponent', 'sensitive'),
                             ('HumidityDay', 'humidity'), ('Issue', 'issues'),
                             ('PackDisposition', 'dispositions')]:
            if 'FROM SC_Data.' in sql and sql.split('FROM SC_Data.', 1)[1].split()[0] == table:
                return deepcopy(state[field])
        if 'FROM BasketReady_Data.Policy' in sql:
            return [(json.dumps(p),) for p in state['policies']]
        pytest.fail('Unexpected SQL: ' + sql)

    monkeypatch.setattr(runtime, 'query', query)
    monkeypatch.setattr(packdata, 'query', query)
    monkeypatch.setattr(runtime, 'today', lambda: '2026-12-11')
    return state


def test_next_lot_skips_held_stock_and_explains_the_exclusion(warehouse):
    status, body = runtime.lots('C', next_only=True)
    assert status == 200 and body['lot']['uid'] == 'DRY'
    assert body['skipped'] == [dict(uid='EARLY', expirationDate='2027-01-10',
                                    reason='humidity hold')]
    assert 'eligible' not in body['lot'] and 'reason' not in body['lot']
    assert 'lots' not in body
    inventory_calls = [(sql, args) for sql, args in warehouse['calls']
                       if sql.startswith('SELECT uid,productId,quantity,quantityReserved,expirationDate,lotNumber,siteLocationId')]
    assert all('WHERE productId=?' in sql and args == ('C',) for sql, args in inventory_calls)


@pytest.mark.parametrize('day_value', ['2026-12-12',
                                     (date(2026, 12, 12) - date(1840, 12, 31)).days])
def test_future_hold_starts_on_its_business_day(warehouse, day_value):
    warehouse['humidity'] = [('H', 'WARE', day_value)]
    assert runtime.lots('C', '2026-12-11', next_only=True)[1]['lot']['uid'] == 'EARLY'
    assert runtime.lots('C', '2026-12-12', next_only=True)[1]['lot']['uid'] == 'DRY'


def test_humidity_in_another_warehouse_does_not_block_local_stock(warehouse):
    warehouse['humidity'] = [('H', 'REMOTE', '2026-12-11')]
    assert runtime.lots('C', next_only=True)[1]['lot']['uid'] == 'EARLY'


def test_explicitly_insensitive_stock_is_not_held(warehouse):
    warehouse['sensitive'] = [('C', 0)]
    assert runtime.lots('C', next_only=True)[1]['lot']['uid'] == 'EARLY'


@pytest.mark.parametrize('classification', [[], [('C', None)], [('C', '')]])
def test_missing_sensitivity_classification_requires_inspection(warehouse, classification):
    warehouse['sensitive'] = classification
    assert runtime.lots('C', next_only=True)[1]['lot']['uid'] == 'DRY'


def test_inspection_release_preserves_shelf_life_boundary(warehouse):
    warehouse['policies'] = [dict(kind='release', lotUid='EARLY')]
    assert runtime.lots('C', next_only=True)[1]['lot']['uid'] == 'EARLY'
    warehouse['lots'][0] = ('EARLY', 'C', 10, 0, '2027-01-01', 'E', 'WARE')
    status, body = runtime.lots('C', next_only=True)
    assert status == 200 and body['lot']['uid'] == 'DRY'
    assert body['skipped'][0]['reason'] == 'expires within 21 days'


def test_no_eligible_stock_returns_404_with_hold_evidence(warehouse):
    warehouse['zones'] = []
    status, body = runtime.lots('C', next_only=True)
    assert status == 404 and body['lot'] is None
    assert len(body['skipped']) == 2
    assert all(row['reason'] == 'humidity hold' for row in body['skipped'])


def test_missing_stock_returns_an_empty_list_and_no_next_lot(warehouse):
    warehouse['lots'] = []

    assert runtime.lots('C')[1]['lots'] == []
    status, body = runtime.lots('C', next_only=True)

    assert status == 404 and body['lot'] is None and body['skipped'] == []
    assert not any('FROM BasketReady_Data.Policy' in sql for sql, _ in warehouse['calls'])


def test_release_cannot_restore_disposed_or_undated_stock(warehouse):
    warehouse['lots'] = [('UNDATED', 'C', 10, 0, None, 'U', 'WARE'),
                         ('DISPOSED', 'C', 10, 2, '2027-02-01', 'D', 'WARE')]
    warehouse['dispositions'] = [('DISPOSED', 8)]
    warehouse['policies'] = [dict(kind='release', lotUid=uid) for uid in ('UNDATED', 'DISPOSED')]

    status, body = runtime.lots('C', next_only=True)

    assert status == 404 and body['lot'] is None
    assert body['skipped'] == [dict(uid='DISPOSED', expirationDate='2027-02-01',
                                   reason='no available quantity after recorded dispositions'),
                               dict(uid='UNDATED', expirationDate=None,
                                    reason='unknown expiration date')]
    assert not any('FROM BasketReady_Data.Policy' in sql for sql, _ in warehouse['calls'])


def test_next_lot_keeps_timestamp_fefo_order_after_excluding_a_hold(warehouse):
    warehouse['lots'] = [('LATE', 'C', 10, 0, '2027-02-01 19:00:00', 'L', 'WARE'),
                         ('EARLY', 'C', 10, 0, '2027-02-01 08:00:00', 'E', 'WARE'),
                         ('HELD', 'C', 10, 0, '2027-02-01 07:00:00', 'H', 'WARE')]
    warehouse['zones'] = [('LATE', 'dry room'), ('EARLY', 'dry room')]

    status, listing = runtime.lots('C')
    assert status == 200 and [row['uid'] for row in listing['lots']] == ['HELD', 'EARLY', 'LATE']
    status, body = runtime.lots('C', next_only=True)

    assert status == 200 and body['lot']['uid'] == 'EARLY'
    assert body['skipped'] == [dict(uid='HELD', expirationDate='2027-02-01', reason='humidity hold')]


@pytest.mark.parametrize('disposed,available', [(3, 5), (8, 0), (12, 0)])
def test_disposition_and_reservation_count_once_in_api_and_planner(warehouse, disposed, available):
    warehouse['lots'] = [('EARLY', 'C', 10, 2, '2027-02-01', 'E', 'WARE')]
    warehouse['humidity'] = []
    warehouse['dispositions'] = [('EARLY', disposed)]
    source = deepcopy(warehouse['lots'])
    status, body = runtime.lots('C')
    assert status == 200 and body['lots'][0]['available'] == available
    data = dict(lots=packdata.inventory(),
                bom=[dict(basket='P', component='C', qty=1)],
                orders=[dict(uid='LINE', orderId='ORDER', basket='P', qty=10,
                             unitValue=5, orderValue=50, due='2026-12-11', location='WARE')])
    allocation = allocate(data, '2026-12-11', 0)
    assert allocation['packed']['LINE'] == available
    assert sum(p['qty'] for p in allocation['picks']) == available
    assert warehouse['lots'] == source


def test_filtered_list_and_next_lot_use_the_same_projection(warehouse):
    warehouse['lots'].append(('REMOTE', 'C', 20, 0, '2027-01-09', 'R', 'REMOTE'))
    status, body = runtime.lots('C', location='WARE')
    assert status == 200 and len(body['lots']) == 2
    eligible = [r for r in body['lots'] if r['eligible']]
    assert [r['uid'] for r in eligible] == ['DRY']
    assert runtime.lots('C', location='WARE', next_only=True)[1]['lot']['uid'] == eligible[0]['uid']


@pytest.mark.parametrize('kwargs', [dict(item='unknown'), dict(item='C', as_of='2026-99-99'),
                                   dict(item='C', min_days='NaN'), dict(item='C', location='unknown')])
def test_invalid_parameters_do_not_read_inventory(warehouse, kwargs):
    assert runtime.lots(**kwargs)[0] == 400
    assert not any('FROM SC_Data.ProductInventory' in sql for sql, _ in warehouse['calls'])
