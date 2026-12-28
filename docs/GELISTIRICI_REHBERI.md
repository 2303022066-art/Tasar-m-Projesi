# Geliştirici Rehberi: Gram Altın Yön Tahmini ve Olay Uyarıları

Bu belge projeye yeni katılan ekip arkadaşı içindir. Projenin nerede durduğunu, hangi servislere bağlı olduğunu, nasıl çalıştığını ve nasıl geliştirme yapılacağını tek yerde toplar.

**Son güncelleme:** 19.12.2026
**Durum:** Faz 0–4 tamamlandı ve onaylandı. Faz 5 (mobil uygulama ve bildirimler) canlıda; rapor: `docs/faz_raporlari/FAZ_5.md`. Açık kalan iki ölçüt zamana bağlı (§10).

> Bu belgede hiçbir gizli bilgi (parola, API anahtarı, bağlantı dizesi) yoktur ve olmamalıdır. Gizli değerler yalnızca `.env` dosyasında (depoya girmez) ve GitHub Secrets'ta durur.

---

## 1. Proje ne yapıyor?

Gram altın için iki şey üretiyor:

1. **Günlük tahmin:** Her sabah 1 ve 5 iş günü sonrası için yön olasılığı ve getiri aralığı (Q10–Q90).
2. **Olay uyarısı:** Fed, TCMB, ECB gibi aktörlerden önemli bir haber gelince, geçmişteki benzer olaylarda gram altının nasıl hareket ettiğini istatistikle gösterir ve isterse telefona bildirim gönderir.

Sonuçlar bir Android uygulamasında gösterilir. Hiçbir çıktı yatırım tavsiyesi değildir; uygulama "al/sat" dili kullanmaz.

Önemli sonuçlar (ayrıntılar faz raporlarında):

| Hipotez | Sonuç |
|---|---|
| H1: En az 12 gösterge, ~3.000 işlem günü | ✅ 15 gösterge, 3.001 gün (2015–2026) |
| H2: En az 300 olay, en az 12 tür | ✅ 926 olay, 13 tür |
| H3: Yön modeli saf modeli ("her gün yükselir") geçer | ❌ Geçemedi (McNemar p 0,73–0,999). B planı devrede: uygulama bunu açıkça yazar. |
| H4: Q10–Q90 aralığının kapsaması %70–90 | ✅ h=1 %79,2 · h=5 %75,8 |

## 2. Mimari

```mermaid
flowchart LR
    GA1["GitHub Actions<br/>Günlük hat (06.00 TSİ civarı)"] --> ML["ml/ (Python CLI)"]
    GA2["GitHub Actions<br/>Aktör taraması (20 dakikada bir)"] --> ML
    ML --> DB[("Neon PostgreSQL")]
    ML -- "bildirim" --> FCM["Firebase Cloud Messaging"]
    API["FastAPI (Render)"] -- "salt okuma + /devices" --> DB
    APP["Flutter Android"] --> API
    FCM --> APP
```

İlkeler:

- **Ağır iş API'de değil:** Veri çekme, model ve olay motoru GitHub Actions'ta `ml/` komutlarıyla çalışır. API yalnızca okur; tek yazma işi cihaz kaydıdır (`/devices`).
- **Önce sözleşme:** `db/migrations/001_init.sql` ve `backend/openapi.yaml` kilitlidir. Değişiklik gerekirse yeni bir migration (`002_...sql`) ve gerekçe yazılır, eski dosya değiştirilmez.
- **Sıfır sızıntı:** Her özellik yalnızca tahmin anında (TSİ 06.00) gerçekten bilinebilecek veriyi kullanır. Bunu `ml/tests/test_no_leakage.py` ve `ml/features/calendar_align.py` korur. Yeni bir veri kaynağı eklerken `config/gostergeler.yaml` içindeki `ek_gecikme_is_gunu` alanını dikkatle seçin.
- **Önceden kayıtlı protokol:** Geri test ayarları (`config/model.yaml`) sonuçlar görülmeden commit edildi (`9ffd3d4`). Test setine bakarak ayar değiştirilmez.

## 3. Depo yapısı

| Klasör / dosya | İçerik |
|---|---|
| `ml/ingest/` | Veri çekiciler: `market` (yfinance), `tcmb_evds`, `gram` (türetme), `fred`, `gpr`; sıralı çalıştırıcı `calistir.py` |
| `ml/features/` | Takvim hizalama (TR iş günleri, erişim gecikmesi) ve 90 özellik |
| `ml/models/` | Walk-forward geri test, saf modeller, aralık tahmini, canlı tahmin |
| `ml/events/` | Olay kataloğu, sınıflandırıcı, benzer olay motoru, FinBERT duygu skoru, TCMB karar yönü |
| `ml/pipeline/` | `daily_run` (günlük hat), `actor_watch` (tarama), `ilk_kurulum` (boş veri tabanını doldurur) |
| `ml/notify/fcm.py` | Bildirim gönderimi (giden kutusu) |
| `ml/events/son_dakika.py` | Büyük askeri saldırılarda "Önemli gelişme" bildirimi |
| `ml/events/saldiri.py` | Saldırı sonrası yön ve dayanağı: geçmiş saldırılar + piyasanın o anki hareketi |
| `ml/notify/gunluk_ozet.py` | İsteğe bağlı günlük özet bildirimi (FCM konusu `gunluk_ozet`) |
| `ml/tests/` | Python testleri |
| `backend/` | FastAPI uygulaması, `openapi.yaml`, Dockerfile, API testleri ve yük testi |
| `mobile/` | Flutter Android uygulaması (5 sekme: Fiyat, Haberler, Tahmin, Takvim, Ayarlar) |
| `db/` | `migrations/001_init.sql` (kilitli şema), `roller.sql` (API'nin kısıtlı rolü) |
| `config/` | YAML ayarları: göstergeler, aktörler, olay türleri, eşikler, kaynaklar, model protokolü, katalog CSV'leri |
| `docs/` | Faz raporları (`faz_raporlari/FAZ_0..4.md`), geri test raporu, katalog özeti, ekran görüntüleri |
| `.github/workflows/` | CI ve zamanlanmış işler (§6) |
| `render.yaml` | Render Blueprint (API barındırma tanımı) |
| `docker-compose.yml` | Yerel PostgreSQL 18.7 |

## 4. Bağlı servisler

Bütün servisler ücretsiz katmanda. Hesapların sahibi proje sahibi; kart bilgisi girilmedi.

| Servis | Ne için | Bilgi |
|---|---|---|
| **GitHub** | Kod, CI, zamanlanmış işler, gizli değerler | Depo: https://github.com/2303022066-art/Tasar-m-Projesi (herkese açık) |
| **Neon** | Üretim veri tabanı | PostgreSQL 18.7, Frankfurt, proje `misty-cake-32556795`. İki rol var: `neondb_owner` (hatlar yazar) ve `api_okuyucu` (API; yalnızca okuma + `cihaz` tablosu). |
| **Render** | API barındırma | https://gram-altin-api.onrender.com · Docker, Frankfurt, Free plan. `main` dalına `backend/` altında bir değişiklik push edilince kendiliğinden yeniden dağıtılır. 15 dk boşta kalınca uyur; ilk istek ~20–50 sn sürer. |
| **Firebase / Google Cloud** | Push bildirimleri (FCM) | Proje `gram-altin`, Android uygulaması `com.gramaltin.uygulama`. Gönderim için yalnızca FCM yetkili `fcm-gonderici` servis hesabı var. |
| **TCMB EVDS** | USD/TRY, EUR/TRY, aylık külçe fiyatı, fonlama maliyeti (PPK karar yönü) | Anahtar gerekir (ücretsiz). |
| **FRED** | ABD faizleri: DGS2, DGS10, DFF, T10YIE | Anahtar gerekir (ücretsiz). Anahtarsız CSV, GitHub sunucularından yanıt vermiyor. |
| **yfinance** | Ons altın (GC=F), USD/TRY yedeği, DXY, VIX, S&P 500, XLF, WTI petrol | Anahtarsız. |
| **GPR endeksi** | Jeopolitik risk (Caldara–Iacoviello) | Anahtarsız, haftalık dosya. |
| **RSS akışları** | Fed, ECB, TCMB duyuruları | `config/kaynaklar.yaml` |
| **GDELT** | Dünya basını taraması: 15 dakikada bir yayımlanan GKG ham dosyaları (İngilizce akış ve çeviri akışının Türkçe kaynakları) | Anahtarsız, istek sınırı yok. Arama API'si (DOC API) GitHub IP'lerinden hep 429 verdiği için 19.12.2026'da bırakıldı. İşlenen dosyalar Actions önbelleğinde tutulur. Süzgeçler `config/kaynaklar.yaml` › `gdelt`. |
| **FinBERT** | Haber başlığı duygu skoru | Hugging Face `ProsusAI/finbert`, CPU'da çalışır, Actions'ta önbelleğe alınır. |

### GitHub Secrets ve Variables

Settings → Secrets and variables → Actions altında. **Değerler hiçbir zaman koda veya sohbete yazılmaz.**

| Ad | Tür | Ne için |
|---|---|---|
| `DATABASE_URL` | Secret | Neon, `neondb_owner`, doğrudan (pooler'sız) uç nokta. Hatlar yazar. |
| `TCMB_EVDS_API_KEY` | Secret | EVDS |
| `FRED_API_KEY` | Secret | FRED API |
| `FCM_SERVICE_ACCOUNT_JSON` | Secret | `fcm-gonderici` servis hesabı anahtarı (JSON) |
| `FB_API_KEY`, `FB_APP_ID`, `FB_SENDER_ID`, `FB_PROJECT_ID` | Variable | Mobil uygulamanın Firebase istemci kimlikleri. APK derlemesinde `--dart-define` ile verilir. |
| `BILDIRIM_KURU_CALISTIRMA` | Variable | `false` (19.12.2026'dan beri): bildirimler gerçekten gönderiliyor. `true` yapılırsa ya da silinirse yalnızca kaydedilir (§7). |

Render'da ayrıca `DATABASE_URL` ortam değişkeni var: `api_okuyucu` rolünün pooled bağlantı dizesi. Diğer API ayarları `render.yaml`'da (`TRUST_PROXY`, `CLIENT_IP_HEADER=cf-connecting-ip`, `FORCE_HTTPS`).

## 5. Yerel geliştirme ortamı

Gereken: Python 3.13, Docker Desktop, Flutter 3.50, Android Studio (emülatör için).

```powershell
git clone https://github.com/2303022066-art/Tasar-m-Projesi.git
cd Tasar-m-Projesi
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -r requirements-ml.txt -r backend/requirements.txt
# Haber taraması (FinBERT) üzerinde çalışacaksan:
pip install -r requirements-nlp.txt --extra-index-url https://download.pytorch.org/whl/cpu
Copy-Item .env.example .env      # sonra .env içini doldur
docker compose up -d db
```

`.env` için kendi ücretsiz anahtarlarını al ve yerel veri tabanını kullan:

- `DATABASE_URL=postgresql://gram:<POSTGRES_PASSWORD>@localhost:5432/gram_altin`
- `TCMB_EVDS_API_KEY`: https://evds3.tcmb.gov.tr adresinden.
- `FRED_API_KEY`: https://fredaccount.stlouisfed.org/apikeys adresinden.

**Üretim (Neon) bağlantı dizesini yerelde kullanma.** Testler ve denemeler yerel Docker veri tabanında yapılır.

Yerel veri tabanını sıfırdan kurup doldurmak (şema, 2015'ten bugüne veri, olay kataloğu, tahmin; ~15 dk):

```powershell
python -m ml.pipeline.ilk_kurulum --hedef-degisken DATABASE_URL
```

Sık kullanılan komutlar:

```powershell
ruff check . ; ruff format --check .
pytest                                    # Docker veri tabanı açık olmalı (aşağıdaki nota bak)
python -m ml.pipeline.daily_run --kuru    # tahmini yazmadan göster
python -m ml.pipeline.actor_watch --kuru --gdelt yok
python -m uvicorn app.main:app --app-dir backend --port 8020 --loop asyncio:SelectorEventLoop
```

Not: `.env` içinde `DATABASE_URL` tanımlıyken Docker kapalıysa veri tabanı testleri bağlantı bekleyip takılır. Veri tabanı olmadan yalnızca birim testleri çalıştırmak için (CI'daki gibi): PowerShell'de `$env:DATABASE_URL=""; pytest`.

Mobil (emülatör yerel API'ye `10.0.2.2` üzerinden erişir):

```powershell
cd mobile
flutter pub get
flutter run --dart-define=API_URL=http://10.0.2.2:8020
flutter analyze ; flutter test
```

Bildirimli derleme için dört `FB_*` tanımı da gerekir (`mobile/README.md`). Bu değerler yoksa uygulama bildirimsiz çalışır.

## 6. Otomatik işler (GitHub Actions)

| İş akışı | Ne zaman | Ne yapar |
|---|---|---|
| `ci.yml` | Her push ve PR | Ruff, OpenAPI doğrulama, pytest, şemanın PostgreSQL 18.7'de kurulması, gitleaks gizli bilgi taraması, Flutter analyze + test. **Dört işin de yeşil olması gerekir.** |
| `daily_pipeline.yml` ("Günlük hat") | Her gün 02.30 UTC (TSİ 05.30; GitHub genelde 30–40 dk geciktirir) | Veri çeker → gram türetir → 1 ve 5 günlük tahmin yazar → gerçekleşen getirileri doldurur → piyasa kaynaklı olay kataloğunu günceller |
| `actor_watch.yml` ("Aktör ve olay taraması") | 20 dakikada bir (`:07`, `:27`, `:47`); her çalışmada RSS ve GDELT GKG | Haberleri çeker → FinBERT → aktör/tür sınıflandırma → önemli olay → benzer olay motoru → bildirim kaydı ve (açıksa) FCM gönderimi. TCMB PPK günlerinde takvimden karar adayı oluşturur, yönü EVDS'den belirler. |
| `apk.yml` ("Android APK") | `mobile/` değişince ya da elle | Testleri çalıştırır, release APK derler (debug imzalı), Actions sayfasına 30 gün saklanan dosya olarak yükler |

Elle çalıştırmak için: Actions → iş akışı → **Run workflow**, ya da `gh workflow run daily_pipeline.yml`.

Not: Herkese açık depolarda 60 gün hiç commit olmazsa GitHub zamanlanmış işleri kapatır. Öyle olursa Actions sekmesinden yeniden açılır.

## 7. Bildirimler: nasıl çalışıyor?

1. Uygulama açılınca FCM belirtecini `POST /devices` ile kaydeder (`cihaz` tablosu).
2. Aktör taraması önemli bir olay bulup benzer olay motoru yeterli sinyal verirse `bildirim_log` tablosuna bir kayıt yazar. Üç yol var: (a) en az 8 benzer olay ve yükseliş oranı %70'in üstünde ya da %30'un altında; (b) 28.12.2026'dan beri, takvimdeki toplantıdan sonraki 36 saat içinde gelen Fed/TCMB faiz kararı, orandan bağımsız (`resmi_karar_turleri`). (b) eklendi, çünkü 2025'ten beri (a) kuralını yalnızca Fed faiz indirimleri geçti; sıradan bir günde oran zaten %55. (c) 28.12.2026'dan beri **son dakika**: yeni bir askeri saldırıyı 3 saat içinde en az 20 farklı başlık yazarsa "Önemli gelişme (ülke)" bildirimi (`ml/events/son_dakika.py`, ayarlar `config/son_dakika.yaml`). Aynı ülke için 3 günde bir kez gider, süren savaşlar elenir. Eşik 16–28 Aralık 2026 arasındaki bütün GKG dosyalarında ölçüldü: 9 günde yalnızca Küba saldırısını 11.15'te yakaladı. Örnek tek büyük olay olduğu için eşik ileride yeniden bakılmalı.

   **Saldırı bildirimindeki yön** `config/katalog/askeri_saldirilar.csv` listesinden hesaplanır (kaynaklı, fiyatlara bakılmadan seçildi; yeni saldırılar elle eklenir). 28.12.2026 ölçümü: 41 saldırının 28'inde gram altın ilk kapanışta yükseldi (%68, sıradan günde %54; p=0,08). Kısa operasyonlarda 16/23, uzun savaşlarda 12/18. "Dolar güçlenince altın düşer" beklentisi tutmadı: dolar endeksinin yükseldiği 27 olayın 18'inde gram yine yükseldi. 5 gün sonunda fark yok (23/41). Bulgu zayıftır: tarihi doğrulanamayan 11 olay da katılınca (9 ek örnek) 32/50 (p=0,20), 2015–2021 arasında 9/16, 2022'den sonra 19/25. Bu yüzden metin hep "zayıf eğilim" der ve sayıları yazar; p < 0,10 değilse yön hiç yazılmaz.
3. Veri tabanı işlemi commit edildikten sonra `ml/notify/fcm.py` gönderilmemiş kayıtları bütün cihazlara yollar ("giden kutusu"). Ölü belirteçleri siler.
4. Bildirime dokununca uygulama ilgili olay sayfasını açar.

**Gerçek gönderim 19.12.2026'da açıldı.** Gönderim için iki anahtarın birlikte `false` olması gerekir; biri `true` olursa bildirim yalnızca kaydedilir (acil durdurma için GitHub Variable'ı `true` yapmak yeterli, kod değişikliği gerekmez):

- `config/esikler.yaml` → `bildirim.kuru_calistirma: false`
- GitHub Variable `BILDIRIM_KURU_CALISTIRMA=false`

**Kullanıcı tercihleri (Ayarlar ekranı):** "Önemli olaylar" kapatılınca telefon `DELETE /devices/{belirteç}` ile kaydını siler. "Günlük özet" açılınca telefon FCM `gunluk_ozet` konusuna abone olur; günlük hat yeni tahminden sonra konuya tek mesaj gönderir. Tercihler telefonda durur, veri tabanı şeması değişmedi.

Model olasılığına bağlı bildirim (yönergedeki 0,60/0,40 kuralı) bilinçli olarak kapalı: modeller aşırı özgüvenli çıktı (Faz 2 raporu).

19.12.2026'da uçtan uca deneme yapıldı: emülatöre gerçek bildirim ulaştı ve dokununca olay sayfası açıldı (`docs/img/faz5_*.png`). Deneme emülatörünün belirteci üretim `cihaz` tablosunda duruyor; o emülatör de gerçek bildirimleri alır.

## 8. Güvenlik kuralları

- API anahtarları, bağlantı dizeleri ve servis hesabı JSON'u **asla** depoya, koda, loglara veya mobil uygulamaya girmez. Yalnızca `.env` (gitignore'da) ve GitHub Secrets kullanılır.
- Her push'ta CI gitleaks ile gizli bilgi taraması yapar. Yerelde `detect-secrets-hook` kullanılabilir.
- Depo herkese açık olduğu için iş kayıtları (Actions logları) da herkese açık. Hata mesajlarında URL ya da anahtar basılmamasına dikkat et; örnek için `ml/ingest/fred.py`'deki hata temizleme.
- API'nin veri tabanı rolü en az yetkili (`db/roller.sql`). API'ye yeni bir yazma ucu eklenecekse önce rol yetkisi tartışılmalı.
- İstek sınırı IP başına dakikada 60. Render'da istemci IP'si Cloudflare'in `CF-Connecting-IP` başlığından okunur.

## 9. Bilinen sınırlamalar

| Konu | Açıklama |
|---|---|
| Render uykusu | Ücretsiz plan 15 dk boşta kalınca uyur; ilk istek ~20–50 sn. Uygulama bu sırada son önbelleği gösterir. |
| Benzer olay havuzu | Haber başlığından otomatik açılan olaylar (kaynak `gdelt`) karşılaştırma havuzuna girmez (`esikler.yaml` › `havuz_disi_kaynaklar`); havuz yalnızca doğrulanmış katalogdur. |
| GDELT süzgeci | Başlıkta izlenen aktör aranır; Trump için başlıkta ekonomi kelimesi de gerekir. 28.12.2026: başlığında aktör olmayan altın, dolar kuru ve enflasyon haberleri de alınır (`konu_kelimeleri`, taramada en çok 10); bunlar "önemli" sayılmaz, bildirim göndermez. Kural tabanlı olduğu için ilgisiz bir başlık arada geçebilir ya da ilgili bir haber kaçabilir; kelime listesi `config/kaynaklar.yaml`'da. |
| TCMB karar yönü | EVDS'de günlük politika faizi serisi yok; fonlama maliyeti vekili 2024 sonrası 29 kararın 26'sını doğru buluyor. |
| GPR | Son haftaların değerleri sonradan revize edilebiliyor; geri testte küçük bir iyimserlik payı yaratır. |
| Gram fiyatı | "Prim hariç teorik gram" (ons × USD/TRY ÷ 31,1035). Kapalıçarşı fiyatı değil; yurt içi prim (medyan ~%0,9) hariç. |
| Haber duygu etiketi | FinBERT yalnızca İngilizce bilir; Türkçe haberler puanlanmaz (`duygu_skoru` boş). |
| Benzer haberler | Uygulama aynı gelişmeyi anlatan başlıkları ortak kelimelere göre tek kartta toplar (`mobile/lib/util/gruplama.dart`). |
| Etki yorumu | "(yön: yukarı)" yerine sayı ve taban oran yazılır. Şablon değişince eski olaylar için `python -m ml.events.olay_isle --hepsi --yeniden` gerekir (bildirim göndermez). |
| Haber duygu skoru | 2015'e uzanan geçmişi yok; geri testte kullanılmadı. |
| Aktör listesi | Lagarde 07.02.2027'de ECB'den ayrılıyor; `config/aktorler.yaml` o tarihte güncellenmeli. |

## 10. Açık işler

- [ ] **Faz 5 kapanışı:** 20 ve 21.12.2026 günlük çalışmalarını FAZ_5 §5'e eklemek (3 günlük log) ve 20 dakikalık taramada bildirim gecikmesini yeniden ölçmek (FAZ_5 §4).
- [ ] Ay sonunda Neon panelinden CU-saat kullanımını kontrol etmek (ücretsiz kota ayda 100; aşılırsa veri tabanı ay sonuna kadar durur).
- [x] Gerçek bildirimlerin açılması (§7) — 19.12.2026.
- [ ] APK'nın herkese açık GitHub Release olarak yayımlanıp yayımlanmayacağı kararı. APK içinde Firebase istemci kimlikleri var; bunlar gizli anahtar değil ama yayımlama kararı ekibe ait.
- [ ] 2028 takvimi (PPK, FOMC, ABD veri açıklamaları) için `config/katalog/` güncellemesi.

## 11. Nasıl katkı verilir?

1. Proje sahibinden GitHub kullanıcı adınla depoya **collaborator** daveti iste (Settings → Collaborators).
2. `main`'den yeni bir dal aç, değişikliği yap, testleri yerelde çalıştır.
3. Pull request aç. CI'ın dört işi de yeşil olmadan birleştirme.
4. Kilitli sözleşmeler (`001_init.sql`, `openapi.yaml`, `config/model.yaml` protokolü) değişecekse önce ekip içinde konuşun ve gerekçeyi PR'a yazın.
5. Üretim servis panellerine (Neon, Render, Firebase) erişim normalde gerekmez. Gerekirse proje sahibi ilgili servisten davet gönderir.

Daha fazla ayrıntı:

- Faz raporları: `docs/faz_raporlari/`
- Geri test sonuçları: `docs/geri_test_raporu.md`
- API sözleşmesi: `backend/openapi.yaml`, `backend/README.md`
- Mobil: `mobile/README.md`
