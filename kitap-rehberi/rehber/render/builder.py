"""Analiz verisinden (rehber_verisi.json) okuma rehberi PDF'ini kurar."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional

from reportlab.platypus import (CondPageBreak, KeepTogether, NextPageTemplate, PageBreak, Paragraph, Spacer,
                                TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

from .flowables import (DrawingFlowable, HRule, box, bullets, chip, concept_map, data_table, h2, h3,
                        keep_heading, kv_table, numbered, numbered_card, para_rows, section_header, timeline,
                        two_col)
from .template import GuideDoc, make_cover_painter
from .theme import FRAME_H, FRAME_W, MUTED_HEX, S, fmt, ref_tag

TR_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık"]

GENRE_TR = {
    "kurgu_disi_genel": "Kurgu dışı", "kisisel_gelisim": "Kişisel gelişim", "is_ve_yonetim": "İş ve yönetim",
    "felsefe": "Felsefe", "tarih": "Tarih", "bilim": "Bilim", "psikoloji": "Psikoloji",
    "din_ve_maneviyat": "Din ve maneviyat", "biyografi": "Biyografi", "akademik": "Akademik",
    "teknik": "Teknik", "siyaset_ve_toplum": "Siyaset ve toplum", "strateji_ve_askeri": "Strateji / askerî",
    "edebiyat_roman": "Roman", "oyku": "Öykü", "siir": "Şiir", "tiyatro": "Tiyatro", "diger": "Diğer",
}


def tr_date(d: date) -> str:
    return f"{d.day} {TR_MONTHS[d.month - 1]} {d.year}"


class Book:
    """Şablonda kullanılan türetilmiş bilgiler."""

    def __init__(self, data: dict):
        self.d = data
        self.p = data.get("profile", {})
        self.ex = data.get("extraction", {})
        self.labels: list[Optional[str]] = data.get("page_labels", [])
        self.units = data.get("structure", {}).get("units", [])
        self.analyzed = [u for u in self.units if u.get("analyze")]
        self.fiction = bool(self.p.get("is_fiction"))

    def ref(self, pdf_page: int) -> str:
        if 1 <= pdf_page <= len(self.labels) and self.labels[pdf_page - 1]:
            return self.labels[pdf_page - 1]
        return f"PDF {pdf_page}"

    def span(self, u: dict) -> str:
        a, b = self.ref(u["start"]), self.ref(u["end"])
        return a if a == b else f"{a}–{b}"

    def unit_label(self, u: dict) -> str:
        if u["kind"] == "chapter" and u.get("number") is not None:
            return f"Bölüm {u['number']}"
        return {"front": "Ön Bölüm", "back": "Son Bölüm"}.get(u["kind"], "Bölüm")

    @property
    def title(self) -> str:
        return self.p.get("title") or self.ex.get("metadata", {}).get("title") or "Kitap"


# ---------------------------------------------------------------------------
# Bölümler
# ---------------------------------------------------------------------------


def _toc_and_legend(b: Book) -> list:
    toc = TableOfContents(levelStyles=[S.toc0, S.toc1], dotsMinLevel=0, tableStyle=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5)]))
    toc.rightColumnWidth = 30
    story: list = [Paragraph("İçindekiler", S.toc_title)]
    page_note = {
        "pdf_labels": "Sayfa referansları (s. 45) kitabın basılı sayfa numaralarını gösterir.",
        "detected": "Sayfa referansları (s. 45) kitabın basılı sayfa numaralarını gösterir; numarasız ön "
                    "sayfalar “PDF 3” biçiminde PDF sırasıyla belirtilmiştir.",
        "none": "Kitapta basılı sayfa numarası tespit edilemediği için referanslar PDF sayfa sırasını gösterir.",
    }.get(b.ex.get("label_source", "none"))
    legend = [
        Paragraph("<b>Bu rehber nasıl okunur?</b>", S.box_title),
        Paragraph(fmt("Rehber, kitabın tamamı okunarak hazırlandı. Yazarın görüşleri ile rehberin yorumları "
                      "görsel olarak ayrılmıştır:"), S.box_left),
        Paragraph(chip("Yazara göre") + "  " + fmt("kutuları yazarın kendi argümanlarını aktarır."), S.box_left),
        Paragraph(chip("Yorum", MUTED_HEX) + "  " + fmt("kutuları rehberin değerlendirmesi, eleştirisi ve "
                                                         "gündelik örnekleridir; kitabın içeriği değildir."),
                  S.box_left),
        Paragraph(fmt(page_note), S.box_left),
    ]
    story.append(box(legend, "plain", label=""))
    story += [Spacer(1, 4), toc]
    return story


def _overview(b: Book) -> list:
    core = b.d.get("core", {})
    ov = core.get("overview", {})
    p = b.p
    story = section_header(1, "Kitaba Genel Bakış",
                           "Kitabın kimliği, yazıldığı bağlam, amacı ve merkezi mesajı.")
    pairs = [
        ("Kitap", p.get("title", "")),
        ("Alt başlık", p.get("subtitle", "")),
        ("Türkçe adı", p.get("title_tr", "") if p.get("title_tr", "").lower() != p.get("title", "").lower() else ""),
        ("Yazar", p.get("author", "")),
        ("Çevirmen", p.get("translator", "")),
        ("Yayın bilgisi", p.get("publication_info", "")),
        ("Dil", p.get("book_language", "")),
        ("Tür / alan", f"{GENRE_TR.get(p.get('genre', ''), p.get('genre', ''))} · {p.get('field', '')}"),
        ("Kapsam", f"{b.ex.get('total_pages')} PDF sayfası · {len([u for u in b.analyzed if u['kind'] == 'chapter'])} "
                   f"bölüm · {len(b.analyzed)} analiz birimi"),
    ]
    story.append(kv_table(pairs))
    if p.get("one_line"):
        story.append(box([Paragraph(fmt(p["one_line"]), S.pull)], "key", label="TEK CÜMLEDE"))

    story += keep_heading(h3("Tarihsel ve entelektüel arka plan"))
    for note in ov.get("background", []):
        tag = chip("Kitaptan") if note.get("source") == "kitap" else chip("Genel bilgi · kitap dışı", MUTED_HEX)
        story.append(Paragraph(f"{tag}  " + fmt(note.get("text", "")) + ref_tag(note.get("pages", "")), S.body))
    if p.get("era_context"):
        story.append(Paragraph(fmt(p["era_context"]), S.body))
    if ov.get("author_note"):
        story += keep_heading(h3("Yazar hakkında"), Paragraph(fmt(ov["author_note"]), S.body))

    story += keep_heading(h3("Yazar bu kitabı neden yazdı?"), Paragraph(fmt(ov.get("why_written", "")), S.body))
    story += keep_heading(h3("Ana amaç"), Paragraph(fmt(ov.get("purpose", "")), S.body))
    story.append(box([Paragraph(fmt(ov.get("central_message", "")), S.pull)], "key", label="MERKEZİ MESAJ"))
    story.append(box([Paragraph(fmt(ov.get("central_question", "")), S.box)], "author",
                     label="KİTABIN YANITLAMAYA ÇALIŞTIĞI ANA SORU"))

    story += keep_heading(h3("Kitabın kurgusu"), Paragraph(fmt(ov.get("structure_overview", "")), S.body))
    rows = []
    for u in b.analyzed:
        notes = b.d.get("chapters", {}).get(f"u{u['index']:02d}", {})
        rows.append([b.unit_label(u), f"{u['title']}" + (f" — {notes.get('title_tr')}" if notes.get("title_tr")
                                                       and notes.get("title_tr") != u["title"] else ""),
                     b.span(u), notes.get("main_topic", "").split(". ")[0].rstrip(".") + "."])
    if rows:
        story.append(data_table(["Birim", "Başlık", "Sayfa", "Ana konu"], rows, [14, 30, 9, 47]))

    if ov.get("audience"):
        story += keep_heading(h3("Kimler okumalı, neden?"))
        story.append(data_table(["Okur", "Neden"], [[a["reader"], a["reason"]] for a in ov["audience"]], [30, 70]))
    return story


def _chapter_section(b: Book) -> list:
    story = section_header(2, "Bölüm Bölüm Ayrıntılı Analiz",
                           "Her bölümün ana konusu, argümanları, örnekleri, kavramları ve kitabın bütünüyle "
                           "bağlantısı. Bölümler kitaptaki sırasıyla ele alınmıştır.")
    first = True
    for u in b.analyzed:
        notes = b.d.get("chapters", {}).get(f"u{u['index']:02d}")
        if not notes:
            story.append(box([Paragraph(fmt(f"{u['title']}: bu birimin analizi bulunamadı."), S.box)], "warn",
                             label="EKSİK ANALİZ"))
            continue
        story += _one_chapter(b, u, notes, first)
        first = False
    return story


def _one_chapter(b: Book, u: dict, n: dict, first: bool) -> list:
    label = b.unit_label(u)
    title = u["title"]
    tr = n.get("title_tr", "")
    story: list = [] if first else [CondPageBreak(260), Spacer(1, 6), HRule(space=8)]
    head = [
        Paragraph(f"{label.upper()}  ·  s. {b.span(u)}", S.chapter_kicker),
        h2(title, toc_text=f"{label}: {title}", chapter_title=f"{label} · {title}", in_toc=True),
    ]
    if tr and tr.strip().lower() != title.strip().lower():
        head.append(Paragraph(fmt(tr), S.h2_sub))
    head.append(Spacer(1, 4))
    head.append(two_col(
        [Paragraph("ANA KONU", S.label), Paragraph(fmt(n.get("main_topic", "")), S.body_left)],
        [Paragraph("YAZARIN AMACI", S.label), Paragraph(fmt(n.get("purpose", "")), S.body_left)],
    ))
    story.append(KeepTogether(head))

    story += keep_heading(h3("Ayrıntılı anlatım"))
    story += [Paragraph(fmt(t), S.body) for t in n.get("summary_paragraphs", [])]

    kp_title = "Olay örgüsü ve temel gelişmeler" if b.fiction else "Temel argümanlar"
    rows = []
    for k, kp in enumerate(n.get("key_points", []), start=1):
        rows.append(Paragraph(f"<b>{k}. {fmt(kp.get('point', ''), refs=False)}</b>" + ref_tag(kp.get("pages", "")),
                              S.box_left))
        rows.append(Paragraph(fmt(kp.get("explanation", "")), S.box))
    if rows:
        story += keep_heading(h3(kp_title))
        story.append(box(rows, "author"))

    if n.get("examples"):
        story += keep_heading(h3("Önemli sahneler ve örnekler" if b.fiction else "Örnekler, vakalar ve benzetmeler"))
        for ex in n["examples"]:
            story.append(Paragraph(f"<b>{fmt(ex.get('title', ''), refs=False)}.</b> " + fmt(ex.get("description", ""))
                                   + ref_tag(ex.get("pages", "")), S.body))
            if ex.get("purpose"):
                story.append(Paragraph(f'<font color="{MUTED_HEX}"><i>Neden önemli:</i></font> '
                                       + fmt(ex["purpose"]), S.body_tight.clone("exp", leftIndent=12, spaceAfter=7)))

    if n.get("key_messages"):
        story += keep_heading(h3("Temel mesajlar"))
        story.append(box(bullets(n["key_messages"]), "key", label=""))

    if n.get("concepts"):
        story += keep_heading(h3("Bölümdeki kavramlar"))
        story.append(data_table(
            ["Kavram", "Özgün terim", "Tanım", "s."],
            [[c.get("term", ""), c.get("original_term", ""), c.get("definition", ""), c.get("pages", "")]
             for c in n["concepts"]], [20, 18, 52, 10], small_last=True))

    people = n.get("people", [])
    events = n.get("events", [])
    if people or events:
        story += keep_heading(h3("Kişiler, kurumlar ve olaylar"))
        for e in people:
            story.append(Paragraph(f"<b>{fmt(e.get('name', ''), refs=False)}</b> — " + fmt(e.get("role", ""))
                                   + ref_tag(e.get("pages", "")), S.bullet, bulletText="•"))
        for ev in events:
            story.append(Paragraph(f"<b>{fmt(ev.get('when', ''), refs=False)}</b> — " + fmt(ev.get("what", ""))
                                   + ref_tag(ev.get("pages", "")), S.bullet, bulletText="›"))

    if n.get("simple_explanations"):
        rows = []
        for se in n["simple_explanations"]:
            rows.append(Paragraph(f"<b>{fmt(se.get('idea', ''), refs=False)}</b>", S.box_left))
            rows.append(Paragraph(fmt(se.get("everyday_example", "")), S.box))
        story += keep_heading(h3("Gündelik hayattan örneklerle"))
        story.append(box(rows, "interp", label="YORUM · GÜNDELİK ÖRNEKLER"))

    if n.get("easily_missed"):
        story += keep_heading(h3("Gözden kaçabilecek ayrıntılar"))
        story += [Paragraph(fmt(d.get("detail", "")) + ref_tag(d.get("pages", "")), S.bullet, bulletText="◦")
                  for d in n["easily_missed"]]

    if n.get("short_quotes"):
        rows = []
        for q in n["short_quotes"]:
            rows.append(Paragraph(f"“{fmt(q.get('text', ''), refs=False)}”" + ref_tag(q.get("pages", "")), S.quote))
            if q.get("translation"):
                rows.append(Paragraph(fmt(q["translation"]), S.small))
        story.append(box(rows, "plain", label="KISA ALINTI"))

    if n.get("connections_previous") or n.get("connections_next"):
        story += keep_heading(h3("Bölümler arası bağlantılar"))
        story.append(two_col(
            [Paragraph("ÖNCEKİ BÖLÜMLERLE", S.label), Paragraph(fmt(n.get("connections_previous", "")), S.body_left)],
            [Paragraph("SONRAKİ BÖLÜME", S.label), Paragraph(fmt(n.get("connections_next", "")), S.body_left)]))
        story.append(Spacer(1, 8))

    if n.get("analyst_comment"):
        story.append(box(para_rows([n["analyst_comment"]]), "interp"))
    if n.get("coverage_note"):
        story.append(box(para_rows([n["coverage_note"]]), "warn", label="ERİŞİM NOTU"))
    return story


def _concepts(b: Book) -> list:
    core = b.d.get("core", {})
    story = section_header(3, "Temel Fikirler ve Kavramlar",
                           "Kitabın taşıyıcı fikirleri, terminolojisi, teorik çerçeveleri ve bunların "
                           "birbiriyle ilişkisi.")
    story.append(h2("En önemli fikirler"))
    for k, idea in enumerate(core.get("key_ideas", []), start=1):
        story.append(numbered_card(k, idea.get("idea", ""), [
            ("Açıklama", idea.get("explanation", "")),
            ("Dayanak", idea.get("evidence", "")),
        ], idea.get("pages", "")))
    story.append(Spacer(1, 8))

    if core.get("concepts"):
        story += keep_heading(h2("Temel kavramlar ve tanımlar"))
        for c in core["concepts"]:
            orig = f' <font color="{MUTED_HEX}"><i>({fmt(c["original_term"], refs=False)})</i></font>' \
                if c.get("original_term") else ""
            rows = [Paragraph(f"<b>{fmt(c.get('term', ''), refs=False)}</b>{orig}" + ref_tag(c.get("pages", "")),
                              S.box_title),
                    Paragraph(fmt(c.get("definition", "")), S.box)]
            if c.get("explanation"):
                rows.append(Paragraph(f"<b>Sade anlatım:</b> {fmt(c['explanation'])}", S.box))
            if c.get("example"):
                rows.append(Paragraph(f"<b>Örnek:</b> {fmt(c['example'])}", S.box))
            if c.get("related"):
                rows.append(Paragraph(chip("İlişkili") + "  " + fmt(", ".join(c["related"])), S.small))
            story.append(box(rows, "definition", label=""))

    if core.get("frameworks"):
        story += keep_heading(h2("Teoriler, modeller ve çerçeveler"))
        for fw in core["frameworks"]:
            rows = [Paragraph(f"<b>{fmt(fw.get('name', ''), refs=False)}</b>" + ref_tag(fw.get("pages", "")),
                              S.box_title),
                    Paragraph(fmt(fw.get("description", "")), S.box)]
            rows += bullets(fw.get("components", []))
            story.append(box(rows, "author", label="YAZARIN ÇERÇEVESİ"))

    drawing = concept_map(core.get("concept_map", {}))
    if drawing:
        story += [CondPageBreak(380), h2("Kavram haritası"),
                  Paragraph(fmt("Kitabın ana kavramlarının birbirine nasıl bağlandığını gösteren şema. Bağlantı "
                                "etiketleri ilişkinin türünü belirtir."), S.small),
                  Spacer(1, 6), DrawingFlowable(drawing),
                  Paragraph("Şema, bölüm notlarından türetilmiş bir özettir (rehberin düzenlemesi).", S.caption)]

    for t in core.get("comparisons", []):
        if not t.get("columns") or not t.get("rows"):
            continue
        story += keep_heading(h2(t.get("title", "Karşılaştırma")))
        story.append(data_table(t["columns"], t["rows"], [1] * len(t["columns"])))
        if t.get("note"):
            story.append(Paragraph(fmt(t["note"]), S.caption))
    return story


def _people(b: Book) -> list:
    core = b.d.get("core", {})
    story = section_header(4, "Önemli Kişiler, Olaylar ve Örnekler",
                           "Kitapta geçen kişiler, kurumlar, olayların sırası ve ana mesaja katkı sağlayan "
                           "örnek olaylar.")
    if core.get("people"):
        story.append(h2("Kişiler ve karakterler"))
        story.append(data_table(["Kişi", "Rolü", "Önemi", "s."],
                                [[p["name"], p["role"], p["significance"], p.get("pages", "")] for p in core["people"]],
                                [18, 28, 44, 10], small_last=True))
    if core.get("institutions"):
        story += keep_heading(h2("Kurumlar, yerler, gruplar ve eserler"))
        story.append(data_table(["Ad", "Tür", "Açıklama", "s."],
                                [[i["name"], i.get("kind", ""), i["description"], i.get("pages", "")]
                                 for i in core["institutions"]], [20, 14, 56, 10], small_last=True))
    if core.get("timeline"):
        story += keep_heading(h2("Zaman çizelgesi"),
                              Paragraph(fmt("Olaylar kronolojik sırayla; kronoloji içermeyen kitaplarda anlatı "
                                            "sırasıyla verilmiştir."), S.small), Spacer(1, 6))
        story.append(timeline(core["timeline"]))
    if core.get("case_studies"):
        story += keep_heading(h2("Vaka çalışmaları ve örnek olaylar"))
        for k, cs in enumerate(core["case_studies"], start=1):
            story.append(numbered_card(k, cs.get("title", ""), [
                ("Özet", cs.get("summary", "")),
                ("Ders", cs.get("lesson", "")),
                ("Ana mesaja katkısı", cs.get("contribution", "")),
            ], cs.get("pages", "")))
    return story


def _deep(b: Book) -> list:
    a = b.d.get("analysis", {})
    story = section_header(5, "Yazarın Düşüncesi ve Derin Analiz",
                           "Önce yazarın bakış açısı, ardından rehberin eleştirel değerlendirmesi. İki kısım "
                           "farklı kutu stilleriyle ayrılmıştır.")
    story.append(h2("Yazar okurun neyi anlamasını istiyor?"))
    story.append(box(para_rows([a.get("what_author_wants", "")]), "author"))
    if a.get("assumptions"):
        story += keep_heading(h3("Yazarın varsayımları"))
        rows = []
        for x in a["assumptions"]:
            rows.append(Paragraph(f"<b>{fmt(x.get('assumption', ''), refs=False)}</b>", S.box_left))
            rows.append(Paragraph(fmt(x.get("explanation", "")), S.box))
        story.append(box(rows, "author", label="YAZARIN VARSAYIMLARI"))
    if a.get("strongest_arguments"):
        story += keep_heading(h3("En güçlü argümanlar"))
        rows = []
        for x in a["strongest_arguments"]:
            rows.append(Paragraph(f"<b>{fmt(x.get('argument', ''), refs=False)}</b>" + ref_tag(x.get("pages", "")),
                                  S.box_left))
            rows.append(Paragraph(f"<i>Neden güçlü:</i> {fmt(x.get('why_strong', ''))}", S.box))
        story.append(box(rows, "author", label="YAZARA GÖRE · GÜÇLÜ ARGÜMANLAR"))

    story += keep_heading(h2("Rehberin değerlendirmesi"))
    if a.get("weaknesses"):
        rows = []
        for x in a["weaknesses"]:
            rows.append(Paragraph(f"<b>{fmt(x.get('issue', ''), refs=False)}</b>", S.box_left))
            rows.append(Paragraph(fmt(x.get("explanation", "")), S.box))
        story += keep_heading(h3("Zayıflıklar ve sınırlılıklar"))
        story.append(box(rows, "interp", label="YORUM · ZAYIFLIKLAR"))
    if a.get("contradictions"):
        rows = []
        for x in a["contradictions"]:
            rows.append(Paragraph(f"<b>{fmt(x.get('tension', ''), refs=False)}</b>" + ref_tag(x.get("pages", "")),
                                  S.box_left))
            rows.append(Paragraph(fmt(x.get("explanation", "")), S.box))
        story += keep_heading(h3("Gerilimler ve çelişkiler"))
        story.append(box(rows, "interp", label="YORUM · GERİLİMLER"))
    if a.get("deeper_meaning"):
        story += keep_heading(h3("Kitabın derin anlamı"))
        story.append(box(para_rows(a["deeper_meaning"]), "interp"))
    if a.get("relevance_today"):
        story += keep_heading(h3("Bugün için anlamı"), Paragraph(fmt(a["relevance_today"]), S.body))
    if a.get("daily_life_ideas"):
        story += keep_heading(h3("Gündelik hayata taşınabilecek fikirler"))
        story += bullets(a["daily_life_ideas"])
    return story


def _lessons(b: Book) -> list:
    a = b.d.get("analysis", {})
    lessons = a.get("lessons", [])
    story = section_header(6, "En Önemli Dersler",
                           f"Kitaptan çıkarılan {len(lessons)} ders: fikir, neden önemli olduğu, pratik bir örnek "
                           "ve kendi hayatınızda nasıl uygulayabileceğiniz.")
    for k, ls in enumerate(lessons, start=1):
        story.append(numbered_card(k, ls.get("title", ""), [
            ("Fikir", ls.get("idea", "")),
            ("Neden önemli", ls.get("why_important", "")),
            ("Örnek", ls.get("example", "")),
            ("Uygulama", ls.get("application", "")),
        ], ls.get("pages", "")))
    return story


def _practice(b: Book) -> list:
    a = b.d.get("analysis", {})
    story = section_header(7, "Pratik Uygulama",
                           "Kitabın fikirlerini davranışa dönüştürmek için başlanacak, bırakılacak ve farklı "
                           "düşünülecek şeyler; alışkanlıklar ve 7 günlük eylem planı.")
    story.append(h2("Başla · Bırak · Farklı düşün"))
    cols = [("BAŞLA", a.get("start_doing", [])), ("BIRAK", a.get("stop_doing", [])),
            ("FARKLI DÜŞÜN", a.get("think_differently", []))]
    width = (FRAME_W - 2 * 10) / 3
    from reportlab.platypus import Table, TableStyle
    from .theme import ACCENT, ACCENT_SOFT, NEUTRAL_SOFT, WHITE

    small_bullet = S.bullet.clone("sb", fontSize=9.4, leading=13.2, spaceAfter=3)
    cells = [[Paragraph(t, S.label) for t, _ in cols], [bullets(items, small_bullet) for _, items in cols]]
    t = Table(cells, colWidths=[width] * 3, hAlign="LEFT", spaceBefore=4, spaceAfter=12)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), NEUTRAL_SOFT),
        ("BACKGROUND", (0, 0), (0, -1), ACCENT_SOFT),
        ("LINEABOVE", (0, 0), (-1, 0), 2, ACCENT),
        ("LINEAFTER", (0, 0), (1, -1), 4, WHITE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(t)

    if a.get("habits_skills"):
        story += keep_heading(h2("Geliştirilebilecek alışkanlıklar ve beceriler"))
        story.append(data_table(["Alışkanlık / beceri", "Ne işe yarar?", "Nasıl yapılır?"],
                                [[h["name"], h["description"], h["how_to"]] for h in a["habits_skills"]],
                                [24, 36, 40]))
    if a.get("recommendations"):
        story += keep_heading(h2("Eyleme dönük öneriler"))
        story += numbered([f"<b>{fmt(r['action'], refs=False)}</b> — {fmt(r['detail'])}"
                           for r in a["recommendations"]], markup=True)
    plan = a.get("seven_day_plan", [])
    if plan:
        story += [CondPageBreak(300), h2("7 günlük uygulama planı")]
        rows = []
        for d in plan:
            tasks = bullets(d.get("tasks", []), S.bullet.clone("tb", fontSize=9.2, leading=12.6, spaceAfter=2))
            rows.append([Paragraph(f"<b>{d.get('day')}. gün</b>", S.td_bold),
                         [Paragraph(f"<b>{fmt(d.get('theme', ''), refs=False)}</b>", S.td)] + tasks,
                         Paragraph(fmt(d.get("reflection", "")), S.td),
                         Paragraph(fmt(d.get("related_chapters", "")), S.td_small)])
        story.append(data_table(["Gün", "Tema ve görevler", "Gün sonu sorusu", "Bölüm"], rows, [9, 48, 30, 13]))
    return story


def _final_notes(b: Book) -> list:
    f = b.d.get("final", {})
    story = section_header(8, "Son Okuma Notları",
                           "Tekrar ve hatırlama için yoğunlaştırılmış notlar.")
    story.append(h2("Merkezi mesaj"))
    story.append(box([Paragraph(fmt(f.get("central_message", "")), S.pull)], "key", label=""))
    if f.get("essential_ideas"):
        story += keep_heading(h2("En önemli 10 fikir"))
        story += numbered([f"<b>{fmt(i['idea'], refs=False)}</b> — {fmt(i['explanation'])}{ref_tag(i.get('pages', ''))}"
                           for i in f["essential_ideas"]], markup=True)
    if f.get("glossary"):
        story += keep_heading(h2("Temel kavramlar sözlüğü"))
        story.append(data_table(["Terim", "Özgün terim", "Tanım"],
                                [[g["term"], g.get("original_term", ""), g["definition"]] for g in f["glossary"]],
                                [22, 20, 58]))
    if f.get("names_events"):
        story += keep_heading(h2("Önemli isimler ve olaylar"))
        story.append(data_table(["İsim / olay", "Not"], [[x["name"], x["note"]] for x in f["names_events"]],
                                [28, 72]))
    if f.get("memorable_arguments"):
        story += keep_heading(h2("En akılda kalıcı argümanlar"))
        story += bullets([fmt(m["argument"], refs=False) + ref_tag(m.get("pages", ""))
                          for m in f["memorable_arguments"]], markup=True)
    if f.get("one_page_summary"):
        story += [PageBreak(), h2("Tek sayfalık genel özet")]
        story += [Paragraph(fmt(p), S.body) for p in f["one_page_summary"]]
    return story


def _quiz(b: Book) -> list:
    q = b.d.get("quiz", {})
    story = section_header(9, "Bilgi Testi",
                           "15 çoktan seçmeli, 10 açık uçlu, 5 eleştirel düşünme ve 5 derin anlama sorusu. "
                           "Ayrıntılı cevap anahtarı testin sonundadır.")
    letters = "ABCD"
    story.append(h2("A. Çoktan seçmeli sorular"))
    for k, mc in enumerate(q.get("multiple_choice", []), start=1):
        block = [Paragraph(f"{k}.&nbsp;&nbsp;{fmt(mc['question'], refs=False)}", S.question)]
        for j, opt in enumerate(mc.get("options", [])[:4]):
            block.append(Paragraph(f"<b>{letters[j]})</b>&nbsp;&nbsp;{fmt(opt, refs=False)}", S.option))
        story.append(KeepTogether(block))
    sections = [("B. Açık uçlu sorular", q.get("open_ended", [])),
                ("C. Eleştirel düşünme soruları", q.get("critical_thinking", [])),
                ("D. Derin anlama soruları", q.get("deep_understanding", []))]
    for title, items in sections:
        story += keep_heading(h2(title))
        for k, it in enumerate(items, start=1):
            story.append(Paragraph(f"{k}.&nbsp;&nbsp;{fmt(it['question'], refs=False)}", S.question))
            story.append(Spacer(1, 4))

    # cevap anahtarı
    story += [PageBreak(), h2("Cevap anahtarı", chapter_title="Cevap anahtarı", in_toc=True)]
    story.append(Paragraph(fmt("Her cevap, ilgili bölüm sayfalarıyla birlikte açıklanmıştır."), S.small))
    story.append(h3("A. Çoktan seçmeli"))
    summary = "   ".join(f"<b>{k}</b>-{mc['answer']}" for k, mc in enumerate(q.get("multiple_choice", []), start=1))
    story.append(box([Paragraph(summary, S.box_left)], "key", label="HIZLI BAKIŞ"))
    for k, mc in enumerate(q.get("multiple_choice", []), start=1):
        idx = letters.index(mc["answer"]) if mc.get("answer") in letters else 0
        opts = mc.get("options", [])
        correct = opts[idx] if idx < len(opts) else ""
        story.append(Paragraph(f"{k}.&nbsp;&nbsp;<b>{mc['answer']}) {fmt(correct, refs=False)}</b>"
                               + ref_tag(mc.get("pages", "")), S.question))
        story.append(Paragraph(fmt(mc.get("explanation", "")), S.answer))
    for title, items, field in [("B. Açık uçlu", q.get("open_ended", []), "model_answer"),
                                ("C. Eleştirel düşünme", q.get("critical_thinking", []), "guidance"),
                                ("D. Derin anlama", q.get("deep_understanding", []), "model_answer")]:
        story += keep_heading(h3(title))
        for k, it in enumerate(items, start=1):
            prefix = "İyi bir cevap şunları içermeli: " if field == "guidance" else ""
            story.append(Paragraph(f"{k}.&nbsp;&nbsp;{fmt(it['question'], refs=False)}" + ref_tag(it.get("pages", "")),
                                   S.question))
            story.append(Paragraph(f"<i>{prefix}</i>" + fmt(it.get(field, "")), S.answer))
    return story


def _engine_text(st: dict) -> str:
    if st.get("backend") == "agent":
        return "ajan modu (API anahtarı olmadan; aşamalar görev dosyaları üzerinden bir yapay zekâ ajanınca yanıtlandı)"
    return f"Claude API ({st.get('model', '')}, efor: {st.get('effort', '')})"


def _access(b: Book) -> list:
    ex = b.ex
    story = section_header(10, "Erişim Raporu ve Yöntem",
                           "Kaynak PDF'in ne kadarının okunabildiği ve rehberin nasıl üretildiği.")
    total = ex.get("total_pages", 0)
    unread = ex.get("unreadable_pages", [])
    ocr = ex.get("ocr_pages", [])
    empty = ex.get("empty_pages", [])
    if not unread:
        story.append(box([Paragraph(fmt(f"Kaynak PDF'in {total} sayfasının tamamı işlendi; okunamayan sayfa yok."
                                        + (f" {len(ocr)} taranmış sayfa OCR ile okundu." if ocr else "")), S.box)],
                         "key", label="ÖZET"))
    else:
        story.append(box([Paragraph(fmt(f"{total} sayfanın {len(unread)} tanesi okunamadı. Bu sayfaların içeriği "
                                        f"analize dahil edilemedi ve rehberde bu sayfalar hakkında çıkarım "
                                        f"yapılmadı."), S.box)], "warn", label="DİKKAT"))

    def plist(xs: list[int]) -> str:
        if not xs:
            return "yok"
        return ", ".join(f"PDF {x} (s. {b.ref(x)})" if b.ref(x) != f"PDF {x}" else f"PDF {x}" for x in xs[:60]) + \
            (" …" if len(xs) > 60 else "")

    not_analyzed = [u for u in b.units if not u.get("analyze")]
    pairs = [
        ("Kaynak dosya", ex.get("source_file", "")),
        ("Toplam PDF sayfası", str(total)),
        ("Okunabilen sayfa", f"{ex.get('readable_pages', 0)} / {total}"),
        ("Metin katmanından", str(len(ex.get("text_pages", [])))),
        ("OCR ile okunan", plist(ocr) + (f" · dil: {ex.get('ocr_language')}" if ocr else "")),
        ("Düşük OCR güveni", plist(ex.get("low_confidence_ocr_pages", []))),
        ("Boş sayfa", plist(empty)),
        ("Okunamayan sayfa", plist(unread)),
        ("Sayfa numaraları", {"pdf_labels": "PDF'teki sayfa etiketlerinden", "detected":
                              "Sayfa üst/alt bilgilerinden tespit edildi", "none": "Tespit edilemedi (PDF sırası)"}
         .get(ex.get("label_source", "none"), "")),
        ("Bölüm yapısı", {"outline": "PDF yer imlerinden", "heuristic": "Başlık biçimlerinden sezgisel olarak",
                          "llm": "Yapay zekâ ile sayfa dökümünden doğrulandı", "chunks": "Sabit parçalara bölündü",
                          "manual": "Elle düzeltildi"}.get(b.d.get("structure", {}).get("source", ""), "")),
        ("Analiz edilen birim", f"{len(b.analyzed)} (" + ", ".join(b.unit_label(u) for u in b.analyzed[:3])
         + (" …" if len(b.analyzed) > 3 else "") + ")"),
        ("Analiz dışı bırakılan", "; ".join(f"{u['title']} (s. {b.span(u)})" for u in not_analyzed) or "yok"),
        ("Toplam kelime", f"{ex.get('total_words', 0):,}".replace(",", ".")),
    ]
    story.append(kv_table(pairs, key_width=0.3))
    st = b.d.get("settings", {})
    story.append(h3("Yöntem"))
    story.append(Paragraph(fmt(
        "Metin PyMuPDF ile sayfa sayfa çıkarıldı; metin katmanı olmayan veya bozuk sayfalar Tesseract OCR ile "
        "okundu. Bölüm yapısı belirlendikten sonra her bölüm tam metniyle ayrı ayrı analiz edildi; kitap geneli "
        "bölümler (genel bakış, kavramlar, derin analiz, dersler, test) yalnızca bu bölüm notlarından sentezlendi. "
        "Sayfa referansları kitapta var olan sayfalara karşı otomatik olarak doğrulandı; alıntılar 15 kelimenin "
        f"altında tutuldu. Analiz motoru: {_engine_text(st)}."), S.body))
    not_analyzed_note = ("Analiz dışı bırakılan birimler (künye, içindekiler, dizin vb.) okundu ancak içerik "
                         "taşımadıkları için özetlenmedi.")
    story.append(Paragraph(fmt(not_analyzed_note), S.small))
    warns = b.d.get("quality_warnings", {})
    unresolved = [w for ws in warns.values() for w in ws if str(w).startswith("ÇÖZÜLMEDİ")]
    if unresolved:
        story.append(box(para_rows(unresolved[:12]), "warn", label="ÇÖZÜLEMEYEN KALİTE UYARILARI"))
    story.append(Spacer(1, 10))
    story.append(Paragraph(fmt(f"Rehber {tr_date(date.today())} tarihinde üretildi. Bu rehber kitabın yerine "
                               "geçmez; kitabı okumaya, tartışmaya ve tekrar etmeye yardımcı olmak için hazırlanmıştır."),
                           S.small))
    return story


# ---------------------------------------------------------------------------
# Ana fonksiyon
# ---------------------------------------------------------------------------


def build_pdf(data: dict, out_path: Path) -> int:
    b = Book(data)
    p = b.p
    ex = b.ex
    n_ch = len([u for u in b.analyzed if u["kind"] == "chapter"])
    meta_lines = [
        f"Kaynak: {ex.get('total_pages')} sayfa · {n_ch} bölüm · okunan sayfa {ex.get('readable_pages')}/{ex.get('total_pages')}",
        f"İçerik: bölüm bölüm analiz · kavramlar · derin analiz · "
        f"{len(data.get('analysis', {}).get('lessons', []))} ders · 7 günlük plan · 35 soruluk test",
        f"Hazırlanma tarihi: {tr_date(date.today())}",
    ]
    painter = make_cover_painter(
        title=b.title, subtitle=p.get("subtitle", ""), title_tr=p.get("title_tr", ""),
        author=p.get("author", ""), translator=p.get("translator", ""), desc=p.get("one_line", ""),
        meta_lines=meta_lines,
        note="Bu rehber kitabın tamamı okunarak hazırlanmıştır. Yazarın görüşleri ile rehberin yorumları "
             "birbirinden ayrı gösterilmiştir.")
    doc = GuideDoc(str(out_path), b.title, painter, {
        "title": f"{b.title} — Türkçe Okuma Rehberi",
        "author": p.get("author", ""),
        "subject": f"{b.title} kitabının bölüm bölüm Türkçe okuma rehberi",
        "keywords": "okuma rehberi, kitap özeti, analiz, Türkçe",
    })
    story: list = [NextPageTemplate("body"), PageBreak()]
    story += _toc_and_legend(b)
    for k, builder in enumerate((_overview, _chapter_section, _concepts, _people, _deep, _lessons, _practice,
                                 _final_notes, _quiz, _access)):
        # Ana bölüm, sayfanın yarısından fazlası boşsa aynı sayfada başlar; böylece bir önceki
        # bölümden taşan birkaç satır yüzünden neredeyse boş sayfalar oluşmaz.
        story += [PageBreak()] if k == 0 else [CondPageBreak(FRAME_H * 0.55), Spacer(1, 16)]
        story += builder(b)
    doc.multiBuild(story)
    return doc.page
