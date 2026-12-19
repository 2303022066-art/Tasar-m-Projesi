# Gram Altın (Android, Flutter)

Gram altın tahmini ve olay uyarıları için mobil istemci. Yalnızca Android (minSdk 26,
applicationId `com.gramaltin.uygulama`). Durum: flutter_riverpod, gezinme: go_router,
HTTP: http, grafik: fl_chart, önbellek: shared_preferences (uç nokta + sorgu başına son
başarılı JSON). Bu içerik yatırım tavsiyesi değildir.

## API adresi

Yalnızca derleme zamanında verilir; uygulamada gizli anahtar yoktur. Boşsa uygulama
"Yapılandırma hatası" ekranı gösterir.

```
flutter pub get
flutter run --dart-define=API_URL=http://10.0.2.2:8020          # emülatör -> yerel API
flutter run --dart-define=API_URL=https://gram-altin-api.onrender.com
```

Ücretsiz Render API uykudan ~50-60 sn'de uyanabilir: istek zaman aşımı 90 sn; 5 sn'yi
aşarsa "Sunucu uyanıyor olabilir…" gösterilir.

## Derleme

```
flutter build apk --debug   --dart-define=API_URL=http://10.0.2.2:8020
flutter build apk --release --dart-define=API_URL=https://gram-altin-api.onrender.com
```

Çıktı: `build/app/outputs/flutter-apk/app-{debug,release}.apk`. Release, şablondaki
**debug imzasıyla** imzalanır (üretim imzası yok). Debug yapıda yalnızca emülatör için
cleartext HTTP açıktır (`android/app/src/debug/AndroidManifest.xml`).

## Test ve analiz

```
flutter analyze
flutter test
```

Model testleri `test/fixtures/` altındaki gerçek API çıktılarını kullanır (yerel API'den
alındı). `haberler_ornek.json` elle yazılmıştır (yerel veritabanında haber yoktu; şema
`openapi.yaml` ile uyumlu).

## Derin bağlantılar / bildirim rotaları

Rotalar: `/fiyat`, `/haberler`, `/tahmin`, `/takvim`, `/olay/:id`.
`bildirimdenRota({"tur":"olay","olay_id":"123"})` -> `/olay/123`, `{"tur":"tahmin"}` -> `/tahmin`.

Elle deneme (emülatör):

```
adb shell am start -a android.intent.action.VIEW -d "gramaltin://olay/274"
adb shell am start -a android.intent.action.VIEW -d "gramaltin://tahmin"
```

## Bildirimler (FCM)

Push bildirimleri için dört derleme tanımı gerekir:

```
--dart-define=FB_API_KEY=... --dart-define=FB_APP_ID=... \
--dart-define=FB_SENDER_ID=... --dart-define=FB_PROJECT_ID=...
```

`google-services.json` YOKTUR ve Google Services Gradle eklentisi kullanılmaz; Firebase
Dart'tan bu tanımlarla başlatılır. Değerler CI'da GitHub repository variables'tan gelir.
Dördünden biri boşsa push tamamen kapalıdır (Firebase hiç çağrılmaz, uygulama bildirimsiz
çalışır). Belirteç `POST /devices` ile kaydedilir; bildirime dokunma `bildirimdenRota` ile
yönlendirilir (`lib/bildirim/`).
