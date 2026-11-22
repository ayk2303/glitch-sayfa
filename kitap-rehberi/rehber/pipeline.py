"""Uçtan uca iş akışı: PDF → metin → yapı → analiz → Markdown → PDF → doğrulama."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .analyze import AgentWorkPending, Ctx, run_analysis
from .config import Settings
from .export import to_markdown
from .extract import extract_pdf, load_pages
from .llm import make_backend
from .structure import detect_structure, load_structure, save_structure, split_long_units
from .utils import (JobLog, ProgressCallback, Timer, estimate_tokens, file_sha256, read_json, slugify,
                    write_json)
from .verify import verify_pdf


@dataclass
class PipelineResult:
    status: str  # done | pending | error
    work_dir: Path
    message: str = ""
    output_pdf: Optional[Path] = None
    summary: dict = field(default_factory=dict)
    pending_requests: list[str] = field(default_factory=list)


def job_dir_for(pdf_path: Path, settings: Settings) -> Path:
    """İş klasörü adı = dosya adı + içerik özetinin ilk 8 hanesi.

    Aynı PDF yeniden verildiğinde kaldığı yerden devam edilir; aynı adlı farklı
    bir PDF ise ayrı bir klasöre gider (eski sonuçlar karışmaz).
    """
    return Path(settings.work_root) / f"{slugify(Path(pdf_path).stem)}_{file_sha256(pdf_path)[:8]}"


def prepare(pdf_path: Path, work_dir: Path, settings: Settings, log: JobLog):
    """Metin çıkarma + yapı tespiti (kayıtlıysa yeniden kullanır)."""
    report = read_json(work_dir / "extraction_report.json")
    if report is not None and Path(pdf_path).exists() and Path(pdf_path).resolve() != (work_dir / "kaynak.pdf").resolve():
        if report.get("sha256") != file_sha256(pdf_path):
            raise ValueError(f"{work_dir} klasörü başka bir PDF'e ait; farklı bir iş klasörü kullanın.")
    if report is None or not (work_dir / "pages.json").exists():
        log.update("metin", 0.01, "Metin çıkarılıyor")
        report = extract_pdf(pdf_path, work_dir, settings, log)
        log.mark_stage("extraction", "done")
    pages = load_pages(work_dir)

    structure = load_structure(work_dir)
    if structure is None or (work_dir / "structure_override.json").exists():
        structure = detect_structure(work_dir / "kaynak.pdf", pages, work_dir, settings.fallback_chunk_pages)
        split_long_units(structure, pages, settings.max_chunk_tokens)
        save_structure(structure, work_dir)
        log.log(f"Bölüm yapısı ({structure.source}, güven: {structure.confidence}): "
                f"{len(structure.chapters)} bölüm, {len(structure.analyzed)} analiz birimi")
    return report, pages, structure


def estimate(pdf_path: Path, settings: Settings) -> dict:
    """API'ye istek göndermeden yaklaşık token ve maliyet tahmini."""
    from .llm import PRICES

    work_dir = job_dir_for(pdf_path, settings)
    log = JobLog(work_dir)
    report, pages, structure = prepare(pdf_path, work_dir, settings, log)
    text_tokens = sum(estimate_tokens(p.text) for p in pages)
    n_units = len(structure.analyzed) + sum(max(0, len(u.parts)) for u in structure.analyzed)
    notes_tokens = n_units * 5500
    # sentezde bölüm notları 4 istekte ortak: 1 önbellek yazımı (1,25x) + 3 önbellek okuması (~0,05x)
    est_in = text_tokens + n_units * 3000 + int(notes_tokens * 1.4) + 20000
    est_out = notes_tokens + 4 * 14000 + n_units * 6000  # düşünme (thinking) dahil kaba pay
    price = PRICES.get(settings.model, (4.0, 20.0, 0.2, 5.0))
    cost = (est_in * price[0] + est_out * price[1]) / 1_000_000
    return {
        "work_dir": str(work_dir), "pages": report["total_pages"], "units": len(structure.analyzed),
        "requests": n_units + 6, "input_tokens": est_in, "output_tokens": est_out,
        "approx_cost_usd": round(cost, 2), "model": settings.model,
    }


def run_pipeline(pdf_path: Optional[Path], settings: Settings, work_dir: Optional[Path] = None,
                 callback: Optional[ProgressCallback] = None, render_only: bool = False) -> PipelineResult:
    timer = Timer()
    if work_dir is None:
        if pdf_path is None:
            raise ValueError("PDF yolu veya iş klasörü gerekli")
        work_dir = job_dir_for(pdf_path, settings)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    log = JobLog(work_dir, callback)
    log.state["status"] = "running"
    if pdf_path is None:
        pdf_path = work_dir / "kaynak.pdf"
    log.log(f"İş klasörü: {work_dir}")

    try:
        report, pages, structure = prepare(Path(pdf_path), work_dir, settings, log)

        data_path = work_dir / "analiz" / "rehber_verisi.json"
        if render_only and data_path.exists():
            data = read_json(data_path)
        else:
            backend = make_backend(settings, work_dir, log)
            ctx = Ctx(work_dir, settings, log, backend, pages, report, structure)
            data = run_analysis(ctx)
            data["page_labels"] = [p.label for p in pages]
            write_json(data_path, data)

        # Markdown
        (work_dir / "rehber.md").write_text(to_markdown(data), encoding="utf-8")

        # PDF
        log.update("pdf", 0.92, "PDF tasarımı oluşturuluyor")
        from .render import build_pdf

        out_pdf = work_dir / settings.output_name
        n_pages = build_pdf(data, out_pdf)
        log.log(f"PDF üretildi: {out_pdf} ({n_pages} sayfa)")

        # doğrulama
        log.update("dogrulama", 0.97, "PDF doğrulanıyor")
        vrep = verify_pdf(out_pdf, data, work_dir / "onizleme")
        write_json(work_dir / "dogrulama_raporu.json", vrep)
        if vrep["ok"]:
            log.log("Doğrulama: tüm kontroller geçti")
        else:
            for p in vrep["problems"]:
                log.log(f"Doğrulama sorunu: {p}")

        summary = {
            "kitap": data.get("profile", {}).get("title"),
            "yazar": data.get("profile", {}).get("author"),
            "kaynak_sayfa": report["total_pages"],
            "okunabilen_sayfa": report["readable_pages"],
            "ocr_sayfalari": report["ocr_pages"],
            "okunamayan_sayfalar": report["unreadable_pages"],
            "bos_sayfalar": report["empty_pages"],
            "analiz_edilen_birim": len(data.get("chapters", {})),
            "bolum_sayisi": len([u for u in data["structure"]["units"] if u["kind"] == "chapter" and u["analyze"]]),
            "rehber_sayfa": vrep.get("pages"),
            "dogrulama": "geçti" if vrep["ok"] else "sorunlar var",
            "sure": timer.elapsed(),
            "cikti": str(out_pdf),
        }
        usage = work_dir / "usage.jsonl"
        if usage.exists():
            import json

            rows = [json.loads(l) for l in usage.read_text(encoding="utf-8").splitlines() if l.strip()]
            summary["api_maliyeti_usd"] = round(sum(r.get("cost_usd", 0) for r in rows), 2)
        write_json(work_dir / "ozet.json", summary)
        tasks = work_dir / "ajan" / "GOREVLER.md"
        if tasks.exists():
            tasks.write_text("# Ajan görevleri\n\nTüm aşamalar tamamlandı; bekleyen görev yok.\n", encoding="utf-8")
        log.finish("done", f"Rehber hazır: {out_pdf.name} ({n_pages} sayfa)")
        return PipelineResult("done", work_dir, "Rehber hazır", out_pdf, summary)

    except AgentWorkPending as pend:
        reqs = [str(p.request_path.relative_to(work_dir)) for p in pend.pending]
        lines = [
            "# Bekleyen ajan görevleri", "",
            f"Aşama: **{pend.phase}** — {len(reqs)} görev.", "",
            "Her görev için `ajan/istekler/<ad>.md` dosyasını okuyun ve yanıtı şemaya uygun JSON olarak",
            "`ajan/yanitlar/<ad>.json` dosyasına yazın. Sonra aynı komutu yeniden çalıştırın.", "",
        ] + [f"- [ ] `{r}`" for r in reqs]
        (work_dir / "ajan" / "GOREVLER.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        msg = f"Ajan modu: '{pend.phase}' aşamasında {len(reqs)} görev bekliyor (ajan/GOREVLER.md)"
        log.finish("pending", msg)
        return PipelineResult("pending", work_dir, msg, pending_requests=reqs)
    except Exception as exc:
        log.log(f"HATA: {exc.__class__.__name__}: {exc}")
        log.finish("error", str(exc))
        raise


def copy_output(result: PipelineResult, dest_dir: Path) -> Optional[Path]:
    if result.output_pdf and result.output_pdf.exists():
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / result.output_pdf.name
        shutil.copy2(result.output_pdf, target)
        return target
    return None
