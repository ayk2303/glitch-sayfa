"""Analiz aşamalarının veri şemaları (Pydantic).

Bu şemalar hem Claude API'nin yapılandırılmış çıktı (JSON schema) kısıtı olarak
hem de ajan modunda doldurulacak yanıt dosyalarının sözleşmesi olarak kullanılır.
Sayı kısıtları (ör. tam 15 soru) JSON şemasında desteklenmediği için
``rehber.quality`` içinde ayrıca doğrulanır.

Alan adları İngilizce, içerik Türkçedir. ``pages`` alanları kitabın basılı sayfa
numaralarını "s." öneki olmadan içerir: "45", "45–47", "45, 52" veya
basılı numarası olmayan sayfalar için "PDF 3".
"""

from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PAGES = "Basılı sayfa numaraları, 's.' öneki olmadan: '45', '45–47' veya '45, 52'. Bilinmiyorsa boş."


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Aşama 0: kitap profili ve yapı doğrulama
# ---------------------------------------------------------------------------

Genre = Literal[
    "kurgu_disi_genel", "kisisel_gelisim", "is_ve_yonetim", "felsefe", "tarih", "bilim",
    "psikoloji", "din_ve_maneviyat", "biyografi", "akademik", "teknik", "siyaset_ve_toplum",
    "strateji_ve_askeri", "edebiyat_roman", "oyku", "siir", "tiyatro", "diger",
]


class BookProfile(_M):
    title: str = Field(description="Kitabın özgün adı (kitapta yazdığı gibi)")
    title_tr: str = Field(description="Adın Türkçesi (kitap zaten Türkçeyse aynısı)")
    subtitle: str = Field(description="Alt başlık; yoksa boş")
    author: str
    translator: str = Field(description="Çevirmen; yoksa boş")
    publication_info: str = Field(description="Kitapta belirtilen yayın/baskı bilgisi; yoksa boş")
    book_language: str = Field(description="Kitabın dili, Türkçe adıyla (ör. 'İngilizce')")
    genre: Genre
    is_fiction: bool
    field: str = Field(description="Alan / disiplin (Türkçe)")
    one_line: str = Field(description="Kitabı tek cümlede anlatan Türkçe tanım")
    era_context: str = Field(description="Kitabın yazıldığı dönem ve bağlam; yalnızca kesin bilgiler")
    reading_notes: str = Field(description="Metinle ilgili dikkat edilmesi gerekenler (çeviri, eksik sayfa vb.); yoksa boş")


class StructUnit(_M):
    kind: Literal["front", "chapter", "back"] = Field(
        description="front: önsöz/giriş vb.; chapter: ana bölüm; back: sonsöz, ekler, dizin vb.")
    title: str = Field(description="Bölümün kitaptaki adı")
    start_pdf_page: int = Field(description="Bölümün başladığı PDF sayfası (PDF numarası, basılı değil)")
    analyze: bool = Field(description="İçerik analizi yapılmalı mı? Dizin, kaynakça, künye, içindekiler: false")


class StructureProposal(_M):
    units: list[StructUnit]
    notes: str = Field(description="Yapıyla ilgili kısa açıklama (ör. 'Kitap 3 kısım, 14 bölüm')")


# ---------------------------------------------------------------------------
# Aşama 1: bölüm notları
# ---------------------------------------------------------------------------


class KeyPoint(_M):
    point: str = Field(description="Yazarın argümanı / iddiası / olay örgüsündeki gelişme (kısa başlık)")
    explanation: str = Field(description="Ayrıntılı açıklama; yazarın gerekçesi ve dayanakları")
    pages: str = Field(description=PAGES)


class Example(_M):
    title: str
    description: str = Field(description="Örneğin / vakanın / deneyin / sahnenin anlatımı")
    purpose: str = Field(description="Yazar bu örneği neyi göstermek için kullanıyor?")
    pages: str = Field(description=PAGES)


class Concept(_M):
    term: str = Field(description="Kavramın Türkçe karşılığı")
    original_term: str = Field(description="Kitaptaki özgün terim (ör. İngilizce); Türkçe kitapta boş")
    definition: str = Field(description="Kitaptaki anlamına sadık, sade tanım")
    pages: str = Field(description=PAGES)


class Entity(_M):
    name: str
    role: str = Field(description="Bu bölümdeki rolü / önemi")
    pages: str = Field(description=PAGES)


class Event(_M):
    when: str = Field(description="Tarih veya zaman ifadesi; yoksa olayın sırası")
    what: str
    pages: str = Field(description=PAGES)


class SimpleExplanation(_M):
    idea: str = Field(description="Zor fikir veya kavram")
    everyday_example: str = Field(description="Gündelik hayattan, yazarın anlamını bozmayan basit örnek (rehberin yorumu)")


class Detail(_M):
    detail: str
    pages: str = Field(description=PAGES)


class Quote(_M):
    text: str = Field(description="Kitaptan 15 kelimeden KISA alıntı, özgün dilinde")
    translation: str = Field(description="Alıntının Türkçesi (kitap Türkçeyse boş)")
    pages: str = Field(description=PAGES)


class ChapterNotes(_M):
    title_tr: str = Field(description="Bölüm adının Türkçesi")
    main_topic: str = Field(description="Bölümün ana konusu (2–4 cümle)")
    purpose: str = Field(description="Yazarın bu bölümdeki amacı (2–4 cümle)")
    summary_paragraphs: list[str] = Field(
        description="Ayrıntılı anlatım paragrafları; bölümü okumadan anlamaya yetecek kadar ayrıntılı, "
                    "her paragraf 80–160 kelime; paragraf içinde (s. 45) biçiminde sayfa referansı ver")
    key_points: list[KeyPoint] = Field(description="Yazara göre: temel argümanlar / olay örgüsü gelişmeleri")
    examples: list[Example] = Field(description="Önemli örnekler, vaka çalışmaları, hikâyeler, deneyler")
    key_messages: list[str] = Field(description="Yazarın bu bölümdeki temel mesajları")
    concepts: list[Concept]
    people: list[Entity] = Field(description="Kişiler, karakterler, kurumlar, yerler")
    events: list[Event] = Field(description="Önemli olaylar / dönüm noktaları; yoksa boş liste")
    simple_explanations: list[SimpleExplanation] = Field(description="Zor kavramların gündelik örneklerle açıklanması")
    easily_missed: list[Detail] = Field(description="Kolayca gözden kaçabilecek önemli ayrıntılar")
    short_quotes: list[Quote] = Field(description="En fazla 2 kısa alıntı (her biri 15 kelimeden az)")
    connections_previous: str = Field(description="Önceki bölüm(ler)le bağlantı; ilk bölümse kitabın girişiyle")
    connections_next: str = Field(description="Sonraki bölüme nasıl zemin hazırlıyor")
    analyst_comment: str = Field(description="DEĞERLENDİRME (rehberin yorumu): bölümün güçlü/zayıf yanları, önemi")
    coverage_note: str = Field(description="Okunamayan/eksik sayfa varsa açıklama; yoksa boş")


# ---------------------------------------------------------------------------
# Aşama 2a: kitap geneli — çekirdek
# ---------------------------------------------------------------------------


class ContextNote(_M):
    text: str
    source: Literal["kitap", "genel_bilgi"] = Field(
        description="kitap: metinde geçiyor; genel_bilgi: kitap dışı, yaygın kabul görmüş kesin bilgi")
    pages: str = Field(description=PAGES)


class Audience(_M):
    reader: str
    reason: str


class Overview(_M):
    background: list[ContextNote] = Field(description="Tarihsel ve entelektüel arka plan notları")
    author_note: str = Field(description="Yazar hakkında kitaptan çıkarılabilenler (+ kesin genel bilgi, belirterek)")
    why_written: str = Field(description="Yazarın kitabı neden yazdığı")
    purpose: str = Field(description="Ana amaç")
    central_message: str
    central_question: str = Field(description="Kitabın yanıtlamaya çalıştığı ana soru")
    structure_overview: str = Field(description="Kitabın kurgusu: bölümler nasıl ilerliyor")
    audience: list[Audience] = Field(description="Kimler okumalı ve neden")


class KeyIdea(_M):
    idea: str
    explanation: str
    evidence: str = Field(description="Yazarın dayanakları / destekleyici kanıtlar")
    pages: str = Field(description=PAGES)


class ConceptFull(_M):
    term: str
    original_term: str
    definition: str
    explanation: str = Field(description="Sade dille açıklama")
    example: str = Field(description="Pratik örnek")
    related: list[str] = Field(description="İlişkili kavramlar (bu listedeki terimlerle)")
    pages: str = Field(description=PAGES)


class Framework(_M):
    name: str
    description: str
    components: list[str]
    pages: str = Field(description=PAGES)


class MapNode(_M):
    id: str = Field(description="Kısa kimlik (ör. 'n1')")
    label: str = Field(description="En fazla 4 kelimelik etiket")


class MapEdge(_M):
    source: str = Field(description="Kaynak düğüm kimliği")
    target: str = Field(description="Hedef düğüm kimliği")
    label: str = Field(description="İlişki (1–3 kelime, ör. 'gerektirir')")


class ConceptMap(_M):
    center: str = Field(description="Merkez kavram (en fazla 4 kelime)")
    nodes: list[MapNode] = Field(description="6–10 düğüm (merkez hariç)")
    edges: list[MapEdge] = Field(description="Düğümler arası ilişkiler; 'center' kimliği merkezi belirtir")


class Person(_M):
    name: str
    role: str
    significance: str
    pages: str = Field(description=PAGES)


class Institution(_M):
    name: str
    kind: str = Field(description="kurum / yer / grup / eser vb.")
    description: str
    pages: str = Field(description=PAGES)


class TimelineItem(_M):
    date: str = Field(description="Tarih veya dönem; kronoloji yoksa anlatı sırası")
    event: str
    significance: str
    pages: str = Field(description=PAGES)


class CaseStudy(_M):
    title: str
    summary: str
    lesson: str
    contribution: str = Field(description="Ana mesaja katkısı")
    pages: str = Field(description=PAGES)


class ComparisonTable(_M):
    title: str
    columns: list[str] = Field(description="2–4 sütun başlığı")
    rows: list[list[str]] = Field(description="Her satır sütun sayısı kadar hücre içerir")
    note: str = Field(description="Tablo hakkında kısa not; yoksa boş")


class BookCore(_M):
    overview: Overview
    key_ideas: list[KeyIdea] = Field(description="Kitabın en önemli 6–10 fikri")
    concepts: list[ConceptFull] = Field(description="Temel terminoloji: 12–25 kavram")
    frameworks: list[Framework] = Field(description="Teoriler, modeller, çerçeveler; yoksa boş")
    concept_map: ConceptMap
    people: list[Person]
    institutions: list[Institution]
    timeline: list[TimelineItem] = Field(description="Kronolojik veya anlatı sırasına göre önemli olaylar")
    case_studies: list[CaseStudy]
    comparisons: list[ComparisonTable] = Field(description="1–2 karşılaştırma tablosu")


# ---------------------------------------------------------------------------
# Aşama 2b: derin analiz, dersler, uygulama
# ---------------------------------------------------------------------------


class Assumption(_M):
    assumption: str
    explanation: str


class StrongArgument(_M):
    argument: str
    why_strong: str
    pages: str = Field(description=PAGES)


class Weakness(_M):
    issue: str
    explanation: str


class Tension(_M):
    tension: str
    explanation: str
    pages: str = Field(description=PAGES)


class Lesson(_M):
    title: str
    idea: str
    why_important: str
    example: str = Field(description="Pratik örnek")
    application: str = Field(description="Okurun kendi hayatında nasıl uygulayacağı")
    pages: str = Field(description=PAGES)


class Habit(_M):
    name: str
    description: str
    how_to: str


class Recommendation(_M):
    action: str
    detail: str


class DayPlan(_M):
    day: int
    theme: str
    tasks: list[str] = Field(description="2–4 somut görev")
    reflection: str = Field(description="Gün sonu düşünme sorusu")
    related_chapters: str = Field(description="İlgili bölüm(ler), ör. 'Bölüm 3, 5'")


class BookAnalysis(_M):
    what_author_wants: str = Field(description="Yazar okurun gerçekte neyi anlamasını istiyor?")
    assumptions: list[Assumption]
    strongest_arguments: list[StrongArgument]
    weaknesses: list[Weakness] = Field(description="Zayıflıklar ve sınırlılıklar (rehberin değerlendirmesi)")
    contradictions: list[Tension] = Field(description="Gerilimler / çelişkiler; yoksa boş liste")
    deeper_meaning: list[str] = Field(description="Kitabın derin anlamı (2–4 paragraf)")
    relevance_today: str
    daily_life_ideas: list[str]
    lessons: list[Lesson] = Field(description="15–20 ders")
    start_doing: list[str]
    stop_doing: list[str]
    think_differently: list[str]
    habits_skills: list[Habit]
    recommendations: list[Recommendation]
    seven_day_plan: list[DayPlan] = Field(description="Tam 7 gün")


# ---------------------------------------------------------------------------
# Aşama 2c: son okuma notları
# ---------------------------------------------------------------------------


class EssentialIdea(_M):
    idea: str
    explanation: str
    pages: str = Field(description=PAGES)


class GlossaryItem(_M):
    term: str
    original_term: str
    definition: str


class NameNote(_M):
    name: str
    note: str


class Memorable(_M):
    argument: str
    pages: str = Field(description=PAGES)


class FinalNotes(_M):
    central_message: str
    essential_ideas: list[EssentialIdea] = Field(description="Tam 10 fikir")
    glossary: list[GlossaryItem]
    names_events: list[NameNote]
    memorable_arguments: list[Memorable]
    one_page_summary: list[str] = Field(description="Tek sayfalık özet: 4–6 paragraf, toplam 380–550 kelime")


# ---------------------------------------------------------------------------
# Aşama 2d: bilgi testi
# ---------------------------------------------------------------------------


class MultipleChoice(_M):
    question: str
    options: list[str] = Field(description="Tam 4 seçenek, harfsiz metin")
    answer: Literal["A", "B", "C", "D"]
    explanation: str = Field(description="Doğru cevabın gerekçesi ve çeldiricilerin neden yanlış olduğu")
    pages: str = Field(description=PAGES)


class OpenQuestion(_M):
    question: str
    model_answer: str = Field(description="Ayrıntılı örnek cevap")
    pages: str = Field(description=PAGES)


class CriticalQuestion(_M):
    question: str
    guidance: str = Field(description="İyi bir cevapta bulunması gereken noktalar")
    pages: str = Field(description=PAGES)


class Quiz(_M):
    multiple_choice: list[MultipleChoice] = Field(description="Tam 15 soru")
    open_ended: list[OpenQuestion] = Field(description="Tam 10 soru")
    critical_thinking: list[CriticalQuestion] = Field(description="Tam 5 soru")
    deep_understanding: list[OpenQuestion] = Field(description="Yazarın derin mesajını ölçen tam 5 soru")


# ---------------------------------------------------------------------------
# JSON Schema dönüştürme (yapılandırılmış çıktı için katı şema)
# ---------------------------------------------------------------------------

_DROP_KEYS = {"title", "default", "minItems", "maxItems", "minLength", "maxLength", "minimum",
              "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "pattern"}


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic şemasını Claude yapılandırılmış çıktısına uygun katı şemaya çevirir.

    Tüm nesnelerde ``additionalProperties: false`` ve tüm alanlar zorunlu;
    desteklenmeyen kısıtlar kaldırılır; ``$ref`` yanındaki ek anahtarlar atılır.
    """
    schema = copy.deepcopy(model.model_json_schema())

    def walk(node: Any, is_mapping: bool = False) -> Any:
        if isinstance(node, dict):
            if is_mapping:  # "properties" / "$defs": anahtarlar alan adıdır, atılmaz
                return {k: walk(v) for k, v in node.items()}
            if "$ref" in node:
                return {"$ref": node["$ref"]}
            out = {
                k: walk(v, is_mapping=k in ("properties", "$defs"))
                for k, v in node.items()
                if k not in _DROP_KEYS
            }
            if out.get("type") == "object" and "properties" in out:
                out["additionalProperties"] = False
                out["required"] = list(out["properties"].keys())
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


STAGE_MODELS: dict[str, type[BaseModel]] = {
    "profile": BookProfile,
    "structure": StructureProposal,
    "chapter": ChapterNotes,
    "core": BookCore,
    "analysis": BookAnalysis,
    "final": FinalNotes,
    "quiz": Quiz,
}
