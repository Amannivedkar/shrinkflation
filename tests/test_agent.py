import pytest

from shrinkflation.agent import (
    INSUFFICIENT_EVIDENCE,
    NO_SIGNIFICANT_CHANGE,
    POSSIBLE_REDUCTION,
    UNIT_PRICE_ALERT,
    analyze_all,
    analyze_product,
)


def record(day, quantity, unit, price, **overrides):
    row = {
        "product_id": "p1",
        "product_name": "Coffee",
        "brand": "Brand",
        "quantity": quantity,
        "unit": unit,
        "base_quantity": quantity / 1000 if unit in ("g", "ml") else quantity,
        "dimension": "mass" if unit in ("g", "kg") else "volume",
        "price": price,
        "currency": "USD",
        "retailer": "Shop",
        "observed_at": day,
    }
    row.update(overrides)
    return row


def test_size_reduction_and_price_increase_are_separately_explained():
    finding = analyze_product(
        [record("2025-01-01", 500, "g", 5), record("2025-02-01", 450, "g", 5.4)]
    )
    assert finding.category == POSSIBLE_REDUCTION
    assert finding.unit_price_alert
    assert "Package quantity decreased" in finding.explanation
    assert "USD/kg" in finding.explanation


def test_price_increase_without_reduction_is_not_shrinkflation():
    finding = analyze_product(
        [record("2025-01-01", 500, "g", 5), record("2025-02-01", 500, "g", 6)]
    )
    assert finding.category == UNIT_PRICE_ALERT
    assert "did not decrease" in finding.explanation


def test_stable_product_and_threshold_boundary():
    finding = analyze_product(
        [record("2025-01-01", 500, "g", 5), record("2025-02-01", 500, "g", 5.25)],
        threshold_percent=5,
    )
    assert finding.category == NO_SIGNIFICANT_CHANGE
    assert not finding.unit_price_alert


def test_different_retailer_and_single_observation_are_insufficient():
    single = analyze_product([record("2025-02-01", 500, "g", 5)])
    across_stores = analyze_product([
        record("2025-01-01", 500, "g", 5),
        record("2025-02-01", 400, "g", 5, retailer="Other Shop"),
    ])
    assert single.category == INSUFFICIENT_EVIDENCE
    assert across_stores.category == INSUFFICIENT_EVIDENCE


def test_products_are_grouped_by_explicit_id():
    first = record("2025-01-01", 500, "g", 5)
    second = record("2025-02-01", 400, "g", 5, product_id="p2")
    findings = analyze_all([first, second])
    assert len(findings) == 2
    assert all(item.category == INSUFFICIENT_EVIDENCE for item in findings)


def test_invalid_dates_are_not_silently_ignored():
    with pytest.raises(ValueError, match="Invalid observation date"):
        analyze_product([record("not-a-date", 500, "g", 5)])


def test_non_finite_threshold_is_rejected():
    with pytest.raises(ValueError, match="finite"):
        analyze_product(
            [record("2025-01-01", 500, "g", 5)],
            threshold_percent=float("nan"),
        )
