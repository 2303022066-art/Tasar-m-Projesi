# Olay kataloğu (resmi kaynaklı CSV'ler)

Tarih aralığı: 2015-01-01 → 2026-12-14 (geçmiş), 2026-12-15 → 2027-12-31 (takvim). Hazırlanma tarihi: 2026-12-14.
Her satır, gerçekten çekilmiş bir resmi sayfadan/veriden gelir; doğrulanamayan öğe katalogda YOKTUR (bkz. "Bilinen boşluklar").
Şema (olay CSV'leri): `tarih,zaman_yerel,saat_dilimi,tur_kod,aktor_kod,baslik,deger,kaynak,kaynak_url,planli`.
`tarih`/`zaman_yerel` yerel duyuru günü/saatidir (`saat_dilimi` IANA). Kodlar `config/olay_turleri.yaml` ve
`config/aktorler.yaml` ile uyumludur. Doğrulama: `python -m ml.events.kaynak_dogrula` (şema + çapraz kontrol),
şema testleri: `pytest ml/tests/test_katalog_csv.py` (ağ/DB gerektirmez).

## 1. fomc.csv (97 satır; 11 indirim, 22 artırım, 64 sabit)
- Kaynak: federalreserve.gov FOMC takvimi (`/monetarypolicy/fomccalendars.htm`, `fomchistorical2015..2020.htm`) ve her
  toplantının basın duyurusu (`/newsevents/pressreleases/monetaryYYYYMMDDa.htm`). `kaynak_url` = ilgili duyuru.
- Karar türü: duyurudaki "decided to raise/lower/maintain(keep) the target range" cümlesinden; `deger` = hedef aralığın üst
  sınırındaki değişim (baz puan; indirim negatif). Başlıktaki aralık duyurudan okunmuş yeni hedef aralıktır.
- Plansız toplantılar: 2020-03-03 (10:00 ET, -50 bp) ve 2020-03-15 (Pazar, **17:00 ET**, -100 bp; duyuruda "For release at
  5:00 p.m. EDT"); ikisi `planli=false`. 2020-03-19/23/31, 2019-10-11, 2020-08-27, 2025-08-22 duyuruları faiz kararı değildir (QE, swap hattı,
  repo, strateji, konuşma) ve dışarıda bırakıldı.
- Saat: 2016+ duyurularında "For release at 2:00 p.m." ifadesinden okundu (14:00 ET; istisnalar 10:00 ve 17:00 yukarıda).
  **2015 duyuru sayfalarında yayın saati yazmıyor; 2015 satırları 14:00 ET varsayımıdır** (doğrulanamadı).
- 2026-06-17 .. 2026-12-09 kararları sayfalardan okunduğu gibidir (2026-09-16 ve 2026-12-09 artırım).

## 2. tcmb_ppk.csv (126 satır; 36 indirim, 24 artırım, 66 sabit)
- Kaynak: tcmb.gov.tr PPK yıl sayfaları (`.../Para+Politikasi/PPK/<YIL>`) ve her kararın "Faiz Oranlarına İlişkin Basın
  Duyurusu" sayfası (`kaynak_url`). Toplantı özetleri (bir hafta sonraki sayfalar) katalogda yoktur.
- **Yön kuralı:** (a) bir hafta vadeli repo ihale faizi değiştiyse yön ve `deger` (bp) onun değişimidir; (b) repo
  değişmemiş fakat koridorun üst bandı (geç likidite penceresi borç verme faizi; 2025'te gecelik borç verme faizi) basın
  duyurusunda artırılmış/indirilmişse yön ve `deger` o faizin değişimidir (başlıkta açıkça belirtilir; `bir hafta vadeli repo
  faizi değişmedi`); (c) hiçbiri değişmediyse `tcmb_faiz_sabit`, `deger=0`.
- **Koridor dönemi (2015–2018-05):** Repo 2015-01/02'de indirildi (8,25→7,75→7,50), 2016-11-24'te 7,50→8,00 artırıldı.
  2016-03..09'da (-25/-50 bp serileri) ve 2017-01..2018-05'te (+100, +75, +50, +50, +75, +300 bp) hareket yalnızca
  üst bantta/LON borç verme faizinde olmuştur; basın duyurusu "sıkı duruş"/gevşeme olarak bu değişimi bildirir, bu yüzden
  (b) kuralıyla sınıflandırıldı. 2018-06-07'den itibaren tek politika faizi bir hafta vadeli repodur.
- 2025-03-20 PPK Ara Toplantısı: repo ihaleleri durduruldu, gecelik borç verme faizi 44→46 (+200 bp) → `artirimi`,
  `planli=false`. 2018-05-23 toplantısı yıl listesinde yıldızsız fakat yıllık PPK takvimindeki sıradan tarih değildir
  (yargı: `planli=false`; resmi "ara toplantı" ifadesi sayfada doğrulanmadı). 2020-03-17, 2024-07-23 ve 2024-08-20 toplantıları
  TCMB tarafından önceden ilan edilen tarihlerden kaydırılmıştır (yıl sayfası dipnotu) → `planli=true`.
- Saat: karar sayfalarında saat yazmaz. 14:00 TSİ, ikincil haber kaynaklarından ve kullanıcı bilgisinden alınmıştır
  (**resmi sayfada doğrulanamadı**); özellikle 2015–2018 için kesin değildir.
- Kapsam notu: 2018-05-29 civarındaki olası ek toplantı yıl sayfasında yoktur; katalogda bulunmaz.

## 3. pboc_altin.csv (61 satır; yalnızca altın rezervinin ARTTIĞI aylar, `mb_altin_alimi`)
- Kaynak: SAFE "Official Reserve Assets" aylık tabloları (altın: "万盎司" = 10 bin ons), yıllık `.xls/.xlsx` dosyaları
  (`safe.gov.cn/en/ForexReserves`, `safe.gov.cn/safe/whcb`). `deger` = bir önceki aya göre değişim (10 bin ons); azalış hiç
  görülmedi. Ardışık iki ay verisi gerekli: ilk hesaplanabilen ay **2016-02** (2015-06..12 dosyasında ons verisi yok, 2016-01 için
  Aralık 2015 yok). Çin altın rezervi 2015-07-17'de PBOC tarafından toptan güncellendi (SAFE tablolarında ons yok) → dışarıda.
- Yayın tarihi (`tarih`): SAFE "外汇储备规模" haberinin tarihidir ("国家外汇管理局公布YYYY年M月末外汇储备规模数据" ya da sözcü
  "就YYYY年M月份外汇储备规模变动情况答记者问" haberi; tarih haber URL'sindeki gündür; `kaynak=safe.gov.cn`, `kaynak_url` = o haber).
  Bu, 2016-12 ve sonrası veri ayları için doğrulanmıştır
  (genelde ayın 5-7'si; hafta sonu da olabilir).
- 2016-02..2016-11 veri ayları için (8 artış) haber sayfası bulunamadı: tarih = **takip eden ayın 7'si kuralı**
  (`kaynak=safe.gov.cn-takvim-kurali`; ±3 gün belirsiz), `kaynak_url` = yıllık tablo sayfası. Bu satırları filtreleyebilirsiniz.
- Saat: SAFE haber sayfaları saat vermez; **16:00 Asia/Shanghai varsayımıdır** (doğrulanmadı). Not: ons içeren
  tablo dosyası bazen manşet duyurudan 3–8 gün sonra yüklenmiştir (ör. 2024-09 verisi: haber 2024-10-06, dosya klasörü 20241010);
  yayın gecikmesine duyarlı modellerde ek gecikme düşünün.
- Dec 2024 ons değeri İngilizce yıllık dosyada boştu; Çince 2024 sayfasının son dosyasından (7329) alındı.

## 4. takvim_2027.csv (61 satır; şema `tarih,zaman_yerel,saat_dilimi,tip,baslik,aktor_kod,kaynak_url`)
- FOMC 2027 (8 toplantı, karar günü = ikinci gün): federalreserve.gov takvimi; "tentative" ibaresi vardır. Saat 14:00 ET
  tarihsel standarttır (2027 için ayrıca doğrulanmadı).
- TCMB PPK 2027: 8 toplantı, tcmb.gov.tr PPK 2027 sayfası (2. yarı 27.12.2026'da eklendi).
- ECB 2027 (8 toplantı, karar günü = ikinci gün): ecb.europa.eu Yönetim Konseyi takvimi. Karar saati 14:15 Frankfurt (ECB para politikası kararları sayfası); dosyada TSİ karşılığı yazılıdır (kışın 16:15, yazın 15:15).
- ABD PCE (12): bea.gov 2027 yayın takvimi, "Personal Income and Outlays" (08:30 ET).
- Türkiye TÜFE: yalnızca 4 Ocak 2027 (TÜİK Kasım 2026 bülteninde yazan sonraki yayın tarihi; bülten sayfası doğrudan açılamadı, arama sonucundaki metinden alındı; 10:00 TSİ olağan saat). TÜİK'in 2027 takvimi 27.12.2026'da yayımlanmamış görünüyordu; diğer aylar tahminle EKLENMEDİ.
- ABD TÜFE (12) ve İstihdam Durumu (12): bls.gov takvim sayfaları (08:30 ET). bls.gov doğrudan istekte 403 verdi; değerler
  WebFetch aracıyla çekilmiş sayfa içeriğinden alındı (hepsi hafta içi gününe düştüğü kontrol edildi). `aktor_kod` boştur (BLS aktör listesinde yok).

## 5. askeri_saldirilar.csv (44 satır; `ilk_haber_utc,saat_guveni,saldiran,hedef,baslik,kapsam,kaynak_url`)
- Veri tabanına yüklenmez; yalnızca `ml/events/saldiri.py` okur. Şeması olay CSV'lerinden farklıdır ve kaynaklar resmî değil,
  haber siteleri ile Wikipedia'dır.
- Seçim kuralı (fiyatlara bakılmadan uygulandı): bir devletin başka ülke topraklarına yeni başlayan, aynı gün dünya manşeti olan
  saldırısı. İki istisna: Abkayk 2019 ve 7 Ekim 2023. Süren çatışmaların sıradan günleri yoktur. Manşet şartı yargıdır.
- `kapsam`: `sinirli` = 3 gün içinde biten operasyon, `genis` = daha uzun süren savaş. Sonradan belli olur, bildirim anında bilinmez.
- **Saatlerin çoğu yaklaşıktır** (`saat_guveni`); kaynak yalnızca günü doğrular. Saatler ±3 saat kaydırılınca sonuç değişmiyor
  (gram 27–29/41).
- Tarihi kaynakta görülemeyen 11 olay listeye alınmadı (ör. Kursk 2024, Nasrallah 2024, Yemen Mart 2025).

## Doğrulama sonuçları (`python -m ml.events.kaynak_dogrula`)
- Şema: dört dosya temiz (başlık, kodlar, tarih/saat, yinelenen yok, başlıkta yasaklı kalıp yok, yön/deger işareti tutarlı).
- FOMC ↔ DFF (DB): 97 kararın 97'sinde DFF, karar öncesi ile karar+3 iş günü sonrası arasında hedef yönünde hareket etti
  (sabit kararlarda |Δ| ≤ 0,15); 0 uyuşmazlık.
- TCMB ↔ EVDS `TP.BISPOLFAIZ.TUR` (aylık, 2015-01..2026-10): CSV'den türetilen ay sonu repo seviyesi ile 142 ayın tamamında
  eşleşti; 0 uyuşmazlık. (Koridor-dönemi üst bant değişimleri bu seriyle doğrulanamaz; onlar yalnızca basın duyurusuna dayanır.)
- PBOC: ons değişimleri farklı yıllık dosyalar arasında çelişki göstermedi.

## Bilinen boşluklar
- PBOC 2015 ve 2016-01 (ons verisi yok); 2016-02..11 yayın tarihleri kuralla; saat varsayımları (FOMC 2015, TCMB tümü, PBOC tümü).
- TCMB 2018-05-23 `planli` değeri yargıdır; FOMC 2027 saat doğrulaması ve TÜİK'in Şubat–Aralık 2027 TÜFE tarihleri yoktur.
