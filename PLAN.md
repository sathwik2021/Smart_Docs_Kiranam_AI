# Kiranam AI: 1-hour plan and agent instructions

Paste or attach this whole file to the IDE agent and say: "Follow PLAN.md."

## Goal
One working flow: add stock -> bill sale -> stock drops -> sell on credit -> record payment -> dashboard updates.
Must be runnable by 11:40 IST and submitted by 11:50 IST. Working and small beats complete.

## Stack
Python, Streamlit, SQLite. No React, no separate API, no auth, no model training.

## Timeline
| Time | Agent | Human |
|---|---|---|
| 11:00-11:10 | Database, seed data | Start agent |
| 11:10-11:20 | Inventory, checkout | Photograph 3-5 products (3 reference photos each, plus separate test photos) |
| 11:20-11:30 | Khata, dashboard | Test a credit sale and a payment |
| 11:30-11:40 | Photo match (optional) | Test on the separate photos |
| 11:40-11:50 | README, fixes | Screenshots, submit |

## Build steps (in order; run and verify each before the next)
1. Tables: products (name, barcode, unit, price, target_stock), stock_movements, sales, sale_items, customers, khata_entries. Store money as integer paise. Compute stock from stock_movements. Seed 10 Indian grocery products.
2. Inventory page: list stock, add product, add or adjust stock.
3. Checkout page: select product or enter barcode, quantity (decimal kg for loose goods; typed weight labelled "simulated scale"), cart with edit and remove, confirm. Save sale, items and stock movements in one transaction. Block negative stock. Prevent double submit.
4. Khata page: add customer, assign a sale as credit, record partial or full payment, show balance and history.
5. Dashboard: today's sales, transaction count, low stock, credit outstanding, reorder quantity = max(0, target_stock - current stock).
6. Only after steps 1-5 work: on Checkout, upload a photo of one product. Match it with pretrained CLIP (openai/clip-vit-base-patch32) against images in references/<product_id>/. Show the top 3; the user picks one before it enters the cart. If not working by 11:35, remove the feature completely.

## Rules for the agent
- Never hardcode or fake detection results or test results.
- Label synthetic data as synthetic.
- Add requirements.txt and a README: run steps, what works, what is simulated, future work (live camera, multi-item detection, real scale, forecasting, supplier comparison).
- Add a test: sale reduces stock, credit sale raises balance, payment lowers it.
- At the end, report what you ran, what passed and what is unfinished.

## If late
Drop photo match first, dashboard polish second. Do not skip the manual test of the sale flow.
