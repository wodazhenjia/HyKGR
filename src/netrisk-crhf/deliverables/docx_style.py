"""生成 Word（DOCX）课程报告。

排版遵循中文学术论文惯例：
* A4 纸，上下 2.54 cm、左右 3.17 cm；
* 正文宋体小四（12 pt），1.5 倍行距，首行缩进 2 字符；
* 一级标题黑体三号，二级标题黑体四号；
* 图表居中、编号连续，图题在下、表题在上。

所有数字均从 ``results/tables/results.json`` 自动读取，确保报告与实验数据严格一致。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "results" / "figures"
TAB = ROOT / "results" / "tables"
OUT = ROOT / "deliverables"
OUT.mkdir(parents=True, exist_ok=True)

SONG = "宋体"
HEI = "黑体"
LATIN = "Times New Roman"

FIG_IDX = [0]
TAB_IDX = [0]


# ======================================================================================
# 排版工具
# ======================================================================================
def _set_font(run, name: str = SONG, size: float = 12, bold: bool = False, color=None):
    run.font.name = LATIN
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), LATIN)
    rfonts.set(qn("w:hAnsi"), LATIN)


def _first_line_indent(p, chars: float = 2.0, size: float = 12):
    p.paragraph_format.first_line_indent = Pt(size * chars)


def doc_init() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_height = Cm(29.7)
    sec.page_width = Cm(21.0)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(3.17)
    sec.right_margin = Cm(3.17)

    style = doc.styles["Normal"]
    style.font.name = LATIN
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)
    style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    style.paragraph_format.space_after = Pt(0)
    return doc


def h1(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    _set_font(p.add_run(text), HEI, 15, bold=True)
    return p


def h2(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(5)
    _set_font(p.add_run(text), HEI, 13, bold=True)
    return p


def h3(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(3)
    _set_font(p.add_run(text), HEI, 12, bold=True)
    return p


def para(doc, text: str, indent: bool = True, size: float = 12):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if indent:
        _first_line_indent(p, 2.0, size)
    _set_font(p.add_run(text), SONG, size)
    return p


def formula(doc, text: str):
    """居中公式段落（用等宽字体近似 LaTeX 排版）。"""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    _set_font(r, SONG, 11)
    r.font.name = "Cambria Math"
    return p


def figure(doc, name: str, caption: str, width_cm: float = 14.5):
    path = FIG / name
    if not path.exists():
        para(doc, f"［缺图：{name}］")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = Pt(8)
    FIG_IDX[0] += 1
    _set_font(c.add_run(f"图 {FIG_IDX[0]}  {caption}"), SONG, 10.5)


def table(doc, headers: List[str], rows: List[List[str]], caption: str,
          widths: Optional[List[float]] = None, font_size: float = 9):
    TAB_IDX[0] += 1
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_before = Pt(8)
    c.paragraph_format.space_after = Pt(3)
    _set_font(c.add_run(f"表 {TAB_IDX[0]}  {caption}"), HEI, 10.5, bold=True)

    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, htxt in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_font(p.add_run(str(htxt)), HEI, font_size, bold=True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_font(p.add_run(str(v)), SONG, font_size)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


def bullet(doc, text: str, size: float = 12):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Pt(24)
    p.paragraph_format.first_line_indent = Pt(-12)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    _set_font(p.add_run("• " + text), SONG, size)


def load_results() -> Dict:
    p = TAB / "results.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _csv_rows(name: str) -> List[Dict[str, str]]:
    import csv

    p = TAB / name
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _pick(rows: List[Dict], key: str, value) -> Optional[Dict]:
    for r in rows:
        if str(r.get(key)) == str(value):
            return r
    return None
