# Ajan görevleri

Bu klasör, rehberin API anahtarı olmadan (ajan modunda) üretilmesi içindir.

* `istekler/<aşama>.md` — her aşamanın tam görevi: sistem talimatı, kitap metni/notları ve
  doldurulacak JSON şeması.
* `yanitlar/<aşama>.json` — görevin yanıtı buraya, şemaya birebir uyan JSON olarak yazılır.
* `hatalar/<aşama>.txt` — yanıt doğrulamadan geçemezse sorunlar burada listelenir.

Tüm yanıtlar yazıldıktan sonra aynı komut yeniden çalıştırılır; araç yanıtları doğrular,
eksik aşamaları listeler veya PDF'i üretir. Aşamalar sırayla açılır: önce profil ve yapı,
sonra bölümler, en son kitap geneli sentez ve test.
