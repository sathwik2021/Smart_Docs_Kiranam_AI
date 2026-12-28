# Kiranam AI

Small grocery-counter prototype for one shop. The counter, stock, and khata share one SQLite file. There is no login and no separate server.

## Run

From this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python db.py
.venv\Scripts\python -m streamlit run app.py
```

`python db.py` creates `data/kiranam.db` if it is missing and prints the synthetic catalog. Opening the app does the same setup.

The automated check:

```powershell
.venv\Scripts\python -m pytest -q
```

That test uses a temporary database. It checks that a credit sale reduces stock and raises the customer's balance, and that a payment lowers the balance.

## What works

- Products, stock movements, sales, sale items, customers, and khata entries.
- Money is stored as integer paise.
- Stock is the sum of stock movements. Products do not have a stock column.
- Inventory: list stock, add a product, add or reduce stock. A movement that would go below zero is rejected.
- Checkout: pick a product or type a barcode, set a quantity, edit or remove cart lines, confirm. The sale, its lines, and the stock movements are written in one transaction. A second confirm with the same token does not sell twice.
- Loose goods take a decimal quantity. That box is labelled as a simulated scale.
- Khata: add a customer, put a sale on credit (at checkout, or by assigning an existing sale), record a partial or full payment, see the amount due and the history.
- Dashboard: today's sales, today's transaction count, credit outstanding, and low stock. Reorder quantity is target stock minus current stock, and it is never negative.

## What is simulated

- The ten opening products, barcodes (`SYN-1001` … `SYN-1010`), prices, and opening quantities are synthetic. They are not a live catalog.
- The scale is a number you type. Nothing is read from a weighing machine.
- "Today" follows the computer's local date.

## Future work

- Live camera
- Multi-item detection
- A real scale
- Forecasting
- Supplier comparison

Photo matching is not in this build. A pretrained image match was only going to be added after the counter worked, and only if it actually ran. There is no stand-in result.
