"""Shared layout for PSP reports (scripts/report/<ip>.py), matching the D2D-Buck-01 reference report:
A4, Arial headings and body, Times table cells, tinted table headers, Fig. x.y.z captions, page number bottom right,
and a table of contents with an Elapsed time column. Fonts are the macOS system Arial / Times New Roman TTFs."""
import io, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Image,
                                Table, TableStyle, PageBreak, KeepTogether, Flowable)

from pathlib import Path
SUPF = "/System/Library/Fonts/Supplemental/"
if not Path(SUPF, "Arial.ttf").exists():
    raise SystemExit(f"Arial.ttf not found in {SUPF}: set SUPF in scripts/report/rptlib.py to a folder with Arial.ttf and Times New Roman.ttf")
for nm, fn in (("Arial", "Arial.ttf"), ("Times", "Times New Roman.ttf")):
    pdfmetrics.registerFont(TTFont(nm, SUPF + fn))

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7, "axes.labelsize": 7, "axes.labelcolor": "#555",
    "xtick.color": "#555", "ytick.color": "#555", "axes.edgecolor": "#888", "axes.linewidth": 0.6,
    "grid.color": "#e3e3e3", "grid.linewidth": 0.5, "axes.grid": True, "legend.fontsize": 6,
    "legend.frameon": True, "legend.framealpha": 1, "legend.edgecolor": "#bbb", "legend.fancybox": False,
    "lines.linewidth": 1.0, "savefig.dpi": 200,
})
BLUE, RED, ORG, GRY, GRN = "#1f6fb5", "#c8281e", "#f5a623", "#7f8c99", "#2e9e5b"

W, H = A4
LM = RM = 17 * mm
TW = W - LM - RM
ss = {
    "title": ParagraphStyle("t", fontName="Arial", fontSize=24, leading=30, alignment=TA_CENTER),
    "auth": ParagraphStyle("a", fontName="Arial", fontSize=15, leading=22, alignment=TA_CENTER),
    "file": ParagraphStyle("f", fontName="Arial", fontSize=10.5, leading=15, alignment=TA_CENTER),
    "h1": ParagraphStyle("h1", fontName="Arial", fontSize=19, leading=24, spaceBefore=4, spaceAfter=10),
    "h2": ParagraphStyle("h2", fontName="Arial", fontSize=16, leading=21, spaceBefore=10, spaceAfter=8),
    "h3": ParagraphStyle("h3", fontName="Arial", fontSize=12.5, leading=17, spaceBefore=8, spaceAfter=4),
    "body": ParagraphStyle("b", fontName="Arial", fontSize=10, leading=15, spaceAfter=6),
    "cap": ParagraphStyle("c", fontName="Arial", fontSize=8.6, leading=11.5, spaceBefore=3, spaceAfter=12),
    "cell": ParagraphStyle("cell", fontName="Times", fontSize=9.5, leading=12),
    "cellh": ParagraphStyle("cellh", fontName="Arial", fontSize=9, leading=12),
    "tcell": ParagraphStyle("tcell", fontName="Arial", fontSize=9, leading=12),
    "bcell": ParagraphStyle("bcell", fontName="Arial", fontSize=7.8, leading=10),
}
HDR = colors.HexColor("#e5eeeb"); RULE = colors.HexColor("#c9cfcd")


class Mark(Flowable):
    """Zero-size marker that records the page a section starts on (for the TOC)."""
    pages = {}
    def __init__(self, key): super().__init__(); self.key = key
    def wrap(self, *a): return (0, 0)
    def draw(self): Mark.pages[self.key] = self.canv.getPageNumber()


def sup(t): return re.sub(r"\^\(?(-?\d+)\)?", r"<super>\1</super>", t)
def P(t, s="body"): return Paragraph(sup(t), ss[s])


def save(fig, path):
    fig.savefig(path, bbox_inches="tight", facecolor="white"); plt.close(fig); return path


def mark(ax, label, y=-0.30):
    ax.text(0.5, y, label, transform=ax.transAxes, ha="center", va="top", fontsize=7.5)


def img(path, width=TW):
    i = Image(str(path)); r = i.imageHeight / i.imageWidth
    i.drawWidth, i.drawHeight = width, width * r
    return i


def fig(path, caption, width=TW):
    return KeepTogether([img(path, width), P(caption, "cap")])


def eq(tex, path, w=7.2, size=11):
    f = plt.figure(figsize=(w, 0.7)); f.text(0.0, 0.5, tex, fontsize=size, va="center", family="DejaVu Sans")
    return save(f, path)


def table(data, widths, cell="cell", hdr=True):
    rows = [[c if isinstance(c, Flowable) else Paragraph(sup(str(c)), ss["cellh" if (hdr and i == 0) else cell])
             for c in row] for i, row in enumerate(data)]
    t = Table(rows, colWidths=widths, repeatRows=1 if hdr else 0)
    small = cell == "bcell"
    st = [("GRID", (0, 0), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
          ("LEFTPADDING", (0, 0), (-1, -1), 3 if small else 6), ("RIGHTPADDING", (0, 0), (-1, -1), 2 if small else 6)]
    if hdr: st.append(("BACKGROUND", (0, 0), (-1, 0), HDR))
    t.setStyle(TableStyle(st))
    return t


def fmt_t(s):
    if s is None: return "—"
    return f"{int(s // 60)} min, {s % 60:04.1f} sec"


def cover(title, author, date, fname, abstract):
    return [Spacer(1, 62 * mm), P(title, "title"), Spacer(1, 8 * mm), P(author, "auth"), Spacer(1, 1 * mm),
            P(date, "auth"), Spacer(1, 1 * mm), P(fname, "file"), Spacer(1, 26 * mm), P("Abstract", "h3"),
            P(abstract), PageBreak()]


def toc(items, elapsed):
    """items: (key, label, indent, elapsed key or None)"""
    rows = [["Operation item", "Elapsed time", "Page"]]
    for key, label, ind, ek in items:
        rows.append([("&nbsp;" * 6 * ind) + label, fmt_t(elapsed.get(ek)) if ek else "—", str(Mark.pages.get(key, ""))])
    r = ParagraphStyle("r", parent=ss["tcell"], alignment=2)
    t = Table([[Paragraph(a, ss["tcell"]), Paragraph(b, r), Paragraph(c, r)] for a, b, c in rows],
              colWidths=[TW * 0.70, TW * 0.19, TW * 0.11])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), HDR), ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return [P("Table of Contents", "h1"), t, PageBreak()]


def _page_num(canv, doc):
    if doc.page > 1:
        canv.setFont("Arial", 8.5); canv.drawRightString(W - RM + 2 * mm, 12 * mm, str(doc.page))


def build(out, story_fn, title, author):
    def one(target):
        doc = BaseDocTemplate(target, pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=18 * mm,
                              bottomMargin=20 * mm, title=title, author=author)
        doc.addPageTemplates([PageTemplate(frames=[Frame(LM, 20 * mm, TW, H - 38 * mm, id="f")], onPage=_page_num)])
        doc.build(story_fn())
    one(io.BytesIO())        # pass 1: collect section pages
    one(str(out))            # pass 2: TOC with page numbers
