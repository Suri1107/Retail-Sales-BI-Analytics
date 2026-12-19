"""Tenant-isolated Executive Analytics Export Service (CSV, XLSX, PDF)."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List
import openpyxl
from openpyxl.styles import Font, PatternFill


def _fmt_money(val: float, rate: float, currency_code: str) -> str:
    return f"{currency_code} {val * rate:,.2f}"


def build_overview_csv(
    overview: Dict[str, Any],
    daily_rows: List[Dict[str, Any]],
    product_rows: List[Dict[str, Any]],
    country_rows: List[Dict[str, Any]],
    currency_code: str,
    exchange_rate: float,
    filters: Dict[str, str],
) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Retail Sales BI Analytics - Executive Export"])
    writer.writerow(["Generated UTC", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")])
    writer.writerow(["Tenant", overview.get("tenant_id", "")])
    writer.writerow(["Currency", currency_code, "Rate vs GBP", f"{exchange_rate:.6f}"])
    writer.writerow(["Active Filters", "; ".join(f"{k}={v}" for k, v in filters.items() if v) or "None"])
    writer.writerow([])

    writer.writerow(["KPI Summary", "Value"])
    writer.writerow(["Total Orders", overview.get("total_orders", 0)])
    writer.writerow(["Total Customers", overview.get("total_customers", 0)])
    writer.writerow(["Guest Orders", overview.get("guest_orders", 0)])
    writer.writerow(["Total Units Sold", overview.get("total_units_sold", 0)])
    writer.writerow(["Gross Sales", _fmt_money(float(overview.get("gross_sales", 0)), exchange_rate, currency_code)])
    writer.writerow(["Credit Note Refunds", _fmt_money(float(overview.get("credit_note_refunds", 0)), exchange_rate, currency_code)])
    writer.writerow(["Net Sales", _fmt_money(float(overview.get("net_sales", 0)), exchange_rate, currency_code)])
    writer.writerow(["Average Order Value", _fmt_money(float(overview.get("average_order_value", 0)), exchange_rate, currency_code)])
    writer.writerow(["Return Rate (%)", f"{float(overview.get('return_rate_pct', 0)):.2f}%"])
    writer.writerow([])

    writer.writerow(["Daily Sales Trend", "Invoices", "Customers", "Units Sold", f"Gross ({currency_code})", f"Refunds ({currency_code})", f"Net ({currency_code})"])
    for d in daily_rows:
        writer.writerow([
            d["sales_date"],
            d["total_invoices"],
            d["total_customers"],
            d["total_units_sold"],
            round(float(d["gross_commercial_revenue"]) * exchange_rate, 2),
            round(float(d["credit_note_refunds"]) * exchange_rate, 2),
            round(float(d["net_commercial_revenue"]) * exchange_rate, 2),
        ])
    writer.writerow([])

    writer.writerow(["Top Products", "Description", "Units Sold", f"Net Revenue ({currency_code})", "Orders"])
    for p in product_rows:
        writer.writerow([
            p["stock_code"],
            p.get("description") or "",
            p["total_quantity_sold"],
            round(float(p["net_revenue"]) * exchange_rate, 2),
            p["orders_count"],
        ])
    writer.writerow([])

    writer.writerow(["Top Countries", "Orders", "Customers", "Units Sold", f"Net Revenue ({currency_code})"])
    for c in country_rows:
        writer.writerow([
            c["country"],
            c["total_orders"],
            c["total_customers"],
            c["total_units_sold"],
            round(float(c["net_revenue"]) * exchange_rate, 2),
        ])

    return buf.getvalue().encode("utf-8-sig")


def build_overview_xlsx(
    overview: Dict[str, Any],
    daily_rows: List[Dict[str, Any]],
    product_rows: List[Dict[str, Any]],
    country_rows: List[Dict[str, Any]],
    currency_code: str,
    exchange_rate: float,
    filters: Dict[str, str],
) -> bytes:
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="152747", end_color="152747", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws = wb.active
    ws.title = "Executive Summary"
    ws.append(["Retail Sales BI Analytics - Executive Summary"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Tenant", overview.get("tenant_id", "")])
    ws.append(["Currency", currency_code, "Rate vs GBP", exchange_rate])
    ws.append(["Filters", ", ".join(f"{k}={v}" for k, v in filters.items() if v) or "None"])
    ws.append([])
    ws.append(["Metric", "Value"])
    for cell in ws[6]:
        cell.fill = header_fill
        cell.font = header_font
    kpis = [
        ("Total Orders", int(overview.get("total_orders", 0))),
        ("Total Customers", int(overview.get("total_customers", 0))),
        ("Guest Orders", int(overview.get("guest_orders", 0))),
        ("Total Units Sold", int(overview.get("total_units_sold", 0))),
        (f"Gross Sales ({currency_code})", round(float(overview.get("gross_sales", 0)) * exchange_rate, 2)),
        (f"Credit Note Refunds ({currency_code})", round(float(overview.get("credit_note_refunds", 0)) * exchange_rate, 2)),
        (f"Net Sales ({currency_code})", round(float(overview.get("net_sales", 0)) * exchange_rate, 2)),
        (f"Average Order Value ({currency_code})", round(float(overview.get("average_order_value", 0)) * exchange_rate, 2)),
        ("Return Rate (%)", round(float(overview.get("return_rate_pct", 0)), 2)),
    ]
    for k, v in kpis:
        ws.append([k, v])

    ws_daily = wb.create_sheet("Daily Sales")
    ws_daily.append(["Date", "Invoices", "Customers", "Units Sold", f"Gross ({currency_code})", f"Refunds ({currency_code})", f"Net ({currency_code})"])
    for cell in ws_daily[1]:
        cell.fill = header_fill
        cell.font = header_font
    for d in daily_rows:
        ws_daily.append([
            str(d["sales_date"]),
            int(d["total_invoices"]),
            int(d["total_customers"]),
            int(d["total_units_sold"]),
            round(float(d["gross_commercial_revenue"]) * exchange_rate, 2),
            round(float(d["credit_note_refunds"]) * exchange_rate, 2),
            round(float(d["net_commercial_revenue"]) * exchange_rate, 2),
        ])

    ws_prod = wb.create_sheet("Top Products")
    ws_prod.append(["Stock Code", "Description", "Units Sold", f"Net Revenue ({currency_code})", "Orders"])
    for cell in ws_prod[1]:
        cell.fill = header_fill
        cell.font = header_font
    for p in product_rows:
        ws_prod.append([
            p["stock_code"],
            p.get("description") or "",
            int(p["total_quantity_sold"]),
            round(float(p["net_revenue"]) * exchange_rate, 2),
            int(p["orders_count"]),
        ])

    ws_ctry = wb.create_sheet("Countries")
    ws_ctry.append(["Country", "Orders", "Customers", "Units Sold", f"Net Revenue ({currency_code})"])
    for cell in ws_ctry[1]:
        cell.fill = header_fill
        cell.font = header_font
    for c in country_rows:
        ws_ctry.append([
            c["country"],
            int(c["total_orders"]),
            int(c["total_customers"]),
            int(c["total_units_sold"]),
            round(float(c["net_revenue"]) * exchange_rate, 2),
        ])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _pdf_escape(text_val: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in text_val)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_overview_pdf(
    overview: Dict[str, Any],
    daily_rows: List[Dict[str, Any]],
    product_rows: List[Dict[str, Any]],
    country_rows: List[Dict[str, Any]],
    currency_code: str,
    exchange_rate: float,
    filters: Dict[str, str],
) -> bytes:
    """Generates a standards-compliant PDF 1.4 executive report without external native deps."""
    lines: List[str] = [
        "RETAIL SALES BI ANALYTICS - EXECUTIVE REPORT",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} | Tenant: {overview.get('tenant_id', '')}",
        f"Currency: {currency_code} (Rate vs GBP: {exchange_rate:.4f})",
        f"Filters: {', '.join(f'{k}={v}' for k, v in filters.items() if v) or 'None'}",
        "-" * 84,
        "KEY PERFORMANCE INDICATORS",
        f"  Total Orders:       {int(overview.get('total_orders', 0)):,}",
        f"  Total Customers:    {int(overview.get('total_customers', 0)):,}",
        f"  Total Units Sold:   {int(overview.get('total_units_sold', 0)):,}",
        f"  Gross Sales:        {_fmt_money(float(overview.get('gross_sales', 0)), exchange_rate, currency_code)}",
        f"  Credit Refunds:     {_fmt_money(float(overview.get('credit_note_refunds', 0)), exchange_rate, currency_code)}",
        f"  Net Sales:          {_fmt_money(float(overview.get('net_sales', 0)), exchange_rate, currency_code)}",
        f"  Avg Order Value:    {_fmt_money(float(overview.get('average_order_value', 0)), exchange_rate, currency_code)}",
        f"  Return Rate:        {float(overview.get('return_rate_pct', 0)):.2f}%",
        "-" * 84,
        "TOP COUNTRIES (NET REVENUE)",
    ]
    for c in country_rows[:8]:
        lines.append(
            f"  {str(c['country'])[:24]:24s} | Orders: {int(c['total_orders']):6,d} | "
            f"Net: {_fmt_money(float(c['net_revenue']), exchange_rate, currency_code)}"
        )
    lines.append("-" * 84)
    lines.append("TOP PRODUCTS (NET REVENUE)")
    for p in product_rows[:8]:
        lines.append(
            f"  {str(p['stock_code'])[:12]:12s} {str(p.get('description') or '')[:26]:26s} | "
            f"Qty: {int(p['total_quantity_sold']):6,d} | {_fmt_money(float(p['net_revenue']), exchange_rate, currency_code)}"
        )
    lines.append("-" * 84)
    lines.append(f"DAILY SALES SNAPSHOT (Latest {min(len(daily_rows), 10)} of {len(daily_rows)} days)")
    for d in daily_rows[-10:]:
        lines.append(
            f"  {str(d['sales_date'])} | Inv: {int(d['total_invoices']):5,d} | "
            f"Units: {int(d['total_units_sold']):6,d} | {_fmt_money(float(d['net_commercial_revenue']), exchange_rate, currency_code)}"
        )

    stream_cmds = ["BT", "/F1 9 Tf", "40 760 Td", "13 TL"]
    for idx, ln in enumerate(lines[:52]):
        if idx == 0:
            stream_cmds.append(f"({_pdf_escape(ln)}) Tj")
        else:
            stream_cmds.append(f"T* ({_pdf_escape(ln)}) Tj")
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

    objs: List[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for o in objs:
        offsets.append(len(pdf))
        pdf.extend(o)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)
