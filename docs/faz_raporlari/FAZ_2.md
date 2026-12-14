# Faz 2: Yön Modeli ve Geri Test (H3, H4)

**Tarih:** 2026-12-14
**Durum:** Tamamlandı; onay bekliyor.
**Sonuç:** H3 **GEÇMEDİ**, H4 **GEÇTİ**.

Ayrıntılı tablolar ve grafikler [`docs/geri_test_raporu.md`](../geri_test_raporu.md) dosyasında. O rapordaki bütün sayılar `python -m ml.models.rapor` tarafından `backtest_ozet.json` dosyasından üretiliyor; elle yazılmış metrik yok.

## 1. Teslim edilenler

| Dosya | İşlev |
|---|---|
| `config/model.yaml` | **Ön kayıtlı protokol.** Hiçbir model çalıştırılmadan önce commit edildi (`9ffd3d4`), sonradan değiştirilmedi. |
| `ml/models/baselines.py` | Saf modeller: "her gün yükselir" ve "dünkü yön sürer". |
| `ml/models/intervals.py` | Q10/Q50/Q90 aralık tahmini. Yöntem: oynaklıkla ölçeklenmiş ampirik kantiller. |
| `ml/models/train_backtest.py` | Walk-forward motoru, metrikler (isabet, MCC, Brier), tek yönlü kesin McNemar testi, sonuç özeti (`backtest_ozet.json`). |
| `ml/models/predict.py` | Canlı tahmin. Geri testle aynı arındırma kuralı ve aynı modeller kullanılıyor. Kanal açıklaması da buradan üretiliyor. |
| `ml/pipeline/daily_run.py` | Sırasıyla: veri çekme, tahmin, `tahmin` tablosuna yazma (tekrar çalıştırmada kopya üretmez), `gerceklesen_getiri` alanının güncellenmesi, GitHub Actions adım özeti. |
| `ml/models/rapor.py` | Geri test raporunu ve 7 grafiği (`docs/img/geri_test_*.png`) üretir. |
| `ml/tests/test_backtest.py`, `test_predict.py`, `test_rapor.py` | Faz 2 testleri (§3). |

## 2. Sonuçlar

Komut `python -m ml.models.train_backtest` (1 dk 22 sn). Test dönemi 2018-01-26 → 2026-12-10, 103 katman.

| h | Model | İsabet | MCC | Brier | n |
|---|---|---:|---:|---:|---:|
| 1 | Lojistik | 0,5573 | 0,0817 | 0,2568 | 2155 |
| 1 | XGBoost | 0,5513 | 0,0640 | 0,2536 | 2155 |
| 1 | **Her gün yükselir** | **0,5647** | 0 | **0,2472** | 2155 |
| 1 | Dünkü yön sürer | 0,4974 | −0,0224 | 0,2508 | 2155 |
| 5 | Lojistik | 0,5816 | 0,0253 | 0,2570 | 2151 |
| 5 | XGBoost | 0,5844 | 0,0438 | 0,2545 | 2151 |
| 5 | **Her gün yükselir** | **0,6248** | 0 | **0,2367** | 2151 |
| 5 | Dünkü yön sürer | 0,5263 | 0,0210 | 0,2509 | 2151 |

### H3: Saf modele karşı anlamlılık testi — GEÇMEDİ

- **Karşılaştırma:** İki ufukta da en iyi saf model "her gün yükselir".
- **Test sonucu:** Tek yönlü kesin McNemar testinde p değerleri şöyle:
  - h=1: lojistik 0,7299, XGBoost 0,8677.
  - h=5: lojistik 0,9960, XGBoost 0,9990. h=5 için p, örtüşmeyen 5 alt örneklemin en büyüğüdür.
- **İsabet:** Hiçbir model saf modeli geçemiyor; anlamlılık bir yana, isabet oranları bile saf modelin altında kalıyor.
- **Olasılık kalitesi:** Brier skorunda da iki model saf modelden kötü. Yani olasılıkları, eğitim dönemindeki yükseliş oranını doğrudan kullanmaktan daha kötü.
- **Neden:** TL'nin sürekli değer kaybı gram altına güçlü bir yukarı eğilim veriyor. Test dönemindeki yükseliş oranı h=1'de %56,5, h=5'te %62,5. Kayan isabet grafiği, modellerin büyük ölçüde bu eğilimi izlediğini gösteriyor.
- **Ayar yapılmadı:** Protokol ön kayıtlıydı. Sonuç görüldükten sonra hiçbir hiperparametre, özellik ya da eşik değiştirilmedi.

### H4: Aralık kapsaması — GEÇTİ

| h | Q10–Q90 kapsama | Hedef |
|---|---:|---|
| 1 | %79,2 | %70–90 ✅ |
| 5 | %75,8 | %70–90 ✅ |

### Kalibrasyon bulgusu

Model olasılıkları gerçekte gözlenenden daha uç değerlere gidiyor (`geri_test_kalibrasyon_h1.png`). Lojistik model:
- Tahmini %90 olduğunda gözlenen yükseliş oranı ~%73.
- Tahmini %5 olduğunda gözlenen yükseliş oranı ~%50.

XGBoost'ta eğri neredeyse yatay: olasılık %26'dan %83'e çıkarken gözlenen yükseliş oranı yalnızca %46 ile %61 arasında değişiyor.

### Canlı tahmin (yerel veri tabanı)

Komut `python -m ml.pipeline.daily_run`.

| tarih | h | hedef | P(yukarı) | Q10 | Q50 | Q90 | model | saf modeli geçti |
|---|---|---|---:|---:|---:|---:|---|---|
| 2026-12-11 | 1 | 2026-12-14 | 0,5526 | −%2,31 | +%0,17 | +%2,93 | v1-xgboost-volq | false |
| 2026-12-11 | 5 | 2026-12-18 | 0,6309 | −%4,48 | +%1,05 | +%7,59 | v1-xgboost-volq | false |

- Üç kez çalıştırıldı ve tabloda yine yalnızca 2 satır var; tekrar çalıştırma kopya üretmiyor.
- `veri_durumu` alanına kaynak bazında durum yazıldı. FRED dört seride `yedek` (anahtarsız CSV), diğer kaynaklar `ok`, güncellik `ok`.

## 3. Testler ve doğrulama

| Kontrol | Sonuç |
|---|---|
| `python -m pytest -q` (veri tabanıyla) | `85 passed` |
| `DATABASE_URL= pytest -q` (CI koşulu) | `78 passed, 7 skipped` |
| `ruff check .` / `ruff format --check .` | temiz / `43 files already formatted` |

Yönergenin istediği testler:

- **Scaler yalnızca eğitim penceresinde fit ediliyor:** Her katmanda `StandardScaler.mean_` değeri, arındırılmış eğitim satırlarının ortalamasına 1e-12 hassasiyetle eşit. Test satırları ortalamaya karışsaydı değer farklı çıkardı; test bunu da sınıyor.
- **Tekrar üretilebilirlik:** Aynı tohumla iki çalıştırma birebir aynı tahminleri veriyor (`assert_frame_equal`).
- **Kapsama oranı:** Dağılımı bilinen yapay veride Q10–Q90 kapsaması %77–83 aralığında. Ayrıca kapsama hesabının kendisi için bir birim testi var.
- **Arındırma (ek test):** Her katmanda son eğitim satırının konumu + h ≤ ilk test satırının konumu. Canlı tahminde de aynı koşul ayrıca test ediliyor.

## 4. Notlar

- **Lojistik regresyonun parametresi:** scikit-learn 1.10 `C` parametresini kullanımdan kaldırdı. Kodda matematiksel olarak eşdeğer `alpha = 1/C` kullanılıyor; ön kayıttaki `C=0.1` değeri değişmedi.
- **Canlı modelin seçimi:** Ön kayıttaki kural (en düşük Brier) iki ufukta da XGBoost'u seçti. Ancak bu model de Brier skorunda saf modelden kötü. Seçim geri test sonucuna dayandığı için raporlanan metrikler hafif iyimser; bu durum raporda yazıyor.
- **HABER_DUYGU:** Geçmiş verisi olmadığı için özellik olarak kullanılmadı.
- **Hedef serideki zaman farkı:** Hedef seride ons ile kur arasında ~8,5 saat fark var (FAZ_1 §4.2). Bu hedefe gürültü ekliyor ve yön isabetini aşağı çekmiş olabilir; ama sızıntı değil.

## 5. Karar gereken konular

1. **B planı.** Yönergeye göre yön modeli uygulamada "saf modeli geçemedi" notuyla gösterilecek; olay motoru ve aralık tahmini öne çıkacak. API'deki `saf_modeli_gecti=false` alanı bunu taşıyor.
2. **Model olasılığına bağlı bildirim (öneri).** Yönergedeki kural "model olasılığı > 0,60 veya < 0,40 ise bildir". Ancak:
   - Model saf modeli geçemiyor.
   - Olasılıkları aşırı özgüvenli.

   Bu yüzden bu tetikleyicinin **kapalı** başlamasını öneriyorum. Böylece yalnızca olay motoru (`|B| ≥ 8` ve yön oranı > 0,70 ya da < 0,30) bildirim tetikler. Bunu `esikler.yaml` dosyasına bir bayrak olarak ekleyebilirim: `model_olasilik_bildirimi: false`. Yönergeden sapma olduğu için **onayınızı istiyorum**.

## 6. Kabul ölçütleri

| Ölçüt | Durum |
|---|---|
| Saf modeller, LR ve XGBoost walk-forward | ✅ |
| Aralık tahmini | ✅ |
| `docs/geri_test_raporu.md` (tablolar ve grafikler) | ✅ 7 grafik |
| `daily_run.py` tahmini `tahmin` tablosuna yazıyor | ✅ |
| Kapsama, tekrar üretilebilirlik ve scaler testleri | ✅ |
| Metrikler komut çıktısından | ✅ |
| H3: p < 0,05 ile en iyi saf modeli geçmek; geçemediyse açıkça yazılması | ❌ **Geçmedi**, açıkça raporlandı |
| H4: kapsama %70–90 | ✅ %79,2 / %75,8 |
