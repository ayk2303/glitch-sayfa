"""Komut satırı arayüzü.

Örnekler:
  python -m rehber kitap.pdf                      # Claude API ile tam otomatik
  python -m rehber kitap.pdf --motor ajan         # API anahtarı olmadan (ajan modu)
  python -m rehber kitap.pdf --tahmin             # yalnızca maliyet/istek tahmini
  python -m rehber --is calisma/Kitap_Adi --sadece-pdf   # analizden PDF'i yeniden çiz
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import DEFAULT_OUTPUT_NAME, DEFAULT_WORK_ROOT, Settings
from .pipeline import copy_output, estimate, run_pipeline


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rehber", description="Kitap PDF'inden Türkçe okuma rehberi üretir.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("pdf", nargs="?", help="Kitap PDF dosyası")
    ap.add_argument("--is", dest="job", help="Var olan iş klasörü (kaldığı yerden devam / yeniden çizim)")
    ap.add_argument("--motor", choices=["api", "ajan"], default=None,
                    help="api: Claude API (ANTHROPIC_API_KEY); ajan: API anahtarsız görev dosyaları. "
                         "Varsayılan: anahtar varsa api, yoksa ajan")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--efor", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--paralel", type=int, default=4, help="Eşzamanlı API isteği sayısı")
    ap.add_argument("--ocr-dil", default="auto", help="Tesseract dil kodu (ör. tur, eng, tur+eng)")
    ap.add_argument("--parca-token", type=int, default=45000, help="Tek istekteki en fazla bölüm metni (token)")
    ap.add_argument("--calisma", default=str(DEFAULT_WORK_ROOT), help="İş klasörlerinin kökü")
    ap.add_argument("--cikti", default=None, help="PDF'in ayrıca kopyalanacağı klasör")
    ap.add_argument("--ad", default=DEFAULT_OUTPUT_NAME, help="Çıktı PDF dosya adı")
    ap.add_argument("--yedeksiz", action="store_true", help="Sunucu tarafı ret yedeğini (beta) kapat")
    ap.add_argument("--tahmin", action="store_true", help="Yalnızca istek/maliyet tahmini yap")
    ap.add_argument("--sadece-pdf", action="store_true", help="Kayıtlı analizden yalnızca PDF'i yeniden üret")
    a = ap.parse_args(argv)

    if not a.pdf and not a.job:
        ap.error("bir PDF dosyası veya --is klasörü verin")
    backend = a.motor
    if backend is None:
        backend = "api" if (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")) else "ajan"
    settings = Settings(
        backend="agent" if backend == "ajan" else "api", model=a.model, effort=a.efor,
        parallel_requests=a.paralel, ocr_lang=a.ocr_dil, max_chunk_tokens=a.parca_token,
        work_root=Path(a.calisma), output_name=a.ad, use_fallbacks=not a.yedeksiz,
    )
    pdf = Path(a.pdf) if a.pdf else None
    if pdf and not pdf.exists():
        print(f"Dosya bulunamadı: {pdf}", file=sys.stderr)
        return 2

    if a.tahmin:
        print(json.dumps(estimate(pdf, settings), ensure_ascii=False, indent=2))
        return 0

    result = run_pipeline(pdf, settings, work_dir=Path(a.job) if a.job else None, render_only=a.sadece_pdf)
    print()
    print(result.message)
    if result.status == "pending":
        print(f"Görev listesi: {result.work_dir / 'ajan' / 'GOREVLER.md'}")
        return 3
    if result.status == "done":
        print(json.dumps(result.summary, ensure_ascii=False, indent=2))
        if a.cikti:
            print(f"Kopyalandı: {copy_output(result, Path(a.cikti))}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
