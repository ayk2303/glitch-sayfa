"""Kitabın bölüm yapısını belirler.

Sıra:
  1. PDF yer imleri (outline) — varsa ve tutarlıysa en güvenilir kaynak
  2. Sezgisel tespit — sayfa başındaki büyük puntolu satırlar ve
     "Chapter / Bölüm / Part / Kısım" kalıpları
  3. (API modunda / ajan modunda) yapay zekâ ile doğrulama — sayfa özetlerinden
     nihai bölüm listesini çıkarır (rehber.analyze içinde çağrılır)
  4. Son çare: sabit uzunlukta parçalar

Elle düzeltme: iş klasörüne ``structure_override.json`` konursa o kullanılır.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf as fitz

from .extract import PageRecord
from .utils import estimate_tokens, read_json, write_json

FRONT_SKIP = re.compile(
    r"^(contents|table of contents|içindekiler|copyright|telif|künye|dedication|ithaf|title page|"
    r"half title|cover|kapak|also by|other books|list of (figures|tables|illustrations))\b",
    re.I,
)
FRONT_KEEP = re.compile(
    r"^(preface|foreword|introduction|prologue|prolog|önsöz|ön söz|giriş|sunuş|takdim|"
    r"translator'?s (note|preface|introduction)|çevirmenin notu|author'?s note|yazarın notu)\b",
    re.I,
)
BACK_SKIP = re.compile(
    r"^(index|dizin|bibliography|kaynakça|kaynaklar|references|notes|notlar|endnotes|sonnotlar|"
    r"acknowledg|teşekkür|about the author|yazar hakkında|glossary|sözlük|appendix [a-z]? ?- ?index|"
    r"further reading|credits|permissions)\b",
    re.I,
)
BACK_KEEP = re.compile(r"^(epilogue|epilog|afterword|sonsöz|son söz|conclusion|sonuç|appendix|ek\b)", re.I)

CHAPTER_RE = re.compile(
    r"^\s*(chapter|chap\.|bölüm|kısım|part|book|kitap|section|ünite|lesson|ders)\s+"
    r"([0-9]{1,3}|[ivxlc]{1,7}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on)\b",
    re.I,
)
NUMBERED_TITLE_RE = re.compile(r"^\s*([0-9]{1,2}|[IVXL]{1,6})[.)]\s+[A-ZÇĞİÖŞÜ][^\n]{2,80}$")


@dataclass
class Unit:
    index: int
    kind: str  # front | chapter | back
    title: str
    start: int  # PDF sayfası (1 tabanlı, dahil)
    end: int  # dahil
    number: Optional[int] = None  # bölüm sırası (yalnızca chapter)
    part: str = ""
    analyze: bool = True
    parts: list[list[int]] = field(default_factory=list)  # uzun bölümlerin alt parçaları

    @property
    def uid(self) -> str:
        return f"u{self.index:02d}"

    @property
    def display_label(self) -> str:
        if self.kind == "chapter" and self.number is not None:
            return f"Bölüm {self.number}"
        return {"front": "Ön Bölüm", "back": "Son Bölüm"}.get(self.kind, "Bölüm")


@dataclass
class Structure:
    units: list[Unit]
    source: str  # outline | heuristic | llm | chunks | manual
    confidence: str  # high | medium | low
    notes: str = ""

    def to_dict(self) -> dict:
        return {"source": self.source, "confidence": self.confidence, "notes": self.notes,
                "units": [asdict(u) for u in self.units]}

    @classmethod
    def from_dict(cls, d: dict) -> "Structure":
        return cls(units=[Unit(**u) for u in d["units"]], source=d.get("source", "manual"),
                   confidence=d.get("confidence", "high"), notes=d.get("notes", ""))

    @property
    def chapters(self) -> list[Unit]:
        return [u for u in self.units if u.kind == "chapter"]

    @property
    def analyzed(self) -> list[Unit]:
        return [u for u in self.units if u.analyze]


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------


def _classify(title: str) -> tuple[str, bool]:
    """Başlıktan tür (front/chapter/back) ve analiz edilip edilmeyeceğini çıkarır."""
    t = title.strip()
    if FRONT_SKIP.match(t):
        return "front", False
    if FRONT_KEEP.match(t):
        return "front", True
    if BACK_SKIP.match(t):
        return "back", False
    if BACK_KEEP.match(t):
        return "back", True
    return "chapter", True


def _finalize(entries: list[tuple[str, int, str]], pages: list[PageRecord], source: str,
              confidence: str, notes: str = "") -> Structure:
    """(başlık, başlangıç sayfası, parça adı) listesinden kesintisiz birim listesi kurar."""
    total = len(pages)
    entries = sorted({(p, t, part) for t, p, part in entries if 1 <= p <= total})
    # aynı sayfada birden fazla giriş varsa ilkini tut
    seen: set[int] = set()
    clean: list[tuple[int, str, str]] = []
    for p, t, part in entries:
        if p in seen:
            continue
        seen.add(p)
        clean.append((p, t, part))
    units: list[Unit] = []
    if clean and clean[0][0] > 1:
        front_chars = sum(r.chars for r in pages[: clean[0][0] - 1])
        units.append(Unit(0, "front", "Ön sayfalar (kapak, künye, içindekiler)", 1, clean[0][0] - 1,
                          analyze=front_chars > 2500))
    for k, (p, t, part) in enumerate(clean):
        end = clean[k + 1][0] - 1 if k + 1 < len(clean) else total
        kind, analyze = _classify(t)
        units.append(Unit(0, kind, t.strip(), p, end, part=part, analyze=analyze))
    # bölüm numaraları ve sıra
    n = 0
    for i, u in enumerate(units, start=1):
        u.index = i
        if u.kind == "chapter":
            n += 1
            u.number = n
    # analiz edilen ama neredeyse boş birimler
    for u in units:
        chars = sum(r.chars for r in pages[u.start - 1 : u.end])
        if chars < 300:
            u.analyze = False
    return Structure(units, source, confidence, notes)


def split_long_units(structure: Structure, pages: list[PageRecord], max_tokens: int) -> None:
    """Çok uzun birimleri sayfa sınırlarından dengeli alt parçalara böler."""
    for u in structure.units:
        u.parts = []
        if not u.analyze:
            continue
        toks = [estimate_tokens(r.text) for r in pages[u.start - 1 : u.end]]
        total = sum(toks)
        if total <= max_tokens:
            continue
        n_parts = -(-total // max_tokens)
        target = total / n_parts
        acc, start = 0, u.start
        for offset, t in enumerate(toks):
            acc += t
            page = u.start + offset
            if acc >= target and len(u.parts) < n_parts - 1 and page < u.end:
                u.parts.append([start, page])
                start, acc = page + 1, 0
        u.parts.append([start, u.end])


# ---------------------------------------------------------------------------
# 1) Outline
# ---------------------------------------------------------------------------


def from_outline(doc: fitz.Document, pages: list[PageRecord]) -> Optional[Structure]:
    toc = [e for e in (doc.get_toc(simple=True) or []) if e[2] >= 1]
    if len(toc) < 2:
        return None
    levels = Counter(e[0] for e in toc)
    chosen = None
    for lvl in sorted(levels):
        content_entries = [e for e in toc if e[0] == lvl and _classify(e[1])[0] == "chapter"]
        if len(content_entries) >= 3:
            chosen = lvl
            break
    if chosen is None:
        chosen = min(levels)
    entries: list[tuple[str, int, str]] = []
    current_part = ""
    for lvl, title, page in toc:
        if lvl < chosen:
            current_part = title.strip()
            # parçanın kendi giriş sayfası (bölümden önce metin varsa) ayrı birim olmasın;
            # ancak üst seviye başlık front/back türündeyse ekle
            kind, _ = _classify(title)
            if kind != "chapter":
                entries.append((title, page, ""))
        elif lvl == chosen:
            entries.append((title, page, current_part))
    if len(entries) < 2:
        return None
    s = _finalize(entries, pages, "outline", "high", f"PDF yer imlerinden (seviye {chosen})")
    return s if _sane(s, pages) else None


# ---------------------------------------------------------------------------
# 2) Sezgisel tespit
# ---------------------------------------------------------------------------


def heading_candidates(doc: fitz.Document, pages: list[PageRecord]) -> list[dict]:
    """Her sayfanın üst kısmındaki olası başlık satırlarını puntolarıyla döndürür."""
    sizes: Counter = Counter()
    page_lines: list[list[tuple[float, float, str]]] = []
    for i in range(doc.page_count):
        lines: list[tuple[float, float, str]] = []
        if pages[i].method == "text":
            try:
                d = doc.load_page(i).get_text("dict")
                height = d.get("height", 800) or 800
                for block in d.get("blocks", []):
                    for line in block.get("lines", []):
                        text = "".join(s["text"] for s in line["spans"]).strip()
                        if not text:
                            continue
                        size = max(s["size"] for s in line["spans"])
                        for s in line["spans"]:
                            sizes[round(s["size"], 1)] += len(s["text"])
                        lines.append((line["bbox"][1] / height, size, text))
            except Exception:
                pass
        page_lines.append(lines)
    body = sizes.most_common(1)[0][0] if sizes else 10.0

    cands = []
    for i, rec in enumerate(pages):
        top_lines = []
        if page_lines[i]:
            for y, size, text in sorted(page_lines[i]):
                if y > 0.45:
                    break
                top_lines.append((size, text))
        else:  # OCR sayfası: yalnızca metnin ilk satırları
            top_lines = [(0.0, l.strip()) for l in rec.text.splitlines()[:5] if l.strip()]
        big = [(s, t) for s, t in top_lines if s >= body * 1.25 and 1 < len(t) <= 120 and not t.isdigit()]
        # "Chapter/Bölüm/Part N" kalıbı her yerde; "3. Başlık" kalıbı yalnızca büyük puntoluysa
        # (aksi hâlde numaralı paragraflar bölüm sanılır)
        pattern = [t for _, t in top_lines[:5] if CHAPTER_RE.match(t)]
        pattern += [t for _, t in big if NUMBERED_TITLE_RE.match(t) and t not in pattern]
        if big or pattern:
            cands.append({
                "pdf_page": rec.pdf_page,
                "label": rec.label,
                "max_size": max((s for s, _ in big), default=0.0),
                "big_lines": [t for _, t in big][:4],
                "pattern_lines": pattern[:2],
                "body_size": body,
            })
    return cands


def _title_from_candidate(c: dict) -> str:
    lines = c["big_lines"] or c["pattern_lines"]
    # "CHAPTER I" + "Laying Plans" -> "Laying Plans"
    named = [l for l in lines if not CHAPTER_RE.fullmatch(l.strip()) and not re.fullmatch(r"[0-9IVXLC .]+", l.strip())]
    marker = next((l for l in lines if CHAPTER_RE.match(l)), "")
    title = " ".join(named[:2]).strip() or marker or lines[0]
    title = re.sub(r"\s+", " ", title)
    return title[:110]


def from_heuristics(doc: fitz.Document, pages: list[PageRecord]) -> Optional[Structure]:
    cands = heading_candidates(doc, pages)
    if not cands:
        return None
    strong = []
    for c in (c for c in cands if c["pattern_lines"]):
        prev = strong[-1] if strong else None
        # her sayfada tekrarlanan üst bilgi ("Chapter 3: ...") bölüm başlangıcı değildir
        if prev and prev["pattern_lines"][0] == c["pattern_lines"][0] and c["pdf_page"] - prev["_last"] <= 2:
            prev["_last"] = c["pdf_page"]
            continue
        c["_last"] = c["pdf_page"]
        strong.append(c)
    chosen: list[dict]
    if len(strong) >= 3:
        chosen = strong
        # ön/son bölüm başlıklarını (Önsöz, Giriş, Sonsöz...) da ekle
        for c in cands:
            if c in strong:
                continue
            t = _title_from_candidate(c)
            if FRONT_KEEP.match(t) or BACK_KEEP.match(t) or BACK_SKIP.match(t):
                chosen.append(c)
        conf = "medium"
    else:
        # en büyük punto kademelerinden, makul sayıda bölüm veren ilkini seç
        tiers = sorted({round(c["max_size"]) for c in cands if c["max_size"]}, reverse=True)
        chosen = []
        for tier in tiers:
            sel = [c for c in cands if round(c["max_size"]) >= tier]
            if len(sel) >= 3 and len(sel) <= max(4, len(pages) // 3):
                chosen = sel
                break
        conf = "low"
        if not chosen:
            return None
    entries = [(_title_from_candidate(c), c["pdf_page"], "") for c in chosen]
    s = _finalize(entries, pages, "heuristic", conf, "Sayfa başı büyük puntolu başlıklar ve bölüm kalıplarından")
    return s if _sane(s, pages) else None


# ---------------------------------------------------------------------------
# 4) Sabit parçalar
# ---------------------------------------------------------------------------


def fixed_chunks(pages: list[PageRecord], chunk_pages: int) -> Structure:
    total = len(pages)
    units = []
    for k, start in enumerate(range(1, total + 1, chunk_pages), start=1):
        end = min(total, start + chunk_pages - 1)
        a = pages[start - 1].ref
        b = pages[end - 1].ref
        units.append(Unit(k, "chapter", f"Kısım {k} (s. {a}–{b})", start, end, number=k))
    return Structure(units, "chunks", "low", "Bölüm yapısı tespit edilemedi; sabit uzunlukta parçalara ayrıldı.")


# ---------------------------------------------------------------------------
# Akıl sağlığı kontrolü ve ana fonksiyon
# ---------------------------------------------------------------------------


def _sane(s: Structure, pages: list[PageRecord]) -> bool:
    content = [u for u in s.units if u.analyze]
    if len(content) < 2:
        return False
    total_chars = sum(r.chars for r in pages) or 1
    for u in content:
        chars = sum(r.chars for r in pages[u.start - 1 : u.end])
        if chars / total_chars > 0.75 and len(pages) > 40:
            return False
    return True


def page_skim(pages: list[PageRecord], lines_per_page: int = 3, max_len: int = 160) -> str:
    """Yapay zekâ ile yapı tespiti için her sayfanın ilk satırlarından kısa bir döküm."""
    out = []
    for r in pages:
        label = f"s.{r.label}" if r.label else "-"
        if r.method in ("text", "ocr"):
            lines = [re.sub(r"\s+", " ", l).strip() for l in r.text.splitlines() if l.strip()][:lines_per_page]
            snippet = " | ".join(lines)[:max_len]
        else:
            snippet = f"({r.method})"
        out.append(f"PDF {r.pdf_page} [{label}] {snippet}")
    return "\n".join(out)


def detect_structure(pdf_path: Path, pages: list[PageRecord], work_dir: Path, chunk_pages: int) -> Structure:
    override = read_json(Path(work_dir) / "structure_override.json")
    if override:
        s = Structure.from_dict(override)
        s.source = "manual"
        return s
    doc = fitz.open(pdf_path)
    try:
        s = from_outline(doc, pages) or from_heuristics(doc, pages) or fixed_chunks(pages, chunk_pages)
        cands = heading_candidates(doc, pages)
    finally:
        doc.close()
    write_json(Path(work_dir) / "heading_candidates.json", cands)
    return s


def save_structure(s: Structure, work_dir: Path) -> None:
    write_json(Path(work_dir) / "structure.json", s.to_dict())


def load_structure(work_dir: Path) -> Optional[Structure]:
    d = read_json(Path(work_dir) / "structure.json")
    return Structure.from_dict(d) if d else None
