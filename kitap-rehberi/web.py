"""Yerel web arayüzü: PDF yükle → okuma rehberi PDF'ini indir.

Çalıştırma:
    python web.py            # http://127.0.0.1:8000
    python web.py --port 9000 --host 0.0.0.0

Analiz motoru: ANTHROPIC_API_KEY tanımlıysa Claude API (tam otomatik); değilse
ajan modu (görev dosyaları üretilir, bir yapay zekâ ajanı yanıtları yazınca
aynı sayfadan "Devam et" ile PDF üretilir).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import uuid
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template_string, request, send_file, url_for

from rehber.config import DEFAULT_WORK_ROOT, Settings
from rehber.pipeline import run_pipeline
from rehber.utils import file_sha256, read_json, slugify

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024  # 300 MB
WORK_ROOT = Path(os.environ.get("REHBER_CALISMA", DEFAULT_WORK_ROOT))
SLUG_RE = re.compile(r"^[A-Za-z0-9_]{1,80}$")
_running: dict[str, threading.Thread] = {}


def _job_dir(slug: str) -> Path:
    if not SLUG_RE.match(slug):
        abort(404)
    d = (WORK_ROOT / slug).resolve()
    if WORK_ROOT.resolve() not in d.parents:
        abort(404)
    return d


def _has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _start(slug: str, pdf: Path | None, motor: str, effort: str) -> None:
    settings = Settings(backend="agent" if motor == "ajan" else "api", effort=effort, work_root=WORK_ROOT)
    (WORK_ROOT / slug / "web_ayarlar.json").write_text(json.dumps({"motor": motor, "efor": effort}), encoding="utf-8")

    def job() -> None:
        try:
            run_pipeline(pdf, settings, work_dir=WORK_ROOT / slug)
        except Exception:
            pass  # hata progress.json ve log.txt'ye yazıldı
        finally:
            _running.pop(slug, None)

    t = threading.Thread(target=job, daemon=True)
    _running[slug] = t
    t.start()


def _jobs() -> list[dict]:
    out = []
    if not WORK_ROOT.exists():
        return out
    for d in sorted(WORK_ROOT.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        prog = read_json(d / "progress.json")
        if not d.is_dir() or prog is None:
            continue
        summary = read_json(d / "ozet.json") or {}
        out.append({"slug": d.name, "status": prog.get("status"), "message": prog.get("message", ""),
                    "title": summary.get("kitap") or d.name})
    return out[:30]


PAGE = """<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kitap Okuma Rehberi</title>
<style>
:root{--ink:#1f2328;--muted:#646d76;--rule:#d9dee3;--accent:#1f5c73;--soft:#eaf1f4;--bg:#f7f8f9;--warn:#c8963e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:760px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 10px}
.kicker{color:var(--accent);font-weight:700;font-size:12px;letter-spacing:.08em;text-transform:uppercase}
.sub{color:var(--muted);margin:0 0 24px}.card{background:#fff;border:1px solid var(--rule);border-left:4px solid var(--accent);border-radius:8px;padding:20px}
label{display:block;font-weight:600;margin:14px 0 6px}select,input[type=file]{width:100%;padding:10px;border:1px solid var(--rule);border-radius:6px;background:#fff;font:inherit}
button,.btn{display:inline-block;margin-top:18px;background:var(--accent);color:#fff;border:0;border-radius:6px;padding:11px 20px;font:600 15px system-ui;text-decoration:none;cursor:pointer}
.note{background:var(--soft);border-radius:6px;padding:10px 12px;font-size:14px;color:var(--ink);margin-top:14px}
.bar{height:10px;background:var(--rule);border-radius:6px;overflow:hidden;margin:14px 0 6px}.bar>i{display:block;height:100%;background:var(--accent);width:0;transition:width .6s}
pre{background:#fff;border:1px solid var(--rule);border-radius:6px;padding:12px;font-size:12.5px;line-height:1.45;max-height:320px;overflow:auto;white-space:pre-wrap}
table{width:100%;border-collapse:collapse;font-size:14px}td{padding:7px 4px;border-bottom:1px solid var(--rule)}td.s{color:var(--muted);white-space:nowrap}
a{color:var(--accent)}.warn{border-left-color:var(--warn)}
</style></head><body><div class="wrap">
<div class="kicker">Türkçe okuma rehberi</div>
{% if page == 'home' %}
<h1>Kitap PDF'inden okuma rehberi</h1>
<p class="sub">Herhangi bir kitap PDF'i yükleyin. Kitabın tamamı okunur (gerekirse OCR), bölüm bölüm analiz edilir ve
bölüm özetleri, kavramlar, derin analiz, dersler, 7 günlük plan ve 35 soruluk test içeren tasarımlı bir PDF hazırlanır.</p>
<form class="card" method="post" action="{{ url_for('upload') }}" enctype="multipart/form-data">
  <label for="pdf">Kitap PDF'i</label><input id="pdf" type="file" name="pdf" accept="application/pdf,.pdf" required>
  <label for="motor">Analiz motoru</label>
  <select id="motor" name="motor">
    <option value="api" {% if has_key %}selected{% endif %}>Claude API — tam otomatik{% if not has_key %} (ANTHROPIC_API_KEY gerekli){% endif %}</option>
    <option value="ajan" {% if not has_key %}selected{% endif %}>Ajan modu — API anahtarsız, görev dosyaları</option>
  </select>
  <label for="efor">Analiz derinliği</label>
  <select id="efor" name="efor"><option value="high" selected>Yüksek (önerilen)</option><option value="xhigh">Çok yüksek</option><option value="medium">Orta (daha hızlı)</option></select>
  <button type="submit">Rehberi oluştur</button>
  {% if not has_key %}<div class="note">API anahtarı bulunamadı. Tam otomatik çalışma için sunucuyu
  <code>ANTHROPIC_API_KEY</code> ortam değişkeniyle başlatın. Ajan modunda araç metni çıkarır ve görev dosyalarını hazırlar.</div>{% endif %}
</form>
{% if jobs %}<h2>Önceki işler</h2><table>{% for j in jobs %}
<tr><td><a href="{{ url_for('job', slug=j.slug) }}">{{ j.title }}</a></td><td class="s">{{ {'done':'hazır','pending':'görev bekliyor','error':'hata','running':'çalışıyor'}.get(j.status, j.status) }}</td></tr>{% endfor %}</table>{% endif %}
{% else %}
<h1>{{ slug }}</h1><p class="sub" id="msg">Durum yükleniyor…</p>
<div class="bar"><i id="bar"></i></div><div id="extra"></div>
<h2>İşlem günlüğü</h2><pre id="log"></pre>
<p><a href="{{ url_for('home') }}">← Yeni kitap yükle</a></p>
<script>
const slug = {{ slug|tojson }};
async function tick(){
  const r = await fetch('/api/is/' + slug); if(!r.ok) return;
  const s = await r.json();
  document.getElementById('bar').style.width = Math.round((s.fraction||0)*100) + '%';
  document.getElementById('msg').textContent = s.message || s.current || '';
  document.getElementById('log').textContent = s.log || '';
  const ex = document.getElementById('extra');
  if (s.status === 'done') {
    ex.innerHTML = '<div class="card"><b>Rehber hazır.</b> ' + (s.summary_text||'') +
      '<br><a class="btn" href="/indir/' + slug + '">PDF\\'i indir</a></div>';
    return;
  }
  if (s.status === 'pending') {
    ex.innerHTML = '<div class="card warn"><b>Ajan görevleri bekliyor.</b><br>' + s.pending.length +
      ' görev dosyası hazırlandı: <code>' + s.work_dir + '/ajan/istekler/</code>. Yanıtlar <code>ajan/yanitlar/</code> klasörüne yazılınca devam edin.' +
      '<form method="post" action="/devam/' + slug + '"><button>Devam et</button></form></div>';
    return;
  }
  if (s.status === 'error') { ex.innerHTML = '<div class="card warn"><b>Hata:</b> ' + (s.message||'') + '</div>'; return; }
  setTimeout(tick, 2000);
}
tick();
</script>
{% endif %}
</div></body></html>"""


@app.get("/")
def home() -> str:
    return render_template_string(PAGE, page="home", jobs=_jobs(), has_key=_has_api_key())


@app.post("/yukle")
def upload() -> Response:
    f = request.files.get("pdf")
    if not f or not f.filename:
        abort(400, "PDF dosyası seçilmedi")
    head = f.stream.read(5)
    f.stream.seek(0)
    if head != b"%PDF-":
        abort(400, "Yüklenen dosya bir PDF değil")
    tmp_dir = WORK_ROOT / "_yuklemeler"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"{uuid.uuid4().hex}.pdf"
    f.save(tmp)
    slug = f"{slugify(Path(f.filename).stem)}_{file_sha256(tmp)[:8]}"
    d = WORK_ROOT / slug
    status = (read_json(d / "progress.json", default={}) or {}).get("status")
    if slug in _running or status == "done":  # aynı PDF zaten işleniyor ya da hazır
        tmp.unlink(missing_ok=True)
        return redirect(url_for("job", slug=slug))
    d.mkdir(parents=True, exist_ok=True)
    pdf_path = d / "yuklenen.pdf"
    tmp.replace(pdf_path)
    motor = request.form.get("motor", "api")
    effort = request.form.get("efor", "high")
    if effort not in ("medium", "high", "xhigh"):
        effort = "high"
    _start(slug, pdf_path, "ajan" if motor == "ajan" else "api", effort)
    return redirect(url_for("job", slug=slug))


@app.post("/devam/<slug>")
def resume(slug: str) -> Response:
    d = _job_dir(slug)
    if slug not in _running:
        cfg = read_json(d / "web_ayarlar.json", default={}) or {}
        _start(slug, None, cfg.get("motor", "ajan"), cfg.get("efor", "high"))
    return redirect(url_for("job", slug=slug))


@app.get("/is/<slug>")
def job(slug: str) -> str:
    _job_dir(slug)
    return render_template_string(PAGE, page="job", slug=slug)


@app.get("/api/is/<slug>")
def job_status(slug: str) -> Response:
    d = _job_dir(slug)
    prog = read_json(d / "progress.json", default={}) or {}
    log = (d / "log.txt").read_text(encoding="utf-8")[-6000:] if (d / "log.txt").exists() else ""
    summary = read_json(d / "ozet.json", default={}) or {}
    pending = sorted(p.name for p in (d / "ajan" / "istekler").glob("*.md")) if prog.get("status") == "pending" else []
    text = ""
    if summary:
        text = (f"{summary.get('kaynak_sayfa')} sayfalık kitap, {summary.get('bolum_sayisi')} bölüm; rehber "
                f"{summary.get('rehber_sayfa')} sayfa. Okunamayan sayfa: {summary.get('okunamayan_sayfalar') or 'yok'}.")
    return jsonify({**prog, "log": log, "pending": pending, "work_dir": str(d), "summary_text": text,
                    "running": slug in _running})


@app.get("/indir/<slug>")
def download(slug: str) -> Response:
    d = _job_dir(slug)
    summary = read_json(d / "ozet.json", default={}) or {}
    pdf = Path(summary.get("cikti", "")) if summary.get("cikti") else None
    if not pdf or not pdf.exists():
        candidates = sorted(d.glob("*.pdf"))
        pdf = next((p for p in candidates if p.name not in ("kaynak.pdf", "yuklenen.pdf")), None)
    if not pdf or not pdf.exists():
        abort(404)
    return send_file(pdf.resolve(), as_attachment=True, download_name=f"{slug.rsplit('_', 1)[0]}_Okuma_Rehberi.pdf")


def main() -> None:
    ap = argparse.ArgumentParser(description="Kitap okuma rehberi web arayüzü")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    print(f"Arayüz: http://{a.host}:{a.port}  (iş klasörü: {WORK_ROOT})")
    app.run(host=a.host, port=a.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
