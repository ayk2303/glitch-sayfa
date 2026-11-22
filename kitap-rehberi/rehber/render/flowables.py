"""Yeniden kullanılabilir tasarım bileşenleri.

Kutuların tamamı çok satırlı tablo olarak kurulur: böylece uzun bir kutu sayfa
sonunda satır aralarından bölünebilir ("Flowable too large" hatası olmaz).
"""

from __future__ import annotations

import math
from typing import Iterable, Optional, Sequence

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib.colors import Color
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import CondPageBreak, Flowable, KeepTogether, Paragraph, Spacer, Table, TableStyle

from .fonts import SANS
from .theme import (ACCENT, ACCENT_DARK, ACCENT_MID, ACCENT_SOFT, BODY, FRAME_W, INK, MUTED, NEUTRAL_LINE,
                    NEUTRAL_SOFT, RULE, WARN_LINE, WARN_SOFT, WHITE, S, fmt, ref_tag)

# ---------------------------------------------------------------------------
# Başlıklar (içindekiler + yer imi bilgisi taşıyan paragraflar)
# ---------------------------------------------------------------------------


class Heading(Paragraph):
    """İçindekiler/yer imi kaydı ve üst bilgi için bölüm adı taşıyan paragraf."""

    def __init__(self, text: str, style, toc: Optional[tuple] = None, section_title: Optional[str] = None,
                 chapter_title: Optional[str] = None):
        super().__init__(text, style)
        self.toc = toc  # (seviye, metin, anahtar)
        self.in_toc = True
        self.section_title = section_title
        self.chapter_title = chapter_title


_key_counter = [0]


def new_key(prefix: str = "k") -> str:
    _key_counter[0] += 1
    return f"{prefix}{_key_counter[0]}"


def section_header(num: int, title: str, intro: str = "") -> list:
    key = new_key("sec")
    items: list = [
        AccentRule(width=36, thickness=3),
        Spacer(1, 7),
        Paragraph(f"BÖLÜM {num:02d}", S.sec_num),
        Heading(fmt(title), S.h1, toc=(0, f"{num:02d}  {title}", key), section_title=f"{num:02d} · {title}"),
    ]
    if intro:
        items.append(Paragraph(fmt(intro), S.sec_intro))
    else:
        items.append(Spacer(1, 8))
    return items


def h2(text: str, toc_text: Optional[str] = None, chapter_title: Optional[str] = None,
       in_toc: bool = False) -> Heading:
    """Alt başlık. Her zaman PDF yer imine eklenir; içindekilere yalnızca in_toc=True ise."""
    key = new_key("h2")
    h = Heading(fmt(text), S.h2, toc=(1, toc_text or text, key), chapter_title=chapter_title)
    h.in_toc = in_toc
    return h


def h3(text: str) -> Paragraph:
    return Paragraph(fmt(text), S.h3)


def keep_heading(*flows) -> list:
    """Başlığın sayfa sonunda yalnız kalmaması için koşullu sayfa sonu + birlikte tut."""
    return [CondPageBreak(90), KeepTogether(list(flows))]


# ---------------------------------------------------------------------------
# Basit çizgiler ve etiketler
# ---------------------------------------------------------------------------


class AccentRule(Flowable):
    def __init__(self, width: float = 36, thickness: float = 3, color=ACCENT):
        super().__init__()
        self.w, self.t, self.color = width, thickness, color

    def wrap(self, aw, ah):
        return self.w, self.t

    def draw(self):
        self.canv.setFillColor(self.color)
        self.canv.rect(0, 0, self.w, self.t, stroke=0, fill=1)


class HRule(Flowable):
    def __init__(self, color=RULE, thickness: float = 0.6, space: float = 6):
        super().__init__()
        self.color, self.t, self.space = color, thickness, space

    def wrap(self, aw, ah):
        self.width = aw
        return aw, self.t + 2 * self.space

    def draw(self):
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.t)
        self.canv.line(0, self.space, self.width, self.space)


def chip(text: str, color_hex: str = "#1F5C73") -> str:
    """Satır içi küçük etiket (paragraf işaretlemesi)."""
    return f'<font name="{SANS}-Bold" size="7.4" color="{color_hex}">{text.upper()}</font>'


# ---------------------------------------------------------------------------
# Kutular
# ---------------------------------------------------------------------------

BOX_STYLES = {
    # tür: (arka plan, kenar çizgisi, etiket stili)
    "author": (ACCENT_SOFT, ACCENT, S.label),
    "interp": (NEUTRAL_SOFT, NEUTRAL_LINE, S.label_muted),
    "definition": (WHITE, ACCENT, S.label),
    "key": (ACCENT_SOFT, ACCENT, S.label),
    "warn": (WARN_SOFT, WARN_LINE, S.label_muted),
    "plain": (NEUTRAL_SOFT, RULE, S.label_muted),
}

BOX_LABELS = {
    "author": "YAZARA GÖRE",
    "interp": "YORUM · REHBERİN DEĞERLENDİRMESİ",
}


def box(rows: Sequence, kind: str = "author", label: Optional[str] = None, width: float = FRAME_W,
        bar: float = 3.0, pad: float = 11) -> Table:
    """Sayfalar arasında bölünebilen renkli kenar çizgili vurgu kutusu."""
    bg, line, label_style = BOX_STYLES[kind]
    label = BOX_LABELS.get(kind) if label is None else label
    data = []
    if label:
        data.append([Paragraph(label, label_style)])
    for r in rows:
        data.append([r])
    if not data:
        return Spacer(1, 0)
    t = Table(data, colWidths=[width], hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), bar, line),
        ("LEFTPADDING", (0, 0), (-1, -1), pad + 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), pad),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, 0), pad - 2),
        ("BOTTOMPADDING", (0, -1), (-1, -1), pad - 3),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    if kind == "definition":
        style += [("BOX", (0, 0), (-1, -1), 0.6, RULE), ("LINEBEFORE", (0, 0), (0, -1), bar, line)]
    t.setStyle(TableStyle(style))
    t.spaceBefore = 4
    t.spaceAfter = 10
    return t


def para_rows(texts: Iterable[str], style=S.box) -> list:
    return [Paragraph(fmt(t), style) for t in texts if t and str(t).strip()]


# ---------------------------------------------------------------------------
# Listeler
# ---------------------------------------------------------------------------


def bullets(items: Iterable[str], style=S.bullet, symbol: str = "•", markup: bool = False) -> list:
    """Madde listesi. markup=True ise öğeler zaten Paragraph işaretlemesidir (yeniden kaçışlanmaz)."""
    conv = (lambda t: t) if markup else fmt
    return [Paragraph(conv(i), style, bulletText=symbol) for i in items if i and str(i).strip()]


def numbered(items: Iterable[str], style=S.numbered, markup: bool = False) -> list:
    conv = (lambda t: t) if markup else fmt
    out = []
    for k, i in enumerate([x for x in items if x and str(x).strip()], start=1):
        out.append(Paragraph(conv(i), style, bulletText=f"{k}."))
    return out


# ---------------------------------------------------------------------------
# Tablolar
# ---------------------------------------------------------------------------


def data_table(headers: Sequence[str], rows: Sequence[Sequence], col_widths: Sequence[float],
               first_bold: bool = True, zebra: bool = True, small_last: bool = False) -> Table:
    """Başlık satırı vurgu renginde, satırları bölünebilen veri tablosu."""
    data = [[Paragraph(fmt(h, refs=False), S.th) for h in headers]]
    for row in rows:
        cells = []
        for j, c in enumerate(row):
            if isinstance(c, (Flowable, list, tuple)):  # hazır flowable veya flowable listesi
                cells.append(list(c) if isinstance(c, tuple) else c)
                continue
            style = S.td_bold if (first_bold and j == 0) else S.td
            if small_last and j == len(row) - 1:
                style = S.td_small
            cells.append(Paragraph(fmt(c), style))
        data.append(cells)
    total = sum(col_widths)
    widths = [w * FRAME_W / total for w in col_widths]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
    ]
    if zebra:
        for r in range(1, len(data)):
            if r % 2 == 0:
                style.append(("BACKGROUND", (0, r), (-1, r), NEUTRAL_SOFT))
    t.setStyle(TableStyle(style))
    t.spaceBefore = 4
    t.spaceAfter = 12
    return t


def kv_table(pairs: Sequence[tuple[str, str]], key_width: float = 0.28) -> Table:
    """Anahtar–değer (künye) tablosu."""
    data = [[Paragraph(fmt(k, refs=False), S.td_small), Paragraph(fmt(v), S.td)] for k, v in pairs if v]
    t = Table(data, colWidths=[FRAME_W * key_width, FRAME_W * (1 - key_width)], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    t.spaceAfter = 12
    return t


def two_col(left: list, right: list, gap: float = 14, ratio: float = 0.5) -> Table:
    lw = (FRAME_W - gap) * ratio
    rw = FRAME_W - gap - lw
    t = Table([[left, "", right]], colWidths=[lw, gap, rw], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


# ---------------------------------------------------------------------------
# Kartlar
# ---------------------------------------------------------------------------


def numbered_card(num: int, title: str, rows: list[tuple[str, str]], pages: str = "") -> Table:
    """Numaralı kart (dersler, temel fikirler). rows: [(etiket, metin), ...]"""
    num_style = S.h1.clone("cardnum", fontSize=19, leading=21, textColor=ACCENT, spaceAfter=0)
    data = [[Paragraph(f"{num:02d}", num_style), Paragraph(fmt(title) + ref_tag(pages), S.box_title)]]
    for lab, text in rows:
        if text and str(text).strip():
            data.append(["", Paragraph(f'<font name="{SANS}-Bold" size="8.6" color="#1F5C73">{lab}</font>  '
                                       + fmt(text), S.box_left)])
    t = Table(data, colWidths=[34, FRAME_W - 34], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 9),
        ("LINEABOVE", (0, 0), (-1, 0), 0.6, RULE),
    ]))
    return t


# ---------------------------------------------------------------------------
# Zaman çizelgesi
# ---------------------------------------------------------------------------


class _Dot(Flowable):
    def __init__(self, r: float = 3.6):
        super().__init__()
        self.r = r

    def wrap(self, aw, ah):
        return 1, 10

    def draw(self):
        c = self.canv
        c.setFillColor(WHITE)
        c.setStrokeColor(ACCENT)
        c.setLineWidth(1.6)
        c.circle(0, 4, self.r, stroke=1, fill=1)


def timeline(items: Sequence[dict]) -> Table:
    """Dikey zaman çizelgesi: tarih | ray + nokta | olay ve önemi."""
    date_w = 92
    data = []
    for it in items:
        content = [Paragraph(fmt(it.get("event", "")) + ref_tag(it.get("pages", "")), S.td_bold)]
        if it.get("significance"):
            content.append(Paragraph(fmt(it["significance"]), S.td))
        data.append([Paragraph(fmt(it.get("date", ""), refs=False), S.td_small.clone("tl_date", textColor=ACCENT,
                                                                                   fontName=f"{SANS}-Bold",
                                                                                   alignment=2)),
                     _Dot(), content])
    t = Table(data, colWidths=[date_w, 14, FRAME_W - date_w - 14], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEAFTER", (0, 0), (0, -1), 1.2, ACCENT_MID),
        ("LEFTPADDING", (1, 0), (1, -1), 0),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("RIGHTPADDING", (0, 0), (0, -1), 9),
        ("LEFTPADDING", (2, 0), (2, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    t.spaceAfter = 10
    return t


# ---------------------------------------------------------------------------
# Kavram haritası
# ---------------------------------------------------------------------------


def _wrap_words(text: str, font: str, size: float, max_w: float) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if stringWidth(trial, font, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:3]


def _order_nodes(nodes: list[dict], edges: list[dict]) -> list[dict]:
    """Birbirine bağlı düğümleri çember üzerinde yan yana dizer (kesişen çizgileri azaltır)."""
    ids = [n["id"] for n in nodes]
    adj: dict[str, list[str]] = {i: [] for i in ids}
    for e in edges:
        a, b = e.get("source"), e.get("target")
        if a in adj and b in adj and a != b:
            adj[a].append(b)
            adj[b].append(a)
    order: list[str] = []
    seen: set[str] = set()

    def walk(start: str) -> None:
        stack = [start]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            order.append(cur)
            # en az bağlantılı komşudan devam et: zincirler bölünmeden dizilir
            for nb in sorted(adj[cur], key=lambda x: len(adj[x]), reverse=True):
                if nb not in seen:
                    stack.append(nb)

    for start in sorted(ids, key=lambda x: (len(adj[x]) != 1, -len(adj[x]))):
        if start not in seen:
            walk(start)
    by_id = {n["id"]: n for n in nodes}
    return [by_id[i] for i in order]


def concept_map(cmap: dict, width: float = FRAME_W, height: float = 318) -> Optional[Drawing]:
    nodes = _order_nodes(cmap.get("nodes", [])[:12], cmap.get("edges", []))
    if len(nodes) < 3:
        return None
    d = Drawing(width, height, initialFontName=SANS, initialFontSize=8)
    cx, cy = width / 2, height / 2
    rx, ry = width * 0.37, height * 0.38
    pos = {"center": (cx, cy)}
    for k, n in enumerate(nodes):
        ang = math.pi / 2 - 2 * math.pi * k / len(nodes)
        pos[n["id"]] = (cx + rx * math.cos(ang), cy + ry * math.sin(ang))

    # kenarlar
    labels = []
    for e in cmap.get("edges", []):
        if e["source"] not in pos or e["target"] not in pos or e["source"] == e["target"]:
            continue
        (x1, y1), (x2, y2) = pos[e["source"]], pos[e["target"]]
        d.add(Line(x1, y1, x2, y2, strokeColor=ACCENT_MID, strokeWidth=1))
        t = 0.58 if "center" in (e["source"], e["target"]) else 0.5
        if e["source"] == "center":
            mx, my = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        elif e["target"] == "center":
            mx, my = x2 + (x1 - x2) * t, y2 + (y1 - y2) * t
        else:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if e.get("label"):
            labels.append((mx, my, e["label"][:28]))
    for mx, my, text in labels:
        w = stringWidth(text, SANS, 6.8) + 6
        d.add(Rect(mx - w / 2, my - 4.5, w, 10, fillColor=WHITE, strokeColor=None, rx=2, ry=2))
        d.add(String(mx, my - 1.8, text, fontName=f"{SANS}-Italic", fontSize=6.8, fillColor=MUTED,
                     textAnchor="middle"))

    def node_box(x, y, text, center=False):
        size = 10 if center else 8.4
        font = f"{SANS}-Bold" if center else f"{SANS}-Bold"
        lines = _wrap_words(text, font, size, 118 if center else 96)
        w = max(stringWidth(l, font, size) for l in lines) + 18
        h = len(lines) * (size + 2) + 10
        d.add(Rect(x - w / 2, y - h / 2, w, h, rx=5, ry=5,
                   fillColor=ACCENT if center else WHITE,
                   strokeColor=ACCENT_DARK if center else ACCENT, strokeWidth=1.1))
        top = y + h / 2 - 5 - size + 1
        for i, l in enumerate(lines):
            d.add(String(x, top - i * (size + 2), l, fontName=font, fontSize=size,
                         fillColor=WHITE if center else INK, textAnchor="middle"))

    for n in nodes:
        x, y = pos[n["id"]]
        node_box(x, y, n.get("label", ""))
    node_box(cx, cy, cmap.get("center", ""), center=True)
    return d


class DrawingFlowable(Flowable):
    def __init__(self, drawing: Drawing):
        super().__init__()
        self.drawing = drawing

    def wrap(self, aw, ah):
        return self.drawing.width, self.drawing.height

    def draw(self):
        from reportlab.graphics import renderPDF

        renderPDF.draw(self.drawing, self.canv, 0, 0)
