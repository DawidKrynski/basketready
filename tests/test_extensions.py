import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with (ROOT / path).open() as source:
        return list(csv.DictReader(source))


def test_extensions_reference_real_records_and_semantic_alternates():
    products = {r['ID']: r for r in rows('data/crunchco/products.csv')}
    bom = rows('data/crunchco/BOM.csv')
    for alt in rows('data/extensions/bom-alternates.csv'):
        assert alt['isAlternate'] == '1'
        assert products[alt['itemId']]['Category'] == products[alt['substituteFor']]['Category'] == 'Cookies'
        assert any(r['ProductId'] == alt['productId'] and r['ItemId'] == alt['substituteFor'] for r in bom)
        assert alt['itemId'] != 'PART005'
    zones = rows('data/extensions/lot-zones.csv')
    assert {r['lotUid'] for r in zones} == {r['id'] for r in rows('data/crunchco/productInventory.csv')}
    assert {r['zone'] for r in zones} == {'dock', 'ambient', 'dry room'}
    assert len(rows('data/extensions/component-sensitivity.csv')) == 16
    assumptions = rows('data/extensions/assumptions.csv')
    assert all(float(r['value']) >= 0 and r['rationale'] for r in assumptions)
