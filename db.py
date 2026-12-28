"""SQLite layer for Kiranam AI.

Money is integer paise. Stock is never stored on a product; it is the sum of
stock_movements.qty (positive in, negative out).
"""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "kiranam.db"

# Synthetic catalog. Prices and opening quantities are not live market data.
SEED_PRODUCTS = [
    {
        "name": "Sona Masoori Rice",
        "barcode": "SYN-1001",
        "unit": "kg",
        "price_paise": 5400,
        "target_stock": 50,
        "is_loose": 1,
        "opening_qty": 25,
    },
    {
        "name": "Toor Dal",
        "barcode": "SYN-1002",
        "unit": "kg",
        "price_paise": 14800,
        "target_stock": 15,
        "is_loose": 1,
        "opening_qty": 6,
    },
    {
        "name": "Chakki Atta",
        "barcode": "SYN-1003",
        "unit": "kg",
        "price_paise": 4200,
        "target_stock": 40,
        "is_loose": 1,
        "opening_qty": 45,
    },
    {
        "name": "Sugar",
        "barcode": "SYN-1004",
        "unit": "kg",
        "price_paise": 4500,
        "target_stock": 30,
        "is_loose": 1,
        "opening_qty": 36,
    },
    {
        "name": "Iodised Salt 1kg",
        "barcode": "SYN-1005",
        "unit": "piece",
        "price_paise": 2500,
        "target_stock": 40,
        "is_loose": 0,
        "opening_qty": 48,
    },
    {
        "name": "Sunflower Oil 1L",
        "barcode": "SYN-1006",
        "unit": "litre",
        "price_paise": 15200,
        "target_stock": 24,
        "is_loose": 0,
        "opening_qty": 24,
    },
    {
        "name": "Turmeric Powder 200g",
        "barcode": "SYN-1007",
        "unit": "piece",
        "price_paise": 4200,
        "target_stock": 30,
        "is_loose": 0,
        "opening_qty": 8,
    },
    {
        "name": "Assam Tea 250g",
        "barcode": "SYN-1008",
        "unit": "piece",
        "price_paise": 9500,
        "target_stock": 12,
        "is_loose": 0,
        "opening_qty": 2,
    },
    {
        "name": "Onion",
        "barcode": "SYN-1009",
        "unit": "kg",
        "price_paise": 4000,
        "target_stock": 20,
        "is_loose": 1,
        "opening_qty": 4,
    },
    {
        "name": "Toned Milk 500ml",
        "barcode": "SYN-1010",
        "unit": "piece",
        "price_paise": 2800,
        "target_stock": 20,
        "is_loose": 0,
        "opening_qty": 22,
    },
]


class KiranamError(Exception):
    pass


class StockError(KiranamError):
    pass


class CheckoutError(KiranamError):
    pass


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def quantize_qty(qty, allow_negative: bool = False) -> float:
    try:
        decimal_qty = Decimal(str(qty))
    except Exception as exc:
        raise KiranamError("Quantity is not a number") from exc
    decimal_qty = decimal_qty.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if decimal_qty == 0:
        raise KiranamError("Quantity cannot be zero")
    if decimal_qty < 0 and not allow_negative:
        raise KiranamError("Quantity must be positive")
    return float(decimal_qty)


def line_paise(qty: float, unit_price_paise: int) -> int:
    total = (Decimal(str(qty)) * Decimal(int(unit_price_paise))).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(total)


def rupees_to_paise(rupees) -> int:
    try:
        decimal_rupees = Decimal(str(rupees))
    except Exception as exc:
        raise KiranamError("Amount is not a number") from exc
    if decimal_rupees < 0:
        raise KiranamError("Amount cannot be negative")
    return int((decimal_rupees * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_rs(paise: int) -> str:
    paise = int(paise)
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    return f"{sign}Rs {paise // 100}.{paise % 100:02d}"


def format_inr(paise: int) -> str:
    paise = int(paise)
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    return f"{sign}₹{paise // 100}.{paise % 100:02d}"


def reorder_qty(target_stock: float, stock: float) -> float:
    gap = Decimal(str(target_stock)) - Decimal(str(stock))
    if gap <= 0:
        return 0.0
    return float(gap.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(db_path: Path | str | None = None):
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _dicts(rows) -> list[dict]:
    return [dict(row) for row in rows]


SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    barcode TEXT NOT NULL UNIQUE,
    unit TEXT NOT NULL,
    price_paise INTEGER NOT NULL CHECK (price_paise >= 0),
    target_stock REAL NOT NULL CHECK (target_stock >= 0),
    is_loose INTEGER NOT NULL DEFAULT 0 CHECK (is_loose IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    total_paise INTEGER NOT NULL CHECK (total_paise >= 0),
    payment_mode TEXT NOT NULL CHECK (payment_mode IN ('cash', 'upi', 'credit')),
    customer_id INTEGER REFERENCES customers(id),
    client_token TEXT NOT NULL UNIQUE,
    note TEXT
);

CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty REAL NOT NULL CHECK (qty > 0),
    unit_price_paise INTEGER NOT NULL CHECK (unit_price_paise >= 0),
    line_total_paise INTEGER NOT NULL CHECK (line_total_paise >= 0)
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty REAL NOT NULL,
    reason TEXT NOT NULL,
    sale_id INTEGER REFERENCES sales(id),
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS khata_entries (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    sale_id INTEGER REFERENCES sales(id),
    amount_paise INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('credit', 'payment')),
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_movements_product ON stock_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_sales_created ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_khata_customer ON khata_entries(customer_id);
CREATE UNIQUE INDEX IF NOT EXISTS one_credit_per_sale
    ON khata_entries(sale_id)
    WHERE kind = 'credit' AND sale_id IS NOT NULL;
"""


def init_db(db_path: Path | str | None = None) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.execute("PRAGMA user_version = 1")
    finally:
        conn.close()
    seed_if_empty(db_path)


def seed_if_empty(db_path: Path | str | None = None) -> int:
    conn = connect(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    finally:
        conn.close()
    if count:
        return 0
    created = 0
    for item in SEED_PRODUCTS:
        add_product(
            name=item["name"],
            barcode=item["barcode"],
            unit=item["unit"],
            price_paise=item["price_paise"],
            target_stock=item["target_stock"],
            is_loose=bool(item["is_loose"]),
            opening_qty=item["opening_qty"],
            opening_note="synthetic opening stock",
            db_path=db_path,
        )
        created += 1
    return created


def _stock_on(conn: sqlite3.Connection, product_id: int) -> float:
    row = conn.execute(
        "SELECT COALESCE(SUM(qty), 0) AS stock FROM stock_movements WHERE product_id = ?",
        (product_id,),
    ).fetchone()
    return float(
        Decimal(str(row["stock"])).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    )


def list_products_with_stock(db_path: Path | str | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.barcode, p.unit, p.price_paise, p.target_stock,
                   p.is_loose,
                   ROUND(COALESCE(SUM(m.qty), 0), 3) AS stock
            FROM products p
            LEFT JOIN stock_movements m ON m.product_id = p.id
            GROUP BY p.id
            ORDER BY p.name
            """
        ).fetchall()
    finally:
        conn.close()
    products = []
    for row in rows:
        item = dict(row)
        item["is_loose"] = bool(item["is_loose"])
        item["stock"] = float(item["stock"])
        item["reorder_qty"] = reorder_qty(item["target_stock"], item["stock"])
        products.append(item)
    return products


def get_product(product_id: int, db_path: Path | str | None = None) -> dict | None:
    for product in list_products_with_stock(db_path):
        if product["id"] == product_id:
            return product
    return None


def get_product_by_barcode(barcode: str, db_path: Path | str | None = None) -> dict | None:
    barcode = (barcode or "").strip()
    if not barcode:
        return None
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT id FROM products WHERE barcode = ? COLLATE NOCASE",
            (barcode,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return get_product(row["id"], db_path)


def get_stock(product_id: int, db_path: Path | str | None = None) -> float:
    conn = connect(db_path)
    try:
        return _stock_on(conn, product_id)
    finally:
        conn.close()


def add_product(
    name: str,
    barcode: str,
    unit: str,
    price_paise: int,
    target_stock: float,
    is_loose: bool = False,
    opening_qty: float = 0,
    opening_note: str = "",
    db_path: Path | str | None = None,
) -> int:
    name = (name or "").strip()
    barcode = (barcode or "").strip()
    unit = (unit or "").strip()
    if not name or not barcode or not unit:
        raise KiranamError("Name, barcode, and unit are required")
    price_paise = int(price_paise)
    if price_paise < 0:
        raise KiranamError("Price cannot be negative")
    target = float(Decimal(str(target_stock)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))
    if target < 0:
        raise KiranamError("Target stock cannot be negative")
    opening = 0.0
    if opening_qty:
        opening = quantize_qty(opening_qty)
    try:
        with transaction(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO products
                    (name, barcode, unit, price_paise, target_stock, is_loose, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name, barcode, unit, price_paise, target, 1 if is_loose else 0, now_iso()),
            )
            product_id = int(cur.lastrowid)
            if opening:
                conn.execute(
                    """
                    INSERT INTO stock_movements
                        (product_id, qty, reason, sale_id, note, created_at)
                    VALUES (?, ?, 'opening', NULL, ?, ?)
                    """,
                    (product_id, opening, opening_note or "opening stock", now_iso()),
                )
            return product_id
    except sqlite3.IntegrityError as exc:
        raise KiranamError(f"Barcode already exists: {barcode}") from exc


def adjust_stock(
    product_id: int,
    qty_delta: float,
    reason: str,
    note: str = "",
    db_path: Path | str | None = None,
) -> float:
    if reason not in {"purchase", "adjustment", "wastage"}:
        raise KiranamError("Reason must be purchase, adjustment, or wastage")
    delta = quantize_qty(qty_delta, allow_negative=True)
    with transaction(db_path) as conn:
        product = conn.execute("SELECT name FROM products WHERE id = ?", (product_id,)).fetchone()
        if not product:
            raise KiranamError("Product not found")
        stock = _stock_on(conn, product_id)
        new_stock = float(
            (Decimal(str(stock)) + Decimal(str(delta))).quantize(
                Decimal("0.001"), rounding=ROUND_HALF_UP
            )
        )
        if new_stock < 0:
            raise StockError(
                f"Not enough stock for {product['name']}: have {stock}, change {delta}"
            )
        conn.execute(
            """
            INSERT INTO stock_movements
                (product_id, qty, reason, sale_id, note, created_at)
            VALUES (?, ?, ?, NULL, ?, ?)
            """,
            (product_id, delta, reason, note, now_iso()),
        )
        return new_stock


def recent_movements(limit: int = 30, db_path: Path | str | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT m.id, m.created_at, p.name AS product_name, m.qty, m.reason,
                   m.sale_id, m.note
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            ORDER BY m.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return _dicts(rows)
    finally:
        conn.close()


def add_customer(name: str, phone: str = "", db_path: Path | str | None = None) -> int:
    name = (name or "").strip()
    phone = (phone or "").strip()
    if not name:
        raise KiranamError("Customer name is required")
    with transaction(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO customers (name, phone, created_at) VALUES (?, ?, ?)",
            (name, phone, now_iso()),
        )
        return int(cur.lastrowid)


def list_customers(db_path: Path | str | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT c.id, c.name, c.phone, c.created_at,
                   COALESCE(SUM(k.amount_paise), 0) AS balance_paise
            FROM customers c
            LEFT JOIN khata_entries k ON k.customer_id = c.id
            GROUP BY c.id
            ORDER BY c.name
            """
        ).fetchall()
        return _dicts(rows)
    finally:
        conn.close()


def customer_balance(customer_id: int, db_path: Path | str | None = None) -> int:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) AS balance FROM khata_entries WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        return int(row["balance"])
    finally:
        conn.close()


def khata_history(customer_id: int, db_path: Path | str | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, created_at, kind, amount_paise, sale_id, note
            FROM khata_entries
            WHERE customer_id = ?
            ORDER BY id DESC
            """,
            (customer_id,),
        ).fetchall()
        return _dicts(rows)
    finally:
        conn.close()


def list_sales(limit: int = 40, db_path: Path | str | None = None) -> list[dict]:
    conn = connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT s.id, s.created_at, s.total_paise, s.payment_mode, s.customer_id,
                   c.name AS customer_name,
                   EXISTS (
                       SELECT 1 FROM khata_entries k
                       WHERE k.sale_id = s.id AND k.kind = 'credit'
                   ) AS on_khata
            FROM sales s
            LEFT JOIN customers c ON c.id = s.customer_id
            ORDER BY s.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["on_khata"] = bool(item["on_khata"])
            result.append(item)
        return result
    finally:
        conn.close()


def sales_not_on_khata(db_path: Path | str | None = None) -> list[dict]:
    return [sale for sale in list_sales(100, db_path) if not sale["on_khata"]]


def get_sale(sale_id: int, db_path: Path | str | None = None) -> dict | None:
    conn = connect(db_path)
    try:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            return None
        items = conn.execute(
            """
            SELECT si.qty, si.unit_price_paise, si.line_total_paise,
                   p.name, p.unit, p.is_loose
            FROM sale_items si
            JOIN products p ON p.id = si.product_id
            WHERE si.sale_id = ?
            ORDER BY si.id
            """,
            (sale_id,),
        ).fetchall()
        payload = dict(sale)
        payload["items"] = _dicts(items)
        return payload
    finally:
        conn.close()


def _price_lines(conn: sqlite3.Connection, lines: list[dict]) -> list[dict]:
    if not lines:
        raise CheckoutError("Cart is empty")
    priced = []
    requested_by_product: dict[int, Decimal] = {}
    product_names: dict[int, str] = {}
    for line in lines:
        product_id = int(line["product_id"])
        qty = quantize_qty(line["qty"])
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not product:
            raise CheckoutError(f"Unknown product {product_id}")
        if not product["is_loose"] and abs(qty - round(qty)) > 0.0001:
            raise CheckoutError(
                f"{product['name']} is sold by the {product['unit']}. Enter a whole number."
            )
        requested_by_product[product_id] = (
            requested_by_product.get(product_id, Decimal("0")) + Decimal(str(qty))
        )
        product_names[product_id] = product["name"]
        unit_price = int(product["price_paise"])
        total = line_paise(qty, unit_price)
        priced.append(
            {
                "product_id": product_id,
                "name": product["name"],
                "qty": qty,
                "unit_price_paise": unit_price,
                "line_total_paise": total,
            }
        )

    for product_id, requested_qty in requested_by_product.items():
        stock = Decimal(str(_stock_on(conn, product_id)))
        if requested_qty > stock:
            raise StockError(
                f"Not enough stock for {product_names[product_id]}: "
                f"have {stock}, need {requested_qty}"
            )
    return priced


def checkout(
    lines: list[dict],
    payment_mode: str,
    customer_id: int | None = None,
    client_token: str | None = None,
    note: str = "",
    db_path: Path | str | None = None,
) -> dict:
    if payment_mode not in {"cash", "upi", "credit"}:
        raise CheckoutError("Payment mode must be cash, upi, or credit")
    if payment_mode == "credit" and not customer_id:
        raise CheckoutError("A credit sale needs a customer")
    token = (client_token or "").strip() or str(uuid.uuid4())
    try:
        with transaction(db_path) as conn:
            existing = conn.execute(
                "SELECT id, total_paise FROM sales WHERE client_token = ?",
                (token,),
            ).fetchone()
            if existing:
                return {
                    "sale_id": int(existing["id"]),
                    "total_paise": int(existing["total_paise"]),
                    "duplicate": True,
                }
            if payment_mode == "credit":
                customer = conn.execute(
                    "SELECT id FROM customers WHERE id = ?",
                    (customer_id,),
                ).fetchone()
                if not customer:
                    raise CheckoutError("Customer not found")
            priced = _price_lines(conn, lines)
            total = sum(item["line_total_paise"] for item in priced)
            created = now_iso()
            cur = conn.execute(
                """
                INSERT INTO sales
                    (created_at, total_paise, payment_mode, customer_id, client_token, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (created, total, payment_mode, customer_id, token, note),
            )
            sale_id = int(cur.lastrowid)
            for item in priced:
                conn.execute(
                    """
                    INSERT INTO sale_items
                        (sale_id, product_id, qty, unit_price_paise, line_total_paise)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        sale_id,
                        item["product_id"],
                        item["qty"],
                        item["unit_price_paise"],
                        item["line_total_paise"],
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO stock_movements
                        (product_id, qty, reason, sale_id, note, created_at)
                    VALUES (?, ?, 'sale', ?, ?, ?)
                    """,
                    (item["product_id"], -item["qty"], sale_id, "sale", created),
                )
            if payment_mode == "credit":
                conn.execute(
                    """
                    INSERT INTO khata_entries
                        (customer_id, sale_id, amount_paise, kind, note, created_at)
                    VALUES (?, ?, ?, 'credit', ?, ?)
                    """,
                    (customer_id, sale_id, total, note or f"credit sale #{sale_id}", created),
                )
            return {"sale_id": sale_id, "total_paise": total, "duplicate": False}
    except sqlite3.IntegrityError as exc:
        conn = connect(db_path)
        try:
            existing = conn.execute(
                "SELECT id, total_paise FROM sales WHERE client_token = ?",
                (token,),
            ).fetchone()
        finally:
            conn.close()
        if existing:
            return {
                "sale_id": int(existing["id"]),
                "total_paise": int(existing["total_paise"]),
                "duplicate": True,
            }
        raise CheckoutError("Could not save the sale") from exc


def assign_sale_as_credit(
    sale_id: int,
    customer_id: int,
    db_path: Path | str | None = None,
) -> int:
    with transaction(db_path) as conn:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            raise CheckoutError("Sale not found")
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise CheckoutError("Customer not found")
        existing = conn.execute(
            """
            SELECT id FROM khata_entries
            WHERE sale_id = ? AND kind = 'credit'
            """,
            (sale_id,),
        ).fetchone()
        if existing or sale["payment_mode"] == "credit":
            raise CheckoutError(f"Sale #{sale_id} is already on khata")
        conn.execute(
            """
            UPDATE sales
            SET payment_mode = 'credit', customer_id = ?
            WHERE id = ?
            """,
            (customer_id, sale_id),
        )
        cur = conn.execute(
            """
            INSERT INTO khata_entries
                (customer_id, sale_id, amount_paise, kind, note, created_at)
            VALUES (?, ?, ?, 'credit', ?, ?)
            """,
            (
                customer_id,
                sale_id,
                int(sale["total_paise"]),
                f"assigned sale #{sale_id} as credit",
                now_iso(),
            ),
        )
        return int(cur.lastrowid)


def record_payment(
    customer_id: int,
    amount_paise: int,
    note: str = "",
    db_path: Path | str | None = None,
) -> int:
    amount_paise = int(amount_paise)
    if amount_paise <= 0:
        raise KiranamError("Payment must be greater than zero")
    with transaction(db_path) as conn:
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()
        if not customer:
            raise KiranamError("Customer not found")
        balance = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) AS balance FROM khata_entries WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()["balance"]
        balance = int(balance)
        if amount_paise > balance:
            raise KiranamError(
                f"Payment {format_rs(amount_paise)} is more than the amount due {format_rs(balance)}"
            )
        cur = conn.execute(
            """
            INSERT INTO khata_entries
                (customer_id, sale_id, amount_paise, kind, note, created_at)
            VALUES (?, NULL, ?, 'payment', ?, ?)
            """,
            (customer_id, -amount_paise, note or "payment", now_iso()),
        )
        return int(cur.lastrowid)


def dashboard(db_path: Path | str | None = None) -> dict:
    today = datetime.now().date().isoformat()
    conn = connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(total_paise), 0) AS total_paise, COUNT(*) AS n
            FROM sales
            WHERE substr(created_at, 1, 10) = ?
            """,
            (today,),
        ).fetchone()
        outstanding = conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) AS outstanding FROM khata_entries"
        ).fetchone()["outstanding"]
    finally:
        conn.close()
    low_stock = [item for item in list_products_with_stock(db_path) if item["reorder_qty"] > 0]
    low_stock.sort(key=lambda item: item["reorder_qty"], reverse=True)
    return {
        "today": today,
        "sales_paise": int(row["total_paise"]),
        "transaction_count": int(row["n"]),
        "credit_outstanding_paise": int(outstanding),
        "low_stock": low_stock,
    }


def main() -> None:
    init_db()
    products = list_products_with_stock()
    print(f"db={DB_PATH}")
    print(f"products={len(products)} synthetic=yes")
    print("stock_column_on_products=no")
    for product in products:
        print(
            f"{product['id']:2} {product['barcode']} {product['name']}"
            f" | {format_rs(product['price_paise'])}/{product['unit']}"
            f" | stock={product['stock']} target={product['target_stock']}"
            f" reorder={product['reorder_qty']}"
        )


if __name__ == "__main__":
    main()
