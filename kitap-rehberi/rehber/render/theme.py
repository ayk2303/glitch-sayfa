"""Görsel kimlik: renkler, sayfa ölçüleri, paragraf stilleri ve metin biçimleme."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

from .fonts import SANS, SERIF, register_fonts

register_fonts()

# Tablo hücreleri için reportlab'ın varsayılan fontu Helvetica'dır; metin taşımayan
# hücrelerde bile sayfa kaynaklarına eklenir. Türkçe destekli fonta yönlendir.
from reportlab.platypus import tables as _rl_tables  # noqa: E402

_rl_tables.CellStyle.fontname = SANS

# --- Sayfa -------------------------------------------------------------------
PAGE_W, PAGE_H = A4
MARGIN_L = 22 * mm
MARGIN_R = 22 * mm
MARGIN_T = 25 * mm
MARGIN_B = 22 * mm
FRAME_W = PAGE_W - MARGIN_L - MARGIN_R
FRAME_H = PAGE_H - MARGIN_T - MARGIN_B

# --- Renkler (tek, sakin vurgu rengi + nötrler) -------------------------------
INK = colors.HexColor("#1F2328")
BODY = colors.HexColor("#2B3036")
MUTED = colors.HexColor("#646D76")
FAINT = colors.HexColor("#9AA3AC")
RULE = colors.HexColor("#D9DEE3")
ACCENT = colors.HexColor("#1F5C73")
ACCENT_DARK = colors.HexColor("#173F4F")
ACCENT_SOFT = colors.HexColor("#EAF1F4")
ACCENT_MID = colors.HexColor("#BFD3DB")
NEUTRAL_SOFT = colors.HexColor("#F5F5F2")
NEUTRAL_LINE = colors.HexColor("#C9C6BC")
WARN_SOFT = colors.HexColor("#FBF3E4")
WARN_LINE = colors.HexColor("#C8963E")
WHITE = colors.white

ACCENT_HEX = "#1F5C73"
MUTED_HEX = "#646D76"


def _ps(name: str, **kw) -> ParagraphStyle:
    base = dict(fontName=SERIF, fontSize=10.5, leading=15.4, textColor=BODY, alignment=TA_JUSTIFY,
                spaceAfter=6.5)
    base.update(kw)
    return ParagraphStyle(name, **base)


class S:
    """Paragraf stilleri."""

    body = _ps("body")
    body_left = _ps("body_left", alignment=TA_LEFT)
    body_tight = _ps("body_tight", spaceAfter=2.5)
    lead = _ps("lead", fontSize=11.6, leading=17.2, textColor=INK, spaceAfter=9)
    small = _ps("small", fontName=SANS, fontSize=8.8, leading=12, textColor=MUTED, alignment=TA_LEFT, spaceAfter=3)
    tiny = _ps("tiny", fontName=SANS, fontSize=7.6, leading=10, textColor=MUTED, alignment=TA_LEFT, spaceAfter=0)
    caption = _ps("caption", fontName=SANS, fontSize=8.4, leading=11, textColor=MUTED, alignment=TA_LEFT,
                  spaceBefore=3, spaceAfter=10)

    # başlıklar
    sec_num = _ps("sec_num", fontName=SANS, fontSize=11, leading=13, textColor=ACCENT, alignment=TA_LEFT,
                  spaceAfter=2)
    h1 = _ps("h1", fontName=f"{SANS}-Bold", fontSize=25, leading=29, textColor=INK, alignment=TA_LEFT,
             spaceAfter=6)
    sec_intro = _ps("sec_intro", fontName=SERIF, fontSize=11, leading=16, textColor=MUTED, alignment=TA_LEFT,
                    spaceAfter=14)
    h2 = _ps("h2", fontName=f"{SANS}-Bold", fontSize=15.5, leading=19.5, textColor=INK, alignment=TA_LEFT,
             spaceBefore=10, spaceAfter=6)
    h2_sub = _ps("h2_sub", fontName=f"{SERIF}-Italic", fontSize=11, leading=14.5, textColor=MUTED,
                 alignment=TA_LEFT, spaceAfter=4)
    h3 = _ps("h3", fontName=f"{SANS}-Bold", fontSize=11.6, leading=15, textColor=ACCENT_DARK, alignment=TA_LEFT,
             spaceBefore=9, spaceAfter=4.5)
    label = _ps("label", fontName=f"{SANS}-Bold", fontSize=7.8, leading=10, textColor=ACCENT, alignment=TA_LEFT,
                spaceAfter=2.5)
    label_muted = _ps("label_muted", fontName=f"{SANS}-Bold", fontSize=7.8, leading=10, textColor=MUTED,
                      alignment=TA_LEFT, spaceAfter=2.5)
    chapter_kicker = _ps("chapter_kicker", fontName=f"{SANS}-Bold", fontSize=9, leading=11, textColor=ACCENT,
                         alignment=TA_LEFT, spaceAfter=3)

    # kutular ve özel
    box = _ps("box", fontSize=10.2, leading=14.8, spaceAfter=4)
    box_left = _ps("box_left", fontSize=10.2, leading=14.8, spaceAfter=4, alignment=TA_LEFT)
    box_title = _ps("box_title", fontName=f"{SANS}-Bold", fontSize=10.6, leading=14, textColor=INK,
                    alignment=TA_LEFT, spaceAfter=2)
    pull = _ps("pull", fontName=f"{SERIF}-Italic", fontSize=14, leading=20.5, textColor=ACCENT_DARK,
               alignment=TA_LEFT, spaceAfter=4)
    quote = _ps("quote", fontName=f"{SERIF}-Italic", fontSize=10.6, leading=15, textColor=INK, alignment=TA_LEFT,
                spaceAfter=2)
    bullet = _ps("bullet", fontSize=10.3, leading=14.8, alignment=TA_LEFT, leftIndent=12, bulletIndent=0,
                 spaceAfter=3.5, bulletFontName=f"{SANS}-Bold", bulletColor=ACCENT)
    numbered = _ps("numbered", fontSize=10.3, leading=14.8, alignment=TA_LEFT, leftIndent=17, bulletIndent=0,
                   spaceAfter=4, bulletFontName=f"{SANS}-Bold", bulletColor=ACCENT)

    # tablolar
    th = _ps("th", fontName=f"{SANS}-Bold", fontSize=8.6, leading=11, textColor=WHITE, alignment=TA_LEFT,
             spaceAfter=0)
    td = _ps("td", fontSize=9.3, leading=12.8, alignment=TA_LEFT, spaceAfter=0)
    td_bold = _ps("td_bold", fontName=f"{SANS}-Bold", fontSize=9.2, leading=12.4, textColor=INK, alignment=TA_LEFT,
                  spaceAfter=0)
    td_small = _ps("td_small", fontName=SANS, fontSize=8.2, leading=10.6, textColor=MUTED, alignment=TA_LEFT,
                   spaceAfter=0)

    # test
    question = _ps("question", fontName=f"{SANS}-Bold", fontSize=10.3, leading=14, textColor=INK, alignment=TA_LEFT,
                   leftIndent=20, firstLineIndent=-20, spaceBefore=5, spaceAfter=3)
    option = _ps("option", fontSize=10, leading=13.8, alignment=TA_LEFT, leftIndent=36, firstLineIndent=-15,
                 spaceAfter=1.2)
    answer = _ps("answer", fontSize=9.8, leading=14, alignment=TA_LEFT, leftIndent=20, spaceAfter=5)

    # kapak
    cover_kicker = _ps("cover_kicker", fontName=f"{SANS}-Bold", fontSize=10, leading=13, textColor=ACCENT,
                       alignment=TA_LEFT)
    cover_title = _ps("cover_title", fontName=f"{SANS}-Bold", fontSize=36, leading=40, textColor=INK,
                      alignment=TA_LEFT)
    cover_sub = _ps("cover_sub", fontName=f"{SERIF}-Italic", fontSize=15, leading=20, textColor=MUTED,
                    alignment=TA_LEFT)
    cover_author = _ps("cover_author", fontName=SANS, fontSize=15, leading=19, textColor=ACCENT_DARK,
                       alignment=TA_LEFT)
    cover_desc = _ps("cover_desc", fontName=SERIF, fontSize=11.5, leading=17, textColor=BODY, alignment=TA_LEFT)
    cover_meta = _ps("cover_meta", fontName=SANS, fontSize=9, leading=13, textColor=MUTED, alignment=TA_LEFT)

    # içindekiler
    toc_title = _ps("toc_title", fontName=f"{SANS}-Bold", fontSize=22, leading=26, textColor=INK,
                    alignment=TA_LEFT, spaceAfter=14)
    toc0 = _ps("toc0", fontName=f"{SANS}-Bold", fontSize=10.8, leading=14, textColor=INK, alignment=TA_LEFT,
               spaceBefore=6, spaceAfter=1)
    toc1 = _ps("toc1", fontName=SERIF, fontSize=9.6, leading=12.6, textColor=BODY, alignment=TA_LEFT,
               leftIndent=16, spaceAfter=0.5)
    center_small = _ps("center_small", fontName=SANS, fontSize=8.5, leading=11, textColor=MUTED,
                       alignment=TA_CENTER)


# --- Metin biçimleme -----------------------------------------------------------

_REF_RE = re.compile(r"\(s\.\s*([^)]{1,40})\)")


def fmt(text: str, refs: bool = True) -> str:
    """Düz metni reportlab Paragraph işaretlemesine çevirir.

    XML kaçışı, **kalın**, *italik* ve (s. 45) referanslarının vurgu rengiyle
    küçük punto gösterimi.
    """
    if text is None:
        return ""
    t = escape(str(text).strip())
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = t.replace("\n", "<br/>")
    if refs:
        t = _REF_RE.sub(lambda m: f'<font name="{SANS}" size="8.3" color="{ACCENT_HEX}">(s.&nbsp;{m.group(1)})</font>', t)
    return t


def ref_tag(pages: str) -> str:
    """'pages' alanını metin sonuna eklenecek küçük referans etiketine çevirir."""
    if not pages:
        return ""
    return f' <font name="{SANS}" size="8.3" color="{ACCENT_HEX}">(s.&nbsp;{escape(pages)})</font>'
