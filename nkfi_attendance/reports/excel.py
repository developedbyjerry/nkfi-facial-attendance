"""An Attendance Sheet as an Excel workbook (.xlsx), through OpenPyXL."""

from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from nkfi_attendance.reports.sheets import Sheet, day, time_of_day

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_NAVY = "1F2A5C"
_TITLE = Font(name="Calibri", size=14, bold=True, color=_NAVY)
_BOLD = Font(name="Calibri", bold=True)
_HEADING = Font(name="Calibri", bold=True, color=_NAVY)
_HEADER_FILL = PatternFill("solid", fgColor="E6E9F2")
_MAX_WIDTH = 60


def workbook(sheet: Sheet, code: str, exported_at: datetime) -> bytes:
    book = Workbook()
    ws = book.create_sheet("Attendance")
    book.remove(book.worksheets[0])  # the empty one a new Workbook starts with
    ws.append(["Nigeria-Korea Friendship Institute, Lokoja"])
    ws.append([sheet.title])
    ws.cell(ws.max_row, 1).font = _TITLE
    ws.append([])
    for label, value in (
        *sheet.details,
        ("Verification Code", code),
        ("Exported", f"{day(exported_at)} {time_of_day(exported_at)}"),
    ):
        ws.append([label, value])
        ws.cell(ws.max_row, 1).font = _BOLD
    for table in sheet.tables:
        ws.append([])
        ws.append([table.heading])
        ws.cell(ws.max_row, 1).font = _HEADING
        ws.append(list(table.columns))
        for column in range(1, len(table.columns) + 1):
            ws.cell(ws.max_row, column).font = _BOLD
            ws.cell(ws.max_row, column).fill = _HEADER_FILL
        for row in table.rows:
            ws.append([cell or None for cell in row])
    _fit_columns(sheet, ws)
    footer = ws.oddFooter
    if footer is not None:
        footer.center.text = f"Verification Code {code}. Check it on the NKFI Central PC."
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _fit_columns(sheet: Sheet, ws: Worksheet) -> None:
    widths: dict[int, int] = {}
    lines = [list(d) for d in sheet.details] + [
        list(r) for t in sheet.tables for r in (t.columns, *t.rows)
    ]
    for line in lines:
        for i, text in enumerate(line, start=1):
            widths[i] = max(widths.get(i, 8), min(len(text) + 2, _MAX_WIDTH))
    for i, width in widths.items():
        ws.column_dimensions[get_column_letter(i)].width = width
