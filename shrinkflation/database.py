"""SQLite persistence for explicitly identified products and their observations."""

import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from shrinkflation.normalization import normalize_quantity, unit_price


DEFAULT_DATABASE = Path(__file__).resolve().parent.parent / "data" / "shrinkflation.db"


def database_path() -> Path:
    return Path(os.environ.get("SHRINKFLATION_DB", str(DEFAULT_DATABASE))).expanduser()


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    db_path = Path(path) if path is not None else database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(path: str | Path | None = None) -> None:
    connection = connect(path)
    try:
        with connection:
            connection.executescript(
                """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                brand TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS observations (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id),
                quantity REAL NOT NULL CHECK (quantity > 0),
                unit TEXT NOT NULL,
                base_quantity REAL NOT NULL CHECK (base_quantity > 0),
                dimension TEXT NOT NULL,
                price REAL NOT NULL CHECK (price > 0),
                currency TEXT NOT NULL,
                retailer TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                image BLOB,
                image_mime TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS observations_product_date
                ON observations(product_id, observed_at, retailer);
                """
            )
    finally:
        connection.close()


@contextmanager
def transaction(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    connection = connect(path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_product(
    connection: sqlite3.Connection, name: str, brand: str, is_demo: bool = False
) -> str:
    name = str(name).strip()
    brand = str(brand).strip()
    if not name or not brand:
        raise ValueError("Product name and brand are required.")
    product_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO products(id, name, brand, is_demo) VALUES (?, ?, ?, ?)",
        (product_id, name, brand, int(is_demo)),
    )
    return product_id


def add_observation(
    connection: sqlite3.Connection,
    product_id: str,
    quantity: float,
    unit: str,
    price: float,
    currency: str,
    retailer: str,
    observed_at: str,
    notes: str = "",
    image: bytes | None = None,
    image_mime: str | None = None,
    is_demo: bool = False,
) -> str:
    normalized = normalize_quantity(quantity, unit)
    unit_price(price, quantity, unit)
    currency = str(currency).strip().upper()
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        raise ValueError("Currency must be a three-letter code, such as USD.")
    if not str(retailer).strip():
        raise ValueError("Retailer is required.")
    if not str(observed_at).strip():
        raise ValueError("Observation date is required.")
    observation_id = str(uuid.uuid4())
    connection.execute(
        """INSERT INTO observations
           (id, product_id, quantity, unit, base_quantity, dimension, price,
            currency, retailer, observed_at, notes, image, image_mime, is_demo)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            observation_id, product_id, float(quantity), str(unit).strip(),
            normalized.value, normalized.dimension, float(price), currency,
            str(retailer).strip(), str(observed_at), str(notes).strip(),
            image, image_mime, int(is_demo),
        ),
    )
    return observation_id


def list_products(
    connection: sqlite3.Connection, scope: str = "all"
) -> list[sqlite3.Row]:
    condition = ""
    if scope == "user":
        condition = "WHERE p.is_demo = 0"
    elif scope == "demo":
        condition = "WHERE p.is_demo = 1"
    return list(
        connection.execute(
            f"""SELECT p.*, COUNT(o.id) AS observation_count
                FROM products p LEFT JOIN observations o ON o.product_id = p.id
                {condition}
                GROUP BY p.id ORDER BY p.name COLLATE NOCASE, p.brand COLLATE NOCASE""",
        )
    )


def list_observations(
    connection: sqlite3.Connection,
    scope: str = "all",
    product_id: str | None = None,
) -> list[sqlite3.Row]:
    conditions = []
    parameters: list[str] = []
    if scope == "user":
        conditions.append("o.is_demo = 0")
    elif scope == "demo":
        conditions.append("o.is_demo = 1")
    if product_id is not None:
        conditions.append("o.product_id = ?")
        parameters.append(product_id)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return list(
        connection.execute(
            f"""SELECT o.*, p.name AS product_name, p.brand AS brand
                FROM observations o JOIN products p ON p.id = o.product_id
                {where}
                ORDER BY o.observed_at, o.created_at""",
            parameters,
        )
    )


def observation_count(connection: sqlite3.Connection, scope: str = "all") -> int:
    where = "WHERE is_demo = 0" if scope == "user" else (
        "WHERE is_demo = 1" if scope == "demo" else ""
    )
    return int(connection.execute(f"SELECT COUNT(*) FROM observations {where}").fetchone()[0])


def seed_demo_data(connection: sqlite3.Connection) -> bool:
    """Insert a small, clearly labeled synthetic dataset only once."""
    if connection.execute(
        "SELECT 1 FROM observations WHERE is_demo = 1 LIMIT 1"
    ).fetchone():
        return False
    from shrinkflation.database import add_observation as add

    with connection:
        coffee = create_product(connection, "Ground Coffee", "Northstar (synthetic)", True)
        add(connection, coffee, 500, "g", 8.00, "USD", "Example Market",
            "2025-01-15", "Synthetic example; not a real market observation.", is_demo=True)
        add(connection, coffee, 450, "g", 8.20, "USD", "Example Market",
            "2025-06-15", "Synthetic example; not a real market observation.", is_demo=True)

        cereal = create_product(connection, "Oat Cereal", "Demo Fields", True)
        add(connection, cereal, 400, "g", 4.00, "USD", "Example Market",
            "2025-03-01", "Synthetic stable-price example.", is_demo=True)
        add(connection, cereal, 400, "g", 4.05, "USD", "Example Market",
            "2025-10-01", "Synthetic stable-price example.", is_demo=True)
    return True
