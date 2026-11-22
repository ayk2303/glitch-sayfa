"""Türkçe karakterleri (ç ğ ı İ ö ş ü) eksiksiz destekleyen TTF fontların kaydı.

Pakete gömülü fontlar (SIL Open Font License 1.1):
  * Caladea — gövde metni (serif)
  * Carlito — başlıklar ve arayüz öğeleri (sans)
Bulunamazsa sistemdeki DejaVu fontlarına düşülür. reportlab'ın yerleşik
Helvetica/Times fontları Türkçe karakterleri doğru göstermediği için kullanılmaz.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"
_DEJAVU = Path("/usr/share/fonts/truetype/dejavu")

SERIF = "RSerif"
SANS = "RSans"
_registered = False


def _family(alias: str, files: dict[str, Path]) -> None:
    names = {}
    for style, path in files.items():
        name = f"{alias}-{style}" if style != "Regular" else alias
        pdfmetrics.registerFont(TTFont(name, str(path)))
        names[style] = name
    reg = names["Regular"]
    bold = names.get("Bold", reg)
    italic = names.get("Italic", reg)
    bi = names.get("BoldItalic", bold)
    pdfmetrics.registerFontFamily(alias, normal=reg, bold=bold, italic=italic, boldItalic=bi)
    addMapping(alias, 0, 0, reg)
    addMapping(alias, 1, 0, bold)
    addMapping(alias, 0, 1, italic)
    addMapping(alias, 1, 1, bi)


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    styles = ("Regular", "Bold", "Italic", "BoldItalic")
    caladea = {s: FONT_DIR / f"Caladea-{s}.ttf" for s in styles}
    carlito = {s: FONT_DIR / f"Carlito-{s}.ttf" for s in styles}
    if all(p.exists() for p in caladea.values()) and all(p.exists() for p in carlito.values()):
        _family(SERIF, caladea)
        _family(SANS, carlito)
    else:  # yedek: DejaVu
        _family(SERIF, {"Regular": _DEJAVU / "DejaVuSerif.ttf", "Bold": _DEJAVU / "DejaVuSerif-Bold.ttf"})
        _family(SANS, {"Regular": _DEJAVU / "DejaVuSans.ttf", "Bold": _DEJAVU / "DejaVuSans-Bold.ttf"})
    _registered = True
