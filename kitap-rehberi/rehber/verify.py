"""Üretilen PDF'in doğrulanması.

* PDF açılıyor mu, sayfa sayısı, meta veriler
* 10 ana bölümün tamamı var mı (metin içinde başlık araması)
* Tüm fontlar gömülü TrueType mı; Helvetica/Times gibi yerleşik font kullanılmış mı
* Türkçe karakterler metinde doğru çıkıyor mu
* Boş sayfa var mı
* Sayı kuralları (dersler, test soruları, 7 gün, 10 fikir)
* Önizleme görüntüleri (kapak, içindekiler, bölüm, test, cevap anahtarı)
"""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
from pypdf import PdfReader

from .utils import write_json

SECTION_TITLES = [
    "Kitaba Genel Bakış", "Bölüm Bölüm Ayrıntılı Analiz", "Temel Fikirler ve Kavramlar",
    "Önemli Kişiler, Olaylar ve Örnekler", "Yazarın Düşüncesi ve Derin Analiz", "En Önemli Dersler",
    "Pratik Uygulama", "Son Okuma Notları", "Bilgi Testi", "Erişim Raporu ve Yöntem",
]


def verify_pdf(pdf_path: Path, data: dict, preview_dir: Path | None = None) -> dict:
    pdf_path = Path(pdf_path)
    report: dict = {"file": str(pdf_path), "ok": True, "problems": [], "warnings": []}

    def problem(msg: str) -> None:
        report["ok"] = False
        report["problems"].append(msg)

    try:
        reader = PdfReader(str(pdf_path))
        report["pages"] = len(reader.pages)
        report["metadata_title"] = (reader.metadata or {}).get("/Title")
        report["outline_entries"] = len(reader.outline or [])
    except Exception as exc:
        problem(f"PDF pypdf ile açılamadı: {exc}")
        write_json(pdf_path.with_suffix(".verify.json"), report)
        return report

    doc = fitz.open(pdf_path)
    texts = [doc.load_page(i).get_text("text") for i in range(doc.page_count)]
    full = "\n".join(texts)

    # bölümler
    missing = [t for t in SECTION_TITLES if t not in full]
    if missing:
        problem(f"Eksik ana bölüm(ler): {', '.join(missing)}")
    report["sections_found"] = len(SECTION_TITLES) - len(missing)

    # fontlar
    fonts = set()
    for i in range(doc.page_count):
        for f in doc.load_page(i).get_fonts(full=True):
            fonts.add((f[3], f[1]))  # (ad, uzantı/tür)
    report["fonts"] = sorted({n for n, _ in fonts})
    builtin = [n for n, ext in fonts if any(b in n for b in ("Helvetica", "Times-", "Courier"))]
    if builtin:
        problem(f"Yerleşik (Türkçe desteklemeyen) font kullanılmış: {builtin}")
    not_embedded = [n for n, ext in fonts if ext in ("n/a", "")]
    if not_embedded:
        problem(f"Gömülü olmayan font: {not_embedded}")

    # Türkçe karakterler
    tr_chars = {c: full.count(c) for c in "çğıİöşüÇĞÖŞÜ"}
    report["turkish_char_counts"] = tr_chars
    if sum(tr_chars.values()) < 50:
        problem("Türkçe karakterler metinde neredeyse hiç görünmüyor (font/kodlama sorunu olabilir)")
    if "�" in full or "■" in full:
        problem("Metinde bozuk karakter (� veya ■) var")

    # boş sayfalar (kapak hariç)
    blank = [i + 1 for i, t in enumerate(texts) if i > 0 and len(t.strip()) < 120]
    report["near_blank_pages"] = blank
    if blank:
        report["warnings"].append(f"Neredeyse boş sayfa(lar): {blank}")

    # sayı kuralları
    a, q, f = data.get("analysis", {}), data.get("quiz", {}), data.get("final", {})
    counts = {
        "lessons": len(a.get("lessons", [])),
        "seven_day_plan": len(a.get("seven_day_plan", [])),
        "essential_ideas": len(f.get("essential_ideas", [])),
        "multiple_choice": len(q.get("multiple_choice", [])),
        "open_ended": len(q.get("open_ended", [])),
        "critical_thinking": len(q.get("critical_thinking", [])),
        "deep_understanding": len(q.get("deep_understanding", [])),
        "chapters_analyzed": len(data.get("chapters", {})),
        "units_to_analyze": len([u for u in data.get("structure", {}).get("units", []) if u.get("analyze")]),
    }
    report["counts"] = counts
    if not 15 <= counts["lessons"] <= 20:
        problem(f"Ders sayısı 15–20 aralığında değil: {counts['lessons']}")
    for k, want in (("seven_day_plan", 7), ("essential_ideas", 10), ("multiple_choice", 15), ("open_ended", 10),
                    ("critical_thinking", 5), ("deep_understanding", 5)):
        if counts[k] != want:
            problem(f"{k}: {counts[k]} (beklenen {want})")
    if counts["chapters_analyzed"] < counts["units_to_analyze"]:
        problem(f"Analiz edilmemiş birim var: {counts['chapters_analyzed']}/{counts['units_to_analyze']}")

    # önizlemeler
    if preview_dir:
        preview_dir = Path(preview_dir)
        preview_dir.mkdir(parents=True, exist_ok=True)
        for old in preview_dir.glob("*.png"):  # önceki çizimlerin önizlemelerini temizle
            old.unlink()
        picks = {"01_kapak": 0, "02_icindekiler": 1}
        for name, title in (("03_genel_bakis", "Kitaba Genel Bakış"), ("04_bolum_analizi", "Bölüm Bölüm Ayrıntılı"),
                            ("05_kavramlar", "Kavram haritası"), ("06_dersler", "En Önemli Dersler"),
                            ("07_uygulama", "7 günlük uygulama planı"), ("08_test", "A. Çoktan seçmeli"),
                            ("09_cevap", "Cevap anahtarı"), ("10_erisim", "Erişim Raporu ve Yöntem")):
            for i, t in enumerate(texts):
                if i > 1 and title in t and "İçindekiler" not in t:
                    picks[name] = i
                    break
        for name, idx in picks.items():
            pix = doc.load_page(idx).get_pixmap(dpi=80)
            pix.save(preview_dir / f"{name}_s{idx + 1}.png")
        report["previews"] = sorted(str(p.name) for p in preview_dir.glob("*.png"))
    doc.close()
    return report
