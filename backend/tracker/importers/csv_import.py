"""CSV transaction import in the app's own template. Broker tradebooks go through importers.tradebook."""
from __future__ import annotations

import csv
import io
from datetime import date

from .. import domain as d

TEMPLATE_HEADERS = ["date", "type", "asset_class", "name", "symbol", "quantity", "amount", "amount_usd",
                    "market", "sector", "market_cap", "category", "notes"]
CLASS_ALIASES = {"equity": d.EQUITY, "stock": d.EQUITY, "stocks": d.EQUITY, "mf": d.MUTUAL_FUND,
                 "mutual_fund": d.MUTUAL_FUND, "mutual fund": d.MUTUAL_FUND, "commodity": d.COMMODITY,
                 "etf": d.COMMODITY, "gold": d.COMMODITY}
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y")

# The downloadable template (GET /api/import/template.xlsx): three example rows and one line of help per column
EXAMPLE_ROWS = [
    [date(2026, 1, 5), "BUY", "equity", "Infosys", "INFY.NS", 10, 15000, None, "India", "IT", "Large", None, "Example: 10 shares at ₹1,500"],
    [date(2026, 1, 10), "BUY", "mutual_fund", "Flexi cap fund (direct, growth)", "AMFI:120503", 123.456, 10000, None, None, None, None, "Equity",
     "Example: a ₹10,000 SIP instalment"],
    [date(2026, 2, 1), "BUY", "commodity", "Gold coin", None, 10, 75000, None, None, None, None, "Physical", "Example: 10 grams"],
]
HOW_TO_FILL = [
    ("date", "When it happened. Formats: YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY, YYYY/MM/DD, DD-Mon-YYYY or DD Mon YYYY. Required."),
    ("type", "BUY, SELL or DIVIDEND. Required."),
    ("asset_class", "equity, mutual_fund or commodity. Also accepted: stock, stocks (equity); mf, mutual fund (mutual_fund); etf, gold (commodity). "
                    "Blank means equity. Keep this column even when every row is a share."),
    ("name", "The holding's name as you want it in the app. Rows with the same name and asset_class go to one holding. Required."),
    ("symbol", "Optional ticker for prices: INFY.NS or INFY.BO for shares, AAPL for US shares, AMFI:120503 for a fund (the AMFI scheme code), "
               "GOLDBEES.NS for an ETF."),
    ("quantity", "Shares, units or grams. Required for BUY and SELL; leave blank for DIVIDEND."),
    ("amount", "The whole amount in rupees, without the ₹ sign or commas. Required. For a US share, the rupees that left your account."),
    ("amount_usd", "Only for US shares: the dollar amount. Leave blank otherwise."),
    ("market", "India or USA. Blank means India, or USA when amount_usd is filled."),
    ("sector", "Optional, for shares: IT, Banking, Pharma and so on."),
    ("market_cap", "Optional, for shares: Large, Mid or Small."),
    ("category", "Optional: Equity, Debt, Hybrid or ELSS for a fund; Physical, ETF or Gold bond for gold."),
    ("notes", "Anything you want to remember about the entry."),
]
RULES = [
    "type must be BUY, SELL or DIVIDEND.",
    "asset_class must be equity, mutual_fund or commodity (aliases: stock, stocks, mf, mutual fund, etf, gold).",
    "quantity is required for BUY and SELL.",
    "Dates: YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY, YYYY/MM/DD, DD-Mon-YYYY or DD Mon YYYY.",
    "Keep the header row as it is; delete the example rows before uploading. The app reads the first sheet only.",
]


def template_xlsx() -> bytes:
    """The template as a workbook: sheet 'Entries' with the headers and example rows, sheet 'How to fill' with help."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Entries"
    ws.append(TEMPLATE_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in EXAMPLE_ROWS:
        ws.append(row)
        ws.cell(row=ws.max_row, column=1).number_format = "yyyy-mm-dd"
    for i, h in enumerate(TEMPLATE_HEADERS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(34, len(h) + 4))
    ws.column_dimensions["D"].width = 34
    ws.freeze_panes = "A2"

    how = wb.create_sheet("How to fill")
    how.append(["Column", "What goes in it"])
    for cell in how[1]:
        cell.font = Font(bold=True)
    for col, text in HOW_TO_FILL:
        how.append([col, text])
    how.append([])
    how.append(["Rules", ""])
    how.cell(row=how.max_row, column=1).font = Font(bold=True)
    for rule in RULES:
        how.append(["", rule])
    how.column_dimensions["A"].width = 14
    how.column_dimensions["B"].width = 110
    for row in how.iter_rows(min_row=2, max_col=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _num(v):
    if v in (None, ""):
        return None
    return float(str(v).replace(",", "").replace("₹", "").replace("$", "").strip())


def _date(v: str) -> str:
    v = (v or "").strip()
    for fmt in DATE_FORMATS:
        try:
            from datetime import datetime
            return datetime.strptime(v[:11].strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return date.fromisoformat(v[:10]).isoformat()


def parse(text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    headers = {h.strip().lower(): h for h in (reader.fieldnames or [])}
    if {"trade_date", "trade_type", "symbol", "quantity", "price"} <= set(headers):
        raise ValueError("This is a Zerodha tradebook: import it from Tools → Import statements → Kite tradebook, "
                         "which also reconciles it with the trades you already have")
    missing = {"date", "type", "name", "amount"} - set(headers)
    if missing:
        raise ValueError("CSV is missing columns: " + ", ".join(sorted(missing))
                         + ". Expected the template headers: " + ", ".join(TEMPLATE_HEADERS))
    rows, errors = [], []
    for n, raw in enumerate(reader, start=2):
        r = {k: (raw.get(orig) or "").strip() for k, orig in headers.items()}
        try:
            typ = r["type"].upper()
            if typ not in (d.BUY, d.SELL, d.DIVIDEND):
                raise ValueError("type must be BUY, SELL or DIVIDEND")
            ac = CLASS_ALIASES.get((r.get("asset_class") or "equity").lower())
            if not ac:
                raise ValueError("asset_class must be equity, mutual_fund or commodity")
            rows.append({"line": n, "date": _date(r["date"]), "type": typ, "asset_class": ac, "name": r["name"],
                         "symbol": r.get("symbol") or None, "quantity": _num(r.get("quantity")),
                         "amount": _num(r["amount"]), "amount_fc": _num(r.get("amount_usd")),
                         "market": r.get("market") or ("USA" if r.get("amount_usd") else "India"),
                         "sector": r.get("sector") or None, "market_cap": r.get("market_cap") or None,
                         "category": r.get("category") or None, "notes": r.get("notes") or None})
        except (ValueError, KeyError) as e:
            errors.append({"line": n, "error": str(e)})
    return {"format": "template", "rows": rows, "errors": errors}
