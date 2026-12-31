"""Styled Excel (.xlsx via openpyxl) and PDF (via reportlab) export builders."""

from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from dusense.api.v1.serializers import json_safe


def build_xlsx_bytes(
    title: str,
    snapshot_id: str,
    columns: list[str],
    rows: list[tuple[Any, ...]],
) -> bytes:
    """Create a styled .xlsx workbook pinned to snapshot_id."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = title[:31]

    ws.append([f"DuSense — {title}", f"Snapshot: {snapshot_id}", f"Rows: {len(rows)}"])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([])

    header_row = 3
    ws.append([c.replace("_", " ").title() for c in columns])
    header_fill = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(columns) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for row in rows:
        ws.append([json_safe(v) for v in row])

    for col_idx, col_name in enumerate(columns, start=1):
        letter_col = get_column_letter(col_idx)
        ws.column_dimensions[letter_col].width = max(12, min(28, len(col_name) + 4))

    ws.freeze_panes = "A4"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_bytes(
    title: str,
    snapshot_id: str,
    columns: list[str],
    rows: list[tuple[Any, ...]],
    max_pdf_rows: int = 250,
    max_pdf_cols: int = 10,
) -> bytes:
    """Create a clean landscape executive PDF report pinned to snapshot_id."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(letter),
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24,
    )
    styles = getSampleStyleSheet()
    elements: list[Any] = [
        Paragraph(f"<b>DuSense — {title}</b>", styles["Title"]),
        Paragraph(
            f"Snapshot: {snapshot_id} · Showing {min(len(rows), max_pdf_rows)} of {len(rows)} row(s)"
            " (Odoo 20 Community Edition)",
            styles["Normal"],
        ),
        Spacer(1, 10),
    ]

    display_cols = columns[:max_pdf_cols]
    table_data: list[list[str]] = [[c.replace("_", " ").title() for c in display_cols]]
    for row in rows[:max_pdf_rows]:
        table_data.append(["" if v is None else str(json_safe(v))[:28] for v in row[:max_pdf_cols]])

    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312E81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()
