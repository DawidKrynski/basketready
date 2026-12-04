"""Hand-calculated acceptance checks for the four synthetic jury scenarios."""
from collections import defaultdict
from copy import deepcopy
import csv
import json
from pathlib import Path
import random
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/python'))
from basketready.demo import AS_OF, HORIZON, SCENARIOS, scenario, stress_snapshot
from basketready.packdemand import expand
from basketready.packplan import allocate, apply_action, plan, version


@pytest.mark.parametrize('name', SCENARIOS)
def test_checked_in_scenarios_are_exact_reproducible_inputs(name):
    data = scenario(name)
    assert json.loads((ROOT / 'data/scenarios' / (name + '.json')).read_text()) == data
    assert data['demo']['synthetic'] is True
    assert data['demo']['currency'] == 'USD'
    assert data['demo']['quantityUnit'] == 'EACH'
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    before = deepcopy(data)
    result = plan(data, AS_OF, HORIZON)
    for key, expected in data['demo']['expectedTotals'].items():
        assert result['totals'][key] == pytest.approx(expected)
    assert data == before
    data['lots'][0]['quantity'] = -1
    assert scenario(name) == before


@pytest.mark.parametrize('name', SCENARIOS)
def test_physical_supply_and_primary_recipe_conservation(name):
    data = scenario(name)
    a = allocate(data, AS_OF, HORIZON)
    used = defaultdict(float)
    per_order = defaultdict(lambda: defaultdict(float))
    source = {r['uid']: r for r in a['lots']}
    for pick in a['picks']:
        used[pick['lotUid']] += pick['qty']
        per_order[pick['salesOrderLineId']][pick['componentId']] += pick['qty']
        assert pick['qty'] > 0
        assert source[pick['lotUid']]['location'] == 'LOC-WARE-001'
    for uid, lot in source.items():
        assert used[uid] + a['stock'][uid] == pytest.approx(lot['quantity'] - lot['reserved'])
        assert a['stock'][uid] >= 0
    for order in a['orders']:
        assert 0 <= a['packed'][order['uid']] <= order['qty']
        for component, per in a['recipes'][order['basket']]:
            assert per_order[order['uid']][component] == pytest.approx(a['packed'][order['uid']] * per)


def test_primary_recipes_and_product_names_match_supplied_catalogue():
    data = scenario('holiday-peak')
    with (ROOT / 'data/crunchco/products.csv').open() as stream:
        names = {r['ID']: r['Name'] for r in csv.DictReader(stream)}
    assert all(names[uid] == name for uid, name in data['names'].items())
    with (ROOT / 'data/crunchco/BOM.csv').open() as stream:
        expected = {(r['ProductId'], r['ItemId'], float(r['Quantity'])) for r in csv.DictReader(stream)
                    if r['ProductId'] in data['basketValues'] and r['Is Alternate'] == 'NO'}
    assert {(r['basket'], r['component'], r['qty']) for r in data['bom']} == expected


def test_holiday_receipt_is_not_available_early_and_reserved_wraps_are_untouched():
    data = scenario('holiday-peak')
    a = allocate(data, AS_OF, HORIZON)
    wraps = [r for r in a['picks'] if r['componentId'] == 'PART016']
    assert sum(r['qty'] for r in wraps if not r['inbound']) == 700
    assert sum(r['qty'] for r in wraps if r['inbound']) == 260
    assert all(r['day'] >= '2026-12-14' for r in wraps if r['inbound'])
    assert allocate(data, AS_OF, 2)['stock']['IN-WRAP-DEC14'] == 260


def test_supplier_failure_has_explicit_delay_and_alternate_recovers_100_baskets():
    data = scenario('supplier-outage')
    before = plan(data, AS_OF, HORIZON)
    assert next(l for l in before['_allocation']['lots'] if l['inbound'])['arrival'] == '2026-12-22'
    choice = next(o for b in before['blockers'] for o in b['options'] if o['_action']['kind'] == 'substitute')
    assert choice['savedBaskets'] == 100
    assert choice['savedValue'] == 3600
    after = plan(apply_action(data, choice['_action'], AS_OF), AS_OF, HORIZON)
    assert after['totals']['basketsPackableNow'] == 260
    assert after['totals']['valueAtRisk'] == 0
    # Shortbread already belongs to this recipe; substitution must add both units.
    allocation = after['_allocation']
    assert sum(p['qty'] for p in allocation['picks'] if p['salesOrderLineId'] == 'SOL-DEMO-000001'
               and p['componentId'] == 'PART006') == 240


def test_spike_consumes_forecast_and_expedite_recovers_180_baskets():
    data = scenario('demand-spike')
    demand = expand(data, AS_OF, '2026-12-18')
    assert sum(r['qty'] for r in demand) == 500
    assert not any(r['source'] == 'forecast' for r in demand)
    before = plan(data, AS_OF, HORIZON)
    choice = next(o for b in before['blockers'] for o in b['options'] if o['_action']['kind'] == 'expedite')
    assert choice['savedBaskets'] == 180
    assert choice['savedValue'] == 9900
    after = plan(apply_action(data, choice['_action'], AS_OF), AS_OF, HORIZON)
    assert after['totals']['basketsPackableInHorizon'] == 500
    assert after['totals']['basketsPackableNow'] == 320


def test_stockouts_never_pick_remote_held_expired_undated_or_day21_stock():
    data = scenario('stockouts')
    before = plan(data, AS_OF, HORIZON)
    assert next(b for b in before['blockers'] if b['componentId'] == 'PART016')['reason'] == 'humidity-hold'
    picks = before['_allocation']['picks']
    assert {p['lotUid'] for p in picks if p['componentId'] == 'PART016'} == {'LOT-PART016'}
    choice = next(o for b in before['blockers'] for o in b['options'] if o['_action']['kind'] == 'release')
    assert choice['savedBaskets'] == 70
    changed = apply_action(data, choice['_action'], AS_OF)
    assert plan(changed, AS_OF, HORIZON)['totals']['basketsPackableNow'] == 100
    assert data['lots'][-1]['quantity'] == 300


def test_seeded_load_is_repeatable_independent_and_has_unique_references():
    state = random.getstate()
    data = stress_snapshot(orders=500, lots_per_component=16, seed=1729)
    assert random.getstate() == state
    assert stress_snapshot(orders=500, lots_per_component=16, seed=1729) == data
    other = stress_snapshot(orders=500, lots_per_component=16, seed=1730)
    assert version(data, AS_OF, HORIZON) != version(other, AS_OF, HORIZON)
    assert len(data['orders']) == 500
    assert len(data['lots']) == 160
    for field in ('orders', 'lots', 'inbound', 'forecast'):
        assert len({r['uid'] for r in data[field]}) == len(data[field])
    assert all(r['basket'] in data['basketValues'] for r in data['orders'])
    assert all(r['component'] in data['names'] and 0 <= r['reserved'] <= r['quantity'] for r in data['lots'])
    assert any(l['holds'] for l in data['lots'])
    assert any(l['expiry'] == '2027-01-01' for l in data['lots'])
    assert json.loads(json.dumps(data, allow_nan=False)) == data


@pytest.mark.parametrize('kwargs', [{'orders': 0}, {'orders': 100001}, {'orders': True},
                                   {'orders': 1.5}, {'lots_per_component': 0},
                                   {'lots_per_component': 1001}, {'seed': '1'}, {'seed': False}])
def test_load_generator_rejects_unbounded_or_ambiguous_sizes(kwargs):
    with pytest.raises(ValueError):
        stress_snapshot(**kwargs)


def test_unknown_scenario_is_rejected():
    with pytest.raises(ValueError, match='unknown scenario'):
        scenario('missing')


def test_cli_results_use_engine_and_input_export_needs_no_runtime():
    command = [sys.executable, str(ROOT / 'scripts/demo-scenarios.py'), '--scenario', 'supplier-outage']
    result = subprocess.run(command + ['--full'], cwd=ROOT, check=True, capture_output=True, text=True, timeout=15)
    output = json.loads(result.stdout)
    assert output['totals']['valueAtRisk'] == 3600
    assert output['plan']['totals'] == output['totals']
    assert '_action' not in result.stdout and '_allocation' not in result.stdout
    result = subprocess.run(command + ['--input'], cwd=ROOT, check=True, capture_output=True, text=True, timeout=15)
    assert json.loads(result.stdout) == scenario('supplier-outage')
