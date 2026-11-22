"""Analiz hattı: profil → (yapı doğrulama) → bölüm notları → kitap geneli sentez → test.

Her aşamanın çıktısı ``analiz/`` klasörüne JSON olarak kaydedilir. Araç yeniden
çalıştırıldığında tamamlanmış aşamalar atlanır (kaldığı yerden devam).
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from . import prompts
from .config import Settings
from .extract import PageRecord, page_text_with_markers
from .llm import AgentBackend, StagePending, save_stage
from .quality import PageIndex, autofix, check
from .schemas import STAGE_MODELS
from .structure import Structure, Unit, page_skim, save_structure, split_long_units
from .utils import JobLog, read_json, write_json


class AgentWorkPending(Exception):
    """Ajan modunda bekleyen görevler var."""

    def __init__(self, phase: str, pending: list[StagePending]):
        super().__init__(phase)
        self.phase = phase
        self.pending = pending


@dataclass
class Ctx:
    work_dir: Path
    settings: Settings
    log: JobLog
    backend: Any
    pages: list[PageRecord]
    report: dict
    structure: Structure
    pidx: PageIndex = None  # type: ignore[assignment]
    profile: dict = field(default_factory=dict)
    warnings: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.pidx = PageIndex(self.pages)
        self.adir = self.work_dir / "analiz"
        (self.adir / "bolumler").mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Aşama çalıştırıcı
# ---------------------------------------------------------------------------


def _validator_for(ctx: Ctx):
    def validate(stage_id: str, result: BaseModel) -> list[str]:
        kind = _kind_of(stage_id)
        data = result.model_dump()
        autofix(kind, data, ctx.pidx, len(ctx.pages))
        return check(kind, data, len(ctx.pages))
    return validate


def _kind_of(stage_id: str) -> str:
    if stage_id.startswith("bolum_"):
        return "chapter"
    return stage_id


def run_stage(ctx: Ctx, stage_id: str, blocks: list[dict], out_path: Path) -> dict:
    """Bir aşamayı çalıştırır (veya kayıtlı sonucu yükler), doğrular, kaydeder."""
    kind = _kind_of(stage_id)
    model_cls = STAGE_MODELS[kind]
    cached = read_json(out_path)
    if cached is not None:
        return cached
    errors: list[str] = []
    data: dict = {}
    for attempt in (1, 2):
        extra = [{"text": prompts.retry_note(errors)}] if errors else []
        result = ctx.backend.run(stage_id, prompts.SYSTEM_PROMPT, blocks + extra, model_cls)
        data = result.model_dump()
        warns = autofix(kind, data, ctx.pidx, len(ctx.pages))
        errors = check(kind, data, len(ctx.pages))
        if warns:
            ctx.warnings.setdefault(stage_id, []).extend(warns)
        if not errors:
            break
        ctx.log.log(f"  ! {stage_id}: kalite kontrolü: {'; '.join(errors)}")
        if isinstance(ctx.backend, AgentBackend):
            break
    if errors:
        ctx.warnings.setdefault(stage_id, []).extend(f"ÇÖZÜLMEDİ: {e}" for e in errors)
    if ctx.warnings.get(stage_id):  # uyarıları hemen kalıcı kaydet (ajan modunda iş yarıda kalabilir)
        wpath = ctx.adir / "kalite_uyarilari.json"
        saved = read_json(wpath, default={}) or {}
        saved[stage_id] = ctx.warnings[stage_id]
        write_json(wpath, saved)
    write_json(out_path, data)
    ctx.log.mark_stage(stage_id, "done")
    return data


# ---------------------------------------------------------------------------
# Yardımcı metinler
# ---------------------------------------------------------------------------


def span_text(ctx: Ctx, start: int, end: int) -> str:
    a, b = ctx.pages[start - 1].ref, ctx.pages[end - 1].ref
    return f"s. {a}" if start == end else f"s. {a}–{b}"


def outline_text(ctx: Ctx) -> str:
    lines = []
    for u in ctx.structure.units:
        flag = "" if u.analyze else "  [analiz dışı: başvuru/ön sayfa]"
        part = f"[{u.part}] " if u.part else ""
        lines.append(f"- {part}{u.display_label}: {u.title} ({span_text(ctx, u.start, u.end)}){flag}")
    return "\n".join(lines)


def _edge_text(ctx: Ctx, unit: Optional[Unit], head: bool, n_chars: int = 900) -> str:
    if unit is None:
        return ""
    text = "\n".join(p.text for p in ctx.pages[unit.start - 1 : unit.end] if p.text)
    text = text.strip()
    return text[:n_chars] if head else text[-n_chars:]


def notes_digest(ctx: Ctx, chapters: dict[str, dict]) -> str:
    parts = []
    for u in ctx.structure.analyzed:
        notes = chapters.get(u.uid)
        if not notes:
            continue
        header = f"##### {u.display_label}: {u.title} ({span_text(ctx, u.start, u.end)})"
        parts.append(header + "\n" + json.dumps(notes, ensure_ascii=False, separators=(",", ":")))
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Aşamalar
# ---------------------------------------------------------------------------


def stage_profile(ctx: Ctx) -> dict:
    skim = page_skim(ctx.pages, lines_per_page=2, max_len=120)
    front, total = [], 0
    for p in ctx.pages:
        if p.method in ("text", "ocr") and total < 24000:
            front.append(f"[[PDF s. {p.pdf_page}]]\n{p.text}")
            total += len(p.text)
    blocks = [{"text": prompts.profile_prompt(ctx.report.get("metadata", {}), skim, "\n\n".join(front))}]
    return run_stage(ctx, "profile", blocks, ctx.adir / "profil.json")


def structure_from_proposal(data: dict, pages: list[PageRecord], previous: Structure) -> Structure:
    units_in = sorted(data["units"], key=lambda u: u["start_pdf_page"])
    units: list[Unit] = []
    total = len(pages)
    n = 0
    for k, u in enumerate(units_in):
        start = u["start_pdf_page"]
        end = units_in[k + 1]["start_pdf_page"] - 1 if k + 1 < len(units_in) else total
        if end < start:
            continue
        number = None
        if u["kind"] == "chapter":
            n += 1
            number = n
        units.append(Unit(len(units) + 1, u["kind"], u["title"].strip(), start, end, number=number,
                          analyze=bool(u["analyze"])))
    for u in units:
        if sum(p.chars for p in pages[u.start - 1 : u.end]) < 300:
            u.analyze = False
    return Structure(units, "llm", "high", data.get("notes", "") + f" (önceki öneri: {previous.source})")


def stage_structure(ctx: Ctx) -> None:
    s = ctx.structure
    is_agent = isinstance(ctx.backend, AgentBackend)
    needed = s.source in ("heuristic", "chunks") if not is_agent else s.confidence == "low"
    if not needed:
        return
    cands = read_json(ctx.work_dir / "heading_candidates.json", default=[]) or []
    cand_text = "\n".join(
        f"PDF {c['pdf_page']} [s.{c.get('label') or '-'}] punto={c['max_size']:.1f} (gövde {c['body_size']:.1f}): "
        f"{' | '.join(c['big_lines'] + c['pattern_lines'])}" for c in cands[:400]
    ) or "(aday yok)"
    blocks = [{"text": prompts.structure_prompt(page_skim(ctx.pages), cand_text, outline_text(ctx))}]
    data = run_stage(ctx, "structure", blocks, ctx.adir / "yapi_onerisi.json")
    new = structure_from_proposal(data, ctx.pages, s)
    if any(u.kind == "chapter" and u.analyze for u in new.units):
        ctx.structure = new
        split_long_units(ctx.structure, ctx.pages, ctx.settings.max_chunk_tokens)
        save_structure(ctx.structure, ctx.work_dir)
        ctx.log.log(f"Yapı yapay zekâ ile doğrulandı: {len(new.chapters)} bölüm")


def _chapter_blocks(ctx: Ctx, unit: Unit, start: int, end: int, part_info: str = "") -> list[dict]:
    analyzed = ctx.structure.analyzed
    idx = analyzed.index(unit)
    prev_u = analyzed[idx - 1] if idx > 0 else None
    next_u = analyzed[idx + 1] if idx + 1 < len(analyzed) else None
    text = page_text_with_markers(ctx.pages, start, end)
    unit_label = unit.display_label if unit.kind == "chapter" else unit.display_label + f" ({unit.title})"
    return [{"text": prompts.chapter_prompt(
        ctx.profile, outline_text(ctx), unit_label, unit.title, span_text(ctx, unit.start, unit.end),
        _edge_text(ctx, prev_u, head=False) if start == unit.start else "",
        _edge_text(ctx, next_u, head=True) if end == unit.end else "",
        text, part_info)}]


def stage_unit(ctx: Ctx, unit: Unit) -> dict:
    out = ctx.adir / "bolumler" / f"{unit.uid}.json"
    if not unit.parts:
        return run_stage(ctx, f"bolum_{unit.uid}", _chapter_blocks(ctx, unit, unit.start, unit.end), out)
    part_notes = []
    for k, (a, b) in enumerate(unit.parts, start=1):
        info = (f"Bu bölüm uzun olduğu için {len(unit.parts)} parçaya bölündü; bu {k}. parça "
                f"({span_text(ctx, a, b)}). Yalnızca bu parçayı analiz et.")
        part_notes.append(run_stage(ctx, f"bolum_{unit.uid}_p{k}", _chapter_blocks(ctx, unit, a, b, info),
                                    ctx.adir / "bolumler" / f"{unit.uid}_p{k}.json"))
    blocks = [{"text": prompts.merge_prompt(ctx.profile, unit.display_label, unit.title,
                                            span_text(ctx, unit.start, unit.end),
                                            json.dumps(part_notes, ensure_ascii=False, indent=0))}]
    return run_stage(ctx, f"bolum_{unit.uid}", blocks, out)


def stage_chapters(ctx: Ctx) -> dict[str, dict]:
    units = ctx.structure.analyzed
    results: dict[str, dict] = {}
    pending: list[StagePending] = []
    total = len(units)
    if isinstance(ctx.backend, AgentBackend):
        for i, u in enumerate(units, start=1):
            try:
                results[u.uid] = stage_unit(ctx, u)
            except StagePending as p:
                pending.append(p)
            ctx.log.update("bolumler", 0.2 + 0.5 * i / total, f"Bölüm {i}/{total}")
        if pending:
            raise AgentWorkPending("bolumler", pending)
        return results
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, ctx.settings.parallel_requests)) as pool:
        futures = {pool.submit(stage_unit, ctx, u): u for u in units}
        for fut in as_completed(futures):
            u = futures[fut]
            results[u.uid] = fut.result()
            done += 1
            ctx.log.update("bolumler", 0.2 + 0.5 * done / total, f"Bölüm notları: {done}/{total} ({u.title})")
    return results


def stage_synthesis(ctx: Ctx, chapters: dict[str, dict]) -> dict[str, dict]:
    context = prompts.synthesis_context(
        {k: ctx.profile.get(k) for k in ("title", "title_tr", "author", "translator", "genre", "field",
                                          "book_language", "era_context")},
        ctx.report, outline_text(ctx), notes_digest(ctx, chapters))
    files = {"core": "cekirdek.json", "analysis": "derin_analiz.json", "final": "son_notlar.json", "quiz": "test.json"}

    def one(kind: str) -> dict:
        blocks = [{"text": context, "cache": True}, {"text": prompts.STAGE_TASKS[kind]}]
        return run_stage(ctx, kind, blocks, ctx.adir / files[kind])

    out: dict[str, dict] = {}
    pending: list[StagePending] = []
    if isinstance(ctx.backend, AgentBackend):
        for kind in files:
            try:
                out[kind] = one(kind)
            except StagePending as p:
                pending.append(p)
        if pending:
            raise AgentWorkPending("sentez", pending)
        return out
    # ilk istek önbelleği yazar; kalan üçü önbellekten okur
    ctx.log.update("sentez", 0.75, "Kitap geneli sentez: genel bakış ve kavramlar")
    out["core"] = one("core")
    ctx.log.update("sentez", 0.82, "Derin analiz, dersler, son notlar ve test")
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {pool.submit(one, k): k for k in ("analysis", "final", "quiz")}
        for fut in as_completed(futs):
            out[futs[fut]] = fut.result()
    return out


# ---------------------------------------------------------------------------
# Ana giriş
# ---------------------------------------------------------------------------


def run_analysis(ctx: Ctx) -> dict:
    if isinstance(ctx.backend, AgentBackend):
        ctx.backend.validator = _validator_for(ctx)

    ctx.log.update("profil", 0.16, "Kitap profili çıkarılıyor")
    try:
        ctx.profile = stage_profile(ctx)
        stage_structure(ctx)
    except StagePending as p:
        raise AgentWorkPending("profil_yapi", [p])
    ctx.log.log(f"Kitap: {ctx.profile.get('title')} — {ctx.profile.get('author')} | "
                f"{len(ctx.structure.analyzed)} birim analiz edilecek")

    chapters = stage_chapters(ctx)
    synthesis = stage_synthesis(ctx, chapters)

    data = {
        "profile": ctx.profile,
        "structure": ctx.structure.to_dict(),
        "extraction": ctx.report,
        "chapters": chapters,
        **synthesis,
        "quality_warnings": ctx.warnings,
        "settings": ctx.settings.describe(),
    }
    old_warn = read_json(ctx.adir / "kalite_uyarilari.json", default={}) or {}
    old_warn.update(ctx.warnings)
    data["quality_warnings"] = old_warn
    write_json(ctx.adir / "kalite_uyarilari.json", old_warn)
    write_json(ctx.adir / "rehber_verisi.json", data)
    return data
