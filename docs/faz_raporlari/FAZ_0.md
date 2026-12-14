# Faz 0 — İskelet ve Sözleşmeler

**Tarih:** 2026-12-14
**Durum:** Dosyalar hazır. Şemanın PostgreSQL'de çalıştırılması (Docker) ve CI'ın yeşil olması **bekliyor**.

## 1. Teslim edilenler

| Dosya | Açıklama |
|---|---|
| `db/migrations/001_init.sql` | 10 tablo (`urun`, `gunluk_fiyat`, `gosterge`, `olay_turu`, `aktor`, `olay`, `haber`, `tahmin`, `takvim`, `cihaz`, `bildirim_log`) ve indeksler. Hedef sürüm PG16. |
| `backend/openapi.yaml` | OpenAPI 3.0.3: 9 uç nokta ve ortak hata/429 yanıtları |
| `config/olay_turleri.yaml` | 14 yönlü tür, üst türler, TR/EN anahtar kelime ve hariç tutulan kalıplar |
| `config/aktorler.yaml` | 7 kurum (2'si pasif örnek) ve 12 kişi. Her kişinin kaynak bağlantısı ve doğrulama tarihi var. |
| `config/yorum_sablonlari.yaml` | Nötr şablonlar, yasak kelime/regex listesi, yasal uyarılar |
| `config/esikler.yaml` | Bildirim, motor, üst tür birleştirme (`abd_makro: false`), önem filtresi, katalog, API eşikleri |
| `config/gostergeler.yaml` | 16 gösterge kodu (H1 için ≥12) ve ek yayın gecikmeleri; ürün tanımı `XAUTRY` |
| `ml/tests/test_config.py` | 16 yapılandırma tutarlılık testi; şablonlarda yasak kelime denetimi de bunlardan biri |
| `docker-compose.yml` | `postgres:16.16-alpine`; migration'lar `/migrations` altına bağlanır ve elle uygulanır |
| `.github/workflows/ci.yml` | İşler: `python` (ruff, OpenAPI, pytest), `schema` (migration'lar PG16 servis konteynerinde), `secrets` (gitleaks), `flutter` (`mobile/pubspec.yaml` yoksa atlanır) |
| `.gitignore`, `.env.example`, `.gitleaks.toml`, `pyproject.toml`, `requirements-dev.txt`, `README.md` | Altyapı ve belgeler |

## 2. Doğrulama çıktıları

| Kontrol | Komut | Sonuç |
|---|---|---|
| OpenAPI | `python -m openapi_spec_validator backend/openapi.yaml` | `backend/openapi.yaml: OK` |
| Testler | `python -m pytest -q` | `16 passed in 0.23s` |
| Lint | `ruff check .` / `ruff format --check .` | `All checks passed!` / temiz (bkz. not) |
| Gizli bilgi (yerel) | `detect-secrets-hook <izlenecek tüm dosyalar>` | Temiz. 3 yanlış alarm satır içi `pragma: allowlist secret` ile işaretlendi (aşağıda). |
| Şema | `docker compose up -d db` + `psql -v ON_ERROR_STOP=1 -f /migrations/001_init.sql` | **BEKLİYOR**: Docker Desktop henüz kurulmadı |
| CI yeşil | GitHub Actions | **BEKLİYOR**: GitHub deposu henüz yok |

Notlar:
- Yapılandırma ajanının yazdığı test dosyası ilk denetimde `ruff format` ve E501 kurallarına takıldı. `ruff format` ile düzeltildi.
- Yanlış alarmlar:
  1. `.env.example` 3. satır: yorumdaki bağlantı dizesi biçim örneği.
  2. `ci.yml` 49. ve 61. satır: CI'daki geçici Postgres servis konteynerinin parolası `ci_gecici`. Gerçek bir sisteme erişim vermez.
- gitleaks yerelde kurulu değil. Yerel taramada pip ile kurulan `detect-secrets==1.5.0` kullanıldı; CI'da `gitleaks/gitleaks-action@v2` çalışır.

## 3. Barındırılan veri tabanı önerisi: Neon (Free)

Ayrıntı ve kaynaklar README'nin "Ücretsiz katman sınırları" bölümünde.

- **Kaynaklar:** proje başına 1 GB depolama, ayda 100 CU-saat hesaplama, ayda 5 GB veri çıkışı.
- **Uyku:** 5 dakika boşta kalınca uyur, birkaç yüz ms içinde kendiliğinden uyanır.
- **Neden Supabase değil:** Supabase ücretsiz projeyi 7 günlük düşük etkinlikten sonra duraklatabiliyor ve geri açmak elle yapılıyor. Bu, kimsenin elle müdahale etmeyeceği bir hatla çelişir.
- **Sürüm:** Neon projesi PG16 ile açılmalı (yeni projelerde varsayılan 18). Böylece yerel ortam ve CI ile aynı sürüm kullanılır.

## 4. Ara sınav raporuna göre şema/sözleşme sapmaları (gerekçeli)

> Ara sınav raporundaki Şekil 3 bu çalışma ortamında bulunmadığı için sapmalar agent_prompt §3'e göre listelendi. **Ekibin Şekil 3 ile karşılaştırması gerekiyor.**

1. **`olay.etkili_tarih` (t_b):** Olayın etkilediği ilk XAUTRY kapanışı. Kapanıştan sonra açıklanan olaylar (ör. FOMC, TSİ 21.00) ertesi iş gününe yazılır. Olay motoru ve sızıntı testleri bu alana dayanır. Ayrıca `olay_zamani` ve `kaynak_url` alanları eklendi.
2. **`olay.motor_sonucu` (JSONB):** API yalnızca okuma yapabildiği için, `/olaylar/{id}` uç noktasının döndürdüğü benzer olay istatistiği ml hattında hesaplanıp burada saklanır. `olay.onemli` önem filtresinin sonucunu tutar.
3. **`haber.aktor_id`, `haber.tur_id`, `haber.onemli`, `ozet`, `url`, `dil`:** Önemsiz haberler bir olaya bağlanmasa da Haberler sekmesinde aktör rozeti ve tür ile listelenir.
4. **`tahmin.hedef_tarih`, `saf_modeli_gecti`, `veri_durumu`:**
   - `hedef_tarih` isabet karnesinde kullanılır.
   - `saf_modeli_gecti`, B planındaki "saf modeli geçemedi" notunu taşır.
   - `veri_durumu`, kaynak atlandığında yapılan işaretlemeyi (§2'deki `veri_durumu`) yeni tablo açmadan saklar.
5. **`bildirim_log`:**
   - Olay bildirimi için `olay_id`, günlük tahmin bildirimi için `tahmin_id` kullanılır; her kayıtta ikisinden yalnızca biri doludur.
   - Benzersizlik `UNIQUE(olay_id, h, kuru_calistirma)` olarak kuruldu, yani `kuru_calistirma` alanı da anahtara eklendi. Böylece Faz 3'teki kuru çalıştırma kayıtları Faz 5'teki gerçek gönderimi engellemez. Kipler kendi içinde yine tekildir.
6. **`olay` benzersizliği:** `UNIQUE NULLS NOT DISTINCT (tur_id, aktor_id, tarih)` kuralı "aynı gün + aktör + tür = tek olay" ilkesini aktörsüz olaylarda da uygular. Bu kural PG15 veya üstünü gerektirir.
7. **`aktor`:**
   - `kod` alanı eklendi; config'den upsert için kararlı bir anahtar görevi görür.
   - `unvan` ve `kurum_id` alanları eklendi.
8. **`gosterge.kaynak`, `gosterge.yayin_t`, `gunluk_fiyat.kaynak`:** Yedek kaynağa geçişin izlenmesi ve sızıntı denetimi için eklendi.
9. **OpenAPI eklentileri:**
   - `/haberler?yalnizca_onemli=`
   - `/tahmin/isabet?ufuk=1|5`
   - `GuncelTahmin.son_olay_istatistigi`
   - `FiyatYaniti.guncel_degil`
   - Her `Tahmin` öğesinde `yon` alanı (`yukari` / `asagi` / `belirsiz`; 0,40 ile 0,60 arası belirsiz)
   - `DELETE /devices/{token}` her zaman 204 döner (idempotent).

**Birim sözleşmesi:** Tüm getiriler doğal log getiridir. Tarihler TR iş günüdür; zaman damgaları UTC olarak saklanan `timestamptz` türündedir.

## 5. Yapılandırma hakkında notlar ve açık konular

- **Aktör doğrulaması (2026-12-14, web):**
  - Kurum ve hükümet görevlileri: Fed başkanı Kevin Warsh (22.05.2026'da göreve başladı), TCMB başkanı Fatih Karahan, PBOC başkanı Pan Gongsheng, ECB başkanı Lagarde, IMF başkanı Georgieva, ABD Hazine Bakanı Bessent, ABD Başkanı Trump.
  - Banka yöneticileri: Dimon, Solomon, Fink.
  - Diğer piyasa figürleri: Dalio ve Abel.
  - **Zayıf doğrulanan kayıtlar:**
    - Solomon: kaynaklar 2026 baharına kadar uzanıyor.
    - Karahan ve Pan: resmî atama sayfası yerine haber kaynağına dayanıyor.
  - **Lagarde 07.02.2027'de görevi bırakacağını açıkladı.** `aktorler.yaml` o tarihte güncellenmeli.
- **EVDS ve GPR kodları:** EVDS seri kodları (`TP.DK.USD.A.YTL`, `TP.DK.EUR.A.YTL`) ile GPR dosya adı ve sütunları **Faz 1'de** güncel belgelerle doğrulanacak.
- **Yön ifadesi:** `yon_ifadeleri.belirsiz` "belirgin değil" olarak değiştirildi; şablon cümlesi "(yön: belirgin değil)" biçiminde okunuyor.
- **Bakım (keepalive) iş akışı:** Uygulanmadı. Yalnızca öneri olarak README'de duruyor; karar ekibe ait.
  - GitHub belgeleri, iş akışını API ile yeniden etkinleştirmenin 60 günlük sayacı sıfırlayıp sıfırlamadığını açıkça yazmıyor.
  - Herkese açık depoda zamanlanmış iş akışları 60 gün depo etkinliği olmazsa kapanır; veri tabanına yazmak bu etkinliğe sayılmayabilir.

## 6. Kabul ölçütleri

| Ölçüt | Durum |
|---|---|
| Klasör yapısı, README taslağı, `.env.example`, `.gitignore` | ✅ |
| `001_init.sql` | ✅ yazıldı · ⏳ PostgreSQL'de çalıştırılması bekliyor |
| `openapi.yaml` + doğrulayıcı | ✅ |
| `config/*.yaml` (14 tür, aktörler, şablonlar, eşikler) | ✅ (16 test geçti) |
| `ci.yml`, docker-compose | ✅ yazıldı · ⏳ CI yeşil olması bekliyor (depo yok) |
| Gizli bilgi taraması temiz | ✅ yerel (detect-secrets) · ⏳ CI (gitleaks) |
| Barındırılan veri tabanı önerisi | ✅ Neon |
| Sapmalar raporlandı | ✅ §4 · ⚠️ Şekil 3 ile karşılaştırma ekipte |

## 7. Faz 0'ı kapatmak için gerekenler

1. **Docker Desktop:** kurulunca `docker compose up -d db` ve migration komutu çalıştırılacak; çıktı bu rapora eklenecek.
2. **GitHub deposu:** herkese açık bir depo açılıp push edilecek ve CI'ın yeşil olduğu görülecek. `gh` CLI kurulu değil; depoyu kullanıcı açmalı ya da izin vermeli.
3. **Ekip onayları:** Şekil 3 ile sapma listesinin karşılaştırılması ve bu fazın onayı.
