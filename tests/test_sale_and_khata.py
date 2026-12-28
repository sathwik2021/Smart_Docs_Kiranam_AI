"""Sale stock, credit balance, and payment. Uses a temporary database."""

from pathlib import Path

import pytest

import db


def test_sale_reduces_stock_credit_raises_balance_payment_lowers_it(tmp_path: Path):
    path = tmp_path / "kiranam.db"
    db.init_db(path)

    conn = db.connect(path)
    try:
        product_columns = [row["name"] for row in conn.execute("PRAGMA table_info(products)")]
    finally:
        conn.close()
    assert "price_paise" in product_columns
    assert "stock" not in product_columns

    rice = next(item for item in db.list_products_with_stock(path) if item["barcode"] == "SYN-1001")
    onion = next(item for item in db.list_products_with_stock(path) if item["barcode"] == "SYN-1009")
    before = rice["stock"]
    assert before > 1.5

    customer_id = db.add_customer("Test Buyer", "9000000000", db_path=path)
    qty = 1.5
    result = db.checkout(
        [{"product_id": rice["id"], "qty": qty}],
        payment_mode="credit",
        customer_id=customer_id,
        client_token="sale-token-1",
        db_path=path,
    )

    after = db.get_stock(rice["id"], path)
    assert after == pytest.approx(before - qty)
    movements = db.recent_movements(limit=5, db_path=path)
    sale_move = next(row for row in movements if row["sale_id"] == result["sale_id"])
    assert sale_move["qty"] == pytest.approx(-qty)

    balance = db.customer_balance(customer_id, path)
    assert balance == result["total_paise"]
    assert balance > 0

    payment = balance // 2
    assert payment > 0
    db.record_payment(customer_id, payment, db_path=path)
    lowered = db.customer_balance(customer_id, path)
    assert lowered == balance - payment

    stock_before_repeat = db.get_stock(rice["id"], path)
    duplicate = db.checkout(
        [{"product_id": rice["id"], "qty": qty}],
        payment_mode="credit",
        customer_id=customer_id,
        client_token="sale-token-1",
        db_path=path,
    )
    assert duplicate["duplicate"] is True
    assert duplicate["sale_id"] == result["sale_id"]
    assert db.get_stock(rice["id"], path) == pytest.approx(stock_before_repeat)
    assert db.customer_balance(customer_id, path) == lowered

    with pytest.raises(db.StockError):
        db.checkout(
            [{"product_id": onion["id"], "qty": 999}],
            payment_mode="cash",
            client_token="too-much",
            db_path=path,
        )
    assert db.get_stock(onion["id"], path) == pytest.approx(onion["stock"])

    with pytest.raises(db.KiranamError):
        db.record_payment(customer_id, lowered + 1, db_path=path)
    assert db.customer_balance(customer_id, path) == lowered

    with pytest.raises(db.StockError):
        db.checkout(
            [
                {"product_id": onion["id"], "qty": 2.5},
                {"product_id": onion["id"], "qty": 2.0},
            ],
            payment_mode="cash",
            client_token="duplicate-product-overdraw",
            db_path=path,
        )
    assert db.get_stock(onion["id"], path) == pytest.approx(onion["stock"])

    rice_before_failed = db.get_stock(rice["id"], path)
    onion_before_failed = db.get_stock(onion["id"], path)
    with pytest.raises(db.StockError):
        db.checkout(
            [
                {"product_id": rice["id"], "qty": 0.25},
                {"product_id": onion["id"], "qty": 999},
            ],
            payment_mode="cash",
            client_token="rolls-back",
            db_path=path,
        )
    assert db.get_stock(rice["id"], path) == pytest.approx(rice_before_failed)
    assert db.get_stock(onion["id"], path) == pytest.approx(onion_before_failed)

    cash = db.checkout(
        [{"product_id": onion["id"], "qty": 1}],
        payment_mode="cash",
        client_token="cash-then-credit",
        db_path=path,
    )
    due_before = db.customer_balance(customer_id, path)
    db.assign_sale_as_credit(cash["sale_id"], customer_id, db_path=path)
    assert db.customer_balance(customer_id, path) == due_before + cash["total_paise"]
    with pytest.raises(db.CheckoutError):
        db.assign_sale_as_credit(cash["sale_id"], customer_id, db_path=path)

    oil = next(item for item in db.list_products_with_stock(path) if item["barcode"] == "SYN-1006")
    assert oil["reorder_qty"] == 0
    tea = next(item for item in db.list_products_with_stock(path) if item["barcode"] == "SYN-1008")
    assert tea["reorder_qty"] == pytest.approx(tea["target_stock"] - tea["stock"])
