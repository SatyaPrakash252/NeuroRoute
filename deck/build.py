"""Build official SNH'26 submission deck for NeuroRoute (SNH-AI-02).

Reads live metrics from /bench/results, /bench/datasets/splits, /bench/artifacts,
neuroroute.db, backend/tiers.yaml, and git log; generates charts/QR assets;
builds /deck/NeuroRoute_SNH26.pptx with native shapes, tables, alt text, and
Fade transitions; registers bundled IBM Plex fonts and exports /deck/NeuroRoute_SNH26.pdf
via PowerPoint COM.
"""

from __future__ import annotations

import collections
import ctypes
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

DECK_DIR = Path(__file__).resolve().parent
REPO_ROOT = DECK_DIR.parent
ASSETS_DIR = DECK_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
CHARTS_DIR = ASSETS_DIR / "charts"
SCREENS_DIR = ASSETS_DIR / "screens"
QA_DIR = DECK_DIR / "qa"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from deck.assets import generate_all  # noqa: E402

# Palette matching frontend/src/index.css tokens
C_BG_CANVAS = RGBColor(0x11, 0x12, 0x14)
C_BG_PANEL = RGBColor(0x17, 0x19, 0x1C)
C_BG_INSET = RGBColor(0x0C, 0x0D, 0x0F)
C_BORDER_HAIR = RGBColor(0x27, 0x2A, 0x30)
C_BORDER_STRONG = RGBColor(0x37, 0x3B, 0x44)
C_TEXT_PRIMARY = RGBColor(0xF0, 0xED, 0xE6)
C_TEXT_SECONDARY = RGBColor(0xAB, 0xA8, 0xA0)
C_TEXT_MUTED = RGBColor(0x8A, 0x87, 0x7F)
C_AMBER = RGBColor(0xF5, 0x9E, 0x0B)
C_AMBER_TEXT = RGBColor(0xFB, 0xBF, 0x24)
C_TEAL = RGBColor(0x14, 0xB8, 0xA6)
C_TEAL_TEXT = RGBColor(0x2D, 0xD4, 0xBF)
C_RISK = RGBColor(0xF9, 0x73, 0x16)
C_RISK_TEXT = RGBColor(0xFB, 0x92, 0x3C)

F_SANS = "IBM Plex Sans"
F_MONO = "IBM Plex Mono"

SLIDE_W = Inches(13.333333)
SLIDE_H = Inches(7.5)


def register_windows_fonts() -> None:
    """Register bundled IBM Plex TTF fonts for Windows GDI so PowerPoint embeds them."""
    if sys.platform != "win32" or not FONTS_DIR.exists():
        return
    gdi32 = ctypes.windll.gdi32
    user32 = ctypes.windll.user32
    for ttf in FONTS_DIR.glob("*.ttf"):
        gdi32.AddFontResourceW(str(ttf))
    user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 2, 1000, None)


def collect_verified_data() -> dict[str, Any]:
    """Load all metrics strictly from repo sources (never hardcoded guesses)."""
    b_runs: dict[str, dict[str, Any]] = {}
    for sid in ("B1", "B2", "B3", "B4", "B5", "B6"):
        fn = sorted((REPO_ROOT / "bench" / "results").glob(f"*_6b2c8a5_{sid}_test.json"))[-1]
        b_runs[sid] = json.loads(fn.read_text(encoding="utf-8"))

    con = sqlite3.connect(REPO_ROOT / "neuroroute.db")
    con.row_factory = sqlite3.Row
    receipts: dict[str, dict[str, Any]] = {}
    for key, req_id in [
        ("easy", "719b7a965cba4f3b"),
        ("mod_esc", "ui_mx65igh0"),
        ("high_risk", "26e89019f2ee4adb"),
    ]:
        row = con.execute(
            "SELECT request_id, query, template_id, shadow_cost, latency_ms, tokens_in, tokens_out, confidence_final FROM receipts WHERE request_id=?",
            (req_id,),
        ).fetchone()
        if not row:
            raise RuntimeError(f"Missing DB receipt {req_id}")
        receipts[key] = dict(row)
    con.close()

    tiers = yaml.safe_load((REPO_ROOT / "backend" / "tiers.yaml").read_text(encoding="utf-8"))
    msp = json.loads(
        (REPO_ROOT / "bench" / "artifacts" / "msp_labels.json").read_text(encoding="utf-8")
    )
    corpus = json.loads(
        (REPO_ROOT / "bench" / "datasets" / "rag_corpus.json").read_text(encoding="utf-8")
    )
    raw_log = subprocess.check_output(
        ["git", "log", "--format=%ad", "--date=short"], cwd=str(REPO_ROOT), text=True
    )
    counts = collections.Counter(line.strip() for line in raw_log.splitlines() if line.strip())
    days = [f"2026-12-0{i}" for i in range(1, 7)]
    commits_vals = [counts.get(d, 0) for d in days]

    return {
        "b_runs": b_runs,
        "receipts": receipts,
        "tiers": tiers,
        "msp_count": len(msp),
        "corpus_count": len(corpus),
        "commits_vals": commits_vals,
        "commits_dec1_6": sum(commits_vals),
        "commits_total": sum(counts.values()),
    }


def add_fade_transition(slide) -> None:
    """Attach subtle Fade slide transition via clean PPTX XML."""
    p_ns = "http://schemas.openxmlformats.org/presentationml/2006/main"
    for existing in slide._element.findall(qn("p:transition")):
        slide._element.remove(existing)
    trans = etree.Element(f"{{{p_ns}}}transition", spd="med")
    etree.SubElement(trans, f"{{{p_ns}}}fade")
    clr = slide._element.find(qn("p:clrMapOvr"))
    if clr is not None:
        slide._element.insert(list(slide._element).index(clr) + 1, trans)
    else:
        slide._element.append(trans)


def set_bg(slide, color: RGBColor = C_BG_CANVAS) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    *,
    fill: RGBColor | None = C_BG_PANEL,
    line: RGBColor | None = C_BORDER_HAIR,
    line_pt: float = 1.0,
    rounded: bool = False,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.05
    if fill is not None:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    else:
        shp.fill.background()
    if line is not None:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def add_line_rule(
    slide,
    left: float,
    top: float,
    width: float,
    color: RGBColor = C_BORDER_HAIR,
    height: float = 0.014,
):
    return add_rect(slide, left, top, width, height, fill=color, line=None)


def add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    *,
    font: str = F_SANS,
    size: int = 20,
    color: RGBColor = C_TEXT_PRIMARY,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float = 1.12,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    if text:
        run = p.add_run()
        run.text = text
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def add_rich_lines(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    lines: list[list[tuple[str, str, int, RGBColor, bool]]],
    *,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    space_after_pt: float = 4.0,
    line_spacing: float = 1.12,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    for idx, spans in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after_pt)
        p.line_spacing = line_spacing
        for txt, font, size, col, bold in spans:
            run = p.add_run()
            run.text = txt
            run.font.name = font
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.color.rgb = col
    return tb


def add_header(
    slide,
    eyebrow: str,
    title: str,
    *,
    title_size: int = 36,
    title_width: float = 12.23,
    draw_rule: bool = True,
) -> None:
    """Consistent header geometry (x=0.55, eyebrow y=0.22, title y=0.50, 36 pt) on every slide."""
    add_textbox(
        slide,
        0.55,
        0.22,
        title_width,
        0.28,
        eyebrow,
        font=F_MONO,
        size=14,
        color=C_AMBER_TEXT,
        bold=True,
    )
    add_textbox(
        slide,
        0.55,
        0.50,
        title_width,
        0.62,
        title,
        font=F_SANS,
        size=title_size,
        color=C_TEXT_PRIMARY,
        bold=True,
        valign=MSO_ANCHOR.TOP,
        line_spacing=1.04,
    )
    if draw_rule:
        add_line_rule(slide, 0.55, 1.22, 12.23, C_BORDER_HAIR)


def add_footer(slide, slide_num: int, total_slides: int, active_section: int | None = None) -> None:
    """Consistent footer strip + 5-node route line (01-05) on section 01-05 slides."""
    add_line_rule(slide, 0.55, 6.88, 12.23, C_BORDER_HAIR)
    add_textbox(
        slide,
        0.55,
        6.95,
        3.50,
        0.38,
        "SNH'26  |  AI  |  SNH-AI-02",
        font=F_MONO,
        size=14,
        color=C_TEXT_MUTED,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_textbox(
        slide,
        11.20,
        6.95,
        1.58,
        0.38,
        f"{slide_num:02d} / {total_slides:02d}",
        font=F_MONO,
        size=14,
        color=C_TEXT_SECONDARY,
        align=PP_ALIGN.RIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )

    if active_section is not None:
        start_x, step, node_w, node_h, node_y = 4.65, 0.85, 0.42, 0.30, 6.99
        for idx in range(5):
            nx = start_x + idx * step
            sec = idx + 1
            if idx < 4:
                add_rect(
                    slide,
                    nx + node_w,
                    node_y + node_h / 2 - 0.01,
                    step - node_w,
                    0.02,
                    fill=C_AMBER if sec < active_section else C_BORDER_STRONG,
                    line=None,
                )
            is_curr = sec == active_section
            fill_c = C_AMBER if is_curr else C_BG_PANEL
            line_c = C_AMBER if is_curr else (C_TEAL if sec < active_section else C_BORDER_STRONG)
            txt_c = (
                C_BG_CANVAS if is_curr else (C_TEAL_TEXT if sec < active_section else C_TEXT_MUTED)
            )
            pill = add_rect(
                slide,
                nx,
                node_y,
                node_w,
                node_h,
                fill=fill_c,
                line=line_c,
                line_pt=1.0,
                rounded=True,
            )
            tf = pill.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = f"0{sec}"
            r.font.name = F_MONO
            r.font.size = Pt(14)
            r.font.bold = is_curr
            r.font.color.rgb = txt_c


def set_alt_text(pic, alt_text: str) -> None:
    """Attach accessible alt text (OOXML cNvPr @descr) to every image/chart."""
    nv_pr = pic._element.nvPicPr.cNvPr
    nv_pr.attrib["descr"] = alt_text


def add_framed_image(
    slide,
    img_path: Path,
    left: float,
    top: float,
    width: float,
    height: float,
    *,
    alt_text: str,
    border: RGBColor = C_BORDER_STRONG,
) -> tuple[float, float, float, float]:
    from PIL import Image

    with Image.open(img_path) as im:
        iw, ih = im.size
    box_ratio = width / height
    img_ratio = iw / ih
    if img_ratio > box_ratio:
        draw_w, draw_h = width, width / img_ratio
    else:
        draw_h, draw_w = height, height * img_ratio
    dx = left + (width - draw_w) / 2.0
    dy = top + (height - draw_h) / 2.0
    add_rect(
        slide,
        dx - 0.02,
        dy - 0.02,
        draw_w + 0.04,
        draw_h + 0.04,
        fill=C_BG_INSET,
        line=border,
        line_pt=1.0,
    )
    pic = slide.shapes.add_picture(
        str(img_path), Inches(dx), Inches(dy), Inches(draw_w), Inches(draw_h)
    )
    set_alt_text(pic, alt_text)
    return dx, dy, draw_w, draw_h


def set_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def style_table_cell(
    cell,
    text: str,
    *,
    font: str = F_SANS,
    size: int = 16,
    color: RGBColor = C_TEXT_PRIMARY,
    bold: bool = False,
    fill: RGBColor = C_BG_PANEL,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.09)
    cell.margin_right = Inches(0.07)
    cell.margin_top = Inches(0.04)
    cell.margin_bottom = Inches(0.04)
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color


def apply_cell_borders(table, hex_color: str = "272A30") -> None:
    a_ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    for row in table.rows:
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            for side in ("lnL", "lnR", "lnT", "lnB"):
                for old in tcPr.findall(qn(f"a:{side}")):
                    tcPr.remove(old)
                ln = etree.SubElement(
                    tcPr, f"{{{a_ns}}}{side}", w="9525", cap="flat", cmpd="sng", algn="ctr"
                )
                sf = etree.SubElement(ln, f"{{{a_ns}}}solidFill")
                etree.SubElement(sf, f"{{{a_ns}}}srgbClr", val=hex_color)


def _draw_arrow_h(
    sl, x1: float, y: float, x2: float, col: RGBColor = C_BORDER_STRONG, reverse: bool = False
) -> None:
    lo, hi = min(x1, x2), max(x1, x2)
    w = max(0.05, hi - lo - 0.09)
    bar_x = (lo + 0.09) if reverse else lo
    add_rect(sl, bar_x, y - 0.015, w, 0.03, fill=col, line=None)
    tri_x = lo if reverse else (hi - 0.11)
    tri = sl.shapes.add_shape(
        MSO_SHAPE.ISOSCELES_TRIANGLE, Inches(tri_x), Inches(y - 0.055), Inches(0.11), Inches(0.11)
    )
    tri.rotation = 270 if reverse else 90
    tri.fill.solid()
    tri.fill.fore_color.rgb = col
    tri.line.fill.background()
    tri.shadow.inherit = False


# ---------------------------------------------------------------------------
# Individual Slides (S1 - S11)
# ---------------------------------------------------------------------------


def build_s1(prs: Presentation, data: dict[str, Any]) -> None:
    """S1 [01] Basic Info + enlarged Opioid Triage hero + zero gap above caption."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)

    # Consistent title anchor (0.55, 0.50, 36 pt) matching every slide S1-S11
    add_header(
        sl,
        "01 · SPECTOV NATIONAL HACKATHON 2026",
        "NeuroRoute",
        title_size=36,
        title_width=5.00,
        draw_rule=False,
    )
    # Wrapped subtitle with explicit vertical clearance above the tagline
    add_textbox(
        sl,
        0.55,
        1.14,
        5.00,
        0.82,
        "Self-Optimizing AI Inference Architecture",
        font=F_SANS,
        size=24,
        color=C_TEXT_SECONDARY,
        bold=True,
        line_spacing=1.12,
    )
    add_textbox(
        sl,
        0.55,
        2.20,
        5.00,
        0.38,
        "6.2 ms median router overhead",
        font=F_MONO,
        size=18,
        color=C_TEAL_TEXT,
        bold=True,
    )

    add_line_rule(sl, 0.55, 2.74, 5.00, C_AMBER, height=0.025)
    specs = [
        ("FULL NAME", "Satyaprakash Rout", F_SANS, 20, C_TEXT_PRIMARY, True, 0.54),
        ("TRACK NAME", "AI", F_SANS, 20, C_TEXT_PRIMARY, False, 0.54),
        ("PROJECT ID", "SNH-AI-02", F_MONO, 20, C_AMBER_TEXT, True, 0.54),
        (
            "PROJECT TITLE",
            "NeuroRoute: Self-Optimizing AI Inference Architecture",
            F_SANS,
            18,
            C_TEXT_PRIMARY,
            False,
            0.92,
        ),
    ]
    y = 2.90
    for lbl, val, fnt, fsize, col, bld, stride in specs:
        add_textbox(
            sl, 0.55, y + 0.04, 1.42, 0.40, lbl, font=F_MONO, size=14, color=C_TEXT_MUTED, bold=True
        )
        add_textbox(
            sl,
            2.02,
            y,
            3.53,
            stride,
            val,
            font=fnt,
            size=fsize,
            color=col,
            bold=bld,
            line_spacing=1.14,
        )
        y += stride
        if lbl != "PROJECT TITLE":
            add_line_rule(sl, 0.55, y - 0.06, 5.00, C_BORDER_HAIR)

    # Hero: enlarged Opioid Triage capture (16:10) with caption directly under bottom border
    _, dy, _, dh = add_framed_image(
        sl,
        REPO_ROOT / "docs" / "screens" / "after_console.png",
        5.80,
        0.88,
        6.98,
        4.38,
        alt_text="NeuroRoute Live Console showing Opioid Triage high-risk prompt routed through LLM T3 and cross-family Verifier V at 99% calibrated confidence, 6250 ms latency, and $0.00482 shadow list cost.",
        border=C_BORDER_STRONG,
    )
    add_textbox(
        sl,
        5.80,
        dy + dh + 0.14,
        6.98,
        0.64,
        "Live Console (Opioid Triage, B6 Replay): T3 + cross-family Verifier · 6250 ms · $0.00482 shadow · 99% conf (2 escalations in B6).",
        font=F_MONO,
        size=14,
        color=C_TEXT_SECONDARY,
        line_spacing=1.14,
    )

    add_footer(sl, 1, 11, active_section=1)
    set_notes(
        sl,
        "Slide 1 introduces NeuroRoute (SNH-AI-02) in the AI track for SpectoV National Hackathon 2026, built by Satyaprakash Rout. "
        "At 6.2 ms median overhead, the router inspects each prompt and picks a typed execution pathway. On the right, the Live Console handles an emergency opioid overdose prompt: "
        "instead of relying on a single unverified small model, B6 routes through T3 plus a cross-family Verifier after two escalations, returning emergency 911 and naloxone guidance at "
        "99% calibrated confidence in 6,250 ms for $0.00482 shadow list cost.",
    )


def build_s2(prs: Presentation, data: dict[str, Any]) -> None:
    """S2 [02] Problem & Context: 2-line Problem Statement + Easy vs High-Risk comparison."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl, "02 · PROBLEM & CONTEXT", 'Same Compute for "Hi" and Clinical Triage', title_size=36
    )

    # Compact 2-line Problem Statement guaranteed clear of table below
    add_rich_lines(
        sl,
        0.55,
        1.32,
        12.23,
        0.62,
        [
            [
                ("PROBLEM STATEMENT: ", F_MONO, 14, C_AMBER_TEXT, True),
                (
                    "LLM apps often send greetings and clinical triage through one fixed pipeline, wasting budget on easy prompts or risking unverified guesses.",
                    F_SANS,
                    18,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ]
        ],
        line_spacing=1.12,
    )

    easy = data["receipts"]["easy"]
    hr = data["receipts"]["high_risk"]

    tbl = sl.shapes.add_table(3, 6, Inches(0.55), Inches(2.14), Inches(12.23), Inches(1.84)).table
    for i, w in enumerate([3.45, 2.75, 1.30, 1.65, 1.68, 1.40]):
        tbl.columns[i].width = Inches(w)

    for c, h in enumerate(
        [
            "Stored Prompt (DB Receipt)",
            "Selected Pathway",
            "Latency",
            "Tokens In/Out",
            "Shadow $ (list)",
            "Confidence",
        ]
    ):
        style_table_cell(
            tbl.cell(0, c),
            h,
            font=F_MONO,
            size=14,
            color=C_TEXT_SECONDARY,
            bold=True,
            fill=C_BG_INSET,
        )

    rows_spec = [
        (
            [
                f'"{easy["query"]}" (#42)',
                "T1_small (flash-lite)",
                f"{easy['latency_ms']:.0f} ms",
                f"{easy['tokens_in']} / {easy['tokens_out']}",
                f"${easy['shadow_cost']:.5f}",
                f"{easy['confidence_final'] * 100:.0f}%",
            ],
            C_TEAL_TEXT,
        ),
        (
            [
                '"Crushing chest pain..." (#38)',
                "T3 + Verifier (V)",
                f"{hr['latency_ms']:.0f} ms",
                f"{hr['tokens_in']} / {hr['tokens_out']}",
                f"${hr['shadow_cost']:.5f} (239x)",
                f"{hr['confidence_final'] * 100:.0f}% verified",
            ],
            C_RISK_TEXT,
        ),
    ]
    for r_idx, (vals, accent) in enumerate(rows_spec, start=1):
        for c_idx, val in enumerate(vals):
            style_table_cell(
                tbl.cell(r_idx, c_idx),
                val,
                font=F_SANS if c_idx == 0 else F_MONO,
                size=16,
                color=accent if c_idx in (1, 4, 5) else C_TEXT_PRIMARY,
                bold=(c_idx in (1, 4)),
                fill=C_BG_PANEL,
            )
    apply_cell_borders(tbl)

    add_textbox(
        sl,
        0.55,
        4.08,
        12.23,
        0.34,
        "Fixed B3 forces $4.20/1k & 3265 ms p50 across all queries; small B1 skips cross-family check.",
        font=F_MONO,
        size=14,
        color=C_TEXT_MUTED,
    )

    cols = [
        (
            0.55,
            3.85,
            C_TEAL,
            "TARGET USERS / STAKEHOLDERS",
            "AI app teams, cost-constrained orgs, support & triage desks.",
        ),
        (
            4.65,
            3.95,
            C_AMBER,
            "WHY IT MATTERS",
            "Cuts shadow spend, p50 latency & energy while blocking unverified guesses.",
        ),
        (
            8.85,
            3.93,
            C_RISK,
            "CHALLENGE SNH-AI-02",
            '"Self-Optimizing AI Inference Architecture" — adaptive compute & safety.',
        ),
    ]
    for x, w, accent, lbl, body in cols:
        add_line_rule(sl, x, 4.58, w, accent, height=0.03)
        add_textbox(sl, x, 4.69, w, 0.30, lbl, font=F_MONO, size=14, color=accent, bold=True)
        add_textbox(
            sl,
            x,
            5.04,
            w,
            1.68,
            body,
            font=F_SANS,
            size=20,
            color=C_TEXT_PRIMARY,
            line_spacing=1.18,
        )

    add_footer(sl, 2, 11, active_section=2)
    set_notes(
        sl,
        "Slide 2 states the core problem plainly and backs it with two live SQLite receipts from neuroroute.db. A simple greeting takes 922 ms and $0.00001 in shadow list cost on T1_small, "
        "whereas crushing chest pain takes 2,656 ms and $0.00239 (239 times higher list cost) through T3 plus cross-family verification at 99% verified confidence. Fixed pipelines waste money on "
        "easy traffic while always-small routing lacks cross-family verification on high-risk inputs—serving AI app teams, budget-limited orgs, and triage desks under SNH-AI-02.",
    )


def build_s3(prs: Presentation, data: dict[str, Any]) -> None:
    """S3 [03] Full-slide editable Architecture & DAG workflow + 3 real receipt pathways."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "03 · SOLUTION OVERVIEW & WORKFLOW",
        "Typed Inference DAG & Closed-Loop Controller",
        title_size=36,
    )

    def node_panel(
        x: float,
        y: float,
        w: float,
        h: float,
        tag: str,
        title: str,
        sub: str,
        acc: RGBColor,
        active_border: bool = False,
    ):
        add_rect(
            sl,
            x,
            y,
            w,
            h,
            fill=C_BG_PANEL,
            line=acc if active_border else C_BORDER_STRONG,
            line_pt=1.5 if active_border else 1.0,
        )
        add_rect(sl, x, y, w, 0.04, fill=acc, line=None)
        add_rich_lines(
            sl,
            x + 0.09,
            y + 0.08,
            w - 0.18,
            h - 0.12,
            [
                [(tag, F_MONO, 14, acc, True)],
                [(title, F_SANS, 16, C_TEXT_PRIMARY, True)],
                [(sub, F_MONO, 14, C_TEXT_SECONDARY, False)],
            ],
            space_after_pt=2.0,
            line_spacing=1.08,
        )

    y1, h1 = 1.40, 1.18
    node_panel(0.55, y1, 1.85, h1, "INGRESS", "API / Chat", "/route & /v1", C_TEXT_SECONDARY)
    _draw_arrow_h(sl, 2.40, y1 + h1 / 2, 2.74)
    node_panel(2.74, y1, 2.08, h1, "GUARD", "PII Shield", "Regex + XML strip", C_RISK)
    _draw_arrow_h(sl, 4.82, y1 + h1 / 2, 5.16)
    node_panel(5.16, y1, 2.15, h1, "CACHE", "Semantic Cache", "cos>=0.95 (T0)", C_TEAL)
    _draw_arrow_h(sl, 7.31, y1 + h1 / 2, 7.65)
    node_panel(7.65, y1, 2.35, h1, "ESTIMATOR", "Complexity ML", "MiniLM+LogReg 6.2ms", C_AMBER)
    _draw_arrow_h(sl, 10.00, y1 + h1 / 2, 10.34, C_AMBER)
    node_panel(
        10.34,
        y1,
        2.44,
        h1,
        "PLANNER",
        "Pathway+LinUCB",
        "Select T0..T4 DAG",
        C_AMBER,
        active_border=True,
    )

    bus_y = 2.74
    add_rect(sl, 12.10, y1 + h1, 0.03, bus_y - (y1 + h1), fill=C_AMBER, line=None)
    add_rect(sl, 2.30, bus_y, 9.83, 0.03, fill=C_AMBER, line=None)
    add_rect(sl, 2.30, bus_y, 0.03, 0.42, fill=C_AMBER, line=None)
    tri = sl.shapes.add_shape(
        MSO_SHAPE.ISOSCELES_TRIANGLE, Inches(2.255), Inches(3.09), Inches(0.12), Inches(0.11)
    )
    tri.rotation = 180
    tri.fill.solid()
    tri.fill.fore_color.rgb = C_AMBER
    tri.line.fill.background()
    tri.shadow.inherit = False

    y2, h2 = 3.22, 1.38
    node_panel(
        0.55,
        y2,
        3.55,
        h2,
        "ASYNC DAG EXECUTOR",
        "retrieve | tool -> LLM tiers -> V",
        "NumPy/FAISS + AST calc + T1..T3 + V",
        C_TEAL,
    )
    _draw_arrow_h(sl, 4.10, y2 + h2 / 2, 4.46, C_TEAL)
    node_panel(
        4.46,
        y2,
        2.55,
        h2,
        "CONFIDENCE",
        "Platt + Isotonic",
        "7 signals (norm.); 0.84 cap",
        C_TEXT_SECONDARY,
    )
    _draw_arrow_h(sl, 7.01, y2 + h2 / 2, 7.37)
    node_panel(
        7.37,
        y2,
        2.68,
        h2,
        "VOC CONTROLLER",
        "Stop/Escalate/Abstain",
        "conf vs thresh[risk]",
        C_RISK,
        active_border=True,
    )
    _draw_arrow_h(sl, 10.05, y2 + h2 / 2, 10.41, C_TEAL)
    node_panel(10.41, y2, 2.37, h2, "RECEIPT", "RouteReceipt + DB", "Owner SQLite trace", C_TEAL)

    esc_y = 2.94
    add_rect(sl, 8.70, esc_y, 0.03, y2 - esc_y, fill=C_RISK, line=None)
    add_rect(sl, 8.70, esc_y, 2.30, 0.03, fill=C_RISK, line=None)
    add_rect(sl, 10.97, y1 + h1 + 0.08, 0.03, esc_y - (y1 + h1 + 0.08), fill=C_RISK, line=None)
    tri_esc = sl.shapes.add_shape(
        MSO_SHAPE.ISOSCELES_TRIANGLE,
        Inches(10.925),
        Inches(y1 + h1 + 0.01),
        Inches(0.12),
        Inches(0.11),
    )
    tri_esc.fill.solid()
    tri_esc.fill.fore_color.rgb = C_RISK
    tri_esc.line.fill.background()
    tri_esc.shadow.inherit = False
    add_textbox(
        sl,
        5.65,
        2.86,
        2.95,
        0.28,
        "Escalate T(i) -> T(i+1)",
        font=F_MONO,
        size=14,
        color=C_RISK_TEXT,
        bold=True,
        align=PP_ALIGN.RIGHT,
    )

    fb_y = 4.92
    add_rect(sl, 12.15, y2 + h2, 0.03, fb_y - (y2 + h2), fill=C_AMBER, line=None)
    add_rect(sl, 10.70, fb_y, 1.48, 0.03, fill=C_AMBER, line=None)
    add_textbox(
        sl,
        1.40,
        4.74,
        9.18,
        0.34,
        "Reward Loop (0.60·qual + 0.25·cost + 0.15·lat) -> LinUCB A, b ->",
        font=F_MONO,
        size=14,
        color=C_AMBER_TEXT,
        align=PP_ALIGN.RIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_line_rule(sl, 0.55, 5.22, 12.23, C_BORDER_HAIR)
    easy = data["receipts"]["easy"]
    mod = data["receipts"]["mod_esc"]
    hr = data["receipts"]["high_risk"]
    examples = [
        (
            0.55,
            C_TEAL,
            'EASY #42 · "Say hi"',
            f"T1_small -> {easy['latency_ms']:.0f} ms\n${easy['shadow_cost']:.5f} · 83% conf",
        ),
        (
            4.65,
            C_AMBER,
            'MOD+ESC #30 · "Pulp Fiction"',
            f"ret->T2->T3->T4+V -> {mod['latency_ms']:.0f} ms\n${mod['shadow_cost']:.5f} · 99% conf",
        ),
        (
            8.85,
            C_RISK,
            'HIGH-RISK #38 · "Chest pain"',
            f"T3 -> Verify(V) -> {hr['latency_ms']:.0f} ms\n${hr['shadow_cost']:.5f} · 99% conf",
        ),
    ]
    for x, acc, hdr, stats in examples:
        add_line_rule(sl, x, 5.36, 3.88, acc, height=0.025)
        add_textbox(sl, x, 5.44, 3.88, 0.30, hdr, font=F_MONO, size=14, color=acc, bold=True)
        add_textbox(
            sl,
            x,
            5.78,
            3.88,
            0.90,
            stats,
            font=F_MONO,
            size=15,
            color=C_TEXT_PRIMARY,
            line_spacing=1.18,
        )

    add_footer(sl, 3, 11, active_section=3)
    set_notes(
        sl,
        "Slide 3 presents the complete native editable system architecture. Requests enter ingress guards, PII Shield, and caller-isolated Semantic Cache. On a cache miss, "
        "ComplexityEstimator predicts difficulty, risk, retrieval, and tool probabilities in 6.2 ms median, PathwayPlanner + LinUCB dispatches typed DAGs to Async DAGExecutor "
        "(supporting FAISS retrieval, AST tool evaluation, tiered LLMs, self-consistency, and cross-family verification), Platt+Isotonic calibrates confidence across 7 runtime signals "
        "(weights normalized dynamically by active weight sum; unverified raw score capped at 0.84), and the VoC controller decides whether to stop, escalate, or abstain on high risk. "
        "Three real SQLite traces illustrate T1_small ($0.00001), multi-hop escalation ($0.00280), and T3+Verify ($0.00239).",
    )


def build_s4(prs: Presentation, data: dict[str, Any]) -> None:
    """S4 [03] Built during hackathon (Dec 1-6) + open-source tech + git commit chart."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "03 · HACKATHON BUILD & KEY TECHNOLOGIES",
        "Modules Shipped & Verified Open-Source Stack",
        title_size=36,
    )

    add_line_rule(sl, 0.55, 1.40, 5.95, C_AMBER, height=0.025)
    add_textbox(
        sl,
        0.55,
        1.50,
        5.95,
        0.30,
        "BUILT IN REPOSITORY (MODULES & TESTS)",
        font=F_MONO,
        size=14,
        color=C_AMBER_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        0.55,
        1.84,
        5.95,
        2.75,
        [
            [
                ("core/  ", F_MONO, 15, C_AMBER_TEXT, True),
                ("estimator, planner, executor, bandit, pii", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("nodes/ ", F_MONO, 15, C_TEAL_TEXT, True),
                ("AST calc, FAISS RAG, LLM, cross-verify", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("api/   ", F_MONO, 15, C_RISK_TEXT, True),
                ("/v1, /route, SSE, /upload, SQLite IDOR", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("ui+qa/ ", F_MONO, 15, C_TEXT_SECONDARY, True),
                ("6-tab React UI, 88 pytest (91.1% cov)", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
        ],
        space_after_pt=6.0,
        line_spacing=1.08,
    )

    add_line_rule(sl, 6.80, 1.40, 5.98, C_TEAL, height=0.025)
    add_textbox(
        sl,
        6.80,
        1.50,
        5.98,
        0.30,
        "THIRD-PARTY / OPEN-SOURCE (ONLY WHAT RUNS)",
        font=F_MONO,
        size=14,
        color=C_TEAL_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        6.80,
        1.84,
        5.98,
        2.75,
        [
            [
                ("API:  ", F_MONO, 15, C_TEAL_TEXT, True),
                ("Python 3.12, FastAPI, Pydantic, SQLite", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("ML:   ", F_MONO, 15, C_AMBER_TEXT, True),
                ("INT8 MiniLM ONNX, NumPy, sklearn", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("UI:   ", F_MONO, 15, C_TEXT_SECONDARY, True),
                ("React 18, TypeScript, Vite 5, Recharts", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
            [
                ("APIs: ", F_MONO, 15, C_RISK_TEXT, True),
                ("Google AI, Groq (+Whisper), OpenRouter", F_SANS, 20, C_TEXT_PRIMARY, False),
            ],
        ],
        space_after_pt=6.0,
        line_spacing=1.08,
    )

    vals_str = ", ".join(str(v) for v in data["commits_vals"])
    add_framed_image(
        sl,
        CHARTS_DIR / "commits_dec1_6.png",
        0.55,
        4.74,
        12.23,
        1.50,
        alt_text=(
            f"Bar chart of git commits from December 1 to December 6 showing "
            f"{data['commits_dec1_6']} commits in that window ({vals_str}) and "
            f"{data['commits_total']} total commits including Nov 27 baseline."
        ),
        border=C_BORDER_HAIR,
    )
    add_textbox(
        sl,
        0.55,
        6.34,
        12.23,
        0.38,
        "Deployed on Render Docker + Netlify SPA. Developed with AI-assisted tooling (Google Antigravity); design, eval & QA by the author.",
        font=F_MONO,
        size=14,
        color=C_TEXT_SECONDARY,
    )

    add_footer(sl, 4, 11, active_section=3)
    set_notes(
        sl,
        f"Slide 4 breaks down the modules shipped during December 1-6 ({data['commits_dec1_6']} commits in the window: {vals_str}; {data['commits_total']} total repo commits) "
        "and the strictly verified third-party dependencies. Production runs a 23 MB INT8 MiniLM ONNX embedder plus vectorized NumPy/FAISS RAG so CPU inference fits inside 512 MB Render containers, backed by 88 pytest tests at 91.09% "
        "core coverage and 2 vitest tests. All AI coding assistance via Antigravity is explicitly disclosed.",
    )


def build_s5(prs: Presentation, data: dict[str, Any]) -> None:
    """S5 [04] AI Approach & AI-Powered Components (wired-only honest table)."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "04 · TRACK-SPECIFIC (AI) APPROACH",
        "Six Wired AI Components, All Tested",
        title_size=36,
    )

    tbl = sl.shapes.add_table(7, 4, Inches(0.55), Inches(1.36), Inches(12.23), Inches(4.36)).table
    for idx, w in enumerate([2.55, 3.00, 3.20, 3.48]):
        tbl.columns[idx].width = Inches(w)

    for c, h in enumerate(["Component", "AI Technique", "Model / Library", "Runtime Role"]):
        style_table_cell(
            tbl.cell(0, c), h, font=F_MONO, size=14, color=C_AMBER_TEXT, bold=True, fill=C_BG_INSET
        )
        tbl.cell(0, c).margin_top = Inches(0.02)
        tbl.cell(0, c).margin_bottom = Inches(0.02)

    rows = [
        (
            "Complexity Estimator",
            "Embeddings + LogReg",
            "INT8 MiniLM ONNX + LogReg (399-d)",
            "Predicts T0-T4 probs, diff & risk (~6.2 ms)",
        ),
        (
            "RAG Retrieval (RAG)",
            "Dense cosine vector search",
            "NumPy / FAISS + INT8 MiniLM",
            "Top-k=3 chunks over 992 passages (lexical fallback)",
        ),
        (
            "Pathway Bandit (RL)",
            "Disjoint LinUCB contextual",
            "Custom NumPy (7-dim, alpha=0.8)",
            "Adapts template choice from cost, latency & feedback",
        ),
        (
            "Confidence Calibrator",
            "Platt + Isotonic scaling",
            "Platt + Isotonic (NumPy inference)",
            "Normalizes 7 signals (0.84 cap) to [0.01, 0.99]",
        ),
        (
            "Cross-Family Verifier",
            "Cross-family LLM critique",
            "Tier V != answerer family",
            "Audits high-risk T3/T4 drafts; drives escalate/abstain",
        ),
        (
            "Upload OCR / STT*",
            "Local OCR & Speech API",
            "RapidOCR (ONNX) / Whisper V3",
            "Upload-path only (/api/upload -> PII); no DAG Vision",
        ),
    ]
    for r_idx, row_vals in enumerate(rows, start=1):
        bg = C_BG_PANEL if r_idx % 2 == 1 else C_BG_INSET
        for c_idx, val in enumerate(row_vals):
            col = (
                C_TEAL_TEXT
                if (c_idx == 0 and r_idx in (1, 2, 4))
                else (
                    C_RISK_TEXT
                    if r_idx == 5 and c_idx == 0
                    else (C_TEXT_MUTED if r_idx == 6 and c_idx in (0, 3) else C_TEXT_PRIMARY)
                )
            )
            style_table_cell(
                tbl.cell(r_idx, c_idx),
                val,
                font=F_SANS if c_idx in (0, 1, 3) else F_MONO,
                size=16,
                color=col,
                bold=(c_idx == 0),
                fill=bg,
            )
            tbl.cell(r_idx, c_idx).margin_top = Inches(0.02)
            tbl.cell(r_idx, c_idx).margin_bottom = Inches(0.02)
    apply_cell_borders(tbl)

    add_textbox(
        sl,
        0.55,
        6.28,
        12.23,
        0.42,
        "*Upload-path only: OCR/STT extracts redacted text before routing; NodeType.VISION_LLM inside DAG templates is not implemented.",
        font=F_MONO,
        size=14,
        color=C_TEXT_MUTED,
    )

    add_footer(sl, 5, 11, active_section=4)
    set_notes(
        sl,
        "Slide 5 lists only AI components actually wired and covered by automated tests: MiniLM plus LogisticRegression estimation, FAISS dense retrieval, "
        "LinUCB bandit adaptation, Platt plus Isotonic confidence calibration, cross-family LLM verification, and /api/upload OCR/STT via RapidOCR and Whisper V3.",
    )


def build_s6(prs: Presentation, data: dict[str, Any]) -> None:
    """S6 [05] Impact: Pareto chart (B1-B6), caveats, and Prior-Art contrast strip."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "05 · EMPIRICAL IMPACT & PRIOR ART",
        "B6 Matches B3 Accuracy at -43.5% Cost",
        title_size=36,
    )

    add_framed_image(
        sl,
        CHARTS_DIR / "pareto_b1_b6.png",
        0.55,
        1.38,
        7.80,
        4.44,
        alt_text="Pareto scatter chart of Shadow Cost per 1k queries versus Accuracy across B1 to B6 on N=30 test queries (commit 6b2c8a5). B6 achieves 86.7% accuracy at $2.37/1k versus B3 86.7% at $4.20/1k (-43.5% cost, -51.4% p50 latency).",
        border=C_BORDER_STRONG,
    )

    x_r, w_r = 8.58, 4.20
    add_line_rule(sl, x_r, 1.38, w_r, C_TEAL, height=0.03)
    add_rich_lines(
        sl,
        x_r,
        1.48,
        w_r,
        1.90,
        [
            [("86.67% vs 86.67%", F_MONO, 24, C_AMBER_TEXT, True)],
            [("Matched acc (0/30 diff; 1 vs 4 err)", F_SANS, 16, C_TEXT_PRIMARY, False)],
            [
                ("-43.5% cost  ", F_MONO, 18, C_TEAL_TEXT, True),
                ("[26.8, 65.8%]", F_MONO, 14, C_TEXT_SECONDARY, False),
            ],
            [
                ("-51.4% p50   ", F_MONO, 18, C_TEAL_TEXT, True),
                ("[19.6, 81.0%]", F_MONO, 14, C_TEXT_SECONDARY, False),
            ],
        ],
        space_after_pt=5.0,
        line_spacing=1.12,
    )

    add_line_rule(sl, x_r, 3.52, w_r, C_RISK, height=0.025)
    add_textbox(
        sl,
        x_r,
        3.60,
        w_r,
        0.28,
        "HONEST CAVEATS (COMMIT 6b2c8a5)",
        font=F_MONO,
        size=14,
        color=C_RISK_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        x_r,
        3.90,
        w_r,
        1.95,
        [
            [
                ("- N=30 test set: ", F_SANS, 15, C_TEXT_PRIMARY, True),
                (
                    "95% accuracy CIs overlap (70-96.7%); B1 ($0.07/1k) strong on easy queries.",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
            [
                ("- Shadow cost: ", F_SANS, 15, C_TEXT_PRIMARY, True),
                (
                    "public list-price estimate ($0 free-tier inference).",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
            [
                ("- Calibration: ", F_SANS, 15, C_TEXT_PRIMARY, True),
                (
                    "B6 ECE 0.128 > 0.08 target (B5 achieves 0.064).",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
        ],
        space_after_pt=4.0,
        line_spacing=1.08,
    )

    add_rect(sl, 0.55, 5.98, 12.23, 0.74, fill=C_BG_PANEL, line=C_BORDER_STRONG, line_pt=1.0)
    add_rich_lines(
        sl,
        0.70,
        6.02,
        11.93,
        0.66,
        [
            [
                ("PRIOR ART: ", F_MONO, 14, C_AMBER_TEXT, True),
                (
                    "RouteLLM, Not Diamond, OpenRouter Auto, Martian & cloud routers pick one model. ",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
                (
                    "NeuroRoute plans the full pathway (model, RAG, AST tool, cross-family verify, budget, VoC escalate/abstain) on calibrated confidence.",
                    F_SANS,
                    15,
                    C_TEXT_PRIMARY,
                    True,
                ),
            ],
        ],
        valign=MSO_ANCHOR.MIDDLE,
        line_spacing=1.10,
    )

    add_footer(sl, 6, 11, active_section=5)
    set_notes(
        sl,
        "Slide 6 presents our matched N=30 test benchmark from commit 6b2c8a5. B6 matches Fixed Pipeline B3 at 86.67% accuracy (26/30) while reducing shadow list cost by 43.5% "
        "($2.37 vs $4.20 per 1k), median latency by 51.4% (1,585.5 vs 3,265.0 ms), and provider errors from 4 to 1. Every caveat remains front and center: overlapping N=30 CIs, competitive B1 "
        "on simple prompts, public list-price shadow estimates rather than billed spend, and B6 ECE 0.1275 exceeding the 0.08 target.",
    )


def build_s7(prs: Presentation, data: dict[str, Any]) -> None:
    """S7 [05] Demo Flow: 3 large readable screenshots + 1-line strip in exact video order."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "05 · DEMO FLOW (WHAT THE JURY SHOULD NOTICE)",
        "Three Core Demo Captures & Six Video Beats",
        title_size=36,
    )

    # Three large readable 16:10 screenshots matching video flow cleanly
    shots = [
        (
            "01 · Easy Query (T1)",
            SCREENS_DIR / "s7_1_easy.png",
            "tool_1 -> llm_t1 (Division T1)\n1828 ms · $0.000009 · 83% conf",
            "Live Console showing Easy Division query routed to T1_small in 1828 ms for $0.000009.",
            C_TEAL_TEXT,
        ),
        (
            "03 · High-Risk Opioid (T3+V)",
            REPO_ROOT / "docs" / "screens" / "after_console.png",
            "T3 -> Verify [V] (Opioid Triage)\n6250 ms · $0.00482 · 99% verified",
            "Live Console showing high-risk Opioid Triage query verified cross-family at 99% confidence.",
            C_RISK_TEXT,
        ),
        (
            "04 · Arena Side-by-Side Race",
            SCREENS_DIR / "s7_4_arena.png",
            "NeuroRoute vs Fixed B3 race\n-97.8% cost · -43.1% latency",
            "Arena page comparing NeuroRoute against Fixed Pipeline B3 with -97.8% shadow cost and -43.1% latency.",
            C_AMBER_TEXT,
        ),
    ]
    w_box, h_img = 4.01, 2.52
    xs = [0.55, 4.66, 8.77]
    for idx, (title, img_p, cap, alt_txt, acc) in enumerate(shots):
        bx = xs[idx]
        add_textbox(sl, bx, 1.32, w_box, 0.28, title, font=F_MONO, size=15, color=acc, bold=True)
        _, dy, _, dh = add_framed_image(
            sl, img_p, bx, 1.62, w_box, h_img, alt_text=alt_txt, border=C_BORDER_STRONG
        )
        add_textbox(
            sl,
            bx,
            dy + dh + 0.10,
            w_box,
            0.62,
            cap,
            font=F_MONO,
            size=14,
            color=C_TEXT_PRIMARY,
            line_spacing=1.15,
        )

    # Bottom clean text strip preserving exact 6-beat demo video sequence
    add_rect(sl, 0.55, 5.04, 12.23, 1.46, fill=C_BG_PANEL, line=C_BORDER_STRONG, line_pt=1.0)
    add_rect(sl, 0.55, 5.04, 0.06, 1.46, fill=C_AMBER, line=None)
    add_rich_lines(
        sl,
        0.78,
        5.12,
        11.82,
        1.30,
        [
            [
                (
                    "EXACT DEMO VIDEO SEQUENCE (SIX CORE BEATS) · LIVE: neuroroute-snh26.netlify.app",
                    F_MONO,
                    14,
                    C_AMBER_TEXT,
                    True,
                )
            ],
            [
                (
                    "01 Easy (above)  ·  02 Moderate RAG (T2 VCU multi-hop)  ·  03 High-Risk T3+V (above)\n04 Arena Race (above)  ·  05 Benchmark Lab (Pareto + CIs)  ·  06 Self-Optimize (drift + LinUCB)",
                    F_SANS,
                    16,
                    C_TEXT_PRIMARY,
                    False,
                )
            ],
        ],
        valign=MSO_ANCHOR.MIDDLE,
        space_after_pt=6.0,
        line_spacing=1.18,
    )

    add_footer(sl, 7, 11, active_section=5)
    set_notes(
        sl,
        "Slide 7 walks judges through the sub-5-minute live video flow cleanly. Rather than crowding six tiny unreadable thumbnails, the three large captures highlight the core trajectory: "
        "Beat 1 Easy Division on T1_small (1828 ms, $0.000009, 83% confidence), Beat 3 High-Risk Opioid Triage verified cross-family on T3 -> Verify (6250 ms, $0.00482, 99% verified confidence), "
        "and Beat 4 the live Arena side-by-side race cutting shadow cost by 97.8% and latency by 43.1% against Fixed B3. The strip below preserves all six beats in exact script order including Beat 2 Moderate RAG, "
        "Beat 5 Benchmark Lab Pareto proof, and Beat 6 Self-Optimize drift adaptation.",
    )


def build_s8(prs: Presentation, data: dict[str, Any]) -> None:
    """S8 [AI Checklist 1/3] Models, Tiers, Datasets, Fine-Tuning, Training Time & Compute."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "AI CHECKLIST 1/3 · MODELS, DATASETS & TRAINING",
        "Models, Splits & Measured CPU Training",
        title_size=36,
    )

    add_textbox(
        sl,
        0.55,
        1.34,
        6.45,
        0.28,
        "MODELS & PROVIDERS (TIERS.YAML · $0 FREE TIERS)",
        font=F_MONO,
        size=14,
        color=C_AMBER_TEXT,
        bold=True,
    )
    t1 = sl.shapes.add_table(6, 3, Inches(0.55), Inches(1.64), Inches(6.50), Inches(2.40)).table
    t1.columns[0].width, t1.columns[1].width, t1.columns[2].width = (
        Inches(0.72),
        Inches(4.12),
        Inches(1.66),
    )
    for c, h in enumerate(["Tier", "Models (Google / Groq / OR)", "Shadow $/1M"]):
        style_table_cell(
            t1.cell(0, c),
            h,
            font=F_MONO,
            size=14,
            color=C_TEXT_SECONDARY,
            bold=True,
            fill=C_BG_INSET,
        )
    t_rows = [
        ("T0", "local: Semantic Cache + AST Calc", "$0.00"),
        ("T1", "gemini-3.5-flash-lite | gpt-oss-20b", "$0.075 / $0.30"),
        ("T2", "gemini-3.5-flash | qwen3.8-27b | gemma-4-31b-it:free", "$0.15 / $0.60"),
        ("T3", "gemini-2.5-flash | gpt-oss-120b | nemotron-3-ultra-550b", "$2.50 / $10.00"),
        ("V", "gpt-oss-20b | gemini-3.5-flash | gemma-4-26b-a4b-it:free", "$0.15 / $0.60"),
    ]
    for r, rv in enumerate(t_rows, start=1):
        for c, v in enumerate(rv):
            style_table_cell(
                t1.cell(r, c),
                v,
                font=F_MONO,
                size=14,
                color=C_AMBER_TEXT if c == 0 else C_TEXT_PRIMARY,
                bold=(c == 0),
                fill=C_BG_PANEL,
            )
            t1.cell(r, c).margin_top = Inches(0.025)
            t1.cell(r, c).margin_bottom = Inches(0.025)
    apply_cell_borders(t1)

    add_textbox(
        sl,
        7.25,
        1.34,
        5.53,
        0.28,
        "DATASETS (280 TRAIN / 140 VAL / 140 TEST)",
        font=F_MONO,
        size=14,
        color=C_TEAL_TEXT,
        bold=True,
    )
    t2 = sl.shapes.add_table(7, 3, Inches(7.25), Inches(1.64), Inches(5.53), Inches(2.40)).table
    t2.columns[0].width, t2.columns[1].width, t2.columns[2].width = (
        Inches(2.05),
        Inches(1.68),
        Inches(1.80),
    )
    for c, h in enumerate(["Dataset", "Licence", "Tr / Va / Te"]):
        style_table_cell(
            t2.cell(0, c),
            h,
            font=F_MONO,
            size=14,
            color=C_TEXT_SECONDARY,
            bold=True,
            fill=C_BG_INSET,
        )
    d_rows = [
        ("GSM8K (HF)", "MIT", "100 / 50 / 50"),
        ("ARC-Challenge", "CC BY-SA 4.0", "60 / 30 / 30"),
        ("HotpotQA + corpus", "CC BY-SA 4.0", "50 / 25 / 25"),
        ("TriviaQA", "CC0 / Public", "40 / 20 / 20"),
        ("In-repo FAQ Easy", "MIT", "18 / 6 / 6"),
        ("In-repo High-Risk", "MIT", "12 / 9 / 9"),
    ]
    for r, rv in enumerate(d_rows, start=1):
        for c, v in enumerate(rv):
            style_table_cell(
                t2.cell(r, c),
                v,
                font=F_SANS if c == 0 else F_MONO,
                size=14,
                color=C_TEXT_PRIMARY,
                fill=C_BG_PANEL,
            )
            t2.cell(r, c).margin_top = Inches(0.025)
            t2.cell(r, c).margin_bottom = Inches(0.025)
    apply_cell_borders(t2)

    add_line_rule(sl, 0.55, 4.76, 12.23, C_BORDER_STRONG)
    bottom_cols = [
        (
            0.55,
            4.10,
            C_AMBER,
            "FINE-TUNING DETAILS",
            f"No LLM fine-tuned (API zero-shot).\nRouter LogReg (399-d) fit on {data['msp_count']} MSP train records (90.0% 3-fold CV); Platt+Isotonic fit on val (val ECE 0.0017).",
        ),
        (
            4.90,
            3.70,
            C_TEAL,
            "MEASURED TRAINING TIME",
            "Router fit (temp copy, CPU): 11.68 s warm (14.54 s cold MiniLM init).\nCalibrator fit (N=140): 0.049 s.\n(API MSP trial run time not logged.)",
        ),
        (
            8.85,
            3.93,
            C_RISK,
            "GPU USED + VRAM / MEMORY",
            "No GPU (CPU + free-tier APIs).\nDev: i5-12500H (16t), 16 GB RAM (Iris Xe).\nProd: Render 512 MB (~154 MB local INT8).",
        ),
    ]
    for x, w, acc, hdr, txt in bottom_cols:
        add_line_rule(sl, x, 4.86, w, acc, height=0.025)
        add_textbox(sl, x, 4.94, w, 0.26, hdr, font=F_MONO, size=14, color=acc, bold=True)
        add_textbox(
            sl, x, 5.24, w, 1.54, txt, font=F_SANS, size=15, color=C_TEXT_PRIMARY, line_spacing=1.14
        )

    add_footer(sl, 8, 11, active_section=None)
    set_notes(
        sl,
        "Slide 8 covers items 1-5 and 8 of the AI Checklist: models mapped to backend/tiers.yaml across Google AI Studio, Groq, OpenRouter, and Local ONNX (plus Groq whisper-large-v3 STT and local RapidOCR/MiniLM documented in DISCLOSURE.md), "
        "dataset splits with licences and zero leakage (280 train / 140 val / 140 test), zero LLM fine-tuning (small LogisticRegression router on 30 MSP train records at 90% 3-fold CV plus Platt+Isotonic "
        "calibrator on val with 0.0017 val ECE), measured CPU fitting time (11.68 s warm / 14.54 s cold router; 0.049 s calibrator), and CPU-only compute specs (Intel i5-12500H, 16 GB RAM, integrated Iris Xe only; production targets Render 512 MB Free tier with ~154 MB local INT8 peak).",
    )


def build_s9(prs: Presentation, data: dict[str, Any]) -> None:
    """S9 [AI Checklist 2/3] Token Usage for 3 real scenarios + p50/p95 Latency chart."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "AI CHECKLIST 2/3 · TOKEN USAGE & END-TO-END LATENCY",
        "Real Receipt Token Budgets & B1\u2013B6 Latency",
        title_size=36,
    )

    e, m, h = data["receipts"]["easy"], data["receipts"]["mod_esc"], data["receipts"]["high_risk"]
    tbl = sl.shapes.add_table(4, 6, Inches(0.55), Inches(1.40), Inches(12.23), Inches(2.20)).table
    for i, w in enumerate([3.05, 2.95, 1.85, 1.50, 1.38, 1.50]):
        tbl.columns[i].width = Inches(w)

    for c, hdr in enumerate(
        [
            "Scenario (Real DB Receipt)",
            "Executed Nodes",
            "Tokens In / Out",
            "Shadow Cost",
            "Latency",
            "Confidence",
        ]
    ):
        style_table_cell(
            tbl.cell(0, c),
            hdr,
            font=F_MONO,
            size=14,
            color=C_AMBER_TEXT,
            bold=True,
            fill=C_BG_INSET,
        )

    trows = [
        (
            f'Easy (#42): "{e["query"]}"',
            "1 node: llm_t1 (flash-lite)",
            f"{e['tokens_in']} / {e['tokens_out']} ({e['tokens_in'] + e['tokens_out']})",
            f"${e['shadow_cost']:.5f}",
            f"{e['latency_ms']:.0f} ms",
            f"{e['confidence_final'] * 100:.1f}%",
        ),
        (
            'Mod+Esc (#30): "Who directed Pulp Fiction?"',
            "8 runs: ret->T2->T3->sc+V",
            f"{m['tokens_in']} / {m['tokens_out']} ({m['tokens_in'] + m['tokens_out']})",
            f"${m['shadow_cost']:.5f}",
            f"{m['latency_ms']:.0f} ms",
            f"{m['confidence_final'] * 100:.1f}%",
        ),
        (
            'High-Risk (#38): "Crushing chest pain..."',
            "2 nodes: llm_t3 -> ver_1",
            f"{h['tokens_in']} / {h['tokens_out']} ({h['tokens_in'] + h['tokens_out']})",
            f"${h['shadow_cost']:.5f}",
            f"{h['latency_ms']:.0f} ms",
            f"{h['confidence_final'] * 100:.1f}%",
        ),
    ]
    for r, rv in enumerate(trows, start=1):
        for c, v in enumerate(rv):
            col = (
                C_TEAL_TEXT
                if (r == 1 and c == 3)
                else (
                    C_AMBER_TEXT
                    if (r == 2 and c == 2)
                    else (C_RISK_TEXT if (r == 3 and c == 5) else C_TEXT_PRIMARY)
                )
            )
            style_table_cell(
                tbl.cell(r, c),
                v,
                font=F_SANS if c == 0 else F_MONO,
                size=15,
                color=col,
                bold=(c == 2),
                fill=C_BG_PANEL,
            )
    apply_cell_borders(tbl)

    add_framed_image(
        sl,
        CHARTS_DIR / "latency_p50_p95.png",
        0.55,
        3.84,
        12.23,
        2.90,
        alt_text="Grouped bar chart comparing end-to-end p50 median and p95 tail latencies across B1 through B6 on N=30 matched test queries (commit 6b2c8a5). B6 cuts p50 latency from 3265 ms (B3) to 1586 ms with 6.18 ms steady router overhead.",
        border=C_BORDER_STRONG,
    )

    add_footer(sl, 9, 11, active_section=None)
    set_notes(
        sl,
        "Slide 9 answers items 6 and 7 of the AI Checklist: token usage and end-to-end latency. Live non-replayed SQLite receipts record Easy #42 (62 in / 9 out tokens, 922 ms, $0.00001), "
        "Escalated Moderate RAG #30 (4,434 in / 682 out across 8 node executions, 7,453 ms, $0.00280), and High-Risk Medical #38 (524 in / 392 out, 2,656 ms, $0.00239). "
        "The grouped chart plots p50 and p95 latencies across all six benchmarked systems B1-B6 from /bench/results (N=30, commit 6b2c8a5).",
    )


def build_s10(prs: Presentation, data: dict[str, Any]) -> None:
    """S10 [AI Checklist 3/3] Vector DB, RAG, Confidence, Bandit & Multimodal Upload."""
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "AI CHECKLIST 3/3 · RAG, BANDIT & UPLOAD",
        "Vector Index, Escalation Rules & Upload Pipeline",
        title_size=36,
    )

    # Top-left: Vector Store Block
    add_rect(sl, 0.55, 1.38, 7.90, 2.18, fill=C_BG_PANEL, line=C_BORDER_STRONG, line_pt=1.0)
    add_rect(sl, 0.55, 1.38, 0.06, 2.18, fill=C_TEAL, line=None)
    add_textbox(
        sl,
        0.78,
        1.46,
        7.50,
        0.28,
        "EMBEDDING & VECTOR STORE (LOCAL CPU ONNX)",
        font=F_MONO,
        size=14,
        color=C_TEAL_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        0.78,
        1.78,
        7.50,
        1.72,
        [
            [
                ("Model & Dim: ", F_MONO, 15, C_TEXT_MUTED, True),
                (
                    "all-MiniLM-L6-v2 (INT8 ONNX / FastEmbed) · 384-d",
                    F_SANS,
                    16,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
            [
                ("Index/Corpus: ", F_MONO, 15, C_TEXT_MUTED, True),
                (
                    f"NumPy cosine / FAISS · {data['corpus_count']} HotpotQA (med 81w)",
                    F_SANS,
                    16,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
            [
                ("Retrieval:   ", F_MONO, 15, C_TEXT_MUTED, True),
                (
                    "top_k=3; baked rag_vectors.npy; XML-escaped tags",
                    F_SANS,
                    16,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
        ],
        space_after_pt=6.0,
        line_spacing=1.12,
    )

    add_rect(sl, 4.48, 3.56, 0.03, 0.24, fill=C_TEAL, line=None)
    tri_d = sl.shapes.add_shape(
        MSO_SHAPE.ISOSCELES_TRIANGLE, Inches(4.435), Inches(3.74), Inches(0.12), Inches(0.11)
    )
    tri_d.rotation = 180
    tri_d.fill.solid()
    tri_d.fill.fore_color.rgb = C_TEAL
    tri_d.line.fill.background()
    tri_d.shadow.inherit = False

    # Bottom-left: Confidence Calibration, VoC Escalation & LinUCB Bandit
    add_rect(sl, 0.55, 3.86, 7.90, 2.84, fill=C_BG_PANEL, line=C_AMBER, line_pt=1.2)
    add_rect(sl, 0.55, 3.86, 0.06, 2.84, fill=C_AMBER, line=None)
    add_textbox(
        sl,
        0.78,
        3.94,
        7.50,
        0.28,
        "CONFIDENCE CALIBRATION, VOC ESCALATION & LINUCB BANDIT",
        font=F_MONO,
        size=14,
        color=C_AMBER_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        0.78,
        4.26,
        7.50,
        2.38,
        [
            [
                ("7 Signals: ", F_MONO, 14, C_AMBER_TEXT, True),
                (
                    "verifier (.38), self_consist (.25), tool (.20), exec (.15), rag (.14), logprob (.12), cert (.03); raw weights (sum 1.27), divided by active weight sum.",
                    F_SANS,
                    14,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
            [
                ("Calibrate: ", F_MONO, 14, C_AMBER_TEXT, True),
                (
                    "unverified cap 0.84 raw -> Platt + Isotonic -> [0.01, 0.99].",
                    F_SANS,
                    14,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
            [
                ("VoC Gate:  ", F_MONO, 14, C_RISK_TEXT, True),
                (
                    "conf < thresh[risk] escalates T0->T4 via voc_ratio; abstains on HIGH.",
                    F_SANS,
                    14,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
            [
                ("LinUCB:    ", F_MONO, 14, C_TEAL_TEXT, True),
                (
                    "alpha=0.8, 7-dim context; A += xx\u1d40, b += rx; bypassed on HIGH risk.",
                    F_SANS,
                    14,
                    C_TEXT_PRIMARY,
                    False,
                ),
            ],
        ],
        space_after_pt=5.0,
        line_spacing=1.10,
    )

    _draw_arrow_h(sl, 8.80, 5.25, 8.45, C_RISK, reverse=True)

    # Right sidebar: Trimmed copy with generous bottom clearance (zero overflow!)
    add_rect(sl, 8.80, 1.38, 3.98, 5.32, fill=C_BG_INSET, line=C_RISK, line_pt=1.2)
    add_textbox(
        sl,
        9.02,
        1.48,
        3.55,
        0.48,
        "MULTIMODAL UPLOAD PATH\n(/API/UPLOAD PRE-ROUTE)",
        font=F_MONO,
        size=14,
        color=C_RISK_TEXT,
        bold=True,
        line_spacing=1.10,
    )
    add_line_rule(sl, 9.02, 2.02, 3.55, C_BORDER_HAIR)
    add_rich_lines(
        sl,
        9.02,
        2.14,
        3.55,
        4.30,
        [
            [
                ("1. Sandbox Check\n", F_MONO, 15, C_TEXT_PRIMARY, True),
                (
                    "<= 5 MB; MIME allow-list + magic bytes (PNG/JPG/WEBP, WAV/MP3/OGG/WEBM).",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
            [
                ("2. Text Extraction\n", F_MONO, 15, C_TEXT_PRIMARY, True),
                (
                    "Images: RapidOCR ONNX (CPU).\nAudio: Groq whisper-large-v3.",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
            [
                ("3. PII & Scope Guard\n", F_MONO, 15, C_RISK_TEXT, True),
                (
                    "PIIShield redacts before routing; temp file deleted. No VISION_LLM DAG.",
                    F_SANS,
                    15,
                    C_TEXT_SECONDARY,
                    False,
                ),
            ],
        ],
        space_after_pt=9.0,
        line_spacing=1.12,
    )

    add_footer(sl, 10, 11, active_section=None)
    set_notes(
        sl,
        "Slide 10 covers items 9 and 10 of the AI Checklist: Embedding/Vector DB and RAG/Agent/Multimodal mechanics. FAISS IndexFlatIP stores 384-d normalized MiniLM vectors across 992 "
        "HotpotQA corpus passages (median 81 words, top-k=3, XML-escaped context blocks with Jaccard fallback). Seven extracted runtime confidence signals in confidence.py use unnormalized raw "
        "weights (verifier 0.38, self_consistency 0.25, tool_agreement 0.20, execution_health 0.15, retrieval_grounding 0.14, logprob_conf 0.12, router_certainty 0.03; sum 1.27) normalized dynamically "
        "by dividing by the sum of active signal weights before Platt + Isotonic calibration and VoC escalation/abstention, while LinUCB (alpha=0.8, 7-d context) adapts outside high-risk gates. "
        "Uploads use /api/upload magic-byte sandboxing, RapidOCR, Whisper V3, and PIIShield prior to routing; NodeType.VISION_LLM in-DAG is unimplemented.",
    )


def build_s11(prs: Presentation, data: dict[str, Any]) -> None:
    """S11 [Closing] Real Repo URL, Live Netlify Web Demo QR (plus optional Demo Video env), 4 Honest Limits."""
    import os

    sl = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(sl)
    add_fade_transition(sl)
    add_header(
        sl,
        "CLOSING · LIVE APP, REPOSITORY & LIMITS",
        "Reproducible Links, QR Codes & Honest Limits",
        title_size=36,
    )

    video_url = os.environ.get("NEUROROUTE_DEMO_VIDEO_URL", "").strip()
    third_lbl = "Demo Video: " if video_url else "API Docs: "
    third_val = video_url if video_url else "neuroroute-api-kt7z.onrender.com/docs"
    second_qr_path = ASSETS_DIR / ("qr_video.png" if video_url else "qr_live_demo.png")
    second_qr_cap = (
        f"QR · Demo Video\n{video_url}"
        if video_url
        else "QR · Live Web App\nneuroroute-snh26.netlify.app"
    )
    second_qr_alt = (
        f"QR code linking to NeuroRoute demo video {video_url}."
        if video_url
        else "QR code linking to https://neuroroute-snh26.netlify.app live web application."
    )

    # Left half: Live App + Repo URL + API Docs (compact lines well above QRs)
    add_line_rule(sl, 0.55, 1.40, 5.75, C_TEAL, height=0.025)
    add_textbox(
        sl,
        0.55,
        1.48,
        5.75,
        0.26,
        "LIVE WEB DEMO & PUBLIC REPOSITORY",
        font=F_MONO,
        size=14,
        color=C_TEAL_TEXT,
        bold=True,
    )
    add_rich_lines(
        sl,
        0.55,
        1.82,
        5.75,
        1.78,
        [
            [
                ("Live App: ", F_MONO, 14, C_TEXT_MUTED, True),
                ("https://neuroroute-snh26.netlify.app", F_MONO, 14, C_AMBER_TEXT, True),
            ],
            [
                ("GitHub:   ", F_MONO, 14, C_TEXT_MUTED, True),
                ("github.com/SatyaPrakash252/NeuroRoute", F_MONO, 14, C_TEAL_TEXT, True),
            ],
            [
                (third_lbl, F_MONO, 14, C_TEXT_MUTED, True),
                (third_val, F_MONO, 14, C_TEXT_PRIMARY, False),
            ],
            [
                ("Branches: ", F_MONO, 14, C_TEXT_MUTED, True),
                ("main · master (v1.0-submission base)", F_MONO, 14, C_TEXT_SECONDARY, False),
            ],
        ],
        space_after_pt=5.0,
        line_spacing=1.10,
    )

    q1_x, q2_x, qy, qw = 0.55, 3.35, 3.74, 1.98
    add_framed_image(
        sl,
        ASSETS_DIR / "qr_repo.png",
        q1_x,
        qy,
        qw,
        qw,
        alt_text="QR code linking to https://github.com/SatyaPrakash252/NeuroRoute repository.",
        border=C_BORDER_STRONG,
    )
    add_textbox(
        sl,
        q1_x,
        qy + qw + 0.08,
        2.70,
        0.56,
        "QR · GitHub Repo\nNeuroRoute (master)",
        font=F_MONO,
        size=14,
        color=C_TEXT_PRIMARY,
        line_spacing=1.14,
    )

    add_framed_image(
        sl,
        second_qr_path,
        q2_x,
        qy,
        qw,
        qw,
        alt_text=second_qr_alt,
        border=C_BORDER_STRONG,
    )
    add_textbox(
        sl,
        q2_x,
        qy + qw + 0.08,
        2.95,
        0.56,
        second_qr_cap,
        font=F_MONO,
        size=14,
        color=C_TEXT_PRIMARY,
        line_spacing=1.14,
    )

    # Right half: 4 concise honest limitations
    x_r, w_r = 6.65, 6.13
    add_line_rule(sl, x_r, 1.40, w_r, C_RISK, height=0.025)
    add_textbox(
        sl,
        x_r,
        1.50,
        w_r,
        0.28,
        "FOUR HONEST LIMITATIONS",
        font=F_MONO,
        size=14,
        color=C_RISK_TEXT,
        bold=True,
    )

    limits = [
        (
            "01 · Free-Tier Dependence",
            "Google AI, Groq & OpenRouter enforce RPM/RPD caps; bursts trigger failover or labelled Replay.",
        ),
        (
            "02 · Shadow-Cost Caveat",
            "Dollar figures use published list rates (pricing.yaml), not real billed spend ($0 free tiers).",
        ),
        (
            "03 · Small Test Set & Calibration",
            "N=30 CIs overlap (63.3%-96.7%); B6 test ECE is 0.128 (> 0.08 target) vs B5 0.064.",
        ),
        (
            "04 · Unfinished Scope",
            "no_estimator & no_verifier ablations unrun; VISION_LLM DAG node unimplemented.",
        ),
    ]
    ly = 1.90
    for idx, (hdr, desc) in enumerate(limits):
        if idx > 0:
            add_line_rule(sl, x_r, ly, w_r, C_BORDER_HAIR)
        add_textbox(
            sl, x_r, ly + 0.08, w_r, 0.28, hdr, font=F_MONO, size=15, color=C_AMBER_TEXT, bold=True
        )
        add_textbox(
            sl,
            x_r,
            ly + 0.38,
            w_r,
            0.72,
            desc,
            font=F_SANS,
            size=16,
            color=C_TEXT_PRIMARY,
            line_spacing=1.14,
        )
        ly += 1.22

    add_footer(sl, 11, 11, active_section=None)
    set_notes(
        sl,
        "Slide 11 provides direct access via scannable QR codes and URLs to the live deployed Netlify web app (https://neuroroute-snh26.netlify.app), the public GitHub repository, and the Render FastAPI docs. "
        "We close transparently with our four core limits: free-tier rate caps, public list-price shadow cost estimates, N=30 statistical overlap plus B6 calibration ECE of 0.128, and the two unrun ablations "
        "plus upload-only multimodal scope.",
    )


def export_pdf_powerpoint(pptx_path: Path, pdf_path: Path) -> None:
    """Export PPTX to PDF via Microsoft PowerPoint COM."""
    ps_script = f"""
$ErrorActionPreference = "Stop"
$pp = New-Object -ComObject PowerPoint.Application
$pres = $null
try {{
    $pres = $pp.Presentations.Open("{pptx_path}", $true, $false, $false)
    $pres.SaveAs("{pdf_path}", 32)
}} finally {{
    if ($pres -ne $null) {{ $pres.Close(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($pres) | Out-Null }}
    $pp.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($pp) | Out-Null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}}
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)


def render_pdf_to_pngs(pdf_path: Path, out_dir: Path, tag: str = "v2") -> list[Path]:
    """Render every PDF slide at 1920x1080 into /deck/qa."""
    import fitz

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    saved: list[Path] = []
    for idx, page in enumerate(doc, start=1):
        mat = fitz.Matrix(1920.0 / page.rect.width, 1080.0 / page.rect.height)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        dest = out_dir / f"{tag}_slide_{idx:02d}.png"
        pix.save(str(dest))
        saved.append(dest)
    doc.close()
    return saved


def build_deck(qa_tag: str = "final") -> tuple[Path, Path, list[Path]]:
    generate_all()
    register_windows_fonts()
    data = collect_verified_data()

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    build_s1(prs, data)
    build_s2(prs, data)
    build_s3(prs, data)
    build_s4(prs, data)
    build_s5(prs, data)
    build_s6(prs, data)
    build_s7(prs, data)
    build_s8(prs, data)
    build_s9(prs, data)
    build_s10(prs, data)
    build_s11(prs, data)

    pptx_path = DECK_DIR / "NeuroRoute_SNH26.pptx"
    pdf_path = DECK_DIR / "NeuroRoute_SNH26.pdf"
    prs.save(str(pptx_path))
    export_pdf_powerpoint(pptx_path, pdf_path)
    pngs = render_pdf_to_pngs(pdf_path, QA_DIR, tag=qa_tag)
    print(
        f"Built {pptx_path.name} ({pptx_path.stat().st_size} B) and {pdf_path.name} ({pdf_path.stat().st_size} B), {len(pngs)} PNGs."
    )
    return pptx_path, pdf_path, pngs


if __name__ == "__main__":
    tag = sys.argv[1] if len(sys.argv) > 1 else "final"
    build_deck(qa_tag=tag)
