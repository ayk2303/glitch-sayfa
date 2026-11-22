"""Belge şablonu: kapak, üst/alt bilgi, yer imleri ve içindekiler kaydı."""

from __future__ import annotations

from typing import Callable, Optional

from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph

from .fonts import SANS, SERIF
from .theme import (ACCENT, ACCENT_SOFT, FAINT, FRAME_W, INK, MARGIN_B, MARGIN_L, MARGIN_R, MARGIN_T, MUTED,
                    PAGE_H, PAGE_W, RULE, S)


class GuideDoc(BaseDocTemplate):
    def __init__(self, path: str, book_title: str, cover_painter: Callable, meta: dict):
        super().__init__(
            path,
            pagesize=(PAGE_W, PAGE_H),
            leftMargin=MARGIN_L, rightMargin=MARGIN_R, topMargin=MARGIN_T, bottomMargin=MARGIN_B,
            title=meta.get("title", ""), author=meta.get("author", ""), subject=meta.get("subject", ""),
            creator="Kitap Okuma Rehberi (reportlab)", keywords=meta.get("keywords", ""),
            lang="tr-TR",
            # tuvalin varsayılan Helvetica'sı sayfa kaynaklarına eklenmesin
            initialFontName=SERIF, initialFontSize=10.5,
        )
        self.book_title = book_title
        self.cover_painter = cover_painter
        self.current_section = ""
        self.current_chapter = ""
        frame = Frame(MARGIN_L, MARGIN_B, FRAME_W, PAGE_H - MARGIN_T - MARGIN_B, id="main",
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([
            PageTemplate("cover", [frame], onPage=self._cover),
            PageTemplate("body", [frame], onPageEnd=self._decorate),
        ])

    # -- içindekiler ve yer imleri ----------------------------------------
    def afterFlowable(self, flowable) -> None:
        sec = getattr(flowable, "section_title", None)
        if sec:
            self.current_section = sec
            self.current_chapter = ""
        chap = getattr(flowable, "chapter_title", None)
        if chap:
            self.current_chapter = chap
        toc = getattr(flowable, "toc", None)
        if toc:
            level, text, key = toc
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
            if getattr(flowable, "in_toc", True):
                self.notify("TOCEntry", (level, text, self.page, key))

    def beforeDocument(self) -> None:
        self.current_section = ""
        self.current_chapter = ""

    # -- sayfa süsleri -------------------------------------------------------
    def _cover(self, canv, doc) -> None:
        self.cover_painter(canv)

    def _decorate(self, canv, doc) -> None:
        canv.saveState()
        top = PAGE_H - MARGIN_T + 9 * mm
        # üst bilgi
        canv.setFont(SANS, 7.6)
        canv.setFillColor(MUTED)
        left = (self.book_title[:60] + "…") if len(self.book_title) > 61 else self.book_title
        canv.drawString(MARGIN_L, top, f"{left.upper()}  ·  OKUMA REHBERİ")
        right = self.current_section
        if self.current_chapter:
            right = self.current_chapter
        if right:
            canv.setFillColor(ACCENT)
            text = right if len(right) < 70 else right[:68] + "…"
            canv.drawRightString(PAGE_W - MARGIN_R, top, text)
        canv.setStrokeColor(RULE)
        canv.setLineWidth(0.5)
        canv.line(MARGIN_L, top - 4.5, PAGE_W - MARGIN_R, top - 4.5)
        # alt bilgi
        bottom = MARGIN_B - 11 * mm
        canv.setFont(SANS, 7.4)
        canv.setFillColor(FAINT)
        canv.drawString(MARGIN_L, bottom, "Türkçe Okuma Rehberi")
        canv.setFont(f"{SANS}-Bold", 8.6)
        canv.setFillColor(INK)
        canv.drawRightString(PAGE_W - MARGIN_R, bottom, str(canv.getPageNumber()))
        canv.setFillColor(ACCENT)
        canv.rect(PAGE_W - MARGIN_R - 22, bottom + 11, 22, 1.4, stroke=0, fill=1)
        canv.restoreState()


def make_cover_painter(title: str, subtitle: str, title_tr: str, author: str, translator: str, desc: str,
                       meta_lines: list[str], note: str) -> Callable:
    def paint(canv) -> None:
        canv.saveState()
        # sol vurgu şeridi
        canv.setFillColor(ACCENT)
        canv.rect(0, 0, 14 * mm, PAGE_H, stroke=0, fill=1)
        canv.setFillColor(ACCENT_SOFT)
        canv.rect(14 * mm, 0, 3 * mm, PAGE_H, stroke=0, fill=1)
        x = 32 * mm
        w = PAGE_W - x - 24 * mm
        y = PAGE_H - 46 * mm

        def put(par: Paragraph, gap: float = 0) -> None:
            nonlocal y
            _, h = par.wrap(w, PAGE_H)
            y -= h
            par.drawOn(canv, x, y)
            y -= gap

        put(Paragraph("TÜRKÇE OKUMA REHBERİ", S.cover_kicker), 14)
        canv.setFillColor(ACCENT)
        canv.rect(x, y + 4, 40, 3, stroke=0, fill=1)
        y -= 22
        put(Paragraph(_x(title), S.cover_title), 10)
        if subtitle:
            put(Paragraph(_x(subtitle), S.cover_sub), 6)
        if title_tr and title_tr.strip().lower() != title.strip().lower():
            put(Paragraph(f"Türkçe adıyla: {_x(title_tr)}", S.cover_sub), 6)
        y -= 18
        put(Paragraph(_x(author), S.cover_author), 4)
        if translator:
            put(Paragraph(f"Çeviri: {_x(translator)}", S.cover_meta), 4)
        y -= 26
        canv.setStrokeColor(RULE)
        canv.setLineWidth(0.7)
        canv.line(x, y, x + w, y)
        y -= 18
        if desc:
            put(Paragraph(_x(desc), S.cover_desc), 10)

        # alt blok
        yb = 40 * mm
        for line in reversed(meta_lines):
            p = Paragraph(_x(line), S.cover_meta)
            _, h = p.wrap(w, 100)
            p.drawOn(canv, x, yb)
            yb += h + 1
        yb += 6
        canv.setFillColor(ACCENT)
        canv.rect(x, yb, 22, 1.6, stroke=0, fill=1)
        p = Paragraph(_x(note), S.cover_meta.clone("cn", textColor=FAINT, fontSize=8, leading=11))
        _, h = p.wrap(w, 100)
        p.drawOn(canv, x, 22 * mm)
        canv.restoreState()

    return paint


def _x(t: Optional[str]) -> str:
    from xml.sax.saxutils import escape

    return escape(t or "")
