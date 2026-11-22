"""Test amaçlı "gerçekçi" bir kitap PDF'i üretir.

Kamu malı bir düz metinden (ör. Project Gutenberg #17405, Sun Tzu - The Art of War,
Lionel Giles çevirisi, 1910) şunları içeren bir kitap oluşturur:
  * başlık sayfası, künye, boş sayfa, içindekiler (roma rakamlı ön sayfalar)
  * her bölüm yeni sayfada, basılı sayfa numaraları 1'den başlar
  * üst bilgi (kitap / bölüm adı) ve alt bilgi (sayfa no)
  * isteğe bağlı: bazı sayfalar "taranmış" (yalnızca görüntü) hâle getirilir -> OCR testi
  * isteğe bağlı: PDF yer imleri (outline). Varsayılan olarak YOK -> sezgisel bölüm tespiti testi

Kullanım:
  python tools/make_test_book.py kaynak.txt cikti.pdf --scan 9 23
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pymupdf as fitz
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer)

FONT_DIR = Path(__file__).resolve().parent.parent / "rehber" / "render" / "fonts"
PAGE = (5.5 * inch, 8.5 * inch)


def parse_gutenberg(text: str):
    start = re.search(r"\*\*\*\s*START OF.*?\*\*\*", text)
    end = re.search(r"\*\*\*\s*END OF.*?\*\*\*", text)
    body = text[start.end() if start else 0 : end.start() if end else len(text)]
    heads = list(re.finditer(r"^([IVXL]+)\.\s+(.+?)\s*$", body, flags=re.M))
    front = body[: heads[0].start()].strip()
    chapters = []
    for k, m in enumerate(heads):
        stop = heads[k + 1].start() if k + 1 < len(heads) else len(body)
        content = body[m.end() : stop].strip()
        content = re.split(r"\n\s*End of (the )?Project Gutenberg", content)[0]
        chapters.append((m.group(1), m.group(2).strip().title(), content))
    return front, chapters


def paragraphs(block: str) -> list[str]:
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", block)]
    return [p for p in paras if p]


def build(src: Path, out: Path, outline: bool) -> None:
    pdfmetrics.registerFont(TTFont("Serif", str(FONT_DIR / "Caladea-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Serif-Bold", str(FONT_DIR / "Caladea-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("Serif-Italic", str(FONT_DIR / "Caladea-Italic.ttf")))

    front, chapters = parse_gutenberg(src.read_text(encoding="utf-8", errors="replace"))
    body = ParagraphStyle("b", fontName="Serif", fontSize=10.5, leading=14.5, spaceAfter=5, firstLineIndent=0)
    chap_num = ParagraphStyle("cn", fontName="Serif", fontSize=11, alignment=TA_CENTER, spaceAfter=6)
    chap_title = ParagraphStyle("ct", fontName="Serif-Bold", fontSize=18, leading=22, alignment=TA_CENTER, spaceAfter=26)
    center = ParagraphStyle("c", fontName="Serif", fontSize=11, alignment=TA_CENTER, leading=16)
    big = ParagraphStyle("big", fontName="Serif-Bold", fontSize=24, leading=30, alignment=TA_CENTER)
    toc_style = ParagraphStyle("toc", fontName="Serif", fontSize=10.5, leading=17)

    state = {"chapter": "", "body_start": None}

    def front_page(canv, doc):
        n = canv.getPageNumber()
        if n >= 3:  # roma rakamı (başlık ve künye numarasız)
            roman = ["i", "ii", "iii", "iv", "v", "vi", "vii"][n - 1]
            canv.setFont("Serif", 9)
            canv.drawCentredString(PAGE[0] / 2, 0.45 * inch, roman)

    def body_page(canv, doc):
        if state["body_start"] is None:
            state["body_start"] = canv.getPageNumber()
        num = canv.getPageNumber() - state["body_start"] + 1
        canv.setFont("Serif-Italic", 8.5)
        header = "THE ART OF WAR" if num % 2 == 0 else state["chapter"].upper()
        if not getattr(doc, "_chapter_first", False):
            canv.drawCentredString(PAGE[0] / 2, PAGE[1] - 0.45 * inch, header)
        doc._chapter_first = False
        canv.setFont("Serif", 9)
        canv.drawCentredString(PAGE[0] / 2, 0.45 * inch, str(num))

    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            key = getattr(f, "_chapter", None)
            if key:
                state["chapter"] = key
                self._chapter_first = True
                if outline:
                    self.canv.bookmarkPage(key)
                    self.canv.addOutlineEntry(key, key, level=0)

    frame = Frame(0.7 * inch, 0.75 * inch, PAGE[0] - 1.4 * inch, PAGE[1] - 1.5 * inch, id="f")
    doc = Doc(str(out), pagesize=PAGE, title="Sun Tzu on the Art of War", author="Sun Tzu (tr. Lionel Giles)")
    doc.addPageTemplates([
        PageTemplate("front", [frame], onPage=front_page),
        PageTemplate("body", [frame], onPage=body_page),
    ])

    story = [Spacer(1, 1.6 * inch), Paragraph("SUN TZU", center), Spacer(1, 10),
             Paragraph("ON THE ART OF WAR", big), Spacer(1, 14),
             Paragraph("The Oldest Military Treatise in the World", center), Spacer(1, 1.2 * inch),
             Paragraph("Translated from the Chinese by Lionel Giles, M.A.", center),
             Paragraph("1910", center), PageBreak()]
    story += [Spacer(1, 3.5 * inch)] + [Paragraph(p, center) for p in paragraphs(front)[-1:]]
    story += [Paragraph("This edition reproduces the basic text of the 1910 translation, without commentary. "
                        "Public domain.", center), PageBreak()]
    story += [Spacer(1, 1), PageBreak()]  # kasıtlı boş sayfa (iii)
    story += [Paragraph("CONTENTS", chap_title)]
    for k, (roman, title, _) in enumerate(chapters):
        story.append(Paragraph(f"{roman}. {title}", toc_style))
    story += [NextPageTemplate("body"), PageBreak()]
    for roman, title, content in chapters:
        p = Paragraph(f"CHAPTER {roman}", chap_num)
        story.append(p)
        t = Paragraph(title, chap_title)
        t._chapter = title
        story.append(t)
        for para in paragraphs(content):
            story.append(Paragraph(para.replace("&", "&amp;").replace("<", "&lt;"), body))
        story.append(PageBreak())
    doc.build(story)


def rasterize(pdf_path: Path, pdf_pages: list[int], dpi: int = 200) -> None:
    """Belirtilen PDF sayfalarını yalnızca görüntü içeren 'taranmış' sayfalara çevirir."""
    src = fitz.open(pdf_path)
    out = fitz.open()
    for i in range(src.page_count):
        if (i + 1) in pdf_pages:
            page = src.load_page(i)
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
            newp = out.new_page(width=page.rect.width, height=page.rect.height)
            newp.insert_image(newp.rect, pixmap=pix)
        else:
            out.insert_pdf(src, from_page=i, to_page=i)
    out.set_metadata(src.metadata)
    toc = src.get_toc()
    if toc:
        out.set_toc(toc)
    tmp = pdf_path.with_suffix(".tmp.pdf")
    out.save(tmp, garbage=3, deflate=True)
    src.close()
    out.close()
    tmp.replace(pdf_path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("output")
    ap.add_argument("--scan", type=int, nargs="*", default=[], help="taranmış hâle getirilecek PDF sayfaları")
    ap.add_argument("--outline", action="store_true", help="PDF yer imleri ekle")
    a = ap.parse_args()
    out = Path(a.output)
    build(Path(a.source), out, a.outline)
    if a.scan:
        rasterize(out, a.scan)
    print(f"Test kitabı yazıldı: {out} ({fitz.open(out).page_count} sayfa)")


if __name__ == "__main__":
    main()
