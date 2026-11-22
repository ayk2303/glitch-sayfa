"""Ortak yardımcılar: JSON G/Ç, ilerleme kaydı, günlük, metin araçları."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

ProgressCallback = Callable[[str, float, str], None]  # (aşama, oran 0..1, mesaj)

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def slugify(text: str, max_len: int = 60) -> str:
    text = (text or "kitap").translate(_TR_MAP)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    return (text[:max_len].rstrip("_") or "kitap")


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path: Path, data: Any) -> None:
    """Atomik JSON yazımı (yarıda kalan iş dosyaları bozmasın diye)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def estimate_tokens(text: str) -> int:
    """Kaba token tahmini (Latin alfabeli metinler için ~3.6 karakter/token)."""
    return int(len(text) / 3.6) + 1


def word_count(text: str) -> int:
    return len(re.findall(r"\w+", text or "", flags=re.UNICODE))


class JobLog:
    """İş klasöründe ilerleme (progress.json) ve günlük (log.txt) tutar."""

    def __init__(self, work_dir: Path, callback: Optional[ProgressCallback] = None):
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.progress_path = self.work_dir / "progress.json"
        self.log_path = self.work_dir / "log.txt"
        self.callback = callback
        self._lock = threading.Lock()
        self.state = read_json(self.progress_path, default=None) or {
            "created": datetime.now().isoformat(timespec="seconds"),
            "stages": {},
            "current": None,
            "fraction": 0.0,
            "message": "",
            "status": "running",
        }

    def log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {message}"
        print(line, flush=True)
        with self._lock:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def update(self, stage: str, fraction: float, message: str = "") -> None:
        with self._lock:
            self.state["current"] = stage
            self.state["fraction"] = round(max(0.0, min(1.0, fraction)), 4)
            self.state["message"] = message
            self.state["updated"] = datetime.now().isoformat(timespec="seconds")
            write_json(self.progress_path, self.state)
        if self.callback:
            self.callback(stage, fraction, message)

    def mark_stage(self, stage: str, status: str, **extra: Any) -> None:
        with self._lock:
            entry = self.state["stages"].setdefault(stage, {})
            entry.update({"status": status, "time": datetime.now().isoformat(timespec="seconds")})
            entry.update(extra)
            write_json(self.progress_path, self.state)

    def stage_done(self, stage: str) -> bool:
        return self.state["stages"].get(stage, {}).get("status") == "done"

    def finish(self, status: str, message: str = "") -> None:
        with self._lock:
            self.state["status"] = status
            self.state["message"] = message
            self.state["fraction"] = 1.0 if status == "done" else self.state.get("fraction", 0)
            self.state["finished"] = datetime.now().isoformat(timespec="seconds")
            write_json(self.progress_path, self.state)
        if self.callback:
            self.callback("bitti" if status == "done" else status, 1.0, message)


class Timer:
    def __init__(self) -> None:
        self.start = time.time()

    def elapsed(self) -> str:
        sec = int(time.time() - self.start)
        return f"{sec // 60} dk {sec % 60} sn"
