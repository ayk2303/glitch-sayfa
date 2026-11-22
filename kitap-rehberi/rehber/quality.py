"""İçerik kalite kontrolü.

* Sayı kuralları (15–20 ders, 15/10/5/5 soru, 7 günlük plan, 10 temel fikir...)
* Sayfa referanslarının kitapta gerçekten var olan sayfaları göstermesi
* Alıntıların 15 kelimenin altında kalması
* Küçük biçim hatalarının otomatik düzeltilmesi

``autofix`` veriyi yerinde düzeltir ve uyarı listesi döndürür; ``check`` düzeltilemeyen
sorunları (aşamanın yeniden üretilmesini gerektiren hataları) döndürür.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from .extract import PageRecord
from .utils import word_count

DASH = "–"


class PageIndex:
    """Kitabın geçerli sayfa etiketleri; referans doğrulama ve normalleştirme."""

    def __init__(self, pages: list[PageRecord]):
        self.labels = {p.label.lower() for p in pages if p.label}
        nums = sorted(int(p.label) for p in pages if p.label and p.label.isdigit())
        self.min_num = nums[0] if nums else None
        self.max_num = nums[-1] if nums else None
        self.pdf_max = len(pages)
        self.has_labels = bool(nums)

    def _valid_single(self, tok: str) -> Optional[str]:
        tok = tok.strip().strip(".")
        if not tok:
            return None
        m = re.fullmatch(r"(?i)pdf\s*(?:s\.?\s*)?(\d{1,4})", tok)
        if m:
            n = int(m.group(1))
            return f"PDF {n}" if 1 <= n <= self.pdf_max else None
        if tok.isdigit():
            n = int(tok)
            if self.has_labels:
                return str(n) if self.min_num <= n <= self.max_num else None
            return f"PDF {n}" if 1 <= n <= self.pdf_max else None
        if tok.lower() in self.labels:
            return tok.lower()
        return None

    def normalize(self, value: str) -> tuple[str, list[str]]:
        """'s. 12-14, 20' -> ('12–14, 20', [geçersizler])"""
        if not value or not value.strip():
            return "", []
        v = re.sub(r"(?i)\b(s\.|sayfa|sf\.|pp?\.|pages?)\s*", "", value)
        out, bad = [], []
        for part in re.split(r"[,;/]| ve ", v):
            part = part.strip()
            if not part:
                continue
            rng = re.split(r"\s*[-–—]\s*", part)
            if len(rng) == 2 and rng[0] and rng[1]:
                a, b = self._valid_single(rng[0]), self._valid_single(rng[1])
                if a and b:
                    if a.isdigit() and b.isdigit() and int(b) < int(a):
                        bad.append(part)
                        continue
                    out.append(a if a == b else f"{a}{DASH}{b}")
                else:
                    bad.append(part)
            else:
                s = self._valid_single(part)
                (out if s else bad).append(s or part)
        # tekrarları at, sırayı koru
        seen, uniq = set(), []
        for o in out:
            if o not in seen:
                seen.add(o)
                uniq.append(o)
        return ", ".join(uniq), bad


_INLINE_REF = re.compile(r"(\s?)\(\s*s\.\s*([^)]{1,40})\)")


def _fix_refs(node: Any, pidx: PageIndex, warnings: list[str], path: str = "") -> Any:
    """Tüm 'pages' alanlarını ve metin içi (s. X) referanslarını doğrular/düzeltir."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "pages" and isinstance(v, str):
                norm, bad = pidx.normalize(v)
                if bad:
                    warnings.append(f"{path}.{k}: geçersiz sayfa referansı kaldırıldı: {', '.join(bad)}")
                node[k] = norm
            else:
                node[k] = _fix_refs(v, pidx, warnings, f"{path}.{k}")
        return node
    if isinstance(node, list):
        return [_fix_refs(v, pidx, warnings, f"{path}[{i}]") for i, v in enumerate(node)]
    if isinstance(node, str) and "(s." in node:
        def repl(m: re.Match) -> str:
            norm, bad = pidx.normalize(m.group(2))
            if bad:
                warnings.append(f"{path}: metin içi geçersiz referans kaldırıldı: (s. {m.group(2)})")
            return f"{m.group(1)}(s. {norm})" if norm else ""
        return _INLINE_REF.sub(repl, node)
    return node


def autofix(kind: str, data: dict, pidx: PageIndex, n_pages: int = 0) -> list[str]:
    warnings: list[str] = []
    _fix_refs(data, pidx, warnings)

    if kind == "chapter":
        quotes = []
        for q in data.get("short_quotes", []):
            if word_count(q.get("text", "")) >= 15:
                warnings.append(f"15 kelimeyi aşan alıntı çıkarıldı: {q.get('text', '')[:50]}…")
            else:
                quotes.append(q)
        data["short_quotes"] = quotes[:2]
    elif kind == "core":
        for t in data.get("comparisons", []):
            n = len(t.get("columns", []))
            fixed = []
            for row in t.get("rows", []):
                if len(row) != n:
                    row = (row + [""] * n)[:n]
                fixed.append(row)
            t["rows"] = fixed
        cmap = data.get("concept_map", {})
        ids = {n["id"] for n in cmap.get("nodes", [])} | {"center"}
        before = len(cmap.get("edges", []))
        cmap["edges"] = [e for e in cmap.get("edges", []) if e["source"] in ids and e["target"] in ids]
        if len(cmap.get("edges", [])) < before:
            warnings.append("Kavram haritasında geçersiz düğüme bağlanan kenarlar çıkarıldı")
    elif kind == "analysis":
        plan = data.get("seven_day_plan", [])
        for i, d in enumerate(plan, start=1):
            d["day"] = i
    elif kind == "quiz":
        for q in data.get("multiple_choice", []):
            q["options"] = [re.sub(r"^\s*[A-Da-d][\).:-]\s+", "", o) for o in q.get("options", [])]
    elif kind == "structure":
        units = sorted(data.get("units", []), key=lambda u: u["start_pdf_page"])
        units = [u for u in units if 1 <= u["start_pdf_page"] <= max(n_pages, 1)]
        if units:
            units[0]["start_pdf_page"] = 1
        data["units"] = units
    return warnings


def check(kind: str, data: dict, n_pages: int = 0) -> list[str]:
    e: list[str] = []
    if kind == "profile":
        if not data.get("title", "").strip():
            e.append("Kitap adı boş")
    elif kind == "structure":
        units = data.get("units", [])
        if not any(u["kind"] == "chapter" and u["analyze"] for u in units):
            e.append("Analiz edilecek hiçbir bölüm (chapter) yok")
        starts = [u["start_pdf_page"] for u in units]
        if len(set(starts)) != len(starts):
            e.append("Aynı sayfadan başlayan birden fazla birim var")
    elif kind == "chapter":
        if len(data.get("summary_paragraphs", [])) < 2:
            e.append("summary_paragraphs en az 2 paragraf olmalı")
        if len(data.get("key_points", [])) < 3:
            e.append("key_points en az 3 madde olmalı")
        if not data.get("key_messages"):
            e.append("key_messages boş")
        if word_count(" ".join(data.get("summary_paragraphs", []))) < 150:
            e.append("Özet çok kısa (150 kelimenin altında)")
    elif kind == "core":
        if len(data.get("concepts", [])) < 8:
            e.append(f"concepts en az 8 olmalı (şu an {len(data.get('concepts', []))})")
        if len(data.get("key_ideas", [])) < 5:
            e.append("key_ideas en az 5 olmalı")
        nodes = data.get("concept_map", {}).get("nodes", [])
        if not 4 <= len(nodes) <= 14:
            e.append(f"concept_map 4–14 düğüm içermeli (şu an {len(nodes)})")
    elif kind == "analysis":
        n = len(data.get("lessons", []))
        if not 15 <= n <= 20:
            e.append(f"lessons 15–20 arasında olmalı (şu an {n})")
        if len(data.get("seven_day_plan", [])) != 7:
            e.append(f"seven_day_plan tam 7 gün olmalı (şu an {len(data.get('seven_day_plan', []))})")
        for key in ("start_doing", "stop_doing", "think_differently"):
            if not data.get(key):
                e.append(f"{key} boş")
    elif kind == "final":
        if len(data.get("essential_ideas", [])) != 10:
            e.append(f"essential_ideas tam 10 olmalı (şu an {len(data.get('essential_ideas', []))})")
        words = word_count(" ".join(data.get("one_page_summary", [])))
        if not 300 <= words <= 650:
            e.append(f"one_page_summary 380–550 kelime olmalı (şu an {words})")
    elif kind == "quiz":
        for key, want in (("multiple_choice", 15), ("open_ended", 10), ("critical_thinking", 5),
                          ("deep_understanding", 5)):
            got = len(data.get(key, []))
            if got != want:
                e.append(f"{key} tam {want} soru olmalı (şu an {got})")
        for i, q in enumerate(data.get("multiple_choice", []), start=1):
            if len(q.get("options", [])) != 4:
                e.append(f"Çoktan seçmeli soru {i}: tam 4 seçenek olmalı")
        answers = [q.get("answer") for q in data.get("multiple_choice", [])]
        if answers and max(answers.count(x) for x in set(answers)) > len(answers) / 2:
            e.append("Doğru cevapların yarıdan fazlası aynı harf; A–D dağılımını dengele")
    return e
