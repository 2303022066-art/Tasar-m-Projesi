/// Kurumların 2027 sonu tahminleri. Uygulamanın kendi modeliyle ilgisi yoktur.
///
/// Elle güncellenir: yeni bir tahmin yayımlanınca değeri, tarihi ve kaynağı birlikte
/// değiştirin, [beklentiKontrolTarihi]'ni de yenileyin. Kaynağı olmayan değer eklenmez.
library;

const String beklentiKontrolTarihi = '28.12.2026';

class Beklenti {
  const Beklenti(this.kurum, this.tarih, this.deger, this.kaynakUrl);
  final String kurum;

  /// Tahminin yayımlandığı ay (ya da kısa açıklama).
  final String tarih;
  final double deger;
  final String kaynakUrl;
}

class BeklentiGrubu {
  const BeklentiGrubu({
    required this.baslik,
    required this.beklentiler,
    this.onEk = '',
    this.sonEk = '',
  });
  final String baslik;
  final String onEk;
  final String sonEk;
  final List<Beklenti> beklentiler;
}

const _altinKaynagi =
    'https://investinglive.com/commodities/gold-price-forecasts-for-2027-big-banks-see-4-500-to-5-000-by-the-end-of-the-year/';
const _enflasyonKaynagi =
    'https://www.herkredi.com/bilgi-merkezi/enflasyon-tahminleri-2026-2027';

const List<BeklentiGrubu> beklentiGruplari = [
  BeklentiGrubu(
    baslik: 'Enflasyon',
    onEk: '%',
    beklentiler: [
      Beklenti('Merkez Bankası', 'Kas 2026', 21,
          'https://www.forbes.com.tr/ekonomi/tcmb-den-2026-nin-son-raporu-enflasyon-tahminleri-yukseltildi'),
      Beklenti('Piyasa anketi (TCMB)', 'Ara 2026', 24.11,
          'https://www.endeks24.com/tcmb-anketinde-yil-sonu-enflasyon-beklentisi-yuzde-29-93-e-geriledi'),
      Beklenti('Bank of America', 'Kas 2026', 25, _enflasyonKaynagi),
      Beklenti('IMF', 'Eki 2026', 26.5, _enflasyonKaynagi),
    ],
  ),
  BeklentiGrubu(
    baslik: 'Dolar/TL',
    sonEk: ' TL',
    beklentiler: [
      Beklenti('JPMorgan', 'Tem 2026', 61.7,
          'https://www.turktime.com/haber/dev-bankadan-turkiye-tahminleri-dolar-enflasyon-faiz-/749342'),
      Beklenti('Piyasa anketi (TCMB)', 'Ara 2026', 61.89,
          'https://www.foreks.com/haber/detay/6b1b9fd802cc4f6e734a101c/PICNEWS/tr/piyasanin-enflasyon-ve-dolar-beklentileri-belli-oldu-2027-sonunda-dolar-tl-61-89-11-12-26/'),
    ],
  ),
  BeklentiGrubu(
    baslik: 'Ons altın',
    sonEk: ' USD',
    beklentiler: [
      // JPMorgan yıl sonu değil, 2027 dördüncü çeyrek ortalaması veriyor.
      Beklenti('JPMorgan', '4. çeyrek ort.', 4500, _altinKaynagi),
      Beklenti('Goldman Sachs', 'Kas 2026', 4650, _altinKaynagi),
      Beklenti('UBS', 'Ara 2026', 5000, _altinKaynagi),
    ],
  ),
];
