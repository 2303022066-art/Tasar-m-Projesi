# Faz 3: Olay Kataloğu, Sınıflandırıcı ve Olay Motoru (H2)

**Tarih:** 2026-12-14
**Durum:** Tamamlandı. Onay ve üç karar bekleniyor (§7).

Bu rapordaki bütün sayılar komut çıktılarından alındı. Katalog özeti `docs/katalog_ozet.md` dosyasında; o dosya `python -m ml.events.seed_catalog` komutuyla otomatik üretiliyor.

## 1. Teslim edilenler

| Dosya | İşlev |
|---|---|
| `config/katalog/fomc.csv`, `tcmb_ppk.csv`, `pboc_altin.csv` | Resmî kaynaklardan derlenmiş kararlar. Her satırda kaynak bağlantısı var. Kurallar ve bilinen boşluklar `config/katalog/README.md` dosyasında. |
| `config/katalog/abd_makro_takvim.csv` | 2015–2026 ABD TÜFE ve tarım dışı istihdam (NFP) açıklama tarihleri, BLS arşivinden. |
| `config/katalog/takvim_2027.csv` | Yaklaşan toplantılar ve veri açıklamaları; `takvim` tablosuna 36 satır yazıldı. |
| `ml/events/turet.py` | Piyasa verisinden olay türetme: GPR tehdit/eylem sıçramaları, TPU (ticaret politikası belirsizliği endeksi) sıçramaları, finansal stres, ABD makro vekili. |
| `ml/events/seed_catalog.py` | Katalog tohumlama (tekrar çalıştırmada kopya üretmez), takvim tablosu, katalog özeti, denetim örneklemi, üst tür tutarlılık kontrolü. |
| `ml/events/kaynak_dogrula.py` | Resmî CSV'leri DFF ve EVDS politika faizi serisiyle karşılaştırır. |
| `ml/events/event_engine.py` | Olay motoru: `t_b` kuralı, gerçekleşme payı, B kümesi, kantiller, baskın kanal, bildirim kararı. |
| `ml/events/classifier.py` | Kural tabanlı aktör ve olay türü sınıflandırıcısı. |
| `ml/events/templates.py` | Şablon tabanlı Türkçe etki yorumu ve bildirim metni. |
| `ml/events/duygu.py` | FinBERT duygu skoru (`ProsusAI/finbert`, CPU). |
| `ml/events/olay_isle.py` | Bir olay için motoru ve yorumu çalıştırır; bildirim kararını kuru çalıştırma kipinde kaydeder. `--hepsi --yeniden` ile bütün olayları baştan hesaplar. |
| `ml/pipeline/actor_watch.py`, `config/kaynaklar.yaml` | 30 dakikalık tarama hattı: RSS ve GDELT, FinBERT, sınıflandırma, önem filtresi, olay oluşturma, kuru çalıştırma kipinde bildirim. |
| `docs/olay_denetim_ornegi.csv` | Türlere dengeli dağıtılmış 100 olaylık denetim örneklemi (tohum 42). |
| `requirements-nlp.txt` | torch 2.15.0 (CPU), transformers 5.27.1, feedparser 6.0.14. |

## 2. Katalog (H2)

Toplam **926 olay**. **13/14** türde en az 8 olay var. H2'nin ölçütü en az 300 olay ve en az 12 türdü; ikisi de karşılandı.

| Tür | Olay | Kaynak |
|---|---:|---|
| fed_faiz_indirimi / artirimi / sabit | 11 / 22 / 64 | federalreserve.gov (2020-03-03 ve 2020-03-15 plan dışı toplantılar dahil) |
| tcmb_faiz_indirimi / artirimi / sabit | 36 / 24 / 66 | tcmb.gov.tr PPK duyuruları |
| mb_altin_alimi | 61 | SAFE (PBOC) aylık rezerv tabloları. Bunların 8'inin yayın tarihi kuralla tahmin edildi, ±3 gün belirsiz. |
| jeopolitik_tehdit / eylem | 118 / 101 | GPR-T ve GPR-A sıçramaları (önceki 250 gözlemin 95. yüzdeliği, 5 günlük ayıklama) |
| ticaret_tarife_gerilimi | 120 | TPU günlük endeksi (`tpu_web_latest.xlsx`, `TPU_DAILY` sayfası) sıçramaları |
| finansal_stres | 55 | VIX log değişimi ≥ 0,20 **veya** XLF log getirisi ≤ −0,035 |
| abd_makro_beklenti_alti / ustu | 115 / 133 | **Vekil yöntem, onay gerekiyor (§7.1)** |
| etkili_kisi_risk_uyarisi | **0** | Geçmiş veri kaynağı yok (§6) |

**Resmî kayıtların doğrulaması (sıfır uyuşmazlık):**
- FOMC kararları DFF serisiyle karşılaştırıldı: **97/97** uyumlu.
- TCMB kararları EVDS `TP.BISPOLFAIZ.TUR` serisiyle karşılaştırıldı: **142 ayın tamamı** uyumlu.
- 2016–2018 koridor dönemindeki üst bant hareketleri bu seriyle doğrulanamıyor; bu kararlar PPK basın duyurularına dayanıyor (README'de yazıyor).

**Tekrar çalıştırma:** İkinci tohumlama çalıştırmasında `eklendi=0 güncellendi=0 aynı=926` çıktı.

## 3. Olay motoru ve sızıntı koruması

**`t_b` kuralı.** `t_b`, olayın etkilediği ilk gram kapanışıdır. Gram kapanışının kur bileşeni TSİ 15.30'da belirleniyor. Kural şöyle:
- Olay 15.30'dan önce biliniyorsa `t_b` aynı TR iş günüdür.
- Değilse `t_b` sonraki TR iş günüdür.
- Örnekler: FOMC kararı (21.00 TSİ) ertesi iş gününe, TCMB kararı (14.00) aynı güne düşer. GPR sıçraması 23.59'da, stres ve makro olayları 16.00 ET'de bilinir sayılıyor; hepsi ertesi güne düşer.

**Gerçekleşme payı (yönergeden sıkı).** Yönergedeki `tarih(b) < t` koşulu tek başına yetmiyor: 2 gün önceki bir olayın 5 günlük getirisi, yeni olay anında henüz gerçekleşmemiştir. Bu yüzden B kümesine yalnızca `konum(t_b(b)) + h ≤ konum(t_b(e)) − 2` koşulunu sağlayan örnekler giriyor.

**`test_event_engine.py` (11 test):**
- FOMC, TCMB, hafta sonu ve tatil örnekleriyle `t_b` hizalaması.
- Örnek sayısı 8'den az olunca üst türe geçiş, ve üst türde de 8'den az olunca "yeterli veri yok".
- Yalnızca geçmişteki ve getirisi gerçekleşmiş örnekler kullanılıyor.
- Gelecekteki fiyatlar bozulsa bile sonuç değişmiyor.
- Bildirim eşikleri.

**Bütün katalogda motor çalıştırması.** `python -m ml.events.olay_isle --hepsi --yeniden --kuru` komutu 926 olayı 11 saniyede **0 hatayla** işledi. Her olay için motor sonucu ve etki yorumu yazıldı. Bildirim kaydı 0 satır; geçmiş olaylar için bildirim yazılmıyor.

**Her türün en son olayında h=1 motor çıktısı:**

| Tür | n | Yükseliş oranı | Baskın kanal |
|---|---:|---:|---|
| tcmb_faiz_artirimi | 23 | **0,391** | **kur** |
| fed_faiz_indirimi | 10 | **0,700** | ons |
| tcmb_faiz_sabit | 65 | 0,646 | ons |
| jeopolitik_eylem | 100 | 0,590 | karma |
| abd_makro_beklenti_alti | 114 | 0,579 | ons |
| mb_altin_alimi | 60 | 0,567 | ons |
| ticaret_tarife_gerilimi | 119 | 0,555 | ons |
| abd_makro_beklenti_ustu | 131 | 0,557 | ons |
| fed_faiz_sabit | 63 | 0,540 | karma |
| jeopolitik_tehdit | 117 | 0,538 | karma |
| finansal_stres | 54 | 0,537 | ons |
| tcmb_faiz_indirimi | 35 | 0,543 | ons |
| fed_faiz_artirimi | 21 | 0,524 | ons |

**Yorum.** Bütün iş günleri üzerinden taban yükseliş oranı h=1 için yaklaşık 0,55. Türlerin çoğu buna yakın, yani olaylar yukarı eğilimin ötesinde az bilgi taşıyor. Ayrışan iki tür iktisadi olarak tutarlı:
- **TCMB faiz artırımları:** gram aşağı yönde, kur kanalıyla. Artırım TL'yi destekliyor.
- **Fed faiz indirimleri:** gram yukarı yönde, ons kanalıyla.

Örnek sayıları küçük, bu yüzden istatistiksel olarak temkinli okunmalı.

**Örnek etki yorumu** (`fed_faiz_indirimi`): *"Fed – Faiz İndirimi: Geçmiş Fed faiz indirimlerinde gram altın, ons altın fiyatı kanalı üzerinden etkilenmiştir (yön: yukarı)."*

## 4. Üst tür tutarlılık kontrolü ve birleştirmelerin kapatılması

**Yöntem değişikliği.** İlk uygulamada kontrol "alt türlerin hepsi 0,5'in aynı tarafında mı" sorusuna bakıyordu. Gram altındaki yukarı eğilim nedeniyle neredeyse her tür 0,5'in üstünde kalıyor. Bu kuralla zıt yönlü iki makro vekili bile "tutarlı" çıkıyordu, yani kontrol hiçbir şey ölçmüyordu.

Kontrol **taban orana göre fazla** üzerinden yeniden kuruldu: `fazla_h = yon_orani − taban_h`, burada `taban_h` bütün iş günlerinde getirinin pozitif olduğu günlerin payı. Ölçütte en az 8 örneği olan alt türlerin fazlası iki ufukta da aynı işarette olmalı. Test, eski kuralın kör noktasını da sınıyor.

**Sonuç: hiçbir üst tür tutarlı değil.**

| Üst tür | Alt tür: fazla h=1 / h=5 |
|---|---|
| parasal_gevseme | fed indirim +0,179 / +0,119 · tcmb indirim −0,021 / +0,086 |
| parasal_sikilasma | fed artırım −0,049 / +0,058 · tcmb artırım −0,174 / −0,025 |
| para_politikasi_sabit | fed sabit −0,002 / +0,032 · tcmb sabit +0,088 / +0,068 |
| risk_istahi_azalma | stres −0,012 / −0,071 · eylem +0,035 / +0,065 · tehdit −0,006 / +0,010 · ticaret +0,010 / −0,008 |
| abd_makro | beklenti altı +0,034 / +0,023 · beklenti üstü 0,000 / −0,022 |

**Karar.** Yönergenin kuralı gereği ("tutarsızsa birleştirmeyi kapat") `esikler.yaml` dosyasındaki **bütün üst tür birleştirmeleri kapatıldı.** Pratik etki yalnızca 8'den az örneği olan türlerde görülür; şu an bu tür yalnızca `etkili_kisi_risk_uyarisi` ve o "yeterli veri yok" döner.

**Not.** Fazlaların çoğu küçük. Yaklaşık 100 örnekte bir oranın standart hatası ~0,05. Bu yüzden tutarsızlığın önemli bir kısmı gürültüden kaynaklanıyor olabilir. Kapatmak muhafazakâr bir seçim: zıt davranan alt türlerin istatistiklerini karıştırmıyor.

## 5. Sınıflandırıcı, duygu analizi ve tarama hattı (kuru çalıştırma)

**Sınıflandırıcı.**
- Kural tabanlı: önce aktör anahtar kelimesi, sonra yön ifadesi, sonra hariç tutulan ifadeler kontrol ediliyor. Birden fazla tür eşleşirse sınıflandırıcı tahmin etmiyor ve sonuç vermiyor.
- TF-IDF + lojistik regresyon **eklenmedi**: katalog başlıkları şablonla üretildiği için bunlarla eğitilen bir model anlamsız olurdu. Yönerge bu adımı "gerekirse" diye tanımlıyor.
- Testler gerçekçi Türkçe ve İngilizce başlıklarla yazıldı. Örneğin "Fed may cut rates" ve "rate cut expectations" **eşleşmiyor**.

**FinBERT.**
- `python -m ml.events.duygu --test` 14,5 saniye sürdü; modelin yüklenmesi dahil.
- **Dikkat:** FinBERT "Fed faiz indirdi" haberine negatif skor (−0,707) veriyor. Skor, altının yönünü değil haberin genel finansal duygusunu ölçüyor. Önem filtresi bu yüzden yalnızca skorun mutlak değerini (|skor| ≥ 0,40) kullanıyor; yön, olay motorundan geliyor.

**`actor_watch --kuru --saat 24` gerçek çalıştırma.**
- Süre 7 dk 45 sn; çıkış kodu 0. 153 kayıt çekildi, 25'i yeniydi. Önemli haber ve olay çıkmadı, bildirim kaydı yazılmadı.
- **Çalışan RSS kaynakları (6):**
  - Fed: `press_monetary.xml` ve `press_all.xml`
  - ECB: `press.xml`
  - TCMB İngilizce Atom akışları: basın duyuruları, PPK kararları, başkanın konuşmaları
- **Çalışmayan kaynaklar:**
  - IMF RSS akışları erişimi engelliyor (403).
  - PBOC'nin İngilizce RSS'i yok.
  - TCMB'nin Türkçe RSS'i yok.
  - Bu kurumlar yalnızca GDELT üzerinden izleniyor.
- **GDELT:** 7 sorgunun 3'ü çalıştı, 4'ü istek sınırına (429) takıldı. Hat çökmedi; o kaynakları atladı ve durumlarını `atlandi` olarak işaretledi.

## 6. Bilinen açıklar

1. **TCMB canlı kararları sınıflandırılamıyor.** TCMB RSS başlıkları genel ifadeler (ör. "Press Release on Interest Rates (2026-53)") ve özet içermiyor. Kural tabanlı sınıflandırıcı faiz kararının yönünü bu başlıklardan çıkaramıyor. Tam metin kazıma yapılmadı. Çözüm önerisi §7.2'de.
2. **`etkili_kisi_risk_uyarisi`:** Geçmiş veri kaynağı yok. GDELT DOC API yalnızca son ~3 ayı tarıyor. Canlıda haberler bu türe sınıflanabiliyor, ama motor "yeterli veri yok" dönüyor ve bildirim gönderilmiyor.
3. **Tarama süresi:** GDELT'te istek sınırına takılmamak için sorgular arasında bekleme var. Bu yüzden bir tarama 7–8 dakika sürüyor. 30 dakikalık zamanlamayla uyumlu, ama GitHub Actions'ta her çalıştırma bu kadar dakika harcar. Depo herkese açık olduğu için bu ücretsiz.
4. **Bildirim eşikleri ve yukarı eğilim:** Eşikler mutlak (> 0,70 / < 0,30). Yukarı eğilim nedeniyle "yukarı" yönlü bildirimler daha kolay tetiklenir. Faz 5'te gözlemlenecek.
5. **Varsayılan saatler:** FOMC 2015 duyurularında saat yazmıyor; 14:00 ET varsayıldı. TCMB için 14:00 TSİ, PBOC için 16:00 Şanghay saati varsayıldı. Ayrıntılar `config/katalog/README.md` dosyasında.

## 7. Karar gereken konular

1. **ABD makro sürprizi için vekil yöntem (yönerge onay istiyor).**
   - Ücretsiz bir piyasa beklentisi (konsensüs) kaynağı yok.
   - Yöntem: TÜFE ve NFP açıklama günlerinde ABD 2 yıllık faizinin (DGS2) günlük değişiminin işareti. Artış → beklenti üstü, düşüş → beklenti altı.
   - Sızıntı önlemi: DGS2(d) ancak ABD kapanışında kesinleşiyor. Bu yüzden olay 16.00 ET'de biliniyor sayıldı ve `t_b` sonraki TR iş günü oldu. Böylece getiri penceresi, sınıflandırmada kullanılan bilgiyle çakışmıyor.
   - Kısıt: Vekil, faizi o gün başka sebeplerle oynatan haberleri de yakalar; gürültülü bir ölçüttür.
   - **Onaylıyor musunuz?** Onaylanmazsa bu iki tür (248 olay) katalogdan çıkarılır. Çıkarılırsa 11 türde 678 olay kalır; H2'nin 12 tür ölçütü karşılanmaz.
2. **TCMB canlı karar sınıflandırması (öneri).** TCMB PPK kararları akışında yeni bir kayıt göründüğünde, kararın yönünü EVDS `TP.BISPOLFAIZ.TUR` serisindeki resmî değişimle belirlemeyi öneriyorum. Bu yöntemde tam metin kazıma yok. Seri kararla aynı gün güncellenmezse, bir sonraki taramada tekrar denenir. Onaylarsanız Faz 5 öncesi eklerim.
3. **GDELT sıklığı.** GDELT sorgularını her 30 dakikada değil saatte bir çalıştırmayı ve bekleme süresini uzatmayı öneriyorum. RSS akışları 30 dakikada bir taranmaya devam eder. Böylece hem istek sınırı hatası hem tarama süresi azalır.

## 8. Testler

| Kontrol | Sonuç |
|---|---|
| `python -m pytest -q` (veri tabanıyla) | `156 passed` |
| `DATABASE_URL= pytest -q` (CI koşulu) | `148 passed, 8 skipped` |
| `ruff check .` / `ruff format --check .` | temiz / `61 files already formatted` |
| `python -m ml.events.kaynak_dogrula --yalniz-sema` | 4 CSV de `[OK]` |

Yönergenin istediği testler: `test_event_engine.py` (§3) ve şablonlarda yasak kelime denetimi (`test_templates.py`). Bu ikincisi her tür için yukarı, aşağı ve belirsiz yönlerle, üst tür ve yetersiz veri durumlarında üretilen bütün metinleri tarıyor.

## 9. Kabul ölçütleri

| Ölçüt | Durum |
|---|---|
| En az 300 olay, en az 12 türde örnek | ✅ 926 olay, 13 tür |
| Türlere göre olay sayısı tablosu | ✅ §2 ve `docs/katalog_ozet.md` |
| Üst tür tutarlılık kontrolü | ✅ §4; tutarsızlık nedeniyle birleştirmeler kapatıldı |
| `classifier.py`, `templates.py`, `event_engine.py` | ✅ |
| `actor_watch.py` kuru çalıştırma kipinde | ✅ |
| 100 olaylık denetim CSV'si | ✅ `docs/olay_denetim_ornegi.csv`. Etiket doğruluğunu ekip ölçecek; H2 hedefi %85. |
| `test_event_engine.py` ve şablon yasak kelime testi | ✅ |
| ABD makro sürprizi yönteminin onaylanması | ⏳ §7.1 |
