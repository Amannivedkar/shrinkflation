from shrinkflation.csv_io import import_rows, template_csv, validate_csv
from shrinkflation.database import connect, initialize_database, list_observations, transaction


def test_template_contains_all_required_and_optional_fields():
    header = template_csv().strip()
    assert header.startswith("product_name,brand,quantity,unit,price,currency,retailer,observed_at")
    assert "product_id" in header and "notes" in header


def test_csv_validation_reports_each_invalid_row_and_blocks_all_rows():
    csv_text = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at\n"
        "Coffee,Brand,500,g,5,USD,Shop,2025-01-01\n"
        "Tea,Brand,2,oz,abc,USD,Shop,not-a-date\n"
    )
    rows, errors = validate_csv(csv_text, {})
    assert len(rows) == 1
    assert len(errors) == 1
    assert errors[0].startswith("Row 3:")
    assert "Unsupported unit" in errors[0]
    assert "unsupported unit" in errors[0].lower()
    assert "price" in errors[0].lower()
    assert "date" in errors[0].lower()


def test_csv_product_ids_must_match_known_identity():
    text = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at,product_id\n"
        "Coffee,Other Brand,500,g,5,USD,Shop,2025-01-01,p1\n"
    )
    rows, errors = validate_csv(text, {"p1": {"name": "Coffee", "brand": "Brand"}})
    assert not rows
    assert "does not exactly match" in errors[0]


def test_csv_rejects_duplicate_headers_and_extra_row_values():
    duplicates = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at,brand\n"
    )
    _, duplicate_errors = validate_csv(duplicates, {})
    assert "duplicate column names" in duplicate_errors[0]

    extra_value = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at\n"
        "Coffee,Brand,500,g,5,USD,Shop,2025-01-01,unexpected\n"
    )
    _, row_errors = validate_csv(extra_value, {})
    assert "Row 2: row contains more values than the header." in row_errors[0]


def test_csv_requires_iso_dates_and_ascii_currency_codes():
    text = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at\n"
        "Coffee,Brand,500,g,5,USÄ,Shop,20250101\n"
    )
    rows, errors = validate_csv(text, {})
    assert not rows
    assert "currency must be a three-letter code" in errors[0]
    assert "valid YYYY-MM-DD date" in errors[0]


def test_import_without_ids_creates_distinct_products_not_name_merges(tmp_path):
    path = tmp_path / "test.sqlite"
    initialize_database(path)
    csv_text = (
        "product_name,brand,quantity,unit,price,currency,retailer,observed_at\n"
        "Coffee,Brand,500,g,5,USD,Shop,2025-01-01\n"
        "Coffee,Brand,450,g,5,USD,Shop,2025-02-01\n"
    )
    rows, errors = validate_csv(csv_text, {})
    assert not errors
    with transaction(path) as connection:
        count, created = import_rows(connection, rows)
        products = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    assert (count, created, products) == (2, 2, 2)
