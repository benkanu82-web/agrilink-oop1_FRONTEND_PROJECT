"""HTML for the printable documents (order receipt, loan-readiness report).
The GUI turns this HTML into a PDF (agrilink/gui/pdf.py). Kept free of Qt so it can be tested."""
from __future__ import annotations

from html import escape

CSS = """
<style>
 body { font-family: Arial, sans-serif; color: #263B2C; }
 h1 { color: #176B3A; font-size: 20pt; margin-bottom: 0; }
 h2 { color: #176B3A; font-size: 13pt; margin-top: 16px; }
 table { border-collapse: collapse; width: 100%; }
 td, th { border: 1px solid #B9CDBE; padding: 6px; text-align: left; }
 th { background: #EDF6EF; }
 .small { color: #6B7F70; font-size: 8.5pt; }
 .badge { font-size: 16pt; font-weight: bold; }
</style>
"""


def _rows(pairs) -> str:
    return "".join(f"<tr><th width='35%'>{escape(str(k))}</th><td>{escape(str(v))}</td></tr>" for k, v in pairs)


def order_receipt_html(order, crop, farmer, buyer) -> str:
    return f"""<html><head>{CSS}</head><body>
<h1>AgriLink Sierra Leone</h1><p class='small'>Order receipt</p>
<h2>Receipt for order #{order.id}</h2>
<table>{_rows([
        ("Crop", crop.name),
        ("Quantity", f"{order.quantity_kg:g} kg"),
        ("Total", f"NLe {order.total_amount:,.2f}"),
        ("Payment method", order.payment_method),
        ("Payment reference", order.payment_ref or "-"),
        ("Order status", order.status.replace("_", " ").capitalize()),
    ])}</table>
<h2>Seller</h2><table>{_rows([("Farmer", farmer.name), ("Phone", farmer.phone),
                              ("Location", f"{farmer.district}, {farmer.region}".strip(", "))])}</table>
<h2>Buyer</h2><table>{_rows([("Customer", buyer.name), ("Phone", buyer.phone), ("Province", buyer.region)])}</table>
<p class='small'>Payments in this prototype are simulated. This receipt is a record of the order, not a bank document.</p>
</body></html>"""


def loan_report_html(r: dict, plantings=()) -> str:
    farmer = r["farmer"]
    rating = f"{r['rating']:.1f} / 5 ({r['rating_count']} rating(s))" if r["rating"] is not None else "no ratings yet"
    todo = "".join(f"<li>{escape(x)}</li>" for x in r["to_do"]) or "<li>Nothing - keep up the good record.</li>"
    grow = "".join(f"<tr><td>{escape(p['crop'].name)}</td><td>{p['planting'].area_ha:g} ha</td>"
                   f"<td>{p['ready']}</td></tr>" for p in plantings) or "<tr><td colspan='3'>No crops planted</td></tr>"
    return f"""<html><head>{CSS}</head><body>
<h1>AgriLink Sierra Leone</h1><p class='small'>Farmer trust and loan-readiness summary - {r['date']}</p>
<h2>{escape(farmer.name)}</h2>
<table>{_rows([("Phone", farmer.phone), ("Location", f"{farmer.district}, {farmer.region}".strip(", ")),
               ("Tribe", farmer.tribe)])}</table>
<h2>Trust</h2>
<p class='badge'>{escape(r['band'])} &nbsp; (score {r['score']} / 100)</p>
<table>{_rows([("Completed sales through AgriLink", r["completed_orders"]),
               ("Total sales", f"NLe {r['total_sales']:,.2f}"),
               ("Customer rating", rating)])}</table>
<h2>Farm record</h2>
<table>{_rows([("Total harvested", f"{r['harvested_kg']:,.0f} kg"),
               ("Lost or spoiled", f"{r['lost_kg']:,.0f} kg ({r['loss_percent']:g}%)")])}</table>
<h2>Crops now growing</h2>
<table><tr><th>Crop</th><th>Area</th><th>Expected harvest</th></tr>{grow}</table>
<h2>Loan readiness: {escape(r['status'])}</h2>
<p>To improve:</p><ul>{todo}</ul>
<p class='small'>This summary is produced from the farmer's records in AgriLink. It is information for a lender
to consider. It is not a credit decision and not a guarantee of a loan.</p>
</body></html>"""
