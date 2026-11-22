"""Analiz verisinin okunabilir Markdown dışa aktarımı (rehber.md).

PDF ile aynı içeriği düz metin olarak saklar; arama, karşılaştırma ve elle
düzeltme için kullanışlıdır.
"""

from __future__ import annotations


def _pg(p: str) -> str:
    return f" (s. {p})" if p else ""


def to_markdown(d: dict) -> str:
    p = d.get("profile", {})
    core = d.get("core", {})
    ov = core.get("overview", {})
    a = d.get("analysis", {})
    f = d.get("final", {})
    q = d.get("quiz", {})
    labels = d.get("page_labels", [])

    def ref(n: int) -> str:
        return labels[n - 1] if 0 < n <= len(labels) and labels[n - 1] else f"PDF {n}"

    L: list[str] = [f"# {p.get('title', '')} — Türkçe Okuma Rehberi", "",
                    f"**Yazar:** {p.get('author', '')}  ", f"**Tür:** {p.get('genre', '')} · {p.get('field', '')}", "",
                    f"> {p.get('one_line', '')}", ""]

    L += ["## 1. Kitaba Genel Bakış", ""]
    for n in ov.get("background", []):
        L.append(f"- [{n['source']}] {n['text']}{_pg(n.get('pages', ''))}")
    L += ["", f"**Yazar hakkında:** {ov.get('author_note', '')}", "",
          f"**Neden yazıldı:** {ov.get('why_written', '')}", "", f"**Ana amaç:** {ov.get('purpose', '')}", "",
          f"**Merkezi mesaj:** {ov.get('central_message', '')}", "", f"**Ana soru:** {ov.get('central_question', '')}",
          "", f"**Kurgu:** {ov.get('structure_overview', '')}", ""]
    for au in ov.get("audience", []):
        L.append(f"- **{au['reader']}:** {au['reason']}")

    L += ["", "## 2. Bölüm Bölüm Ayrıntılı Analiz", ""]
    for u in d.get("structure", {}).get("units", []):
        if not u.get("analyze"):
            continue
        n = d.get("chapters", {}).get(f"u{u['index']:02d}")
        if not n:
            continue
        lab = f"Bölüm {u['number']}" if u.get("number") else "Ön/Son Bölüm"
        L += [f"### {lab}: {u['title']} (s. {ref(u['start'])}–{ref(u['end'])})", "",
              f"*{n.get('title_tr', '')}*", "", f"**Ana konu:** {n.get('main_topic', '')}", "",
              f"**Amaç:** {n.get('purpose', '')}", ""]
        L += [para + "\n" for para in n.get("summary_paragraphs", [])]
        L.append("**Yazara göre — temel argümanlar:**")
        L += [f"{i}. **{k['point']}** — {k['explanation']}{_pg(k.get('pages', ''))}"
              for i, k in enumerate(n.get("key_points", []), 1)]
        if n.get("examples"):
            L += ["", "**Örnekler:**"] + [f"- **{e['title']}:** {e['description']} *{e['purpose']}*{_pg(e.get('pages', ''))}"
                                         for e in n["examples"]]
        L += ["", "**Temel mesajlar:**"] + [f"- {m}" for m in n.get("key_messages", [])]
        if n.get("concepts"):
            L += ["", "**Kavramlar:**"] + [f"- **{c['term']}** ({c.get('original_term', '')}): {c['definition']}"
                                          f"{_pg(c.get('pages', ''))}" for c in n["concepts"]]
        if n.get("simple_explanations"):
            L += ["", "**Yorum — gündelik örnekler:**"] + [f"- *{s['idea']}:* {s['everyday_example']}"
                                                          for s in n["simple_explanations"]]
        if n.get("easily_missed"):
            L += ["", "**Gözden kaçabilecek ayrıntılar:**"] + [f"- {x['detail']}{_pg(x.get('pages', ''))}"
                                                              for x in n["easily_missed"]]
        L += ["", f"**Önceki bölümlerle bağlantı:** {n.get('connections_previous', '')}", "",
              f"**Sonraki bölüme:** {n.get('connections_next', '')}", "",
              f"**Yorum — değerlendirme:** {n.get('analyst_comment', '')}", ""]

    L += ["## 3. Temel Fikirler ve Kavramlar", ""]
    L += [f"{i}. **{k['idea']}** — {k['explanation']} *Dayanak:* {k['evidence']}{_pg(k.get('pages', ''))}"
          for i, k in enumerate(core.get("key_ideas", []), 1)]
    L.append("")
    for c in core.get("concepts", []):
        L.append(f"- **{c['term']}** ({c.get('original_term', '')}): {c['definition']} {c.get('explanation', '')} "
                 f"*Örnek:* {c.get('example', '')}{_pg(c.get('pages', ''))}")
    for fw in core.get("frameworks", []):
        L += ["", f"**Çerçeve — {fw['name']}:** {fw['description']}"] + [f"  - {x}" for x in fw.get("components", [])]

    L += ["", "## 4. Önemli Kişiler, Olaylar ve Örnekler", ""]
    L += [f"- **{x['name']}** — {x['role']}. {x['significance']}{_pg(x.get('pages', ''))}" for x in core.get("people", [])]
    L += [f"- **{x['name']}** ({x.get('kind', '')}) — {x['description']}" for x in core.get("institutions", [])]
    L += ["", "**Zaman çizelgesi:**"] + [f"- {t['date']}: {t['event']} — {t['significance']}{_pg(t.get('pages', ''))}"
                                         for t in core.get("timeline", [])]
    L += ["", "**Vakalar:**"] + [f"- **{c['title']}:** {c['summary']} *Ders:* {c['lesson']}" for c in core.get("case_studies", [])]

    L += ["", "## 5. Yazarın Düşüncesi ve Derin Analiz", "", f"**Yazara göre:** {a.get('what_author_wants', '')}", ""]
    L += [f"- *Varsayım:* {x['assumption']} — {x['explanation']}" for x in a.get("assumptions", [])]
    L += [f"- *Güçlü argüman:* {x['argument']} — {x['why_strong']}" for x in a.get("strongest_arguments", [])]
    L += [f"- *Yorum — zayıflık:* {x['issue']} — {x['explanation']}" for x in a.get("weaknesses", [])]
    L += [f"- *Yorum — gerilim:* {x['tension']} — {x['explanation']}" for x in a.get("contradictions", [])]
    L += [""] + a.get("deeper_meaning", []) + ["", a.get("relevance_today", "")]

    L += ["", "## 6. En Önemli Dersler", ""]
    for i, ls in enumerate(a.get("lessons", []), 1):
        L += [f"### {i}. {ls['title']}", f"{ls['idea']}", f"- *Neden önemli:* {ls['why_important']}",
              f"- *Örnek:* {ls['example']}", f"- *Uygulama:* {ls['application']}", ""]

    L += ["## 7. Pratik Uygulama", "", "**Başla:**"] + [f"- {x}" for x in a.get("start_doing", [])]
    L += ["", "**Bırak:**"] + [f"- {x}" for x in a.get("stop_doing", [])]
    L += ["", "**Farklı düşün:**"] + [f"- {x}" for x in a.get("think_differently", [])]
    L += ["", "**Alışkanlıklar:**"] + [f"- **{h['name']}:** {h['description']} — {h['how_to']}" for h in a.get("habits_skills", [])]
    L += ["", "**7 günlük plan:**", "", "| Gün | Tema | Görevler | Soru |", "|---|---|---|---|"]
    for dp in a.get("seven_day_plan", []):
        L.append(f"| {dp['day']} | {dp['theme']} | {'; '.join(dp['tasks'])} | {dp['reflection']} |")

    L += ["", "## 8. Son Okuma Notları", "", f"**Merkezi mesaj:** {f.get('central_message', '')}", ""]
    L += [f"{i}. **{x['idea']}** — {x['explanation']}" for i, x in enumerate(f.get("essential_ideas", []), 1)]
    L += ["", "**Sözlük:**"] + [f"- **{g['term']}** ({g.get('original_term', '')}): {g['definition']}" for g in f.get("glossary", [])]
    L += ["", "**Tek sayfalık özet:**", ""] + [x + "\n" for x in f.get("one_page_summary", [])]

    L += ["## 9. Bilgi Testi", ""]
    for i, m in enumerate(q.get("multiple_choice", []), 1):
        L.append(f"{i}. {m['question']}")
        L += [f"   {'ABCD'[j]}) {o}" for j, o in enumerate(m.get("options", []))]
    for title, key in (("Açık uçlu", "open_ended"), ("Eleştirel düşünme", "critical_thinking"),
                       ("Derin anlama", "deep_understanding")):
        L += ["", f"**{title}:**"] + [f"{i}. {x['question']}" for i, x in enumerate(q.get(key, []), 1)]
    L += ["", "### Cevap anahtarı", ""]
    L += [f"{i}. **{m['answer']}** — {m['explanation']}" for i, m in enumerate(q.get("multiple_choice", []), 1)]
    for title, key, field in (("Açık uçlu", "open_ended", "model_answer"), ("Eleştirel", "critical_thinking", "guidance"),
                              ("Derin anlama", "deep_understanding", "model_answer")):
        L += ["", f"**{title}:**"] + [f"{i}. {x[field]}" for i, x in enumerate(q.get(key, []), 1)]

    ex = d.get("extraction", {})
    L += ["", "## 10. Erişim Raporu", "",
          f"- Toplam sayfa: {ex.get('total_pages')}; okunabilen: {ex.get('readable_pages')}",
          f"- OCR: {ex.get('ocr_pages') or 'yok'}; boş: {ex.get('empty_pages') or 'yok'}; "
          f"okunamayan: {ex.get('unreadable_pages') or 'yok'}"]
    return "\n".join(L) + "\n"
