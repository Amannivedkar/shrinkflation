"""Strict, row-aware CSV import and portable observation/finding exports."""

import csv
import io
from datetime import date
from typing import Any

from shrinkflation.database import add_observation
from shrinkflation.normalization import normalize_quantity, unit_price


REQUIRED_COLUMNS = (
    "product_name", "brand", "quantity", "unit", "price", "currency",
    "retailer", "observed_at",
)
OPTIONAL_COLUMNS = ("product_id", "notes")
TEMPLATE_COLUMNS = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)


def template_csv() -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(TEMPLATE_COLUMNS)
    return output.getvalue()


def validate_csv(text: str, existing_products: dict[str, dict[str, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate all rows; no import should occur if even one row is invalid."""
    errors: list[str] = []
    valid_rows: list[dict[str, Any]] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            return [], ["CSV contains duplicate column names."]
        missing = [column for column in REQUIRED_COLUMNS if column not in headers]
        if missing:
            return [], [f"CSV is missing required column(s): {', '.join(missing)}."]
        unexpected = [column for column in headers if column not in TEMPLATE_COLUMNS]
        if unexpected:
            return [], [f"CSV has unsupported column(s): {', '.join(unexpected)}."]
        for line_number, row in enumerate(reader, start=2):
            problems = []
            if None in row:
                problems.append("row contains more values than the header")
            cleaned = {
                key: (value or "").strip()
                for key, value in row.items()
                if key is not None and isinstance(value, str)
            }
            for column in REQUIRED_COLUMNS:
                if not cleaned.get(column):
                    problems.append(f"{column} is required")
            try:
                quantity = float(cleaned.get("quantity", ""))
                normalize_quantity(quantity, cleaned.get("unit", ""))
            except (TypeError, ValueError) as exc:
                problems.append(f"quantity/unit: {exc}")
            try:
                price = float(cleaned.get("price", ""))
                unit_price(price, 1, "item")
            except (TypeError, ValueError) as exc:
                problems.append(f"price: {exc}")
            currency = cleaned.get("currency", "").upper()
            if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                problems.append("currency must be a three-letter code")
            try:
                entered_date = cleaned.get("observed_at", "")
                parsed_date = date.fromisoformat(entered_date)
                if parsed_date.isoformat() != entered_date:
                    raise ValueError("date must use YYYY-MM-DD")
            except ValueError:
                problems.append("observed_at must be a valid YYYY-MM-DD date")
            product_id = cleaned.get("product_id", "")
            if product_id:
                product = existing_products.get(product_id)
                if product is None:
                    problems.append(f"product_id '{product_id}' does not exist")
                elif (product["name"].strip().casefold() != cleaned.get("product_name", "").casefold()
                      or product["brand"].strip().casefold() != cleaned.get("brand", "").casefold()):
                    problems.append(
                        f"product_id '{product_id}' name/brand does not exactly match the existing product"
                    )
            if problems:
                errors.append(f"Row {line_number}: " + "; ".join(problems) + ".")
                continue
            cleaned["quantity"] = quantity
            cleaned["price"] = price
            cleaned["currency"] = currency
            valid_rows.append(cleaned)
    except csv.Error as exc:
        return [], [f"Could not parse CSV: {exc}"]
    if not valid_rows and not errors:
        errors.append("CSV contains a header but no observation rows.")
    return valid_rows, errors


def import_rows(connection, rows: list[dict[str, Any]]) -> tuple[int, int]:
    """Import validated rows; rows without IDs become distinct products, never merged."""
    from shrinkflation.database import create_product

    created_products = 0
    with connection:
        for row in rows:
            product_id = row.get("product_id")
            if not product_id:
                product_id = create_product(connection, row["product_name"], row["brand"])
                created_products += 1
            add_observation(
                connection, product_id, row["quantity"], row["unit"], row["price"],
                row["currency"], row["retailer"], row["observed_at"], row.get("notes", ""),
            )
    return len(rows), created_products


def observations_csv(rows) -> str:
    columns = (
        "product_id", "product_name", "brand", "quantity", "unit", "price",
        "currency", "retailer", "observed_at", "notes", "is_demo",
    )
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    writer.writerows({column: row[column] for column in columns} for row in rows)
    return output.getvalue()


def findings_csv(findings) -> str:
    columns = (
        "product_id", "product_name", "brand", "category", "earlier_date",
        "latest_date", "explanation", "confidence_percent", "confidence_reason",
        "next_action",
    )
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    writer.writerows(
        {column: getattr(item, "confidence" if column == "confidence_percent" else column)
         for column in columns}
        for item in findings
    )
    return output.getvalue()
