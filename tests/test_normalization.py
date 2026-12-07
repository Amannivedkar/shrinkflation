import pytest

from shrinkflation.normalization import normalize_quantity, unit_price


@pytest.mark.parametrize(
    ("quantity", "unit", "expected", "dimension", "price_unit"),
    [
        (500, "g", 0.5, "mass", "kg"),
        (1.25, "kg", 1.25, "mass", "kg"),
        (750, "ml", 0.75, "volume", "L"),
        (2, "L", 2, "volume", "L"),
        (6, "count", 6, "count", "item"),
    ],
)
def test_normalize_supported_units(quantity, unit, expected, dimension, price_unit):
    result = normalize_quantity(quantity, unit)
    assert result.value == pytest.approx(expected)
    assert result.dimension == dimension
    assert result.unit_price_unit == price_unit


def test_unit_price_uses_normalized_quantity():
    amount, denominator = unit_price(4.5, 500, "g")
    assert amount == pytest.approx(9.0)
    assert denominator == "kg"


@pytest.mark.parametrize(("quantity", "unit"), [(0, "g"), (-1, "kg"), (1, "oz"), (float("inf"), "L")])
def test_invalid_or_unsupported_quantity_is_rejected(quantity, unit):
    with pytest.raises(ValueError):
        normalize_quantity(quantity, unit)


def test_extreme_values_cannot_overflow_normalized_quantity_or_unit_price():
    with pytest.raises(ValueError, match="unit price"):
        unit_price(1e308, 1e-320, "g")
