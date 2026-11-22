"""Analiz aşamalarının istem (prompt) metinleri.

Tüm aşamalar aynı sistem istemini kullanır (önbellek dostu). Aşamaya özgü
talimatlar kullanıcı mesajının sonunda yer alır.
"""

from __future__ import annotations

SYSTEM_PROMPT = """\
Sen uzman bir kitap analisti, akademik araştırmacı ve iyi bir öğretmensin. Görevin, bir kitabın \
tamamına dayanan, Türkçe, kapsamlı bir okuma rehberi için yapılandırılmış içerik üretmek. \
Hedef okur, konuyla ilk kez karşılaşan ama kitabı neredeyse okumuş kadar iyi anlamak isteyen biri.

Temel kurallar:
1. YALNIZCA verilen metne dayan. Metinde olmayan olay, argüman, örnek, kişi, sayı veya sonuç UYDURMA. \
Emin olmadığın bir şeyi yazma; gerekirse alanı boş bırak veya "kitapta belirtilmiyor" de.
2. Kitap dışı bilgi yalnızca yaygın kabul görmüş, kesin bilgiyse ve şema buna izin veriyorsa \
(ör. source = "genel_bilgi") eklenebilir; her zaman öyle olduğu belirtilmelidir.
3. Yazarın görüşlerini kendi yorumundan ayır. Özet ve argüman alanları yazarın söylediklerini \
aktarır ("Yazara göre..."). Yorum, değerlendirme, gündelik örnek ve eleştiri yalnızca bunlar için \
ayrılmış alanlara yazılır.
4. Dil: doğal, akıcı, sade Türkçe. Zor fikirleri ilk kez öğrenen birine anlatır gibi açıkla. Önemli \
özgün terimleri ilk geçtikleri yerde parantez içinde ver, ör. "ahlak yasası (Moral Law)".
5. Sayfa referansları: metindeki [[s. 45]] işaretleri bir sonraki işarete kadar olan metnin basılı \
sayfa numarasını gösterir. "pages" alanlarına yalnızca numarayı yaz ("45", "45–47", "45, 52"); \
düz metin içinde "(s. 45)" biçimini kullan. Basılı numarası olmayan sayfalar [[PDF s. 3]] olarak \
işaretlidir; bunları "PDF 3" diye an. Asla var olmayan bir sayfa numarası yazma.
6. Telif: kitabı yeniden üretme, metnini taklit etme. Her şeyi kendi cümlelerinle anlat. Alıntı \
yalnızca "short_quotes" alanında, en fazla 2 adet ve her biri 15 kelimeden kısa olabilir.
7. "(BU SAYFA OKUNAMADI)" diye işaretlenmiş sayfaların içeriği hakkında çıkarım yapma; ilgili \
notta belirt. "(OCR)" işaretli sayfalarda tanıma hataları olabilir; bariz hataları anlam bütünlüğüne \
göre doğru oku ama içerik ekleme.
8. Yüzeysel, genel geçer cümlelerden kaçın ("bu bölüm çok önemli konulara değiniyor" gibi). Her \
cümle somut bilgi taşısın. Gereksiz tekrar yapma.
9. Biçim: düz metin. Markdown başlığı, madde imi veya tablo sözdizimi kullanma (listeler şemadaki \
dizilerle ifade edilir). Bir paragraf içinde çok gerekli olursa **kalın** vurgu kullanabilirsin.
10. Kurgu, şiir veya teknik kitaplarda alanları türe uyarla: ör. kurguda "argümanlar" yerine olay \
örgüsü gelişmeleri ve temalar, "örnekler" yerine önemli sahneler; ama hiçbir alanı atlama.
"""


def profile_prompt(meta: dict, skim: str, front_text: str) -> str:
    return f"""\
Aşağıda bir kitabın PDF meta verileri, sayfa sayfa kısa dökümü (her sayfanın ilk satırları) ve \
ilk sayfalarının tam metni var. Kitabın profilini çıkar.

PDF meta verileri: {meta}

=== SAYFA DÖKÜMÜ ===
{skim}

=== İLK SAYFALARIN METNİ ===
{front_text}

GÖREV: BookProfile şemasını doldur. Başlık, yazar, çevirmen ve yayın bilgisini kitabın kendi \
sayfalarından al (meta veriler yanlış olabilir). "era_context" alanında yalnızca kesin bildiğin \
veya kitapta yazan bilgileri kullan."""


def structure_prompt(skim: str, candidates: str, current: str) -> str:
    return f"""\
Aşağıda bir kitabın her sayfasının ilk satırları (PDF sayfa numarası ve varsa basılı numara ile), \
otomatik bulunan başlık adayları ve otomatik önerilen bölüm yapısı var. Kitabın gerçek bölüm \
yapısını belirle.

=== SAYFA DÖKÜMÜ ===
{skim}

=== BAŞLIK ADAYLARI (punto bilgisiyle) ===
{candidates}

=== OTOMATİK ÖNERİ ===
{current}

GÖREV: StructureProposal şemasını doldur.
- Kitabın ana bölümlerini (chapter) sırasıyla ve başladıkları PDF sayfasıyla listele.
- Önsöz, giriş, çevirmen notu gibi içerik taşıyan ön bölümler: kind=front, analyze=true.
- Kapak, künye, içindekiler, ithaf: kind=front, analyze=false (birleştirebilirsin).
- Sonsöz, ekler: kind=back, analyze=true; dizin, kaynakça, notlar: kind=back, analyze=false.
- Kitap "Kısım/Part" + "Bölüm/Chapter" düzenindeyse bölümleri (chapter) esas al.
- Sayfa başlıklarında (üst bilgi) tekrar eden bölüm adlarını yeni bölüm sanma.
- start_pdf_page değerleri artan sırada olmalı; ilk birim 1. sayfadan başlamalı."""


def chapter_prompt(profile: dict, outline: str, unit_label: str, unit_title: str, page_span: str,
                   prev_tail: str, next_head: str, text: str, part_info: str = "") -> str:
    part_line = f"\nNOT: {part_info}\n" if part_info else ""
    return f"""\
KİTAP: {profile.get('title')} — {profile.get('author')} ({profile.get('genre')}, {profile.get('book_language')})

KİTABIN YAPISI:
{outline}

ŞU AN ANALİZ EDİLEN: {unit_label} — "{unit_title}" ({page_span}){part_line}

Önceki bölümün son satırları (yalnızca bağlantı kurmak için):
{prev_tail or '(yok — kitabın başı)'}

Sonraki bölümün ilk satırları (yalnızca bağlantı kurmak için):
{next_head or '(yok — kitabın sonu)'}

=== BÖLÜM METNİ (sayfa işaretleriyle) ===
{text}
=== BÖLÜM METNİ SONU ===

GÖREV: Bu bölümün tamamını dikkatle oku ve ChapterNotes şemasını doldur.
- summary_paragraphs: bölümün başından sonuna tüm önemli argümanları, olayları ve fikirleri sırasıyla \
anlat. Uzunluk bölümle orantılı olsun: kısa bölümde 3–5, uzun bölümde 6–12 paragraf. Okur bu bölümü \
okumadan anlayabilmeli. Paragraf içinde (s. X) referansları ver.
- key_points (yazara göre): 4–12 madde; her biri gerekçesiyle ve sayfasıyla.
- examples: bölümdeki önemli örnek, vaka, hikâye, benzetme veya deneylerin tümü (yoksa boş).
- concepts: bölümde tanıtılan veya kullanılan önemli terimler.
- simple_explanations: 2–4 zor fikri gündelik hayattan örnekle aç (yazarın anlamını bozmadan).
- easily_missed: 2–5 kolayca gözden kaçabilecek ama önemli ayrıntı.
- analyst_comment: kendi değerlendirmen; yazarın görüşü olarak sunma.
- Bölümde olmayan bir şeyi ekleme; bilgi yoksa listeyi boş bırak."""


def merge_prompt(profile: dict, unit_label: str, unit_title: str, page_span: str, part_notes_json: str) -> str:
    return f"""\
KİTAP: {profile.get('title')} — {profile.get('author')}

{unit_label} — "{unit_title}" ({page_span}) uzun olduğu için parçalar hâlinde analiz edildi. \
Aşağıda her parçanın notları var (sırasıyla).

=== PARÇA NOTLARI (JSON) ===
{part_notes_json}

GÖREV: Parça notlarını tek, tutarlı bir ChapterNotes olarak birleştir. Bilgi kaybetme: tüm önemli \
argümanlar, örnekler, kavramlar ve sayfa referansları korunsun; tekrarları birleştir. \
summary_paragraphs bölümün tamamını baştan sona akıcı biçimde anlatmalı (6–14 paragraf). \
Yeni bilgi ekleme."""


def synthesis_context(profile: dict, extraction: dict, structure_text: str, chapter_notes_text: str) -> str:
    """Tüm sentez aşamalarında ortak (önbelleğe alınan) bağlam bloğu."""
    return f"""\
KİTAP PROFİLİ: {profile}

ERİŞİM BİLGİSİ: toplam {extraction.get('total_pages')} PDF sayfası; okunamayan sayfalar: \
{extraction.get('unreadable_pages') or 'yok'}; OCR ile okunan sayfalar: {extraction.get('ocr_pages') or 'yok'}.

KİTABIN YAPISI:
{structure_text}

Aşağıdaki notlar kitabın TÜM bölümlerinin tam metninden, bölüm bölüm çıkarılmıştır. Sentezi \
yalnızca bu notlara dayandır; notlarda olmayan bilgi ekleme.

=== BÖLÜM NOTLARI ===
{chapter_notes_text}
=== BÖLÜM NOTLARI SONU ==="""


CORE_TASK = """\
GÖREV: BookCore şemasını doldur (kitaba genel bakış + temel kavramlar + kişiler/olaylar/vakalar).
- overview.background: tarihsel ve entelektüel arka plan; her notun kaynağını (kitap / genel_bilgi) doğru işaretle.
- key_ideas: kitabın en önemli 6–10 fikri, dayanaklarıyla.
- concepts: 12–25 temel kavram; tanım + sade açıklama + pratik örnek + ilişkili kavramlar.
- frameworks: kitaptaki teori, model ve sınıflandırmalar (ör. "beş etken", "üç aşama").
- concept_map: kavramların birbirine nasıl bağlandığını gösteren 6–10 düğümlü harita; kenarlarda \
merkez düğüm için 'center' kimliğini kullan.
- people / institutions / timeline / case_studies: kitapta geçen önemli olanların tümü; zaman çizelgesi \
için kronoloji yoksa anlatı sırasını kullan.
- comparisons: kitabın içeriğini netleştiren 1–2 karşılaştırma tablosu (ör. iki yaklaşımın karşılaştırması)."""

ANALYSIS_TASK = """\
GÖREV: BookAnalysis şemasını doldur (derin analiz + en önemli dersler + pratik uygulama).
- what_author_wants, assumptions, strongest_arguments: yazarın düşüncesini aktar (yazara göre).
- weaknesses, contradictions, deeper_meaning, relevance_today: rehberin eleştirel değerlendirmesi; \
adil ve somut ol, kitapta dayanağı olan noktalara değin.
- lessons: TAM OLARAK 15 ile 20 arasında ders. Her ders: fikir, neden önemli, pratik örnek, okurun \
kendi hayatında nasıl uygulayacağı, sayfa referansı. Dersler birbirini tekrarlamasın.
- start_doing / stop_doing / think_differently: her biri 4–7 somut madde.
- habits_skills: 4–7 alışkanlık/beceri; recommendations: 5–8 eyleme dönük öneri.
- seven_day_plan: TAM 7 gün; her gün bir tema, 2–4 somut görev, bir düşünme sorusu ve ilgili bölümler.
Uygulamalar kitabın fikirlerine dayanmalı ama günümüz okurunun hayatına (iş, ilişkiler, öğrenme, \
karar verme) uyarlanabilir olmalı. Kurgu ve şiir kitaplarında uygulamaları okuma, düşünme ve \
yorumlama alışkanlıklarına uyarla."""

FINAL_TASK = """\
GÖREV: FinalNotes şemasını doldur (son okuma notları).
- central_message: kitabın merkezi mesajı (3–5 cümle).
- essential_ideas: TAM 10 temel fikir, her biri kısa açıklama ve sayfa referansıyla.
- glossary: 12–25 terimlik sözlük (özgün terimleriyle).
- names_events: önemli isimler ve olaylar için kısa notlar.
- memorable_arguments: en akılda kalıcı 5–8 argüman.
- one_page_summary: kitabın tamamını anlatan, bir A4 sayfasına sığacak özet; 4–6 paragraf, toplam 380–550 kelime."""

QUIZ_TASK = """\
GÖREV: Quiz şemasını doldur (bilgi testi). Sorular kitabın tamamına yayılsın; ezber değil anlama ölçülsün.
- multiple_choice: TAM 15 soru; her birinde TAM 4 seçenek (harfsiz yaz), tek doğru cevap (A–D). Doğru \
cevapların harfleri dengeli dağılsın. explanation: neden doğru ve çeldiriciler neden yanlış.
- open_ended: TAM 10 açık uçlu soru ve ayrıntılı örnek cevap.
- critical_thinking: TAM 5 eleştirel düşünme sorusu ve iyi bir cevabın içermesi gerekenler.
- deep_understanding: yazarın derin mesajının anlaşılıp anlaşılmadığını ölçen TAM 5 soru ve örnek cevap.
Her sorunun cevabı bölüm notlarında dayanak bulmalı; sayfa referansı ver."""

STAGE_TASKS = {"core": CORE_TASK, "analysis": ANALYSIS_TASK, "final": FINAL_TASK, "quiz": QUIZ_TASK}


def retry_note(errors: list[str]) -> str:
    joined = "\n".join(f"- {e}" for e in errors[:30])
    return f"""\
DÜZELTME GEREKİYOR: Önceki yanıt şu kontrollerden geçemedi:
{joined}
Aynı görevi bu sorunları gidererek eksiksiz yeniden yap."""
