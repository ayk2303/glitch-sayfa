"""Uçtan uca ve birim testleri.

Çalıştırma (kitap-rehberi klasöründe):  python -m pytest -q
Örnek kitap: ornek/Sun_Tzu_The_Art_of_War.pdf (2 sayfası taranmış görüntü)
Örnek analiz: ornek/Sun_Tzu_The_Art_of_War/ajan/yanitlar/*.json
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from rehber.config import Settings
from rehber.extract import load_pages
from rehber.quality import PageIndex, autofix, check
from rehber.schemas import STAGE_MODELS, strict_schema

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PDF = ROOT / "ornek" / "Sun_Tzu_The_Art_of_War.pdf"
SAMPLE_JOB = ROOT / "ornek" / "Sun_Tzu_The_Art_of_War"
ANSWERS = SAMPLE_JOB / "ajan" / "yanitlar"
HAS_TESSERACT = shutil.which("tesseract") is not None


# ---------------------------------------------------------------------------
# Birim testleri
# ---------------------------------------------------------------------------


def test_strict_schema_keeps_field_names_and_is_strict():
    s = strict_schema(STAGE_MODELS["profile"])
    assert "title" in s["properties"] and "title" in s["required"]
    assert s["additionalProperties"] is False
    chapter = strict_schema(STAGE_MODELS["chapter"])
    for d in chapter["$defs"].values():
        assert d["additionalProperties"] is False
        assert set(d["required"]) == set(d["properties"])


def test_page_index_normalizes_and_rejects_missing_pages():
    pages = [SimpleNamespace(label=l) for l in (None, None, "iii", "iv")] + \
            [SimpleNamespace(label=str(n)) for n in range(1, 46)]
    pidx = PageIndex(pages)  # type: ignore[arg-type]
    assert pidx.normalize("s. 12-14, 20") == ("12–14, 20", [])
    assert pidx.normalize("12-14, 20")[0] == "12–14, 20"
    norm, bad = pidx.normalize("44, 99, PDF 2, iv")
    assert norm == "44, PDF 2, iv" and bad == ["99"]


def test_quality_rules_on_quiz_counts():
    q = json.loads((ANSWERS / "quiz.json").read_text(encoding="utf-8"))
    assert check("quiz", q) == []
    broken = dict(q, multiple_choice=q["multiple_choice"][:14])
    assert any("15" in e for e in check("quiz", broken))


def test_autofix_removes_long_quotes_and_bad_refs():
    pages = [SimpleNamespace(label=str(n)) for n in range(1, 46)]
    pidx = PageIndex(pages)  # type: ignore[arg-type]
    data = {"short_quotes": [{"text": " ".join(["kelime"] * 20), "translation": "", "pages": "3"}],
            "summary_paragraphs": ["Bir iddia (s. 7) ve uydurma bir referans (s. 400)."]}
    warns = autofix("chapter", data, pidx)
    assert data["short_quotes"] == []
    assert "(s. 7)" in data["summary_paragraphs"][0] and "400" not in data["summary_paragraphs"][0]
    assert len(warns) == 2


# ---------------------------------------------------------------------------
# Metin çıkarma ve yapı
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def extracted(tmp_path_factory):
    from rehber.extract import extract_pdf
    from rehber.utils import JobLog

    wd = tmp_path_factory.mktemp("cikarma")
    report = extract_pdf(SAMPLE_PDF, wd, Settings(), JobLog(wd))
    return wd, report


def test_extraction_reads_every_page(extracted):
    wd, report = extracted
    assert report["total_pages"] == 49
    assert report["label_source"] == "detected" and report["first_labeled_page"] == 5
    assert report["empty_pages"] == [3]
    if HAS_TESSERACT:
        assert report["ocr_pages"] == [10, 24] and report["unreadable_pages"] == []
        pages = load_pages(wd)
        assert "using the conquered foe" in pages[9].text  # taranmış sayfa OCR ile okundu
    else:
        assert report["unreadable_pages"] == [10, 24]


def test_structure_detects_13_chapters(extracted):
    from rehber.structure import detect_structure

    wd, _ = extracted
    s = detect_structure(wd / "kaynak.pdf", load_pages(wd), wd, 20)
    titles = [u.title for u in s.chapters]
    assert len(titles) == 13 and titles[0] == "Laying Plans" and titles[-1] == "The Use Of Spies"


# ---------------------------------------------------------------------------
# PDF üretimi ve doğrulama
# ---------------------------------------------------------------------------


def test_render_and_verify_sample(tmp_path):
    from rehber.render import build_pdf
    from rehber.verify import verify_pdf

    data = json.loads((SAMPLE_JOB / "analiz" / "rehber_verisi.json").read_text(encoding="utf-8"))
    out = tmp_path / "rehber.pdf"
    n = build_pdf(data, out)
    rep = verify_pdf(out, data)
    assert n > 40 and rep["ok"], rep["problems"]
    assert all(("Caladea" in f or "Carlito" in f) for f in rep["fonts"])


# ---------------------------------------------------------------------------
# Claude API motoru (sahte istemciyle, ağ olmadan)
# ---------------------------------------------------------------------------


class _FakeStream:
    def __init__(self, text: str):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        usage = SimpleNamespace(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0,
                                cache_creation_input_tokens=0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], stop_reason="end_turn",
                               usage=usage, model="claude-opus-5-5")


class _FakeMessages:
    """İstemi okuyup hangi aşama olduğunu anlar ve örnek yanıtı döndürür."""

    def __init__(self, title_to_uid: dict[str, str], calls: list, structure_json: str):
        self.title_to_uid = title_to_uid
        self.calls = calls
        self.structure_json = structure_json

    def stream(self, **params):
        self.calls.append(params)
        assert params["model"] == "claude-opus-5-5"
        assert params["thinking"] == {"type": "adaptive"}
        assert params["output_config"]["format"]["type"] == "json_schema"
        text = "\n".join(b["text"] for b in params["messages"][0]["content"])
        if "StructureProposal şemasını" in text:
            return _FakeStream(self.structure_json)
        if "BookProfile şemasını" in text:
            name = "profile"
        elif "BookCore şemasını" in text:
            name = "core"
        elif "BookAnalysis şemasını" in text:
            name = "analysis"
        elif "FinalNotes şemasını" in text:
            name = "final"
        elif "Quiz şemasını" in text:
            name = "quiz"
        else:
            title = re.search(r'ŞU AN ANALİZ EDİLEN: .*? — "(.+?)"', text).group(1)
            name = f"bolum_{self.title_to_uid[title]}"
        return _FakeStream((ANSWERS / f"{name}.json").read_text(encoding="utf-8"))


def test_api_backend_full_pipeline_with_fake_client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    from rehber import llm
    from rehber.pipeline import run_pipeline
    from rehber.structure import Structure

    structure = Structure.from_dict(json.loads((SAMPLE_JOB / "structure.json").read_text(encoding="utf-8")))
    title_to_uid = {u.title: u.uid for u in structure.units}
    proposal = json.dumps({"notes": "test", "units": [
        {"kind": u.kind, "title": u.title, "start_pdf_page": u.start, "analyze": u.analyze} for u in structure.units]})
    calls: list = []

    class FakeClient:
        def __init__(self, *a, **k):
            self.messages = _FakeMessages(title_to_uid, calls, proposal)
            self.beta = SimpleNamespace(messages=self.messages)

    monkeypatch.setattr("anthropic.Anthropic", FakeClient)
    # çıkarma/yapı adımlarını hızlandırmak için örnek iş klasörünün çıktıları kopyalanır
    job = tmp_path / "is"
    job.mkdir()
    for name in ("pages.json", "extraction_report.json", "structure.json", "heading_candidates.json"):
        shutil.copy(SAMPLE_JOB / name, job / name)
    settings = Settings(backend="api", work_root=tmp_path, parallel_requests=4)
    result = run_pipeline(SAMPLE_PDF, settings, work_dir=job)
    assert result.status == "done", result.message
    assert result.summary["dogrulama"] == "geçti"
    # 1 profil + 1 yapı doğrulama (sezgisel yapı) + 13 bölüm + 4 sentez isteği
    assert len(calls) == 1 + 1 + 13 + 4
    assert json.loads((job / "structure.json").read_text(encoding="utf-8"))["source"] == "llm"
    synth = [c for c in calls if "BÖLÜM NOTLARI" in c["messages"][0]["content"][0]["text"]]
    assert len(synth) == 4 and all(c["messages"][0]["content"][0].get("cache_control") for c in synth)
    assert all(c.get("fallbacks") == "default" for c in calls)
    usage = [json.loads(l) for l in (job / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(usage) == 19 and all("cost_usd" in u for u in usage)
