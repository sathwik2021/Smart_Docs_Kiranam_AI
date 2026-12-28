"""Kiranam AI — a small grocery counter prototype."""

from __future__ import annotations

import uuid

import streamlit as st

import db

st.set_page_config(page_title="Kiranam AI", layout="wide")
db.init_db()
st.markdown(
    """
    <style>
    [data-testid="stSidebar"] { background:#8E1B19; border-right:5px solid #E8B93E; }
    [data-testid="stSidebar"] * { color:#FFF6E0 !important; }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        background:#A3201D; border:1px solid #E8B93E; border-radius:8px;
        padding:8px; font-weight:700;
    }
    h1, h2 { border-bottom:6px double #A3201D; padding-bottom:10px; }
    [data-testid="stMetric"] {
        background:#FFFFFF; border-top:4px solid #1F3A93; border-radius:8px;
        padding:16px; box-shadow:0 2px 8px #17233F18;
    }
    [data-testid="stMetricLabel"] p {
        font-size:.82rem !important; white-space:normal !important;
        overflow:visible !important; text-overflow:clip !important;
    }
    .stButton button, [data-testid="stFormSubmitButton"] button {
        min-height:3rem; font-size:1.05rem; font-weight:700;
    }
    @media (max-width: 640px) {
        [data-testid="stSidebar"] [role="radiogroup"] label {
            min-height:44px; width:100%; display:flex; align-items:center;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

flash = st.session_state.pop("flash", None)
if flash:
    level, text = flash
    getattr(st, level)(text)


def _cart() -> dict:
    if "cart" not in st.session_state:
        st.session_state.cart = {}
    return st.session_state.cart


def _checkout_token() -> str:
    if not st.session_state.get("checkout_token"):
        st.session_state.checkout_token = str(uuid.uuid4())
    return st.session_state.checkout_token


def _format_qty(qty: float, unit: str, is_loose: bool) -> str:
    if is_loose:
        return f"{qty:.3f} {unit}"
    if abs(qty - round(qty)) < 0.001:
        return f"{int(round(qty))} {unit}"
    return f"{qty:.3f} {unit}"


def page_dashboard() -> None:
    st.header("Dashboard")
    st.caption("Prices, opening stock, and barcodes in this prototype are synthetic.")
    stats = db.dashboard()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Today's sales", db.format_inr(stats["sales_paise"]))
    c2.metric("Transactions today", stats["transaction_count"])
    c3.metric("Credit outstanding", db.format_inr(stats["credit_outstanding_paise"]))
    c4.metric("Items low on stock", len(stats["low_stock"]))
    st.subheader("Low stock")
    st.caption("Reorder quantity = target stock − current stock, and never below zero.")
    if not stats["low_stock"]:
        st.success("All products are at or above target stock.")
    else:
        st.dataframe(
            [
                {
                    "Product": item["name"],
                    "Stock": _format_qty(item["stock"], item["unit"], item["is_loose"]),
                    "Target": _format_qty(item["target_stock"], item["unit"], item["is_loose"]),
                    "Reorder": _format_qty(item["reorder_qty"], item["unit"], item["is_loose"]),
                }
                for item in stats["low_stock"]
            ],
            hide_index=True,
            width="stretch",
        )
    st.subheader("Recent sales")
    sales = db.list_sales(15)
    if not sales:
        st.info("No sales yet. Start a bill in Checkout to see transactions here.")
        return
    st.dataframe(
        [
            {
                "Sale": str(sale["id"]),
                "When": sale["created_at"].replace("T", " "),
                "Total": db.format_inr(sale["total_paise"]),
                "Payment": sale["payment_mode"],
                "Customer": sale["customer_name"] or "",
            }
            for sale in sales
        ],
        hide_index=True,
        width="stretch",
    )


def page_inventory() -> None:
    st.header("Inventory")
    st.caption("Stock is the sum of stock movements. It is not stored on the product.")
    products = db.list_products_with_stock()
    st.dataframe(
        [
            {
                "Product": item["name"],
                "Barcode": item["barcode"],
                "Unit": item["unit"],
                "Loose": "yes" if item["is_loose"] else "no",
                "Price": db.format_inr(item["price_paise"]),
                "Stock": _format_qty(item["stock"], item["unit"], item["is_loose"]),
                "Target": item["target_stock"],
                "Reorder": item["reorder_qty"],
            }
            for item in products
        ],
        hide_index=True,
        width="stretch",
    )

    stock_tab, product_tab = st.tabs(["Add or reduce stock", "New product"])
    with stock_tab:
        if not products:
            st.info("Add a product in the New product tab to start tracking stock.")
        else:
            labels = {f"{item['name']} ({item['barcode']})": item for item in products}
            choice = st.selectbox("Product", list(labels))
            product = labels[choice]
            st.write(
                f"Current stock: **{_format_qty(product['stock'], product['unit'], product['is_loose'])}**"
            )
            direction = st.radio("Direction", ["Add stock", "Reduce stock"], horizontal=True)
            qty = st.number_input(
                "Quantity",
                min_value=0.0,
                step=0.05 if product["is_loose"] else 1.0,
                format="%.3f" if product["is_loose"] else "%.0f",
            )
            reason = st.selectbox(
                "Reason",
                ["purchase", "adjustment", "wastage"],
                help="Purchase and most adjustments add stock. Wastage reduces it.",
            )
            note = st.text_input("Note", key="adjust_note")
            if st.button("Save stock movement", width="stretch"):
                try:
                    delta = qty if direction == "Add stock" else -qty
                    if reason == "wastage" and delta > 0:
                        raise db.KiranamError("Wastage must reduce stock. Choose Reduce stock.")
                    new_stock = db.adjust_stock(product["id"], delta, reason, note)
                except db.KiranamError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.flash = ("success", f"Stock is now {new_stock}.")
                    st.rerun()

            with st.expander("Recent stock movements"):
                movements = db.recent_movements()
                if not movements:
                    st.info("No stock movements yet. Add or reduce stock to create one.")
                else:
                    st.dataframe(
                        [
                            {
                                "When": row["created_at"].replace("T", " "),
                                "Product": row["product_name"],
                                "Qty": row["qty"],
                                "Reason": row["reason"],
                                "Sale": str(row["sale_id"]) if row["sale_id"] else "",
                                "Note": row["note"] or "",
                            }
                            for row in movements
                        ],
                        hide_index=True,
                        width="stretch",
                    )

    with product_tab:
        with st.form("add_product", clear_on_submit=True):
            name = st.text_input("Name")
            barcode = st.text_input("Barcode", placeholder="SYN-1011")
            unit = st.selectbox("Unit", ["kg", "piece", "litre"])
            price = st.number_input("Price (₹)", min_value=0.0, step=1.0, format="%.2f")
            target = st.number_input("Target stock", min_value=0.0, step=1.0, format="%.3f")
            loose = st.checkbox(
                "Sold loose (decimal quantity)",
                value=False,
                help="Tick only for items sold by weight",
            )
            opening = st.number_input("Opening stock", min_value=0.0, step=1.0, format="%.3f")
            submitted = st.form_submit_button("Save product")
        if submitted:
            try:
                product_id = db.add_product(
                    name=name,
                    barcode=barcode,
                    unit=unit,
                    price_paise=db.rupees_to_paise(price),
                    target_stock=target,
                    is_loose=loose,
                    opening_qty=opening,
                    opening_note="opening stock added in inventory",
                )
            except db.KiranamError as exc:
                st.error(str(exc))
            else:
                st.session_state.flash = ("success", f"Saved product #{product_id}.")
                st.rerun()


def _add_to_cart(product: dict, qty: float) -> None:
    cart = _cart()
    current = cart.get(product["id"], 0)
    new_qty = db.quantize_qty(current + qty) if current else db.quantize_qty(qty)
    cart[product["id"]] = new_qty
    st.session_state[f"qty_{product['id']}"] = new_qty


def page_checkout() -> None:
    st.header("Checkout")
    st.caption("Weight for loose goods is typed. The field is a simulated scale, not a live scale.")
    products = db.list_products_with_stock()
    if not products:
        st.info("Add products in Inventory before starting a bill.")
        return
    by_id = {item["id"]: item for item in products}

    left, right = st.columns(2)
    with left:
        st.subheader("1. Add items")
        with st.form("barcode_form", clear_on_submit=True):
            barcode = st.text_input("Barcode", placeholder="SYN-1001")
            barcode_qty = st.number_input(
                "Quantity (simulated scale for loose goods)",
                min_value=0.001,
                value=1.0,
                step=1.0,
                format="%.3f",
                key="barcode_qty",
                help="Type the weight or count. This does not read a scale.",
            )
            barcode_submit = st.form_submit_button("Add barcode")
        if barcode_submit:
            found = db.get_product_by_barcode(barcode)
            if not found:
                st.error("Barcode not found. Check it or choose a product below.")
            else:
                try:
                    _add_to_cart(found, barcode_qty)
                except db.KiranamError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
        picked_label = st.selectbox(
            "Or choose a product",
            [f"{item['name']} ({item['barcode']})" for item in products],
        )
        picked = next(
            item
            for item in products
            if f"{item['name']} ({item['barcode']})" == picked_label
        )
        if picked["is_loose"]:
            qty = st.number_input(
                "Quantity on simulated scale (kg)",
                min_value=0.001,
                value=0.500,
                step=0.050,
                format="%.3f",
                key="add_qty_loose",
                help="Type the weight. This does not read a scale.",
            )
        else:
            qty = st.number_input(
                f"Quantity ({picked['unit']})",
                min_value=1.0,
                value=1.0,
                step=1.0,
                format="%.0f",
                key="add_qty_piece",
            )
        st.caption(f"In stock: {_format_qty(picked['stock'], picked['unit'], picked['is_loose'])}")
        if st.button("Add to cart"):
            try:
                _add_to_cart(picked, qty)
            except db.KiranamError as exc:
                st.error(str(exc))
            else:
                st.rerun()

    with right:
        st.subheader("2. Bill")
        cart = _cart()
        if not cart:
            st.info("No items yet. Add a product by barcode or choose one on the left.")
        total = 0
        for product_id in list(cart):
            product = by_id.get(product_id)
            if not product:
                cart.pop(product_id, None)
                continue
            widget_key = f"qty_{product_id}"
            if widget_key not in st.session_state:
                st.session_state[widget_key] = cart[product_id]
            cols = st.columns([3, 2])
            cols[0].write(f"**{product['name']}**")
            cols[0].caption(db.format_inr(product["price_paise"]) + " / " + product["unit"])
            edited = cols[1].number_input(
                "Qty",
                min_value=0.001,
                step=0.05 if product["is_loose"] else 1.0,
                format="%.3f" if product["is_loose"] else "%.0f",
                key=widget_key,
                label_visibility="collapsed",
            )
            cart[product_id] = float(edited)
            line = db.line_paise(edited, product["price_paise"])
            total += line
            cols[0].write(db.format_inr(line))
            if st.button("Remove", key=f"rm_{product_id}", width="stretch"):
                cart.pop(product_id, None)
                st.session_state.pop(widget_key, None)
                st.rerun()
        if cart:
            st.markdown(f"## Total {db.format_inr(total)}")

        st.subheader("3. Take payment")
        payment_labels = {"cash": "Cash", "upi": "UPI", "credit": "Credit"}
        mode = st.radio(
            "Payment",
            list(payment_labels),
            format_func=lambda value: payment_labels[value],
            horizontal=True,
        )
        customer_id = None
        if mode == "credit":
            customers = db.list_customers()
            if not customers:
                st.warning("Add a customer in Khata before confirming a credit sale.")
            else:
                customer_labels = {
                    f"{row['name']} (due {db.format_inr(row['balance_paise'])})": row["id"]
                    for row in customers
                }
                customer_id = customer_labels[st.selectbox("Customer", list(customer_labels))]
        can_confirm = bool(_cart()) and (mode != "credit" or customer_id is not None)
        if st.button("Confirm sale", type="primary", disabled=not can_confirm, width="stretch"):
            lines = [{"product_id": pid, "qty": qty} for pid, qty in _cart().items()]
            token = _checkout_token()
            try:
                result = db.checkout(
                    lines,
                    payment_mode=mode,
                    customer_id=customer_id,
                    client_token=token,
                )
            except db.KiranamError as exc:
                st.error(str(exc))
            else:
                st.session_state.cart = {}
                st.session_state.checkout_token = str(uuid.uuid4())
                st.session_state.last_sale_id = result["sale_id"]
                for key in list(st.session_state):
                    if key.startswith("qty_"):
                        st.session_state.pop(key, None)
                if result["duplicate"]:
                    st.session_state.flash = (
                        "warning",
                        f"This confirm was already saved as sale #{result['sale_id']}. Stock was not reduced again.",
                    )
                else:
                    st.session_state.flash = (
                        "success",
                        f"Saved sale #{result['sale_id']} for {db.format_inr(result['total_paise'])} ({mode}).",
                    )
                st.rerun()
        last_sale_id = st.session_state.get("last_sale_id")
        if last_sale_id and not _cart():
            sale = db.get_sale(last_sale_id)
            if sale:
                st.caption(
                    f"Last sale #{sale['id']} · {sale['payment_mode']} · {db.format_inr(sale['total_paise'])}"
                )
                st.dataframe(
                    [
                        {
                            "Product": item["name"],
                            "Qty": item["qty"],
                            "Amount": db.format_inr(item["line_total_paise"]),
                        }
                        for item in sale["items"]
                    ],
                    hide_index=True,
                    width="stretch",
                )


def page_khata() -> None:
    st.header("Khata")
    st.caption("A credit entry increases the amount due. A payment decreases it.")
    with st.expander("Add a new customer"):
        with st.form("add_customer", clear_on_submit=True):
            name = st.text_input("Customer name")
            phone = st.text_input("Phone")
            submitted = st.form_submit_button("Add customer")
    if submitted:
        try:
            customer_id = db.add_customer(name, phone)
        except db.KiranamError as exc:
            st.error(str(exc))
        else:
            st.session_state.flash = ("success", f"Added customer #{customer_id}.")
            st.rerun()

    customers = db.list_customers()
    if not customers:
        st.info("Add a new customer above to create a khata or record a payment.")
        for tab in st.tabs(["Take a payment", "History", "Put a past sale on khata"]):
            with tab:
                st.info("Add a customer above to continue.")
        return
    st.dataframe(
        [
            {
                "Customer": row["name"],
                "Phone": row["phone"] or "",
                "Amount due": db.format_inr(row["balance_paise"]),
            }
            for row in customers
        ],
        hide_index=True,
        width="stretch",
    )
    labels = {f"{row['name']} (#{row['id']})": row for row in customers}
    selected = labels[st.selectbox("Customer ledger", list(labels))]
    balance = db.customer_balance(selected["id"])
    st.metric("Amount due", db.format_inr(balance))

    payment_tab, history_tab, assign_tab = st.tabs(
        ["Take a payment", "History", "Put a past sale on khata"]
    )
    with payment_tab:
        if balance <= 0:
            st.success("Nothing is due. This customer's khata is settled.")
        else:
            amount = st.number_input(
                "Payment (₹)",
                min_value=0.0,
                max_value=balance / 100,
                step=1.0,
                format="%.2f",
            )
            pay_cols = st.columns(2)
            if pay_cols[0].button("Record this payment", width="stretch"):
                try:
                    db.record_payment(selected["id"], db.rupees_to_paise(amount))
                except db.KiranamError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.flash = ("success", "Payment recorded.")
                    st.rerun()
            if pay_cols[1].button("Record full payment", width="stretch"):
                try:
                    db.record_payment(selected["id"], balance, note="full payment")
                except db.KiranamError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.flash = ("success", "Full payment recorded.")
                    st.rerun()

    with history_tab:
        history = db.khata_history(selected["id"])
        if not history:
            st.info("No khata entries yet. Credit sales and payments will appear here.")
        else:
            st.dataframe(
                [
                    {
                        "When": row["created_at"].replace("T", " "),
                        "Kind": row["kind"],
                        "Amount": db.format_inr(row["amount_paise"]),
                        "Sale": str(row["sale_id"]) if row["sale_id"] else "",
                        "Note": row["note"] or "",
                    }
                    for row in history
                ],
                hide_index=True,
                width="stretch",
            )

    with assign_tab:
        open_sales = db.sales_not_on_khata()
        if not open_sales:
            st.info("No unassigned sales. Complete a cash/UPI sale first to put it on khata.")
        else:
            sale_labels = {
                f"Sale #{sale['id']} · {db.format_inr(sale['total_paise'])} · {sale['payment_mode']} · {sale['created_at'].replace('T', ' ')}": sale[
                    "id"
                ]
                for sale in open_sales
            }
            sale_id = sale_labels[st.selectbox("Sale", list(sale_labels))]
            if st.button("Assign this sale as credit", width="stretch"):
                try:
                    db.assign_sale_as_credit(sale_id, selected["id"])
                except db.KiranamError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.flash = (
                        "success",
                        f"Sale #{sale_id} is now on {selected['name']}'s khata.",
                    )
                    st.rerun()


PAGES = {
    "📊 Dashboard": page_dashboard,
    "📦 Inventory": page_inventory,
    "🛒 Checkout": page_checkout,
    "📒 Khata": page_khata,
}

st.sidebar.title("Kiranam AI")
st.sidebar.caption("Synthetic grocery prototype")
page_name = st.sidebar.radio("Page", list(PAGES), label_visibility="collapsed")
PAGES[page_name]()
