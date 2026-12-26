"""Small authored value probes. No document paths or external input."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .fixtures import _types


@dataclass(frozen=True)
class Case:
    label: str
    value: str
    kind: str = "text"


COMMON = (
    Case("account", "001204"),
    Case("region", "NA"),
    Case("literal", "#N/A"),
    Case("empty", "", "blank"),
    Case("positive", "1.2e-7", "number"),
    Case("negative", "-2.3e-7", "number"),
    Case("zero", "0", "number"),
    Case("debit", "-125.75", "number"),
    Case("credit", "125.75", "number"),
    Case("status", "Not approved"),
)
TOKENS = (
    Case("literal", "#N/A"),
    Case("error", "#N/A", "error"),
    Case("reference", "#REF!", "error"),
    Case("empty", "", "blank"),
    Case("region", "NA"),
    Case("slash", "N/A"),
    Case("upper", "NULL"),
    Case("lower", "null"),
    Case("none", "None"),
    Case("control", "ordinary"),
)
NUMBERS = COMMON[4:7]
PROBES = {
    "tokens.xlsx": TOKENS,
    "codes.xlsx": (COMMON[0], Case("branch", "0007"), Case("phone", "+12025550123")),
    "blank.xlsx": (NUMBERS[0], COMMON[3], *NUMBERS[1:]),
    "region.xlsx": (NUMBERS[0], COMMON[1], *NUMBERS[1:]),
    "amounts.xlsx": (
        *COMMON[7:9],
        Case("rate", "0.123456789012", "number"),
        Case("total", "6", "formula"),
        Case("balance", "0", "formula"),
    ),
    "table.docx": COMMON,
    "slide.pptx": COMMON,
    "page.pdf": COMMON,
}


def _archive(parts: dict[str, bytes]) -> bytes:
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, data in sorted(parts.items()):
            info = ZipInfo(name)
            info.create_system = 3
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def _xlsx(cases: tuple[Case, ...]) -> bytes:
    # Explicit cell types keep literal #N/A distinct from a saved Excel error.
    base = "http://schemas.openxmlformats.org/"
    main = base + "spreadsheetml/2006/main"
    rel = base + "officeDocument/2006/relationships"
    package = base + "package/2006/relationships"

    def link(kind: str, target: str) -> str:
        return (
            f'<Relationships xmlns="{package}"><Relationship Id="rId1" '
            f'Type="{rel}/{kind}" Target="{target}"/></Relationships>'
        )

    def cell(ref: str, case: Case) -> str:
        value = escape(case.value)
        if case.kind == "text":
            return f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
        if case.kind == "blank":
            return ""
        if case.kind == "error":
            return f'<c r="{ref}" t="e"><v>{value}</v></c>'
        formula = {"total": "<f>2*3</f>", "balance": "<f>3-3</f>"}.get(case.label, "")
        return f'<c r="{ref}">{formula}<v>{value}</v></c>'

    rows = []
    for i, case in enumerate((Case("key", "value"), *cases), 1):
        label = cell(f"A{i}", Case("", case.label))
        rows.append(f'<row r="{i}">{label}{cell(f"B{i}", case)}</row>')
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    parts = {
        "[Content_Types].xml": _types(
            [
                ("xl/workbook.xml", mime + "sheet.main+xml"),
                ("xl/worksheets/sheet1.xml", mime + "worksheet+xml"),
            ]
        ),
        "_rels/.rels": link("officeDocument", "xl/workbook.xml"),
        "xl/_rels/workbook.xml.rels": link("worksheet", "worksheets/sheet1.xml"),
        "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
        '<sheet name="Probe" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{main}"><sheetData>'
        + "".join(rows)
        + "</sheetData></worksheet>",
    }
    return _archive({name: data.encode() for name, data in parts.items()})


def generate(name: str) -> bytes:
    cases = PROBES[name]
    if name.endswith(".xlsx"):
        return _xlsx(cases)
    stream = BytesIO()
    if name.endswith(".pdf"):
        from reportlab.pdfgen.canvas import Canvas

        page = Canvas(stream, pagesize=(612, 792), invariant=1)
        for i, case in enumerate(cases):
            page.drawString(60, 740 - 24 * i, f"{case.label}: {case.value}")
        page.save()
        return stream.getvalue()
    if name.endswith(".docx"):
        from docx import Document

        document = Document()
        table = document.add_table(rows=len(cases) + 1, cols=2)
    else:
        from pptx import Presentation
        from pptx.util import Inches

        document = Presentation()
        slide = document.slides.add_slide(document.slide_layouts[6])
        table = slide.shapes.add_table(
            len(cases) + 1, 2, Inches(1), Inches(1), Inches(8), Inches(5)
        ).table
    for i, case in enumerate((Case("key", "value"), *cases)):
        table.cell(i, 0).text = case.label
        table.cell(i, 1).text = case.value
    document.save(stream)
    with ZipFile(stream) as archive:
        return _archive({part: archive.read(part) for part in archive.namelist()})


def read_control(name: str, data: bytes) -> list[tuple[str, str]]:
    """Read each generated source before testing a candidate extractor."""
    stream = BytesIO(data)
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook

        book = load_workbook(stream, data_only=True)
        rows = list(book.active.rows)[1:]
        formulas = load_workbook(BytesIO(data), data_only=False).active
        for case, (_, cell) in zip(PROBES[name], rows):
            kind = formulas[cell.coordinate].data_type
            if kind != {"error": "e", "formula": "f", "text": "s"}.get(case.kind, "n"):
                raise ValueError("unexpected source cell type")
        return [(a.value, "" if b.value is None else str(b.value)) for a, b in rows]
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        return parse_rows(name, PdfReader(stream).pages[0].extract_text())
    if name.endswith(".docx"):
        from docx import Document

        table = Document(stream).tables[0]
    else:
        from pptx import Presentation

        table = Presentation(stream).slides[0].shapes[0].table
    return [(row.cells[0].text, row.cells[1].text) for row in list(table.rows)[1:]]


def parse_rows(name: str, text: str) -> list[tuple[str, str]]:
    """Only the simple two-column Markdown and labelled PDF lines we generate."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if name.endswith(".pdf"):
            key, sep, value = line.partition(":")
            if sep:
                rows.append((key.strip(), value.strip()))
        elif line.startswith("|") and line.endswith("|"):
            fields = [s.strip() for s in line[1:-1].split("|")]
            if (
                len(fields) == 2
                and fields[0] != "key"
                and not fields[0].startswith("-")
            ):
                rows.append((fields[0], fields[1]))
    return rows
