# Geri test raporu

Model sürümü: v1; rastgelelik tohumu: 42.

## 1. Özet

**h=1.** Lojistik en iyi saf modeli (Her gün yükselir) anlamlı biçimde geçemedi (karar p = 0.7299, eşik 0.05; isabet 0.5573 karşı 0.5647); Brier 0.2568 ile saf modelin 0.2472 değerinden daha yüksek veya eşit. XGBoost en iyi saf modeli (Her gün yükselir) anlamlı biçimde geçemedi (karar p = 0.8677, eşik 0.05; isabet 0.5513 karşı 0.5647); Brier 0.2536 ile saf modelin 0.2472 değerinden daha yüksek veya eşit. Q10–Q90 aralık kapsaması %79.2; hedef bandın içinde (%70.0–%90.0).

**h=5.** Lojistik en iyi saf modeli (Her gün yükselir) anlamlı biçimde geçemedi (karar p = 0.9960, eşik 0.05; isabet 0.5816 karşı 0.6248); Brier 0.2570 ile saf modelin 0.2367 değerinden daha yüksek veya eşit. XGBoost en iyi saf modeli (Her gün yükselir) anlamlı biçimde geçemedi (karar p = 0.9990, eşik 0.05; isabet 0.5844 karşı 0.6248); Brier 0.2545 ile saf modelin 0.2367 değerinden daha yüksek veya eşit. Q10–Q90 aralık kapsaması %75.8; hedef bandın içinde (%70.0–%90.0).

**H3** (canlı yön modeli, her ufukta en iyi saf modeli McNemar tek yönlü p < 0.05 ile geçer): GEÇMEDİ.

**H4** (Q10–Q90 aralık kapsaması her ufukta %70.0–%90.0 hedef bandında kalır): GEÇTİ.

B planı: olay motoru ve aralık tahmini öne çıkar; yön modeli uygulamada 'saf modeli geçemedi' notuyla gösterilir.

## 2. Protokol

Protokol, hiçbir model çalıştırılmadan önce `config/model.yaml` içinde ön kayıt olarak commit edilmiştir (2026-12-14, commit 9ffd3d4); sonuçlar görüldükten sonra değiştirilmemiştir.

- Yürüyen ileri (walk-forward) doğrulama, genişleyen pencere; ilk eğitim 750 iş günü, her 21 iş günde yeniden fit.
- Arındırma (purge): test bloğu i'de başlıyorsa yalnızca j + h <= i olan eğitim satırları kullanılır.
- Ölçekleyici pipeline içindedir; yalnızca eğitim penceresinde fit edilir.
- Hiperparametreler sabit ve ön kayıtlıdır:

| Model | Parametre | Değer |
|---|---|---|
| Lojistik | C | 0.1 |
| Lojistik | max_iter | 5000 |
| XGBoost | n_estimators | 300 |
| XGBoost | max_depth | 3 |
| XGBoost | learning_rate | 0.03 |
| XGBoost | subsample | 0.8 |
| XGBoost | colsample_bytree | 0.6 |
| XGBoost | min_child_weight | 10 |
| XGBoost | reg_lambda | 1.0 |
| XGBoost | n_jobs | 1 |
| XGBoost | tree_method | hist |

- Saf modeller: **Her gün yükselir** (yön her zaman yukarı; olasılık eğitim penceresindeki yukarı oranı) ve **Dünkü yön sürer** (yön son 1 günlük gram getirisinin işareti; olasılık eğitimde kuralın isabet oranı). En iyi saf model, test döneminde yön isabeti en yüksek olandır.
- Anlamlılık: McNemar tam testi, tek yönlü (H1: model isabeti > saf model isabeti), alfa = 0.05.
- h=5 hedefleri örtüştüğü için test, her 5. satırdan oluşan örtüşmeyen 5 alt örneklemde yapılır; 5 p değerinin tamamı gösterilir ve karar en büyük p değerine göre verilir.
- Aralık: oynaklık ölçekli ampirik kantiller (0.1, 0.5, 0.9); kapsama hedefi %70.0–%90.0.
- Canlı model seçimi: her ufuk için en düşük Brier skorlu model. Bu seçim geri test sonucuna dayandığından seçilen modelin raporlanan metrikleri hafif iyimserdir.

Canlı model seçimleri: h=1: XGBoost; h=5: XGBoost.

## 3. Veri

- Satır sayısı: 2906; özellik sayısı: 90; veri aralığı: 2015-01-30 – 2026-12-11.
- h=1: test dönemi 2018-01-26 – 2026-12-10; 103 katman; test yükseliş oranı %56.5.
- h=5: test dönemi 2018-01-26 – 2026-12-04; 103 katman; test yükseliş oranı %62.5.

## 4. Sonuçlar

### h=1

| Model | İsabet | MCC | Brier | n |
|---|---:|---:|---:|---:|
| Lojistik | 0.5573 | 0.0817 | 0.2568 | 2155 |
| XGBoost | 0.5513 | 0.0640 | 0.2536 | 2155 |
| Her gün yükselir | 0.5647 | 0.0000 | 0.2472 | 2155 |
| Dünkü yön sürer | 0.4974 | -0.0224 | 0.2508 | 2155 |

Anlamlılık (McNemar tam testi, tek yönlü; b: model doğru/saf yanlış, c: model yanlış/saf doğru):

| Model | Alt örneklem | b | c | p |
|---|---|---:|---:|---:|
| Lojistik | tüm test | 377 | 393 | 0.7299 |
| XGBoost | tüm test | 347 | 376 | 0.8677 |

Yıllık yön isabeti:

| Yıl | Lojistik | XGBoost | Her gün yükselir | Dünkü yön sürer |
|---|---:|---:|---:|---:|
| 2018 | 0.5570 | 0.5482 | 0.4868 | 0.5132 |
| 2019 | 0.5615 | 0.5410 | 0.5328 | 0.4959 |
| 2020 | 0.5806 | 0.5760 | 0.5899 | 0.4562 |
| 2021 | 0.5897 | 0.5427 | 0.5513 | 0.5214 |
| 2022 | 0.5425 | 0.5344 | 0.5709 | 0.4818 |
| 2023 | 0.4704 | 0.5178 | 0.5771 | 0.5494 |
| 2024 | 0.5800 | 0.6000 | 0.6080 | 0.5200 |
| 2025 | 0.6096 | 0.5857 | 0.6135 | 0.4701 |
| 2026 | 0.5281 | 0.5152 | 0.5455 | 0.4632 |

### h=5

| Model | İsabet | MCC | Brier | n |
|---|---:|---:|---:|---:|
| Lojistik | 0.5816 | 0.0253 | 0.2570 | 2151 |
| XGBoost | 0.5844 | 0.0438 | 0.2545 | 2151 |
| Her gün yükselir | 0.6248 | 0.0000 | 0.2367 | 2151 |
| Dünkü yön sürer | 0.5263 | 0.0210 | 0.2509 | 2151 |

Anlamlılık (McNemar tam testi, tek yönlü; b: model doğru/saf yanlış, c: model yanlış/saf doğru):

| Model | Alt örneklem | b | c | p |
|---|---|---:|---:|---:|
| Lojistik | kaydirma_0 | 31 | 54 | 0.9956 |
| Lojistik | kaydirma_1 | 42 | 51 | 0.8501 |
| Lojistik | kaydirma_2 | 36 | 61 | 0.9960 |
| Lojistik | kaydirma_3 | 34 | 54 | 0.9877 |
| Lojistik | kaydirma_4 | 40 | 56 | 0.9589 |
| Lojistik | **karar (en büyük p)** | | | 0.9960 |
| XGBoost | kaydirma_0 | 46 | 63 | 0.9579 |
| XGBoost | kaydirma_1 | 42 | 58 | 0.9557 |
| XGBoost | kaydirma_2 | 33 | 57 | 0.9960 |
| XGBoost | kaydirma_3 | 48 | 47 | 0.5000 |
| XGBoost | kaydirma_4 | 39 | 70 | 0.9990 |
| XGBoost | **karar (en büyük p)** | | | 0.9990 |

Yıllık yön isabeti:

| Yıl | Lojistik | XGBoost | Her gün yükselir | Dünkü yön sürer |
|---|---:|---:|---:|---:|
| 2018 | 0.6009 | 0.5614 | 0.5614 | 0.5263 |
| 2019 | 0.5984 | 0.6066 | 0.6230 | 0.5287 |
| 2020 | 0.5853 | 0.5760 | 0.6129 | 0.5069 |
| 2021 | 0.5000 | 0.5641 | 0.6325 | 0.5342 |
| 2022 | 0.5061 | 0.5425 | 0.6113 | 0.5223 |
| 2023 | 0.5375 | 0.4941 | 0.6206 | 0.5455 |
| 2024 | 0.6640 | 0.6680 | 0.6800 | 0.5280 |
| 2025 | 0.7171 | 0.7291 | 0.7371 | 0.5219 |
| 2026 | 0.5154 | 0.5066 | 0.5286 | 0.5198 |

## 5. Grafikler

### h=1

![Kayan isabet h=1](img/geri_test_kayan_isabet_h1.png)

![Kalibrasyon h=1](img/geri_test_kalibrasyon_h1.png)

![Kapsama h=1](img/geri_test_kapsama_h1.png)

![Aralık h=1](img/geri_test_aralik_h1.png)

### h=5

![Kayan isabet h=5](img/geri_test_kayan_isabet_h5.png)

![Kalibrasyon h=5](img/geri_test_kalibrasyon_h5.png)

![Kapsama h=5](img/geri_test_kapsama_h5.png)

## 6. Sınırlılıklar

- Gram altın serisi türetilmiştir (ons × kur / 31,1035) ve yurt içi prim içermez; ons değeri ABD kapanışına (~TSİ 00.00), kur 15.30 değerine dayandığından aralarında yaklaşık 8,5 saatlik zamanlama farkı vardır. Bu bir sızıntı değildir, ancak hedefe gürültü ekler.
- GPR (jeopolitik risk) serisi sonradan revize edilebilir; geçmiş değerler yayın anındaki halinden farklı olabilir.
- HABER_DUYGU özelliği geçmişi olmadığı için modellerden hariç tutulmuştur.
- TL değer kaybı güçlü bir yukarı eğilim yaratır; bu nedenle 'her gün yükselir' saf modeli zor bir kıyas çizgisidir.
- Geri test geçmiş davranışı ölçer; gelecekteki performansı göstermez.

Bu içerik yatırım tavsiyesi değildir.
