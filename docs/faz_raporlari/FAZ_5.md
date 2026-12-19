# Faz 5: Mobil uygulama, bildirim ve canlıya alma (H5)

**Tarih:** 2026-12-19
**Durum:** Teslimlerin hepsi canlıda; uçtan uca senaryo geçti. İki ölçüt **zamana bağlı** olarak açık:
- **Çalışma logu:** "Ardışık en az 3 günlük çalışma logu" 21.12.2026 sabahki günlük çalışmayla dolacak (§5).
- **Bildirim gecikmesi:** "Olay bildirimi en geç 60 dakikada" ölçütü 30 dakikalık zamanlamayla **karşılanmadı** (§4). Zamanlama 20 dakikaya indirildi; yeni ölçüm birkaç gün sürecek.

## 1. Teslim edilenler

| Teslim | Durum | Kanıt |
|---|---|---|
| Flutter dört sekme (Fiyat, Haberler, Tahmin, Takvim) ve olay ayrıntısı | ✅ | `mobile/lib/ui/`, ekran görüntüleri `docs/img/faz5_*.png` |
| FCM entegrasyonu | ✅ | Cihaz kaydı (`POST /devices`), uygulama açıkken uyarı, bildirime dokununca yönlendirme |
| Derin bağlantı | ✅ | `gramaltin://olay/<id>`, `gramaltin://tahmin` ve bildirim verisi `{"tur": "olay", "olay_id": ...}` / `{"tur": "tahmin"}` |
| Debug ve release APK | ✅ | Debug: yerelde. Release: GitHub Actions `apk.yml`, 52,5 MB, 30 gün saklanan artifact. Herkese açık Release yayımlanmıyor (ekip kararı, 19.12.2026). |
| `daily_pipeline.yml` canlıda | ✅ | Her gün UTC 02.30 (TSİ 05.30); §5 |
| `actor_watch.yml` canlıda | ✅ | 20 dakikada bir; her çalışmada RSS ve GDELT GKG (§4, §6) |
| Kuru çalıştırma kapatılarak gerçek bildirim | ✅ | `config/esikler.yaml` → `kuru_calistirma: false` ve GitHub Variable `BILDIRIM_KURU_CALISTIRMA=false` (19.12.2026). İş kaydı: "Kuru çalıştırma: kapalı (gerçek bildirim)". |
| Elle tetiklenen uçtan uca deneme | ✅ | `bildirim_deneme.yml` ve `python -m ml.notify.fcm --deneme` (§3) |

**Bildirim mimarisi (giden kutusu):**
- Olay işlenirken `bildirim_log` kaydı aynı veri tabanı işlemi içinde yazılıyor.
- Gönderim işlem commit edildikten **sonra** yapılıyor (`ml/notify/fcm.py`, FCM HTTP v1). İşlem geri alınırsa bildirim gitmiyor ve aynı kayıt iki kez gönderilmiyor.
- FCM'in geçersiz saydığı cihaz belirteçleri tablodan siliniyor.

**Firebase kurulumu:**
- Proje `gram-altin`; ayrı bir servis hesabı yalnızca `roles/firebasecloudmessaging.admin` yetkisiyle açıldı.
- Servis hesabı anahtarı yalnızca GitHub Secret `FCM_SERVICE_ACCOUNT_JSON` içinde; yerel kopyası silindi.
- Mobil uygulama Firebase'i `--dart-define` değerleriyle başlatıyor. `google-services.json` dosyası ve Gradle eklentisi yok; uygulamada gizli anahtar bulunmuyor.

## 2. Doğrulama

| Kontrol | Sonuç |
|---|---|
| `flutter analyze` | `No issues found!` |
| `flutter test` | `40 tests passed` (yasal uyarının dört sekmede de tam bir kez göründüğünü denetleyen test dahil) |
| `flutter build apk --release` | ✅ GitHub Actions (`apk.yml`). Yerelde derlenemiyor: klasör yolundaki "Masaüstü" kelimesi Flutter'ın release derlemesini bozuyor (bilinen hata). Debug derleme yerelde çalışıyor. |
| `pytest` (deponun tamamı, veri tabanı yok) | `206 passed, 42 skipped` (atlananlar veri tabanı gerektiren testler; CI'da şema işi ayrıca çalışıyor) |
| `ruff check .` / `ruff format --check .` | temiz / `93 files already formatted` |
| GitHub Actions CI | ✅ 4/4 iş (python, schema, secrets, flutter) |

**Denetimde yakalanan ve düzeltilen hatalar:**
- **Yasal uyarı eksikti:** Şerit yalnızca Tahmin ve Olay ekranlarındaydı. Fiyat, Haberler ve Takvim sekmelerinde yoktu. Ana iskelete, alt menünün hemen üstüne taşındı; artık sunucu uyanırken bile görünüyor.
- **Aktör taraması zaman zaman çöküyordu:** 18–19.12'de 5 tarama başarısız oldu. Tarama veri tabanı bağlantısını baştan açıp yavaş web isteklerini bekliyordu; TCMB sitesine ulaşılamadığında ya da GDELT beklemelerinde 4–5 dakika boşta kalınca Neon bağlantıyı kapatıyordu (`AdminShutdown`). Bağlantı artık kaynak başına ve web isteği bittikten sonra açılıyor (`8420bcb`). Bu değişiklikten sonraki taramalar başarılı.
- **Dar tarama penceresi:** Tarama yalnızca son 2 saatin haberlerine bakıyordu. GitHub'ın zamanlama gecikmeleri yüzünden haber kaçırma riski vardı; pencere 6 saate çıkarıldı. Tekrarlar `UNIQUE(kaynak, baslik, yayin_zamani)` ile eleniyor.
- **Mobil log sızıntısı:** Cihaz kaydı hatasında belirteç günlüğe düşebiliyordu; düzeltildi.
- **Release derlemesi:** `firebase_core` eklentisini incelerken Android lint aracı kendi içinde çöküyordu; release lint denetimi kapatıldı.

## 3. Uçtan uca senaryo

Yönergedeki zincir: elle tetiklenen iş akışı → veri tabanı → API → uygulama → test cihazına bildirim.

1. GitHub'da `Bildirim denemesi (uçtan uca)` iş akışı elle tetiklendi (run `50510241262`, commit `235fd74`).
2. İş akışı **sahte olay üretmedi.** En son yayımlanmış gerçek tahmine (18.12.2026, h=1) bağlı, "DENEME" etiketli bir `bildirim_log` kaydı yazdı (`id=2`), işlemi commit etti ve kaydı FCM ile gönderdi. İş kaydı:
   `FCM: {'kayit': 1, 'alici': 1, 'basarili': 1, 'silinen_belirtec': 0}`
3. Bildirim, Pixel 9 (API 37) emülatörüne yaklaşık 10 saniyede ulaştı:

   ![Deneme bildirimi](../img/faz5_deneme_bildirimi.png)

4. Bildirime dokununca uygulama **Tahmin** sayfasını açtı ve veriyi Render'daki API'den çekti. Sayfada "Son güncelleme: 19.12.2026 06:13 (TSİ)" ve yasal uyarı görünüyor ([ekran görüntüsü](../img/faz5_deneme_tahmin_sayfasi.png)).

**Olay bildirimi yolu da denendi (19.12.2026, 10.41 TSİ):**
- 274 numaralı gerçek olaya ("Finansal stres: VIX %+26.5, XLF %-2.7") bağlı bir deneme kaydı gönderildi.
- Bildirime dokununca olay ayrıntısı sayfası açıldı ([bildirim](../img/faz5_bildirim.png), [olay ayrıntısı](../img/faz5_olay_ayrintisi.png)).

**Deneme sınırı:** `bildirim_deneme.yml` her tahmin için en çok iki kez çalışır (h=1, h=5), çünkü `UNIQUE(tahmin_id, h, kuru_calistirma)` aynı tahmine üçüncü bir kayda izin vermez. Sonraki deneme için ertesi günün tahmini beklenir.

## 4. Kabul ölçütleri

| Ölçüt | Durum | Ölçüm |
|---|---|---|
| Tahmin her gün TSİ 09.00'dan önce yayımlanıyor | ✅ şimdiye kadar | 19.12: tahmin 06.13 TSİ'de yazıldı (zamanlanmış çalışma 06.10'da başladı, 4,5 dakika sürdü). 20 ve 21.12 bekleniyor (§5). |
| Olay bildirimi en geç 60 dakikada geliyor | ❌ 30 dk zamanlamayla karşılanmadı → 20 dk zamanlama ölçülecek | Aşağıda |
| Yasal uyarı her yerde görünüyor | ✅ | Dört sekme ve olay ayrıntısı (test: `ekran_test.dart`), her bildirim metni (`deneme_metni` testi ve şablon yasak kelime denetimi) |

**60 dakika ölçütü (aktör taraması, 18.12 14.00 – 19.12 16.15 UTC):**

| Ölçüm | Değer |
|---|---|
| Olması gereken zamanlanmış çalışma (30 dakikada bir) | ~52 |
| GitHub'ın gerçekten başlattığı | 33 (%63); 28'i başarılı, 5'i §2'deki bağlantı hatasıyla başarısız |
| Zamanlanan dakikaya göre başlama gecikmesi | medyan 22 dk, en çok 29 dk |
| Çalışma süresi | medyan 1,6 dk (yalnızca RSS), p95 9,8 dk (GDELT beklemeleri) |
| Ardışık iki başarılı tarama arası | medyan 52 dk, p95 161 dk, en çok 168 dk |

- **Sonuç:** Bir haberin yayımlanmasıyla bildirimin gelmesi arasındaki süre, iki tarama arasındaki boşluk artı çalışma süresi kadar. Bu süre ölçülen dönemde çoğu zaman 60 dakikayı aşıyordu.
- **Sebep:** GitHub, ücretsiz zamanlanmış işleri yoğunlukta geciktiriyor ve bir kısmını hiç başlatmıyor; bunu belgelerinde de belirtiyor.
- **Önlem:** Zamanlama 30 dakikadan **20 dakikaya** indirildi (`:07`, `:27`, `:47`; her çalışmada RSS ve GDELT GKG). GDELT artık istek sınırına takılmadığı için uzun beklemeler de kalktı (§6).
- **Neden 15 değil:**
  - Neon ücretsiz planında ayda 100 CU-saat kotası var ve her tarama veri tabanını en az 5 dakika uyanık tutuyor.
  - Kota aşılırsa veri tabanı ay sonuna kadar duruyor.
  - Tahmini kullanım: 20 dakikada ayda yaklaşık 45–60 CU-saat; 15 dakikada GitHub hiç atlamazsa yaklaşık 80 CU-saat.
- **Kalan risk:** Ücretsiz altyapıda 60 dakika **garanti edilemez**. Kesin garanti için tarama işinin sürekli açık bir sunucuda çalışması gerekir; bu da ücretli. Yeni zamanlamanın ölçümü birkaç gün sonra bu tabloya eklenecek.

## 5. Günlük hat çalışma logu

| Tarih (TSİ) | Tetikleyici | Sonuç | Not |
|---|---|---|---|
| 17.12 06.13 | zamanlanmış | atlandı | GitHub Secrets henüz tanımlı değildi; iş "atlandı" diyerek bitti (6 sn) |
| 18.12 06.15 | zamanlanmış | atlandı | Aynı sebep |
| 18.12 16.44 | elle | ❌ | FRED anahtarsız CSV adresi GitHub sunucularından yanıt vermedi; 30 dakikalık sınır aşıldı. Düzeltme: FRED API anahtarı, kaynak sırası, kısa zaman aşımları ve devre kesici. |
| 18.12 20.35 | elle | ✅ | Bütün kaynaklar "ok"; 17.12 tahmini yazıldı |
| **19.12 06.10** | **zamanlanmış** | ✅ | 18.12 tahmini 06.13'te yazıldı (h=1 yükseliş olasılığı 0,700; h=5 0,527; ikisi de "saf modeli geçemedi" notlu) |
| 19.12 12.42 | elle | ✅ | Doğrulama çalışması |
| 20.12 ~06.10 | zamanlanmış | bekleniyor | |
| 21.12 ~06.10 | zamanlanmış | bekleniyor | 3. ardışık gün |

Son iki satırı doldurmak için:
```bash
gh run list -R 2303022066-art/Tasar-m-Projesi -w daily_pipeline.yml -L 5
```

## 6. Kaynak durumu ve bilinen sınırlamalar

- **Resmî kaynaklar seyrek yayın yapıyor:** Tarama 18.12'de gerçekten çalışmaya başladığından beri Fed, ECB ve TCMB akışlarında tek yeni duyuru çıktı (ECB, 18.12). Haber hacmini artık GDELT taşıyor.
- **GDELT sorunu çözüldü (19.12.2026):**
  - **Sorun:** GDELT'in arama API'si (DOC API), GitHub sunucularından yapılan her denemede istek sınırına (429) takılıyordu; paylaşılan GitHub IP'leri GDELT'in IP başına sınırına giriyordu.
  - **Çözüm:** Okuyucu, GDELT'in her 15 dakikada düz dosya olarak yayımladığı GKG ham dosyalarına geçirildi; bu dosyalarda istek sınırı yok. İngilizce akışın yanında çeviri akışından Türkçe kaynaklar da alınıyor. İşlenen dosyaların adları Actions önbelleğinde tutuluyor, her tarama yalnızca yeni dosyaları indiriyor.
  - **Süzgeç:** Başlıkta izlenen aktör aranıyor; Trump için başlıkta ekonomi kelimesi de gerekiyor. Aynı başlığın kopyaları 2 gün içinde tek kayıt.
  - **İlk canlı çalışma:** 17 dosya indirildi, hiç hata yok; 14 uygun başlıktan 12'si yeni haber olarak yazıldı (IMF, Fed, Bessent, Trump'ın ticaret haberleri, TCMB'nin 2027 PPK takvimi). Haberler API'den uygulamaya geliyor. İkinci çalışma yalnızca 2 yeni dosya indirdi.
  - **Ek düzeltme:** Aktör eşleştirmede "Fed" artık harf duyarlı. Daha önce "fed-up FedEx driver" başlığı Fed sayılıyordu.
- **Yahoo Finance haberleri eklenmedi:** Altın için dönen haberlerin çoğu tık tuzağı içerikti; örneğin başlığında Scott Bessent geçen bir "zengin olma" yazısı yanlış "önemli olay" üretirdi. Ayrıca bu resmî bir API değil (19.12.2026).
- **Yapay zekâ yorumu (LLM) yok:** Yorumlar şablonla üretiliyor. Yönerge LLM destekli yorumu bahar dönemine bırakıyor; ekip şablonla devam kararı verdi (19.12.2026). Haber duygu skoru için FinBERT kullanılıyor.
- **Ücretsiz Render servisi:** 15 dakika istek almazsa uyuyor; ilk istek 17–22 saniye sürüyor. Bu sırada uygulama "Sunucu uyanıyor olabilir" mesajını ve önbelleği gösteriyor.
- **Emülatör üretim tablosunda:** Deneme emülatörünün belirteci üretim `cihaz` tablosunda duruyor ve gerçek bildirimleri de alıyor.

## 7. Açık işler

- [ ] 20 ve 21.12 günlük çalışmalarını §5'e eklemek (3 günlük log ölçütü).
- [ ] 20 dakikalık zamanlamada tarama aralıklarını yeniden ölçmek (§4).
- [ ] Ay sonunda Neon panelinden CU-saat kullanımını kontrol etmek.
- [ ] 07.02.2027: Lagarde'ın ECB'den ayrılışıyla `config/aktorler.yaml` güncellemesi.
