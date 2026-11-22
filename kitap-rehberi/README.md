# Kitap Okuma Rehberi

Herhangi bir kitap PDF'ini baştan sona okuyup **Türkçe, kapsamlı ve profesyonel tasarımlı bir okuma
rehberi PDF'i** (`Book_Reading_Companion_TR.pdf`) üreten Python aracı.

PDF'i yüklersiniz; araç:

1. Her sayfanın metnini çıkarır; metin katmanı olmayan (taranmış) sayfaları **OCR** ile okur ve hiçbir
   sayfayı sessizce atlamaz. Okunamayan sayfalar rapora yazılır.
2. Kitabın **basılı sayfa numaralarını** tespit eder; rehberdeki her referans (s. 45) kitapta gerçekten var olan
   bir sayfayı gösterir.
3. **Bölüm yapısını** bulur (PDF yer imleri → başlık biçimleri → yapay zekâ doğrulaması → sabit parçalar).
4. Her bölümü **tam metniyle** ayrı ayrı analiz eder, ardından kitap geneli sentezi yalnızca bu bölüm
   notlarından yapar. Her aşamanın sonucu JSON olarak kaydedilir; iş yarıda kalırsa kaldığı yerden devam eder.
5. Sonuçları otomatik **kalite kontrolünden** geçirir: soru/ders sayıları, sayfa referansları, alıntı uzunluğu.
6. reportlab ile A4 rehberi dizer ve **PDF'i doğrular** (bölümler, gömülü Türkçe fontlar, boş sayfa, sayılar).

## Rehberin içeriği

| # | Bölüm | İçerik |
|---|-------|--------|
| 01 | Kitaba Genel Bakış | künye, tarihsel/entelektüel arka plan (kitaptan / genel bilgi ayrımıyla), amaç, merkezi mesaj, ana soru, kimler okumalı |
| 02 | Bölüm Bölüm Ayrıntılı Analiz | her bölüm için ana konu, ayrıntılı anlatım, yazara göre argümanlar, örnekler, kavramlar, kişiler, gündelik örnekler, gözden kaçabilecek ayrıntılar, kısa alıntı, bağlantılar, değerlendirme |
| 03 | Temel Fikirler ve Kavramlar | en önemli fikirler, kavram tanımları (özgün terimleriyle), teoriler/çerçeveler, **kavram haritası**, karşılaştırma tabloları |
| 04 | Önemli Kişiler, Olaylar ve Örnekler | kişiler, kurumlar, **zaman çizelgesi**, vaka çalışmaları |
| 05 | Yazarın Düşüncesi ve Derin Analiz | varsayımlar, güçlü argümanlar (*Yazara göre* kutuları) ve zayıflıklar, çelişkiler, derin anlam (*Yorum* kutuları) |
| 06 | En Önemli Dersler | 15–20 ders: fikir, neden önemli, örnek, uygulama |
| 07 | Pratik Uygulama | başla / bırak / farklı düşün, alışkanlıklar, öneriler, **7 günlük plan** |
| 08 | Son Okuma Notları | merkezi mesaj, 10 temel fikir, sözlük, isimler, akılda kalıcı argümanlar, **tek sayfalık özet** |
| 09 | Bilgi Testi | 15 çoktan seçmeli, 10 açık uçlu, 5 eleştirel düşünme, 5 derin anlama sorusu + ayrıntılı cevap anahtarı |
| 10 | Erişim Raporu ve Yöntem | okunan/OCR/boş/okunamayan sayfalar, yöntem, kalite uyarıları |

Yazarın görüşleri ile rehberin yorumları iki ayrı kutu stiliyle gösterilir. Kitaptan alıntılar 15 kelimenin
altında tutulur ve seyrektir; geri kalan her şey kendi cümleleriyle anlatılır.

## Kurulum

```bash
cd kitap-rehberi
pip install -r requirements.txt
# Taranmış sayfalar için OCR (isteğe bağlı ama önerilir):
#   Debian/Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-tur tesseract-ocr-eng
#   macOS:         brew install tesseract tesseract-lang
#   Windows:       https://github.com/UB-Mannheim/tesseract/wiki  (Türkçe dil paketini seçin)
```

Türkçe karakterler için fontlar (Caladea ve Carlito, SIL OFL) pakete gömülüdür; ek font kurmanız gerekmez.

## Kullanım

### 1) Web arayüzü — PDF yükle, rehberi indir

```bash
export ANTHROPIC_API_KEY=...      # tam otomatik analiz için
python web.py                     # http://127.0.0.1:8000
```

Sayfada PDF'i seçip **Rehberi oluştur**'a basın; ilerleme çubuğu ve işlem günlüğü canlı güncellenir, iş bitince
**PDF'i indir** düğmesi çıkar. Aynı PDF tekrar yüklenirse hazır sonuç açılır.

### 2) Komut satırı

```bash
python -m rehber kitap.pdf                    # tam otomatik (Claude API)
python -m rehber kitap.pdf --tahmin           # yalnızca istek sayısı ve yaklaşık maliyet
python -m rehber kitap.pdf --efor xhigh       # daha derin analiz
python -m rehber kitap.pdf --cikti ~/Masaustu # PDF'i ayrıca bir klasöre kopyala
python -m rehber --is calisma/<is_klasoru> --sadece-pdf   # analizden PDF'i yeniden çiz
```

Varsayılan model `claude-opus-5-5`, analiz eforu `high`. Bölümler paralel (varsayılan 4 istek) işlenir; kitap
geneli sentezde bölüm notları istem önbelleğiyle (prompt caching) dört istekte paylaşılır. `--tahmin` çıktısı
kaba bir tahmindir; gerçek kullanım iş klasöründeki `usage.jsonl` dosyasına yazılır. Örnek: 49 sayfalık test
kitabı için tahmin yaklaşık 19 istektir.

### 3) API anahtarı olmadan: ajan modu

Claude Code gibi bir yapay zekâ ajanıyla çalışırken API anahtarı gerekmez:

```bash
python -m rehber kitap.pdf --motor ajan
```

Araç metni çıkarır, yapıyı bulur ve her aşama için `ajan/istekler/<aşama>.md` görev dosyası yazar (sistem
talimatı + bölüm metni + doldurulacak JSON şeması). Ajan yanıtı `ajan/yanitlar/<aşama>.json` olarak yazar ve
aynı komut yeniden çalıştırılır. Yanıtlar şemaya ve kalite kurallarına göre doğrulanır; sorun varsa
`ajan/hatalar/` altında listelenir. Aşamalar sırayla açılır: profil → bölümler → sentez → PDF.
Bekleyen görevler her zaman `ajan/GOREVLER.md` dosyasındadır.

## İş klasörü (yapılandırılmış analiz)

Her kitap `calisma/<ad>_<içerik-özeti>/` altında işlenir:

| Dosya | Ne içerir |
|-------|-----------|
| `pages.json`, `pages/` | her sayfanın metni, basılı numarası ve okuma yöntemi (text / ocr / empty / unreadable) |
| `extraction_report.json` | sayfa sayıları, OCR ve okunamayan sayfalar, dil, sayfa numarası kaynağı |
| `structure.json` | bölüm yapısı ve sayfa aralıkları (`structure_override.json` ile elle düzeltilebilir) |
| `analiz/profil.json` | kitap profili |
| `analiz/bolumler/uNN.json` | bölüm notları (bilgi tabanı) |
| `analiz/cekirdek.json`, `derin_analiz.json`, `son_notlar.json`, `test.json` | kitap geneli sentez |
| `analiz/rehber_verisi.json` | yukarıdakilerin tamamı tek dosyada |
| `analiz/kalite_uyarilari.json` | otomatik düzeltmeler ve çözülemeyen uyarılar |
| `rehber.md` | rehberin Markdown sürümü |
| `Book_Reading_Companion_TR.pdf` | **son rehber** |
| `dogrulama_raporu.json`, `onizleme/` | PDF doğrulama sonuçları ve sayfa önizlemeleri |
| `ozet.json`, `log.txt`, `progress.json` | özet, işlem günlüğü, ilerleme |

## Örnek

`ornek/` klasöründe kamu malı bir kitapla (Sun Tzu, *The Art of War*, Lionel Giles çevirisi, 1910) uçtan uca
üretilmiş bir örnek vardır:

- Girdi: `ornek/Sun_Tzu_The_Art_of_War.pdf` — 49 sayfa; 2 sayfası OCR testi için yalnızca görüntüdür, yer imi
  (outline) yoktur. `tools/make_test_book.py` ile düz metinden üretilmiştir.
- Çıktı: `ornek/Sun_Tzu_The_Art_of_War/Book_Reading_Companion_TR.pdf` — 89 sayfa, tüm doğrulamalar geçti.
- Bu örnekte analiz ajan modunda yapılmıştır (yanıtlar `ajan/yanitlar/` altında).

## Testler

```bash
python -m pytest -q
```

Testler; metin çıkarma ve OCR'yi, bölüm tespitini, kalite kurallarını, PDF üretimi ve doğrulamayı ve Claude API
motorunun tüm akışını (sahte bir API istemcisiyle, ağ olmadan) kapsar.

## Proje yapısı

```
rehber/
  extract.py     PDF → sayfa metni (PyMuPDF, pdfplumber yedeği, Tesseract OCR), basılı sayfa numaraları
  structure.py   bölüm yapısı (yer imleri, başlık sezgileri, sabit parçalar), uzun bölümleri bölme
  schemas.py     aşama şemaları (Pydantic) ve katı JSON şeması
  prompts.py     Türkçe sistem ve aşama talimatları
  llm.py         Claude API motoru (akış, yapılandırılmış çıktı, ret yedeği, maliyet kaydı) ve ajan motoru
  analyze.py     aşamalar, paralel işleme, kaldığı yerden devam
  quality.py     sayı kuralları, sayfa referansı doğrulama, alıntı denetimi
  export.py      Markdown dışa aktarımı
  render/        reportlab tasarımı: fontlar, tema, bileşenler, şablon, kurucu
  verify.py      PDF doğrulama ve önizlemeler
  pipeline.py    uçtan uca akış
web.py           yerel web arayüzü
tools/           test kitabı üretici
tests/           testler
```

## Sınırlar

- OCR kalitesi tarama kalitesine bağlıdır; düşük güvenli OCR sayfaları erişim raporunda listelenir. El yazısı ve
  karmaşık çok sütunlu düzenler hatalı okunabilir.
- Bölüm tespiti PDF'e göre değişir; yanlışsa `structure_override.json` ile düzeltilebilir.
- Rehber kitabın yerini tutmaz. Telifli kitaplarda yalnızca kişisel çalışma amacıyla, hakkına sahip olduğunuz
  kopyalarla kullanın.
