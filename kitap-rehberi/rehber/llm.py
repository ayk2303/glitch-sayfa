"""Analiz motorları.

* :class:`ClaudeBackend` — Anthropic Claude API (tam otomatik). ``ANTHROPIC_API_KEY``
  ortam değişkeni (veya ``ant auth login`` profili) gerekir.
* :class:`AgentBackend` — API anahtarı olmadan çalışma. Her aşama için
  ``ajan/istekler/<aşama>.md`` görev dosyası yazılır; bir yapay zekâ ajanı
  (ör. Claude Code) veya bir kişi ``ajan/yanitlar/<aşama>.json`` dosyasını şemaya
  uygun doldurur, ardından araç yeniden çalıştırılır.

Her iki motor da aynı arayüzü sunar: ``run(stage_id, system, blocks, model_cls)``.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ValidationError

from .config import Settings
from .schemas import strict_schema
from .utils import JobLog, write_json

# 1M token başına ABD doları (giriş, çıkış, önbellek okuma, önbellek yazma)
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),
}


class StagePending(Exception):
    """Ajan modunda: bu aşamanın yanıtı henüz yazılmadı."""

    def __init__(self, stage_id: str, request_path: Path):
        super().__init__(stage_id)
        self.stage_id = stage_id
        self.request_path = request_path


class LLMError(RuntimeError):
    pass


class RefusalError(LLMError):
    """Model isteği güvenlik gerekçesiyle reddetti (yeniden denemek anlamsız)."""


def _parse_json_text(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(0))


# ---------------------------------------------------------------------------
# Claude API
# ---------------------------------------------------------------------------


class ClaudeBackend:
    name = "api"

    def __init__(self, settings: Settings, work_dir: Path, log: JobLog):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError("'anthropic' paketi kurulu değil: pip install anthropic") from exc
        self.anthropic = anthropic
        self.settings = settings
        self.log = log
        self.usage_path = Path(work_dir) / "usage.jsonl"
        self._lock = threading.Lock()
        self.client = anthropic.Anthropic(max_retries=4, timeout=1800.0)
        self.totals = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "cost_usd": 0.0}

    # -- kullanım/maliyet kaydı ----------------------------------------
    def _record(self, stage_id: str, msg) -> None:
        u = msg.usage
        row = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "stage": stage_id,
            "model": getattr(msg, "model", self.settings.model),
            "input": getattr(u, "input_tokens", 0) or 0,
            "output": getattr(u, "output_tokens", 0) or 0,
            "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
            "stop_reason": msg.stop_reason,
        }
        price = PRICES.get(self.settings.model)
        if price:
            row["cost_usd"] = round(
                (row["input"] * price[0] + row["output"] * price[1] + row["cache_read"] * price[2]
                 + row["cache_write"] * price[3]) / 1_000_000, 4)
        with self._lock:
            for k in ("input", "output", "cache_read", "cache_write"):
                self.totals[k] += row[k]
            self.totals["cost_usd"] = round(self.totals["cost_usd"] + row.get("cost_usd", 0.0), 4)
            with self.usage_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    # -- tek istek -------------------------------------------------------
    def _request(self, stage_id: str, system: str, blocks: list[dict], model_cls: type[BaseModel],
                 use_format: bool) -> BaseModel:
        anthropic = self.anthropic
        content = []
        for b in blocks:
            block = {"type": "text", "text": b["text"]}
            if b.get("cache"):
                block["cache_control"] = {"type": "ephemeral"}
            content.append(block)
        output_config: dict = {"effort": self.settings.effort}
        if use_format:
            output_config["format"] = {"type": "json_schema", "schema": strict_schema(model_cls)}
        else:
            content.append({"type": "text", "text": "Yanıtı YALNIZCA şu JSON şemasına uyan tek bir JSON nesnesi "
                            "olarak ver, başka metin ekleme:\n" + json.dumps(strict_schema(model_cls), ensure_ascii=False)})
        params = dict(
            model=self.settings.model,
            max_tokens=self.settings.max_output_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": content}],
            thinking={"type": "adaptive"},
            output_config=output_config,
        )
        if self.settings.use_fallbacks:
            stream_ctx = self.client.beta.messages.stream(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
        else:
            stream_ctx = self.client.messages.stream(**params)
        with stream_ctx as stream:
            msg = stream.get_final_message()
        self._record(stage_id, msg)

        if msg.stop_reason == "refusal":
            details = getattr(msg, "stop_details", None)
            raise RefusalError(f"{stage_id}: model isteği reddetti ({getattr(details, 'category', None)})")
        if msg.stop_reason == "max_tokens":
            raise LLMError(f"{stage_id}: yanıt çıktı sınırına takıldı (max_tokens)")
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            return model_cls.model_validate(_parse_json_text(text))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMError(f"{stage_id}: yanıt şemaya uymuyor: {str(exc)[:400]}") from exc

    def run(self, stage_id: str, system: str, blocks: list[dict], model_cls: type[BaseModel]) -> BaseModel:
        anthropic = self.anthropic
        use_format = True
        last_exc: Optional[Exception] = None
        for attempt in range(1, 4):
            t0 = time.time()
            try:
                result = self._request(stage_id, system, blocks, model_cls, use_format)
                self.log.log(f"  ✓ {stage_id} ({int(time.time() - t0)} sn)")
                return result
            except anthropic.AuthenticationError as exc:
                raise LLMError(
                    "Claude API kimlik doğrulaması başarısız. ANTHROPIC_API_KEY ortam değişkenini ayarlayın "
                    "veya API anahtarı olmadan çalışmak için --motor ajan kullanın.") from exc
            except anthropic.BadRequestError as exc:
                msg = str(exc)
                if use_format and ("schema" in msg.lower() or "output_config" in msg.lower()):
                    self.log.log(f"  ! {stage_id}: şema kısıtı reddedildi, serbest JSON moduna geçiliyor")
                    use_format = False
                    last_exc = exc
                    continue
                raise LLMError(f"{stage_id}: geçersiz istek: {msg[:500]}") from exc
            except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as exc:
                last_exc = exc
                wait = 20 * attempt
                self.log.log(f"  ! {stage_id}: geçici hata ({exc.__class__.__name__}), {wait} sn sonra tekrar")
                time.sleep(wait)
            except RefusalError:
                raise
            except LLMError as exc:
                last_exc = exc
                self.log.log(f"  ! {exc} — yeniden deneniyor ({attempt}/3)")
        raise LLMError(f"{stage_id}: 3 denemede başarısız: {last_exc}")


# ---------------------------------------------------------------------------
# Ajan modu (API anahtarı olmadan)
# ---------------------------------------------------------------------------

AGENT_README = """\
# Ajan görevleri

Bu klasör, rehberin API anahtarı olmadan (ajan modunda) üretilmesi içindir.

* `istekler/<aşama>.md` — her aşamanın tam görevi: sistem talimatı, kitap metni/notları ve
  doldurulacak JSON şeması.
* `yanitlar/<aşama>.json` — görevin yanıtı buraya, şemaya birebir uyan JSON olarak yazılır.
* `hatalar/<aşama>.txt` — yanıt doğrulamadan geçemezse sorunlar burada listelenir.

Tüm yanıtlar yazıldıktan sonra aynı komut yeniden çalıştırılır; araç yanıtları doğrular,
eksik aşamaları listeler veya PDF'i üretir. Aşamalar sırayla açılır: önce profil ve yapı,
sonra bölümler, en son kitap geneli sentez ve test.
"""


class AgentBackend:
    name = "agent"

    def __init__(self, settings: Settings, work_dir: Path, log: JobLog):
        self.settings = settings
        self.log = log
        self.root = Path(work_dir) / "ajan"
        self.req_dir = self.root / "istekler"
        self.resp_dir = self.root / "yanitlar"
        self.err_dir = self.root / "hatalar"
        for d in (self.req_dir, self.resp_dir, self.err_dir):
            d.mkdir(parents=True, exist_ok=True)
        (self.root / "README.md").write_text(AGENT_README, encoding="utf-8")
        self.validator = None  # pipeline tarafından atanır: (stage_id, model) -> list[str]

    def run(self, stage_id: str, system: str, blocks: list[dict], model_cls: type[BaseModel]) -> BaseModel:
        resp = self.resp_dir / f"{stage_id}.json"
        req = self.req_dir / f"{stage_id}.md"
        err = self.err_dir / f"{stage_id}.txt"
        if resp.exists():
            try:
                result = model_cls.model_validate(_parse_json_text(resp.read_text(encoding="utf-8")))
                problems = self.validator(stage_id, result) if self.validator else []
                if not problems:
                    err.unlink(missing_ok=True)
                    return result
            except (json.JSONDecodeError, ValidationError) as exc:
                problems = [f"JSON/şema hatası: {str(exc)[:1500]}"]
            err.write_text("\n".join(problems), encoding="utf-8")
            self.log.log(f"  ! {stage_id}: yanıt doğrulanamadı ({len(problems)} sorun) -> {err.name}")
        body = [
            f"# Görev: `{stage_id}`\n",
            f"Yanıt dosyası: `ajan/yanitlar/{stage_id}.json` (yalnızca JSON, şemaya birebir uygun).\n",
            "## Sistem talimatı\n", system, "\n## Görev ve girdi\n",
        ]
        body += [b["text"] for b in blocks]
        body += ["\n## JSON şeması\n```json\n" + json.dumps(strict_schema(model_cls), ensure_ascii=False, indent=1) + "\n```\n"]
        if err.exists():
            body += ["\n## Önceki yanıttaki sorunlar\n", err.read_text(encoding="utf-8")]
        req.write_text("\n".join(body), encoding="utf-8")
        raise StagePending(stage_id, req)


def make_backend(settings: Settings, work_dir: Path, log: JobLog):
    if settings.backend == "agent":
        return AgentBackend(settings, work_dir, log)
    return ClaudeBackend(settings, work_dir, log)


def save_stage(path: Path, result: BaseModel) -> None:
    write_json(path, result.model_dump())
