"""Transparent, rule-based comparisons; no machine-learning or LLM claims."""

from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Any, Iterable


POSSIBLE_REDUCTION = "Possible size reduction"
UNIT_PRICE_ALERT = "Unit price increased"
NO_SIGNIFICANT_CHANGE = "No significant change"
INSUFFICIENT_EVIDENCE = "Insufficient evidence"


@dataclass(frozen=True)
class Finding:
    product_id: str
    product_name: str
    brand: str
    category: str
    earlier_date: str | None
    latest_date: str | None
    explanation: str
    confidence: int
    confidence_reason: str
    next_action: str
    unit_price_alert: bool
    earlier_unit_price: float | None = None
    latest_unit_price: float | None = None
    currency: str | None = None
    price_unit: str | None = None


def _date_key(record: Any) -> tuple[date, str]:
    text = str(record["observed_at"])
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid observation date '{text}'; expected YYYY-MM-DD.") from exc
    return parsed, text


def _confidence(
    comparable_count: int,
    product_match: bool,
    brand_match: bool,
    size_unit_match: bool,
    retailer_match: bool,
) -> tuple[int, str]:
    score = 0
    score += 30 if product_match else 0
    score += 20 if brand_match else 0
    score += 20 if size_unit_match else 0
    score += 15 if retailer_match else 0
    score += 15 if comparable_count >= 3 else 8 if comparable_count == 2 else 0
    reasons = [
        "product ID match" if product_match else "product ID mismatch",
        "brand match" if brand_match else "brand differs",
        "size dimension match" if size_unit_match else "size dimension differs",
        "retailer match" if retailer_match else "retailer differs",
        f"{comparable_count} comparable observation(s)",
    ]
    return score, "; ".join(reasons)


def analyze_product(
    observations: Iterable[Any], threshold_percent: float = 5.0
) -> Finding:
    """Compare the latest observation with its nearest valid prior observation."""
    if not isfinite(threshold_percent) or threshold_percent < 0:
        raise ValueError("Unit-price alert threshold must be a finite non-negative number.")
    records = sorted(list(observations), key=_date_key)
    if not records:
        raise ValueError("At least one observation is required.")
    latest = records[-1]
    comparable = [
        row for row in records[:-1]
        if row["product_id"] == latest["product_id"]
        and row["dimension"] == latest["dimension"]
        and row["currency"].upper() == latest["currency"].upper()
        and row["retailer"].strip().casefold() == latest["retailer"].strip().casefold()
    ]
    earlier = comparable[-1] if comparable else None
    brand_match = bool(earlier and earlier["brand"].strip().casefold()
                       == latest["brand"].strip().casefold())
    score, confidence_reason = _confidence(
        len(comparable) + 1,
        product_match=bool(earlier and earlier["product_id"] == latest["product_id"]),
        brand_match=brand_match,
        size_unit_match=bool(earlier and earlier["dimension"] == latest["dimension"]),
        retailer_match=bool(earlier and earlier["retailer"].strip().casefold()
                            == latest["retailer"].strip().casefold()),
    )
    if earlier is None:
        category = INSUFFICIENT_EVIDENCE
        explanation = (
            f"Only one comparable observation is available for this product at "
            f"{latest['retailer']} in {latest['currency']}; an earlier same-retailer "
            "record with a matching size dimension and currency is needed."
        )
        action = "Record another dated observation for the same product at this retailer."
        return _finding(latest, category, explanation, score, confidence_reason, action, False)

    earlier_quantity = float(earlier["base_quantity"])
    latest_quantity = float(latest["base_quantity"])
    earlier_price = float(earlier["price"]) / earlier_quantity
    latest_price = float(latest["price"]) / latest_quantity
    price_change = (latest_price - earlier_price) / earlier_price * 100
    reduction = latest_quantity < earlier_quantity
    alert = price_change > threshold_percent
    denominator = {"mass": "kg", "volume": "L", "count": "item"}[latest["dimension"]]
    unit_name = f"{latest['currency']}/{denominator}"
    dates = f"{earlier['observed_at']} to {latest['observed_at']}"
    math = (
        f"Compared {earlier['quantity']:g} {earlier['unit']} on {earlier['observed_at']} "
        f"with {latest['quantity']:g} {latest['unit']} on {latest['observed_at']} "
        f"at {latest['retailer']}. Unit price: {earlier_price:.2f} to "
        f"{latest_price:.2f} {unit_name} ({price_change:+.1f}%). "
        f"The configured alert is strictly above {threshold_percent:g}%."
    )
    if reduction:
        category = POSSIBLE_REDUCTION
        explanation = f"Package quantity decreased. {math}"
        if alert:
            explanation += " The unit-price threshold was also exceeded."
        action = (
            "Check the package label and compare another purchase; this flags a size "
            "change, not proof of intent or cause."
        )
    elif alert:
        category = UNIT_PRICE_ALERT
        explanation = f"Package quantity did not decrease; unit price rose above the threshold. {math}"
        action = "Compare the shelf price and package quantity before deciding whether value changed."
    else:
        category = NO_SIGNIFICANT_CHANGE
        explanation = f"No package-size decrease or unit-price increase above the threshold. {math}"
        action = "Keep recording observations to strengthen the comparison over time."
    return Finding(
        product_id=latest["product_id"],
        product_name=latest["product_name"],
        brand=latest["brand"],
        category=category,
        earlier_date=str(earlier["observed_at"]),
        latest_date=str(latest["observed_at"]),
        explanation=explanation,
        confidence=score,
        confidence_reason=confidence_reason,
        next_action=action,
        unit_price_alert=alert,
        earlier_unit_price=earlier_price,
        latest_unit_price=latest_price,
        currency=str(latest["currency"]),
        price_unit=unit_name,
    )


def analyze_all(
    observations: Iterable[Any], threshold_percent: float = 5.0
) -> list[Finding]:
    grouped: dict[str, list[Any]] = {}
    for row in observations:
        grouped.setdefault(row["product_id"], []).append(row)
    return [
        analyze_product(rows, threshold_percent)
        for rows in grouped.values()
    ]


def _finding(latest, category, explanation, score, reason, action, alert):
    return Finding(
        product_id=latest["product_id"],
        product_name=latest["product_name"],
        brand=latest["brand"],
        category=category,
        earlier_date=None,
        latest_date=str(latest["observed_at"]),
        explanation=explanation,
        confidence=score,
        confidence_reason=reason,
        next_action=action,
        unit_price_alert=alert,
    )
