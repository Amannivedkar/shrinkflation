"""Unit conversion and unit-price calculations used by the app and agent."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class NormalizedQuantity:
    value: float
    dimension: str
    unit_price_unit: str


_UNIT_FACTORS = {
    "kg": (1.0, "mass", "kg"),
    "g": (0.001, "mass", "kg"),
    "l": (1.0, "volume", "L"),
    "ml": (0.001, "volume", "L"),
    "item": (1.0, "count", "item"),
    "items": (1.0, "count", "item"),
    "count": (1.0, "count", "item"),
    "each": (1.0, "count", "item"),
    "ea": (1.0, "count", "item"),
    "piece": (1.0, "count", "item"),
    "pieces": (1.0, "count", "item"),
    "pc": (1.0, "count", "item"),
    "pcs": (1.0, "count", "item"),
}


def normalize_quantity(quantity: float, unit: str) -> NormalizedQuantity:
    """Convert supported mass and volume units to kg/L; counts remain items."""
    try:
        numeric_quantity = float(quantity)
    except (TypeError, ValueError) as exc:
        raise ValueError("Quantity must be a number greater than zero.") from exc
    if not isfinite(numeric_quantity) or numeric_quantity <= 0:
        raise ValueError("Quantity must be a finite number greater than zero.")

    normalized_unit = str(unit).strip().casefold()
    if normalized_unit not in _UNIT_FACTORS:
        raise ValueError(f"Unsupported unit '{unit}'. Use g, kg, ml, L, or a count unit.")
    factor, dimension, price_unit = _UNIT_FACTORS[normalized_unit]
    base_quantity = numeric_quantity * factor
    if not isfinite(base_quantity) or base_quantity <= 0:
        raise ValueError("Normalized package quantity is outside the supported numeric range.")
    return NormalizedQuantity(base_quantity, dimension, price_unit)


def unit_price(price: float, quantity: float, unit: str) -> tuple[float, str]:
    """Return price per kg, litre, or item and its denominator label."""
    try:
        numeric_price = float(price)
    except (TypeError, ValueError) as exc:
        raise ValueError("Price must be a number greater than zero.") from exc
    if not isfinite(numeric_price) or numeric_price <= 0:
        raise ValueError("Price must be a finite number greater than zero.")
    normalized = normalize_quantity(quantity, unit)
    calculated = numeric_price / normalized.value
    if not isfinite(calculated):
        raise ValueError("Calculated unit price is outside the supported numeric range.")
    return calculated, normalized.unit_price_unit


def quantity_label(quantity: float, unit: str) -> str:
    """Format an entered amount and its unit without changing its magnitude."""
    return f"{float(quantity):g} {str(unit).strip()}"
