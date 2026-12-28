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

/// Firebase (FCM) değerleri YALNIZCA derleme zamanında verilir; google-services.json yoktur.
///   --dart-define=FB_API_KEY=... --dart-define=FB_APP_ID=...
///   --dart-define=FB_SENDER_ID=... --dart-define=FB_PROJECT_ID=...
/// Dördünden biri bile boşsa Firebase/FCM tamamen kapalıdır.
const String fbApiKey = String.fromEnvironment('FB_API_KEY');
const String fbAppId = String.fromEnvironment('FB_APP_ID');
const String fbSenderId = String.fromEnvironment('FB_SENDER_ID');
const String fbProjectId = String.fromEnvironment('FB_PROJECT_ID');

bool get firebaseYapilandirildi => fbApiKey.isNotEmpty &&
    fbAppId.isNotEmpty &&
    fbSenderId.isNotEmpty &&
    fbProjectId.isNotEmpty;

/// Ayarlar › Hakkında'da görünür; APK'nın sürüm adı da buradan alınır (apk.yml). pubspec.yaml
/// yalnızca üç basamak kabul eder: 0.5.2.1 için orada 0.5.2 yazar (test denetler).
const String uygulamaSurumu = '0.5.2.1';
