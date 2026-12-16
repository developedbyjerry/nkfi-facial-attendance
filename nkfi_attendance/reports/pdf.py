"""An Attendance Sheet as a PDF, through fpdf2, ready to print on A4.

The text is set in a Windows system font, embedded in the file, so any name prints as
typed. Without one (tests, which skip the slow embedding, or a machine without Windows'
fonts) the PDF falls back to Helvetica, which shows only Western European letters.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

from nkfi_attendance.reports.sheets import Sheet, Table, day, time_of_day

MEDIA_TYPE = "application/pdf"

_NAVY = (31, 42, 92)
_HEADER_FILL = (230, 233, 242)
WINDOWS_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
_FAMILY = "NKFI"


class _Pdf(FPDF):
    def __init__(self, code: str, fonts: Path | None) -> None:
        super().__init__(orientation="portrait", unit="mm", format="A4")
        self.sheet_code = code
        self.typeface = "helvetica" if fonts is None else self._load_font(fonts)
        self.set_auto_page_break(auto=True, margin=15)
        self.set_margins(12, 12, 12)

    def _load_font(self, fonts: Path) -> str:
        regular, bold = fonts / "segoeui.ttf", fonts / "segoeuib.ttf"
        if not (regular.is_file() and bold.is_file()):
            regular, bold = fonts / "arial.ttf", fonts / "arialbd.ttf"
        if regular.is_file() and bold.is_file():
            self.add_font(_FAMILY, "", str(regular))
            self.add_font(_FAMILY, "B", str(bold))
            return _FAMILY
        return "helvetica"

    def text_of(self, text: str) -> str:
        if self.typeface != "helvetica":
            return text
        return text.encode("latin-1", "replace").decode("latin-1")

    def footer(self) -> None:
        self.set_y(-11)
        self.set_font(self.typeface, "", 8)
        self.set_text_color(90, 90, 90)
        self.cell(
            0,
            5,
            f"Verification Code {self.sheet_code}. Check it on the NKFI Central PC."
            f"   Page {self.page_no()} of {{nb}}",
            align="C",
        )


def document(sheet: Sheet, code: str, exported_at: datetime, fonts: Path | None) -> bytes:
    """`fonts`: the folder of Windows' fonts, or None for Helvetica."""
    pdf = _Pdf(code, fonts)
    pdf.add_page()
    t = pdf.text_of
    pdf.set_text_color(*_NAVY)
    pdf.set_font(pdf.typeface, "B", 9)
    pdf.cell(0, 5, t("NIGERIA-KOREA FRIENDSHIP INSTITUTE, LOKOJA"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(pdf.typeface, "B", 16)
    pdf.cell(0, 9, t(sheet.title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*_NAVY)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.set_text_color(0, 0, 0)
    for label, value in (
        *sheet.details,
        ("Verification Code", code),
        ("Exported", f"{day(exported_at)} {time_of_day(exported_at)}"),
    ):
        pdf.set_font(pdf.typeface, "B", 10)
        pdf.cell(45, 6, t(label))
        pdf.set_font(pdf.typeface, "", 10)
        pdf.multi_cell(0, 6, t(value), new_x="LMARGIN", new_y="NEXT")
    for table in sheet.tables:
        pdf.ln(4)
        pdf.set_text_color(*_NAVY)
        pdf.set_font(pdf.typeface, "B", 11)
        pdf.multi_cell(0, 6, t(table.heading), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font(pdf.typeface, "", 8.5)
        with pdf.table(
            col_widths=_column_widths(table),
            headings_style=FontFace(emphasis="BOLD", fill_color=_HEADER_FILL),
            line_height=5,
            text_align="LEFT",
            borders_layout="HORIZONTAL_LINES",
        ) as rows:
            heading = rows.row()
            for column in table.columns:
                heading.cell(t(column))
            for line in table.rows:
                row = rows.row()
                for cell in line:
                    row.cell(t(cell))
    return bytes(pdf.output())


def _column_widths(table: Table) -> tuple[int, ...]:
    """Each column as wide as its longest line needs, within bounds, as shares of the page."""
    return tuple(
        min(max(len(text) for text in (column, *(row[i] for row in table.rows))), 40) + 4
        for i, column in enumerate(table.columns)
    )
