# Olay kataloğu özeti

Otomatik üretildi (`python -m ml.events.seed_catalog`). Toplam olay: **926**;
en az 1 olayı olan tür: **13/14**;
en az 8 olayı olan tür: **13/14**.

## Tür bazında

| tur_kod | olay | ilk | son |
|---|---|---|---|
| fed_faiz_indirimi | 11 | 2019-07-31 | 2025-12-10 |
| fed_faiz_artirimi | 22 | 2015-12-16 | 2026-12-09 |
| fed_faiz_sabit | 64 | 2015-01-28 | 2026-10-28 |
| tcmb_faiz_indirimi | 36 | 2015-01-20 | 2026-10-22 |
| tcmb_faiz_artirimi | 24 | 2016-11-24 | 2025-04-17 |
| tcmb_faiz_sabit | 66 | 2015-03-17 | 2026-12-10 |
| mb_altin_alimi | 61 | 2016-03-07 | 2026-12-07 |
| jeopolitik_tehdit | 118 | 2015-09-10 | 2026-05-05 |
| jeopolitik_eylem | 101 | 2015-10-02 | 2026-04-09 |
| abd_makro_beklenti_alti | 115 | 2015-03-24 | 2026-12-05 |
| abd_makro_beklenti_ustu | 133 | 2015-02-06 | 2026-11-11 |
| ticaret_tarife_gerilimi | 120 | 2015-10-06 | 2026-11-02 |
| finansal_stres | 55 | 2015-06-29 | 2026-12-11 |
| etkili_kisi_risk_uyarisi | 0 | nan | nan |

## Kaynak bazında

| kaynak | olay | ilk | son |
|---|---|---|---|
| federalreserve.gov | 97 | 2015-01-28 | 2026-12-09 |
| gpr | 219 | 2015-09-10 | 2026-05-05 |
| makro_vekil | 248 | 2015-02-06 | 2026-12-05 |
| safe.gov.cn | 53 | 2019-01-07 | 2026-12-07 |
| safe.gov.cn-takvim-kurali | 8 | 2016-03-07 | 2016-11-07 |
| tcmb.gov.tr | 126 | 2015-01-20 | 2026-12-10 |
| tpu | 120 | 2015-10-06 | 2026-11-02 |
| yfinance | 55 | 2015-06-29 | 2026-12-11 |

## Üst tür tutarlılık kontrolü (birleştirme önerisi)

r = ln(G[t_b+h]/G[t_b]), h = 1 ve 5 iş günü; yalnızca ≥8 olaylı alt türler. Tutarlı =
nitelikli alt türlerin hepsi iki ufukta da yon_orani'nin 0,5'in aynı tarafında.
`config/esikler.yaml` bu belge tarafından DEĞİŞTİRİLMEZ; öneri ekip kararına sunulur.

| ust_tur | tur_kod | n | yon_h1 | fazla_h1 | medyan_h1 | yon_h5 | fazla_h5 | medyan_h5 | karar |
|---|---|---|---|---|---|---|---|---|---|
| abd_makro | abd_makro_beklenti_alti | 115 | 0.583 | 0.034 | 0.002 | 0.626 | 0.018 | 0.007 | tutarsiz |
| abd_makro | abd_makro_beklenti_ustu | 133 | 0.549 | 0.000 | 0.001 | 0.586 | -0.022 | 0.005 | tutarsiz |
| para_politikasi_sabit | fed_faiz_sabit | 64 | 0.547 | -0.002 | 0.001 | 0.641 | 0.033 | 0.006 | tutarsiz |
| para_politikasi_sabit | tcmb_faiz_sabit | 66 | 0.636 | 0.088 | 0.002 | 0.677 | 0.069 | 0.010 | tutarsiz |
| parasal_gevseme | fed_faiz_indirimi | 11 | 0.727 | 0.179 | 0.007 | 0.727 | 0.119 | 0.015 | tutarsiz |
| parasal_gevseme | tcmb_faiz_indirimi | 36 | 0.528 | -0.021 | 0.001 | 0.694 | 0.086 | 0.009 | tutarsiz |
| parasal_sikilasma | fed_faiz_artirimi | 22 | 0.500 | -0.049 | 0.000 | 0.667 | 0.059 | 0.006 | tutarsiz |
| parasal_sikilasma | tcmb_faiz_artirimi | 24 | 0.375 | -0.174 | -0.006 | 0.583 | -0.025 | 0.006 | tutarsiz |
| risk_istahi_azalma | etkili_kisi_risk_uyarisi | 0 |  |  |  |  |  |  | tutarsiz |
| risk_istahi_azalma | finansal_stres | 55 | 0.527 | -0.021 | 0.000 | 0.537 | -0.071 | 0.001 | tutarsiz |
| risk_istahi_azalma | jeopolitik_eylem | 101 | 0.584 | 0.036 | 0.002 | 0.673 | 0.065 | 0.008 | tutarsiz |
| risk_istahi_azalma | jeopolitik_tehdit | 118 | 0.542 | -0.006 | 0.001 | 0.619 | 0.011 | 0.006 | tutarsiz |
| risk_istahi_azalma | ticaret_tarife_gerilimi | 120 | 0.558 | 0.010 | 0.001 | 0.600 | -0.008 | 0.007 | tutarsiz |

| ust_tur | karar | mevcut_birlestirme | oneri |
|---|---|---|---|
| abd_makro | tutarsiz | False | KAPALI |
| para_politikasi_sabit | tutarsiz | False | KAPALI |
| parasal_gevseme | tutarsiz | False | KAPALI |
| parasal_sikilasma | tutarsiz | False | KAPALI |
| risk_istahi_azalma | tutarsiz | False | KAPALI |

## Üretim kuralları ve zaman varsayımları

* **GPR sıçraması** (`gpr`): GPRD_THREAT → jeopolitik_tehdit, GPRD_ACT → jeopolitik_eylem. Gün d,
  değeri d'den ÖNCEKİ 250 gözlemin %95 yüzdeliğini aşarsa sıçramadır (pencere d'yi içermez).
  5 takvim günü içindeki ardışık sıçramalar tek episoda (ilk gün) indirilir. Endeks d günü
  gazetelerinden hesaplanır → **d günü 23:59 TSİ'de bilinir**; t_b = sonraki TR iş günü.
* **Ticaret gerilimi** (`tpu`): Caldara–Iacoviello günlük TPU (`TPUD_index`, TPU_DAILY sayfası,
  https://www.matteoiacoviello.com/tpu_files/tpu_web_latest.xlsx), 2015-01-01 → 2026-12-07 günlük; aynı sıçrama kuralı ve 23:59 TSİ.
* **Finansal stres** (`yfinance`): VIX log değişimi ≥ 0,20 VEYA XLF log getirisi ≤ −0,035;
  ABD kapanışı 16:00 America/New_York'ta bilinir; 5 gün episod tekilleştirme.
* **ABD makro vekili** (`makro_vekil`, **ekip onayı bekliyor**): konsensüs verisi YOKTUR; bu bir
  gerçek "beklenti sürprizi" değil, açıklama günü DGS2 günlük değişim işaretidir (>0 → beklenti
  üstü, <0 → altı, 0 → atlanır). Açıklama 08:30 ET olsa da DGS2(d) kapanışta
  kesinleşir; sınıflandırma bilgisi ABD kapanışına (d, 16:00 ET) uzandığı için bilinme anı
  **16:00 America/New_York** alınmıştır (t_b = d'den sonraki ilk TR iş günü);
  getiri penceresi sınıflandırma bilgisiyle çakışmaz.
  Açıklama tarihleri resmî BLS arşivinden (`config/katalog/abd_makro_takvim.csv`, kaynak_url:
  `news.release/archives/cpi_MMDDYYYY.htm`, `empsit_MMDDYYYY.htm`). Arşiv sayfasında Ocak 2015'te
  yayımlanan iki açıklama (TÜFE 16.01.2015, NFP 09.01.2015) listelenmediği için yoktur; Ekim 2025
  TÜFE ve Ekim 2025 NFP hükümet kapanışı nedeniyle yayımlanmamıştır.
* t_b: `event_engine.etkili_tarih` (kesim 15:30 TSİ; TR tatil takvimi 2015–2027).
