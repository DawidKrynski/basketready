"""Execute the embedded Python inventory adapter without a database process."""
import json
from pathlib import Path
import sys
import textwrap
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/python'))
from basketready import packbootstrap
from test_lot_api import warehouse


@pytest.fixture
def lot_json(monkeypatch, warehouse):
    source = (ROOT / 'src/cls/BasketReady/API/REST.cls').read_text()
    body = source.split('ClassMethod LotJSON(', 1)[1].split('\n{\n', 1)[1].split('\n}', 1)[0]
    namespace = {}
    exec('def lot_json(item, asOf, minDays, location, nextOnly):\n' +
         textwrap.indent(textwrap.dedent(body), '    '), namespace)
    clock = SimpleNamespace(SnapshotISO=lambda: '2026-12-11', ISO=lambda: '2026-12-14')
    monkeypatch.setitem(sys.modules, 'iris', SimpleNamespace(cls=lambda name: clock,
        gref=lambda name: {'appDir': str(ROOT)}))
    monkeypatch.setattr(packbootstrap, 'reload_changed', lambda: None)
    warehouse.update(lots=[('L', 'C', 10, 0, '2027-02-01', 'LOT', 'WARE')], humidity=[])
    return namespace['lot_json']


@pytest.mark.parametrize('quantities', [(-2, 5), (5, -2), (1e308, 1e308)])
def test_invalid_disposition_cannot_hide_inside_a_valid_aggregate(warehouse, lot_json, quantities):
    warehouse['dispositions'] = [('L', value) for value in quantities]
    result = json.loads(lot_json('C', '2026-12-14', '21', '', False))
    assert result['status'] == 422
    assert result['body']['error'] == 'invalid-inventory-data'
    assert 'lots' not in result['body']


@pytest.mark.parametrize('next_only', [False, True])
def test_all_valid_dispositions_are_subtracted_once(warehouse, lot_json, next_only):
    warehouse['dispositions'] = [('L', 2), ('L', 3), ('OTHER', 9)]
    result = json.loads(lot_json('C', '2026-12-14', '21', '', next_only))
    assert result['status'] == 200
    row = result['body']['lot'] if next_only else result['body']['lots'][0]
    assert row['available'] == 5


def test_fully_disposed_lot_cannot_be_returned_as_next_pick(warehouse, lot_json):
    warehouse['dispositions'] = [('L', 6), ('L', 4)]
    result = json.loads(lot_json('C', '2026-12-14', '21', '', True))
    assert result['status'] == 404
    assert result['body']['lot'] is None
    assert result['body']['skipped'][0]['reason'] == 'no available quantity after recorded dispositions'
