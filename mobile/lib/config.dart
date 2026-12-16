/// API adresi YALNIZCA derleme zamanında verilir:
///   flutter run --dart-define=API_URL=http://10.0.2.2:8020
/// Uygulamada gizli anahtar bulunmaz.
const String apiUrl = String.fromEnvironment('API_URL');

/// Render ücretsiz katmanı uykudan ~50-60 sn'de uyanabilir.
const Duration istekZamanAsimi = Duration(seconds: 90);

/// İstek bu süreyi aşarsa "sunucu uyanıyor olabilir" mesajı gösterilir.
const Duration uyanmaIpucuSuresi = Duration(seconds: 5);

const String yasalUyariMetni = 'Bu içerik yatırım tavsiyesi değildir.';

const String safModeliNotu =
    'Yön modeli geri testte saf modeli (her gün yükselir) geçemedi; yön '
    'olasılığı bilgi amaçlıdır. Aralık tahmini ve geçmiş olay istatistikleri '
    'öne çıkarılmıştır.';
