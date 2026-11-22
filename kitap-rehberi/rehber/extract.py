"""PDF metin çıkarma: PyMuPDF (birincil), pdfplumber (yedek), Tesseract OCR.

Her sayfa için şunlar kaydedilir:
  * PDF sayfa numarası (1'den başlar) ve varsa kitabın *basılı* sayfa numarası
  * metnin nasıl elde edildiği: text | ocr | empty | unreadable
  * metnin kendisi

Hiçbir sayfa sessizce atlanmaz: okunamayan sayfalar erişim raporuna yazılır.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import pymupdf as fitz  # PyMuPDF

from .config import Settings
from .utils import JobLog, file_sha256, read_json, word_count, write_json

# ---------------------------------------------------------------------------
# Veri yapıları
# ---------------------------------------------------------------------------


@dataclass
class PageRecord:
    pdf_page: int  # 1 tabanlı
    label: Optional[str]  # basılı sayfa numarası (yoksa None)
    method: str  # text | ocr | empty | unreadable
    chars: int
    text: str
    note: str = ""
    ocr_confidence: Optional[float] = None

    @property
    def ref(self) -> str:
        """Rehberde kullanılacak sayfa etiketi (ör. '45' veya 'PDF 3')."""
        return self.label if self.label else f"PDF {self.pdf_page}"


def load_pages(work_dir: Path) -> list[PageRecord]:
    rows = read_json(Path(work_dir) / "pages.json", default=None)
    if rows is None:
        raise FileNotFoundError("pages.json bulunamadı; önce metin çıkarma çalıştırılmalı.")
    return [PageRecord(**r) for r in rows]


# ---------------------------------------------------------------------------
# Dil tespiti
# ---------------------------------------------------------------------------

_TR_STOP = set(
    "ve bir bu da de için ile olarak daha çok gibi ama ancak her şey olan ise kadar sonra "
    "değil mi ne o şu ki en hem veya yani bütün diye".split()
)
_EN_STOP = set(
    "the and of to in is that it for as with was on be by this are not but from or have "
    "an they which you his her their at".split()
)
_DE_STOP = set("der die und das ist nicht mit sich auf für ein eine den von zu".split())
_FR_STOP = set("le la les et des est une un pour dans que qui pas sur avec".split())


def detect_language(text: str) -> str:
    words = re.findall(r"[a-zçğıöşüäßéèàâêîôû]+", text.lower())[:20000]
    if not words:
        return "unknown"
    scores = {
        "tr": sum(w in _TR_STOP for w in words) + 3 * len(re.findall(r"[ğışİ]", text[:200000])) / 10,
        "en": sum(w in _EN_STOP for w in words),
        "de": sum(w in _DE_STOP for w in words),
        "fr": sum(w in _FR_STOP for w in words),
    }
    lang, score = max(scores.items(), key=lambda kv: kv[1])
    return lang if score >= 5 else "unknown"


_TESS_CODES = {"tr": "tur", "en": "eng", "de": "deu", "fr": "fra"}


def tesseract_languages() -> set[str]:
    exe = shutil.which("tesseract")
    if not exe:
        return set()
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=30)
        lines = (out.stdout + out.stderr).splitlines()
        return {l.strip() for l in lines if l.strip() and " " not in l.strip() and not l.endswith(":")}
    except Exception:
        return set()


def choose_ocr_lang(setting: str, book_lang: str) -> str:
    available = tesseract_languages()
    if setting and setting != "auto":
        wanted = setting.split("+")
    else:
        primary = _TESS_CODES.get(book_lang)
        wanted = [primary] if primary else []
        for extra in ("eng", "tur"):
            if extra not in wanted:
                wanted.append(extra)
        wanted = wanted[:2]
    usable = [w for w in wanted if w in available] or (["eng"] if "eng" in available else [])
    return "+".join(usable)


# ---------------------------------------------------------------------------
# Metin temizliği ve bozuk metin tespiti
# ---------------------------------------------------------------------------


def clean_text(text: str) -> str:
    text = text.replace("\r", "\n").replace("­", "")
    # satır sonu tirelemesini birleştir: "ör-\nnek" -> "örnek"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def looks_garbled(text: str) -> bool:
    """Bozuk font kodlaması nedeniyle anlamsız metin dönen sayfaları yakalar."""
    if len(text) < 80:
        return False
    bad = sum(1 for ch in text if ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF or (ord(ch) < 32 and ch not in "\n\t"))
    letters = sum(ch.isalpha() for ch in text)
    vowels = len(re.findall(r"[aeıioöuüAEIİOÖUÜ]", text))
    if bad / len(text) > 0.1:
        return True
    if letters > 200 and vowels / max(letters, 1) < 0.12:  # sesli harf neredeyse yoksa şifreli metindir
        return True
    return False


# ---------------------------------------------------------------------------
# Basılı sayfa numarası tespiti
# ---------------------------------------------------------------------------

_ROMAN_RE = re.compile(r"^(?=[ivxlcdm]+$)m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$", re.I)


def _edge_lines(text: str, n: int = 3) -> list[str]:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[:n] + lines[-n:] if len(lines) > n else lines


def _numbers_on_edges(text: str) -> tuple[set[int], set[str]]:
    nums: set[int] = set()
    romans: set[str] = set()
    for line in _edge_lines(text):
        m = re.fullmatch(r"[-–—\s]*(\d{1,4})[-–—\s]*", line)
        if m:
            nums.add(int(m.group(1)))
            continue
        m = re.match(r"^(\d{1,4})\s{2,}\S", line) or re.search(r"\S\s{2,}(\d{1,4})$", line)
        if m:
            nums.add(int(m.group(1)))
            continue
        if _ROMAN_RE.match(line) and len(line) <= 6:
            romans.add(line.lower())
    return nums, romans


def detect_printed_labels(texts: list[str]) -> tuple[list[Optional[str]], str, Optional[int]]:
    """Sayfa üst/alt bilgisindeki numaralardan basılı sayfa numaralarını çıkarır.

    Dönüş: (etiketler, kaynak, ofset). Ofset = basılı numara - PDF sıra no (0 tabanlı).
    """
    n = len(texts)
    cand: dict[int, set[int]] = {}
    roman: dict[int, set[str]] = {}
    for i, t in enumerate(texts):
        nums, romans = _numbers_on_edges(t)
        if nums:
            cand[i] = nums
        if romans:
            roman[i] = romans
    offsets = Counter(num - i for i, nums in cand.items() for num in nums if num - i > -n)
    if not offsets:
        return [None] * n, "none", None
    offset, support = offsets.most_common(1)[0]
    if support < max(3, int(0.2 * n)):
        return [None] * n, "none", None
    supporting = sorted(i for i, nums in cand.items() if (i + offset) in nums)
    first = supporting[0]
    labels: list[Optional[str]] = [None] * n
    for i in range(n):
        if i >= first and i + offset >= 1:
            labels[i] = str(i + offset)
        elif i in roman:
            labels[i] = sorted(roman[i])[0]
    return labels, "detected", offset


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------


def _ocr_image(png_path: Path, lang: str) -> tuple[str, Optional[float]]:
    exe = shutil.which("tesseract")
    if not exe:
        raise RuntimeError("tesseract bulunamadı")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "out"
        cmd = [exe, str(png_path), str(base), "--psm", "3"]
        if lang:
            cmd += ["-l", lang]
        cmd += ["txt", "tsv"]
        # Paralel çalışan tesseract süreçleri OpenMP iş parçacıklarıyla birbirini
        # boğar (sayfa başına dakikalar); her süreci tek iş parçacığına sınırla.
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        subprocess.run(cmd, capture_output=True, timeout=300, check=True, env=env)
        text = (base.with_suffix(".txt")).read_text(encoding="utf-8", errors="replace")
        conf = None
        tsv = base.with_suffix(".tsv")
        if tsv.exists():
            vals = []
            for row in tsv.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
                parts = row.split("\t")
                if len(parts) >= 12 and parts[11].strip():
                    try:
                        c = float(parts[10])
                        if c >= 0:
                            vals.append(c)
                    except ValueError:
                        pass
            conf = round(sum(vals) / len(vals), 1) if vals else None
        return text, conf


# ---------------------------------------------------------------------------
# Ana fonksiyon
# ---------------------------------------------------------------------------


def extract_pdf(pdf_path: Path, work_dir: Path, settings: Settings, log: JobLog) -> dict:
    """PDF'in tüm sayfalarından metin çıkarır; sonuçları iş klasörüne kaydeder."""
    pdf_path = Path(pdf_path)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    source_copy = work_dir / "kaynak.pdf"
    if pdf_path.resolve() != source_copy.resolve():
        shutil.copy2(pdf_path, source_copy)  # orijinal dosyaya dokunulmaz

    doc = fitz.open(source_copy)
    if doc.needs_pass and not doc.authenticate(""):
        raise RuntimeError("PDF parola korumalı; metin çıkarılamıyor.")
    total = doc.page_count
    log.log(f"PDF açıldı: {total} sayfa")

    raw_texts: list[str] = []
    notes: list[str] = []
    has_images: list[bool] = []
    for i in range(total):
        note = ""
        try:
            page = doc.load_page(i)
            txt = page.get_text("text", sort=True)
            imgs = bool(page.get_images(full=False))
        except Exception as exc:  # PyMuPDF başarısız olursa pdfplumber ile dene
            txt, imgs = _pdfplumber_page(source_copy, i), True
            note = f"PyMuPDF hatası ({exc.__class__.__name__}); pdfplumber kullanıldı"
        raw_texts.append(clean_text(txt))
        has_images.append(imgs)
        notes.append(note)
        if (i + 1) % 25 == 0 or i + 1 == total:
            log.update("metin", 0.05 * (i + 1) / total, f"Metin katmanı okundu: {i + 1}/{total}")

    # dil (yalnızca metin katmanından)
    sample = "\n".join(t for t in raw_texts if len(t) > 200)[:400000]
    book_lang = detect_language(sample) if sample else "unknown"

    need_ocr = [
        i for i, t in enumerate(raw_texts)
        if (len(t) < settings.min_chars_per_page and has_images[i]) or looks_garbled(t)
    ]
    methods = ["text" if len(t) >= settings.min_chars_per_page else "empty" for t in raw_texts]
    confidences: list[Optional[float]] = [None] * total

    ocr_lang = ""
    if need_ocr:
        ocr_lang = choose_ocr_lang(settings.ocr_lang, book_lang)
        log.log(f"{len(need_ocr)} sayfada metin katmanı yok/bozuk -> OCR ({ocr_lang or 'tesseract yok'})")
        if not shutil.which("tesseract"):
            for i in need_ocr:
                methods[i] = "unreadable"
                notes[i] = "Taranmış sayfa; OCR aracı (tesseract) kurulu olmadığından okunamadı"
        else:
            ocr_dir = work_dir / "ocr"
            ocr_dir.mkdir(exist_ok=True)
            workers = max(1, os.cpu_count() or 2)
            done_count = 0

            def run_one(i: int) -> tuple[int, str, Optional[float], str]:
                png = ocr_dir / f"page_{i + 1:04d}.png"
                try:
                    text, conf = _ocr_image(png, ocr_lang)
                    png.unlink(missing_ok=True)  # disk alanı için görüntüyü sil
                    return i, clean_text(text), conf, ""
                except Exception as exc:
                    return i, "", None, f"OCR hatası: {exc}"

            def ocr_results():
                # PyMuPDF iş parçacığı güvenli değildir: görüntüler ana iş parçacığında,
                # küçük gruplar hâlinde üretilir; OCR paralel çalışır.
                batch = workers * 2
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for b in range(0, len(need_ocr), batch):
                        group = need_ocr[b : b + batch]
                        for i in group:
                            pix = doc.load_page(i).get_pixmap(dpi=settings.ocr_dpi, colorspace=fitz.csGRAY)
                            pix.save(ocr_dir / f"page_{i + 1:04d}.png")
                        yield from pool.map(run_one, group)

            for i, text, conf, err in ocr_results():
                done_count += 1
                log.update("ocr", 0.05 + 0.1 * done_count / len(need_ocr),
                           f"OCR: {done_count}/{len(need_ocr)}")
                if len(text) >= settings.min_chars_per_page:
                    raw_texts[i] = text
                    methods[i] = "ocr"
                    confidences[i] = conf
                    notes[i] = (notes[i] + "; " if notes[i] else "") + "OCR ile okundu"
                else:
                    methods[i] = "unreadable" if (has_images[i] or looks_garbled(raw_texts[i])) else "empty"
                    if methods[i] == "unreadable":
                        notes[i] = err or "OCR denendi ancak okunabilir metin elde edilemedi"
                        raw_texts[i] = ""

        # yalnızca OCR sayfalarından oluşan kitaplarda dili yeniden belirle
        if book_lang == "unknown":
            book_lang = detect_language("\n".join(raw_texts))

    # basılı sayfa numaraları
    pdf_labels = []
    try:
        pdf_labels = [doc.load_page(i).get_label() or "" for i in range(total)]
    except Exception:
        pdf_labels = [""] * total
    if sum(1 for l in pdf_labels if l) >= total * 0.5:
        labels: list[Optional[str]] = [l or None for l in pdf_labels]
        label_source, offset = "pdf_labels", None
    else:
        labels, label_source, offset = detect_printed_labels(raw_texts)

    records = [
        PageRecord(
            pdf_page=i + 1,
            label=labels[i],
            method=methods[i],
            chars=len(raw_texts[i]),
            text=raw_texts[i] if methods[i] in ("text", "ocr") else raw_texts[i],
            note=notes[i],
            ocr_confidence=confidences[i],
        )
        for i in range(total)
    ]

    # kayıt
    write_json(work_dir / "pages.json", [asdict(r) for r in records])
    pages_dir = work_dir / "pages"
    pages_dir.mkdir(exist_ok=True)
    for r in records:
        (pages_dir / f"page_{r.pdf_page:04d}.txt").write_text(
            f"# PDF sayfa {r.pdf_page} | basılı: {r.label or '-'} | yöntem: {r.method}\n\n{r.text}", encoding="utf-8"
        )

    meta = doc.metadata or {}
    report = {
        "source_file": pdf_path.name,
        "file_size_bytes": pdf_path.stat().st_size,
        "sha256": file_sha256(source_copy),
        "total_pages": total,
        "text_pages": [r.pdf_page for r in records if r.method == "text"],
        "ocr_pages": [r.pdf_page for r in records if r.method == "ocr"],
        "empty_pages": [r.pdf_page for r in records if r.method == "empty"],
        "unreadable_pages": [r.pdf_page for r in records if r.method == "unreadable"],
        "low_confidence_ocr_pages": [
            r.pdf_page for r in records if r.method == "ocr" and (r.ocr_confidence or 100) < 70
        ],
        "ocr_language": ocr_lang or None,
        "label_source": label_source,
        "label_offset": offset,
        "first_labeled_page": next((r.pdf_page for r in records if r.label and r.label.isdigit()), None),
        "language": book_lang,
        "metadata": {
            "title": (meta.get("title") or "").strip(),
            "author": (meta.get("author") or "").strip(),
            "subject": (meta.get("subject") or "").strip(),
        },
        "outline_entries": len(doc.get_toc(simple=True) or []),
        "total_chars": sum(r.chars for r in records),
        "total_words": sum(word_count(r.text) for r in records),
        "extracted_at": datetime.now().isoformat(timespec="seconds"),
    }
    report["readable_pages"] = len(report["text_pages"]) + len(report["ocr_pages"])
    write_json(work_dir / "extraction_report.json", report)
    log.log(
        f"Metin çıkarma bitti: {report['readable_pages']} okunabilir, {len(report['ocr_pages'])} OCR, "
        f"{len(report['empty_pages'])} boş, {len(report['unreadable_pages'])} okunamayan sayfa; dil={book_lang}; "
        f"sayfa numarası kaynağı={label_source}"
    )
    doc.close()
    return report


def _pdfplumber_page(path: Path, index: int) -> str:
    try:
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            return pdf.pages[index].extract_text() or ""
    except Exception:
        return ""


def page_text_with_markers(pages: list[PageRecord], start: int, end: int) -> str:
    """[start, end] PDF sayfa aralığının metnini sayfa işaretleriyle birleştirir."""
    parts = []
    for r in pages[start - 1 : end]:
        marker = f"[[s. {r.label}]]" if r.label else f"[[PDF s. {r.pdf_page}]]"
        if r.method in ("text", "ocr"):
            body = r.text
            if r.method == "ocr":
                marker += " (OCR)"
        elif r.method == "empty":
            body = "(boş sayfa)"
        else:
            body = "(BU SAYFA OKUNAMADI — içeriği hakkında çıkarım yapma)"
        parts.append(f"{marker}\n{body}")
    return "\n\n".join(parts)
