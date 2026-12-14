# Faz 4: API

**Tarih:** 2026-12-14
**Durum:** Kod tamamlandı ve CI yeşil. Barındırılan ortamda kurulum ve ölçüm, Neon ve Render hesaplarını bekliyor (§5).

## 1. Teslim edilenler

| Dosya | İşlev |
|---|---|
| `backend/app/` | FastAPI uygulaması: 9 uç nokta, `openapi.yaml` sözleşmesine birebir uygun. |
| `backend/app/rate_limit.py` | IP başına dakikada 60 istek (kayan pencere, bellek içi). İstemci IP'si güvenilen vekil sunucunun eklediği **son** `X-Forwarded-For` girdisinden alınıyor (§3). |
| `backend/app/db.py` | `psycopg_pool` ile asenkron bağlantı havuzu (en az 1, en çok 10 bağlantı; Neon'un uyanması için 30 sn bekleme; sorgu başına 5 sn zaman aşımı). |
| `backend/Dockerfile` | `python:3.13-slim`, root olmayan kullanıcı, imaj 280 MB. Yerelde derlendi ve çalıştırıldı. |
| `backend/tests/test_api.py` | 54 test (sözleşme, şema doğrulama, hata gövdeleri, istek sınırı, cihaz kaydı, güncellik, CORS ve HTTPS). |
| `backend/tests/load_test.py` | FOG-01 yük testi (patlama ve yoğun kip) ve soğuk başlangıç ölçümü. |
| `render.yaml` | Render Blueprint: ücretsiz plan, Frankfurt, Docker, sağlık kontrolü `/health`. |
| `db/roller.sql` | API için en az yetkili `api_okuyucu` rolü (parola depoya girmiyor). |
| `ml/pipeline/ilk_kurulum.py` | Boş bir veri tabanını tek komutla kurar ve doldurur (6 adım). |

## 2. Testler

| Kontrol | Sonuç |
|---|---|
| `pytest backend/tests` | `54 passed` |
| Aynı testler `api_okuyucu` (kısıtlı) rolüyle | `54 passed` |
| Deponun tamamı, veri tabanıyla | `231 passed` |
| CI koşulu (veri tabanı yok) | `189 passed, 42 skipped` |
| `ruff check .` / `ruff format --check .` | temiz / `87 files already formatted` |
| GitHub Actions CI | ✅ 4/4 iş (python, schema, secrets, flutter) |

**Sözleşme uyumu:**
- `openapi.yaml`'daki her yol ve metot uygulamada tanımlı; uygulamada da sözleşme dışında yol yok.
- Her yanıtın durum kodu ve gövdesi, sözleşmedeki şemaya göre jsonschema ile doğrulanıyor (OAS 3.0 `nullable` dönüşümü dahil). Zaman damgaları `Z` ile bitiyor.

**Hata gövdeleri:** Doğrulama hatası (422), istek sınırı (429), bulunamadı (404), veri tabanına erişilemedi (503) ve beklenmeyen hata (500) gövdelerinin hepsi `Hata` şemasında.

## 3. Güvenlik

- **İstek sınırı:** İlk taslakta istemci IP'si `X-Forwarded-For` başlığının **ilk** girdisinden alınıyordu. İstemci bu girdiyi uydurarak sınırı atlatabilirdi; denetimde yakalandı. Şimdi güvenilen vekilin eklediği **son** girdi kullanılıyor (`TRUST_PROXY_HOPS`).
  - Test: `X-Forwarded-For: 6.6.6.6, 1.2.3.4` başlıklı istek `1.2.3.4` adına sayılıyor; yalnızca ilk girdi değiştirildiğinde sayaç sıfırlanmıyor.
- **En az yetki:** `api_okuyucu` rolü bütün tablolarda yalnızca SELECT yapabiliyor; `cihaz` tablosunda ek olarak INSERT, UPDATE ve DELETE yetkisi var. Diğer tablolara yazma denemesi `permission denied` ile reddedildi (yerelde doğrulandı).
- **HTTPS:**
  - `FORCE_HTTPS=true` iken `X-Forwarded-Proto: http` ile gelen istekler 308 ile HTTPS'e yönlendiriliyor.
  - Yanıtlara HSTS başlığı ekleniyor.
- **CORS:** Yalnızca `API_CORS_ORIGINS` değişkenindeki kaynaklara izin veriliyor. Mobil uygulama CORS'a ihtiyaç duymuyor; değer boş.
- **Gizli bilgi:** Depoda yok; `DATABASE_URL` Render panelinden giriliyor. `.dockerignore` dosyası `.env`'i dışarıda bırakıyor.

## 4. Yük testi (FOG-01: 50 eşzamanlı istekte P95 < 2 sn)

### Yerel ölçüm (Windows, uvicorn tek süreç, yerel Docker PostgreSQL)

| Kip | İstek | 200 | P50 | P95 | En yüksek |
|---|---:|---:|---:|---:|---:|
| Yoğun: 50 eşzamanlı kullanıcı, 1000 istek, kullanıcı başına farklı IP | 1000 | 1000 | 0,245 sn | **0,873 sn** | 2,186 sn |
| Patlama: 50 eşzamanlı istek × 2 tur, tek IP | 100 | 100 | 0,118 sn | **0,228 sn** | 0,237 sn |

- Yoğun kipte en yavaş uç nokta `/fiyat` (P95 1,006 sn).
- Yerel soğuk başlangıç, yani sürecin açılmasından ilk başarılı `/health` yanıtına kadar geçen süre: **0,984 sn**.

### Barındırılan ölçüm — ⏳ bekliyor

Ölçüm planı:
- Neon ve Render kurulunca `load_test.py` patlama kipinde çalıştırılacak: 50 eşzamanlı istek × 3 tur, ölçüm öncesi bir ısınma isteğiyle.
- Soğuk başlangıç, servis ≥ 15 dakika boşta kaldıktan sonra `--soguk` ile ayrı ölçülecek.

## 5. Barındırma önerisi: Render (Free) + Neon (Free, Frankfurt)

| Seçenek | Kart istiyor mu? | Not |
|---|---|---|
| **Render Free** | **Hayır** | 512 MB RAM, 0,1 CPU, Frankfurt. **15 dk boşta kalınca uyur; uyanma ~1 dk.** Ayda 750 saat, tek servis için yeterli. |
| Railway Free | Hayır | Ayda 5 $ kredi; bitince servis durur. Frankfurt bölgesi doğrulanamadı. |
| Koyeb, Fly.io, Northflank | **Evet** | Bütçe koşulu nedeniyle elendi. |
| HF Spaces (Docker) | Ücretli plan gerekiyor | Elendi. |

Kaynaklar: render.com/docs/free, docs.railway.com/reference/pricing/plans, koyeb.com/docs/faqs/pricing, fly.io/changelog (2026-11-23), northflank.com/pricing.

**Soğuk başlangıcın uygulamaya etkisi:**
- Gece veya düşük trafikte ilk istek ~1 dk sürebilir.
- Mobil uygulama bu durumda son önbelleği gösterecek (yönerge §5'te istenen davranış).
- Uyumayı engellemek için dışarıdan periyodik istek göndermek ücretsiz katmanın amacına aykırı olabileceğinden önerilmiyor.

## 6. Kabul ölçütleri

| Ölçüt | Durum |
|---|---|
| FastAPI uç noktaları, istek sınırı, `/devices` | ✅ |
| API barındırma önerisi | ✅ Render |
| Barındırma kurulumu | ⏳ Hesaplar bekleniyor |
| `test_api.py` (sözleşme uyumu) | ✅ 54/54 |
| `load_test.py`: P95 < 2 sn | ✅ yerelde (0,873 sn / 0,228 sn) · ⏳ barındırılan |
| Soğuk başlangıç ayrıca ölçülmüş | ✅ yerelde (0,984 sn) · ⏳ barındırılan |
| Uç noktalar gerçek veri tabanı verisi döndürüyor | ✅ (yerel veri tabanı; Neon'da kurulumdan sonra tekrarlanacak) |
