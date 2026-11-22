"""Ayarlar ve sabitler."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORK_ROOT = PROJECT_ROOT / "calisma"
DEFAULT_OUTPUT_NAME = "Book_Reading_Companion_TR.pdf"


@dataclass
class Settings:
    """Tek bir rehber üretim işinin ayarları."""

    # --- Analiz motoru -------------------------------------------------
    # "api"   : Claude API ile tamamen otomatik (ANTHROPIC_API_KEY gerekir)
    # "agent" : API anahtarı olmadan; görev dosyaları yazılır, bir yapay zekâ
    #           ajanı (ör. Claude Code) veya bir kişi yanıt JSON'larını doldurur.
    backend: str = "api"
    model: str = "claude-opus-5-5"
    effort: str = "high"  # low | medium | high | xhigh | max
    use_fallbacks: bool = True  # sunucu tarafı ret yedeği (beta)
    max_output_tokens: int = 64000
    parallel_requests: int = 4

    # --- Metin çıkarma / OCR --------------------------------------------
    ocr_lang: str = "auto"  # "auto" -> kitap diline göre (tur, eng, tur+eng)
    ocr_dpi: int = 300
    min_chars_per_page: int = 40  # bunun altı "metinsiz" sayılır ve OCR denenir

    # --- Bölümleme -------------------------------------------------------
    # Tek bir istekte analiz edilecek en fazla metin (yaklaşık token).
    # Daha uzun bölümler sayfa sınırlarından parçalara ayrılıp birleştirilir.
    max_chunk_tokens: int = 45000
    fallback_chunk_pages: int = 20  # bölüm bulunamazsa sabit parça uzunluğu

    # --- Çıktı -----------------------------------------------------------
    work_root: Path = field(default_factory=lambda: DEFAULT_WORK_ROOT)
    output_name: str = DEFAULT_OUTPUT_NAME

    def describe(self) -> dict:
        return {
            "backend": self.backend,
            "model": self.model if self.backend == "api" else "(ajan modu)",
            "effort": self.effort,
            "ocr_lang": self.ocr_lang,
            "max_chunk_tokens": self.max_chunk_tokens,
        }
