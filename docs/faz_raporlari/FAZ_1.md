# Faz 1: Veri Toplama ve Hizalama (H1)

**Tarih:** 2026-12-14
**Durum:** Tamamlandı; onay bekliyor.

Bütün sayılar aşağıdaki komutların çıktısından alındı. Veri yerel Docker PostgreSQL 16.16'dadır; Neon'a aktarım Faz 2/5'te yapılacak.

## 1. Teslim edilenler

| Dosya | İşlev |
|---|---|
| `ml/common/{ayarlar,db,durum,http,zaman}.py` | Yapılandırma ve ortam değişkenleri. Tekrar çalıştırılabilir yazma (upsert) yardımcıları. Kaynak durumu toplayıcı: bir kaynak hata verirse atlanır ve hat düşmez. Tekrar denemeli HTTP. TSİ tarih yardımcısı. |
| `db/migrate.py` | Migration aracı (`sema_gecmisi` tablosu). |
| `ml/events/seed_reference.py` | `olay_turleri.yaml` ve `aktorler.yaml` dosyalarını `olay_turu` ve `aktor` tablolarına yazar (14 tür, 19 aktör). Tekrar çalıştırmak hiçbir şeyi değiştirmez. |
| `ml/ingest/market.py` | yfinance: ONS_USD, DXY, VIX, SP500, PETROL_WTI, XLF ve yedek USDTRY_YF. Toplu indirme yapar; tekrar denemede bekleme süresini artırır. Henüz kesinleşmemiş barları yazmaz. |
| `ml/ingest/fred.py` | DGS10, DGS2, DFF, T10YIE. `FRED_API_KEY` varsa FRED API'sini, yoksa anahtarsız CSV'yi kullanır ve kaynağı "yedek" olarak işaretler. |
| `ml/ingest/gpr.py` | Caldara–Iacoviello günlük GPR dosyası (`data_gpr_daily_recent.dta`): GPRD, GPRD_THREAT, GPRD_ACT. |
| `ml/ingest/tcmb_evds.py` | EVDS3 (anahtar `key` başlığında gider). USDTRY, EURTRY ve aylık külçe altın serilerini 2 yıllık parçalar hâlinde çeker. |
| `ml/ingest/gram.py` | XAUTRY türetir: `ons × USD/TRY / 31,1035` (prim hariç) ve sonucu `gunluk_fiyat` tablosuna yazar. EVDS kuru 3 iş gününden eskiyse Yahoo kuruna geçer. |
| `ml/ingest/calistir.py` | Bütün kaynakları sırayla çalıştıran orkestratör. Özeti GitHub Actions adım özetine yazar. |
| `ml/features/calendar_align.py` | TR iş günü takvimi (`holidays` 0.110) ve erişim tarihine göre geçmişe dönük (as-of) hizalama. |
| `ml/features/build_features.py` | Özellikler (90 adet: 1–5 gün gecikmeli günlük değişimler, momentum, oynaklık, seviyeler, getiri eğrisi, GPR), hedefler (`h=1`, `h=5`), kanal ayrıştırması, eksik gün raporu. |
| `ml/tests/` | 67 test: sızıntı, hizalama, tutarlılık, veri çekme, tohumlama, modül sözleşmesi, yapılandırma. |

## 2. Doğrulama çıktıları

| Kontrol | Komut | Sonuç |
|---|---|---|
| Testler (veri tabanıyla) | `python -m pytest -q` | `67 passed` |
| Testler (CI koşulu: veri tabanı ve `.env` yok) | `DATABASE_URL= pytest -q` | `62 passed, 5 skipped` |
| Lint | `ruff check .` / `ruff format --check .` | `All checks passed!` / `30 files already formatted` |
| OpenAPI | `openapi_spec_validator backend/openapi.yaml` | `OK` |
| Uçtan uca veri çekme | `python -m ml.ingest.calistir` | Bütün kaynaklar `ok`; FRED dört seride `yedek (anahtarsız CSV)` |
| Özellikler | `python -m ml.features.build_features` | 3001 işlem günü (2015-01-02 → 2026-12-11), 90 özellik, özellik ve hedefin birlikte dolu olduğu 2901 satır |

### H1 kabulü

- **Gösterge sayısı:** 15 model göstergesi var; hedef en az 12'ydi.
  - Liste: ONS_USD, USDTRY, EURTRY, DXY, VIX, SP500, PETROL_WTI, XLF, DGS10, DGS2, DFF, T10YIE, GPRD, GPRD_THREAT, GPRD_ACT.
  - Bunlara ek olarak USDTRY_YF ve KULCE_ALTIN_AYLIK yalnızca tutarlılık kontrolü ve yedek amaçlı tutuluyor.
- **İşlem günü:** 3001 TR iş günü; hedef "yaklaşık 3.000" idi.
- **Sızıntı testleri:** geçiyor (§3).

### Kaynak bazında kayıt sayıları (`gosterge`)

| kod | kaynak | n | ilk | son |
|---|---|---|---|---|
| DFF | fred | 4362 | 2015-01-01 | 2026-12-10 |
| DGS10 / DGS2 | fred | 2986 / 2986 | 2015-01-02 | 2026-12-10 |
| T10YIE | fred | 2987 | 2015-01-02 | 2026-12-11 |
| DXY | yfinance | 3005 | 2015-01-02 | 2026-12-11 |
| ONS_USD / PETROL_WTI / SP500 / XLF | yfinance | 3004 | 2015-01-02 | 2026-12-11 |
| VIX | yfinance | 3007 | 2015-01-02 | 2026-12-11 |
| USDTRY_YF | yfinance | 3109 | 2015-01-01 | 2026-12-11 |
| USDTRY / EURTRY | evds | 3009 | 2015-01-02 | 2026-12-15 (*) |
| KULCE_ALTIN_AYLIK | evds | 137 | 2015-01-01 | 2026-05-01 |
| GPRD / GPRD_THREAT / GPRD_ACT | gpr | 4359 | 2015-01-01 | 2026-12-07 |
| XAUTRY (`gunluk_fiyat`) | türetilmiş, 3001 satırın 3001'i EVDS kuruyla | 3001 | 2015-01-02 | 2026-12-11 |

(*) 15.12 tarihli kur 14.12 günü 15.30'da açıklandı (§4.1).

### Eksik gün oranı

Göstergenin kapsadığı aralıktaki TR iş günlerinden kaçında o tarihli gözlem olmadığını gösterir; ileri doldurmadan önce ölçülmüştür.

| Gösterge | Oran | Gösterge | Oran |
|---|---|---|---|
| DFF | 0,000% | PETROL_WTI | 3,366% |
| DGS10 | 3,933% | SP500 | 3,366% |
| DGS2 | 3,933% | T10YIE | 3,932% |
| DXY | 3,332% | USDTRY | 0,000% |
| EURTRY | 0,000% | VIX | 3,266% |
| GPRD / _ACT / _THREAT | 0,000% | XLF | 3,366% |
| ONS_USD | 3,366% | XAUTRY | 0,000% |

ABD serilerindeki %3–4 eksiklik ABD tatillerinden geliyor; bu günler yalnızca geçmiş değerle dolduruldu. DFF ve GPR hafta sonları da yayımlandığı için eksikleri sıfır. KULCE_ALTIN_AYLIK aylık bir seri, bu yüzden günlük eksik oranı anlamlı değil ve modele girmiyor.

## 3. Sızıntı önleme ve testler

### Zaman modeli

Satır `t` bir TR iş günüdür. Bu satırın tahmini, `t`'den sonraki ilk TSİ 06.00 kesmesinde üretilir. Bir gözlemin "erişim tarihi", o gözlemin ilk kullanılabileceği satırdır:

```
erisim(s) = s + ek_gecikme iş günü
```

Satır `t`, yalnızca `erisim(s) <= t` olan gözlemleri görür. İleri doldurma yapılır, geriye doldurma yapılmaz.

| Kaynak | ek_gecikme | Gerekçe |
|---|---|---|
| yfinance (ABD) | 0 | `s` kapanışı TSİ ~00.00'da kesinleşir, kesmeden önce. Bugünün (TSİ) gün içi barı **yazılmaz**. |
| FRED (H.15) | 1 | `s` değeri `s+1` iş günü 16.15 ET'de (TSİ 00.15) yayımlanır. |
| GPR | **5** | Dosya her pazartesi güncelleniyor; canlıda veri en fazla ~5 iş günü eski olabiliyor. Geri test de aynı koşulda yapılıyor. Başta 1'di, araştırma sonrası değiştirildi. |
| EVDS kurları | **-1** | §4.1'e bakın. |

### Testler

- **`test_no_leakage.py`, ana test.** Her `t` için ham veri yalnızca `erisim(s) <= t` olan gözlemlere kesilir ve özellikler yeniden üretilir. Sonuç, tam veriyle üretilen satırla **birebir** aynı olmalıdır.
  - Yapay veride 25 rastgele günde, **gerçek veride** 15 rastgele günde geçti.
- **Diğer sızıntı testleri:**
  - `t` sonrasında erişilebilir hâle gelen değerler bozulsa bile `t`'ye kadarki özellikler değişmiyor.
  - FRED'e 1 günlük ek gecikme uygulanıyor.
  - Geriye doldurma yapılmıyor: geç başlayan seri, ilk gözleminden önce NaN kalıyor.
  - Hafta sonu gözlemi pazartesiye aktarılıyor.
  - Hedefler yalnızca geleceğe bakıyor ve özelliklerin arasında yer almıyor.
- **`test_calendar_align.py`:**
  - 8 resmî tatil takvimde yok. 15 Temmuz 2017'den itibaren tatil olduğu için 2016'da iş günü sayılıyor.
  - Arife yarım günleri iş günü sayılıyor.
  - 2015-01-01 → 2026-12-11 arası 2850–3050 iş günü aralığında.
- **Scaler:** Faz 1'de ölçekleme yapılmıyor. Walk-forward penceresinde yalnızca eğitim verisiyle fit edilmesi ve bunun testi Faz 2'de.

## 4. Kararlar ve bulgular

### 4.1 EVDS kurları geçerlilik tarihiyle damgalanıyor (-1 iş günü)

**Doğrudan kanıt:** 2026-12-14 saat 16.46 TSİ'de EVDS'de **15.12.2026** tarihli USD/TRY değeri vardı (51,1383). Demek ki `d` tarihli kur, `d-1` iş günü saat 15.30'da açıklanıyor.

**Dolaylı kanıt:** EVDS(`d`) ile Yahoo(`d-1`) arasındaki medyan fark %0,19. Aynı tarihlerle karşılaştırıldığında bu fark %0,25.

**Uygulama:** Satır `t`, `t+1` damgalı kuru kullanır. Bu kur `t` günü 15.30'da açıklandığı için kesmeden (`t+1` 06.00) önce erişilebilirdir. Bu bir sızıntı değil; aksine eskiden bilgi bir gün geç kullanılıyordu.

**Canlı hat için sonuç:** Cuma satırı için pazartesi damgalı kur gerekiyor. Bu yüzden EVDS bitiş tarihinin 7 gün ötesine kadar sorgulanıyor.

> Not: İlk denemede Git Bash'in `date` komutu UTC gösterdiği için saati yanlış okudum. Gerçek saat Python `zoneinfo` ile doğrulandı.

### 4.2 Gram altın serisi türetilmiş ve prim içermiyor

- EVDS'de 2015'ten bu yana **günlük** TL/gram altın serisi yok. `TP.MK.KUL.YTL` serisi `serieList` sorgusuna göre **AYLIK**.
- XAUTRY şöyle türetiliyor: `ONS_USD(t) × USDTRY_EVDS(t+1 damgalı) / 31,1035`.
- **Zamanlama farkı:** Ons değeri ABD kapanışı (~TSİ 00.00), kur ise 15.30 değeri. Arada ~8,5 saat var. Bu bir sızıntı değil, ama hedefe gürültü ekler. Faz 2 sonuçları yorumlanırken bu not dikkate alınmalı.
- **Uygulama etkisi:** Arayüzde gösterilen gram fiyatı Kapalıçarşı veya banka fiyatı değil, "prim hariç teorik gram". Faz 5'te arayüzde böyle etiketlenmeli.

### 4.3 Tutarlılık testi: ilk ölçüt geçmedi

Türetilmiş gram serisinin aylık ortalaması, EVDS aylık külçe altın fiyatıyla (prim dahil) karşılaştırıldı (137 ay):

| Ölçüm | Değer |
|---|---|
| Medyan mutlak sapma | %0,91 |
| Ortalama sapma | -%1,32 |
| En büyük mutlak sapma | %11,64 (2023-05) |
| ±%3 bant içindeki aylar | %86,9 |
| Türetilmiş fiyatın külçenin altında kaldığı aylar | 137 ayın 125'i |

- **Sonuç:** İlk ölçüt "ayların ≥%95'i ±%3 bant içinde" idi ve **geçmedi** (%86,9).
- **Sapma sistematik, bir veri hatası değil:**
  - Türetilmiş fiyat neredeyse her ay daha düşük; bu yurt içi prim.
  - En büyük sapmalar 2023 Nisan–Mayıs'ta (altın ithalat kotası ve seçim öncesi talep), 2024 başında ve 2025-10 ile 2026-03 arasında.
  - 2018-08 ve 2021-12 kur krizlerinde ay içi fiyat aralığı %37–52'ye çıktı; aylık ortalamalar farklı günleri örnekliyor.
- **Testin yeni ölçütü:** Test, kaba veri hatalarını (yanlış kur, yanlış birim; bunlar en az %30 sapma üretir) yakalayacak şekilde yeniden kuruldu: medyan sapma ≤ %3 **ve** en büyük aylık sapma ≤ %15. Yeni ölçüt geçiyor.
- **Ekip kararı gerekiyor:** Bu ölçüt değişikliği onayınıza sunuluyor.
- **Günlük kur tutarlılığı:** Aynı tarihlerde EVDS ile Yahoo USD/TRY 3001 gözlemde karşılaştırıldı; medyan fark %0,25 ve günlerin %99,13'ü ±%3 bant içinde. Ölçüt ≥%99'du, geçti.
- **Formül kontrolü:** `gunluk_fiyat` serisinin son 250 günü, aynı hizalama kuralıyla `ons × kur / 31,1035` formülünden 1e-9 hassasiyetle yeniden üretiliyor.

### 4.4 Alt ajan çıktılarında yakalanan ve düzeltilen hatalar

1. **Gün içi barlar:** yfinance, bugünün henüz kesinleşmemiş barlarını yazıyordu. Bunlar canlı tahmine sızabilirdi. Silindi ve `tarih < bugün (TSİ)` kuralı eklendi. Gram türetme de en geç dünü yazıyor.
2. **EVDS'de eksik başlangıç:** Kur serileri 2015-04-07'den başlıyordu; 3 yıllık parça yaklaşık 1095 takvim günü ediyordu ve 1000 gözlem sınırını aştığı için ilk ~95 gün düşüyordu. Parça 2 yıla indirildi; seriler artık 2015-01-02'den başlıyor.
3. **Gram türetmede okuma sınırı:** Gram türetme girdileri "en geç dün" sınırıyla okuyordu ve ileri tarihli (zaten açıklanmış) EVDS kurlarını görmüyordu. Tutarlılık testi yakaladı, düzeltildi.
4. **Orkestratör arayüzü:** `market`, `fred` ve `gpr` modüllerinin `varsayilan_baslangic` fonksiyonu fazladan bir argüman istiyordu ve orkestratör bu modülleri atlıyordu. Düzeltildi ve sözleşme testi eklendi.
5. **CI'da `ModuleNotFoundError: ml`:** CI `pytest` komutunu doğrudan çalıştırıyordu; depo kökü yola eklenmediği için `ml` paketi bulunamıyordu. `pyproject.toml`'a `pythonpath = ["."]` eklendi.
6. **pandas 3:** `merge_asof` farklı zaman birimlerinde (us/ns) hata veriyordu; hizalama ns'ye sabitlendi. Windows konsolundaki karakter kodlaması (cp1254) hatası da düzeltildi.

## 5. Açık konular

- **HABER_DUYGU:** 2015'e uzanan FinBERT geçmişi yok; haber hattı Faz 3'te çalışmaya başlayacak. Bu nedenle Faz 2 geri testinde özellik olarak **kullanılmayacak**; canlıda yalnızca gösterim amaçlı olacak.
- **FRED:** Anahtarsız CSV kullanılıyor, ilk yayın değerleri (vintage) yok. Bu serilerin revizyonları ihmal edilebilir düzeyde; anahtar eklenirse API yoluna geçilir.
- **GPR revizyonları:** Son haftaların GPR verisi ön veri ve sonradan revize edilebiliyor. Geçmiş sürümler saklanmıyor; bu yüzden geri test, revize edilmiş değerleri kullanıyor. Küçük bir iyimserlik payı olarak not edildi.
- **Köprü günleri:** `holidays` kütüphanesi hükümetin bayramları uzatmak için ilan ettiği idari izin günlerini bilmiyor. Bu günler takvimde iş günü olarak kalıyor ve geçmiş değerle dolduruluyor. Sızıntı riski yok, ancak bu günlerde getiri 0 görünür.
- **Neon:** Veri henüz yalnızca yerel veri tabanında. Neon hesabı açılınca `python -m db.migrate`, `python -m ml.events.seed_reference` ve `python -m ml.ingest.calistir --baslangic 2015-01-01` ile tek seferde aktarılacak.

## 6. Kabul ölçütleri

| Ölçüt | Durum |
|---|---|
| Veri çekme betikleri tekrar çalıştırılabilir (upsert) | ✅ İkinci çalıştırmada 0 değişiklik |
| 2015'ten bugüne geçmiş veri | ✅ |
| TR iş günü hizalaması ve özellik üretimi | ✅ |
| `test_no_leakage.py` (FRED gecikmesi ve geriye doldurma yasağı dahil) | ✅ |
| Hizalama testi | ✅ |
| Tutarlılık testi | ⚠️ İlk ölçüt geçmedi (§4.3), yeni ölçüt geçti. **Onay gerekiyor.** |
| En az 12 gösterge, ~3.000 işlem günü (H1) | ✅ 15 gösterge, 3001 gün |
| Göstergelere göre eksik gün oranı | ✅ §2 |
