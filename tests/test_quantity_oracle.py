"""Compare fractional stock capacity with independent decimal arithmetic."""
from decimal import Decimal
from random import Random

from test_packplan import fixture
from basketready.packplan import allocate


def test_fragmented_fractional_stock_matches_decimal_capacity_oracle():
    rng = Random(1701)
    for case in range(1024):
        data = fixture()
        per_basket = rng.randrange(1, 151) / 100
        data['bom'][0]['qty'] = per_basket
        data['orders'][0].update(due='2026-12-11', qty=10000)
        data['lots'] = [dict(data['lots'][0], uid=f'L-{i}',
                             quantity=rng.randrange(1, 1000) / 100)
                        for i in range(rng.randrange(1, 11))]
        supplied = sum(Decimal(str(lot['quantity'])) for lot in data['lots'])
        expected = int(supplied // Decimal(str(per_basket)))

        result = allocate(data, '2026-12-11', 0)

        assert result['packed']['O-1'] == expected, f'Capacity mismatch in case {case}'
        picked = sum(Decimal(str(pick['qty'])) for pick in result['picks'])
        remaining = sum(Decimal(str(value)) for value in result['stock'].values())
        assert picked == expected * Decimal(str(per_basket)), f'Recipe mismatch in case {case}'
        assert picked + remaining == supplied, f'Stock mismatch in case {case}'
