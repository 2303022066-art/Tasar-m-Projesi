import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';

import '../config.dart';

/// Bildirim mesajının Firebase'den bağımsız görünümü.
class BildirimMesaji {
  const BildirimMesaji({this.baslik, this.govde, this.data = const {}});
  final String? baslik;
  final String? govde;
  final Map<String, dynamic> data;
}

/// FirebaseMessaging üzerindeki ince arayüz; testlerde sahtesi kullanılır.
abstract class BildirimIstemcisi {
  /// Firebase'i başlatır (yalnızca yapılandırılmışsa çağrılır).
  Future<void> baslat();
  Future<void> izinIste();
  Future<String?> belirtecAl();
  Stream<String> get belirtecYenilenince;
  Stream<BildirimMesaji> get onPlandaGelen;
  Stream<BildirimMesaji> get acilan;
  Future<BildirimMesaji?> ilkMesaj();
  Future<void> konuyaAboneOl(String konu);
  Future<void> konudanCik(String konu);
}

BildirimMesaji _cevir(RemoteMessage m) => BildirimMesaji(
      baslik: m.notification?.title,
      govde: m.notification?.body,
      data: Map<String, dynamic>.from(m.data),
    );

/// Gerçek uygulama: seçenekler derleme zamanı tanımlarından kurulur.
class FirebaseBildirimIstemcisi implements BildirimIstemcisi {
  @override
  Future<void> baslat() => Firebase.initializeApp(
        options: const FirebaseOptions(
          apiKey: fbApiKey,
          appId: fbAppId,
          messagingSenderId: fbSenderId,
          projectId: fbProjectId,
        ),
      );

  FirebaseMessaging get _fm => FirebaseMessaging.instance;

  @override
  Future<void> izinIste() => _fm.requestPermission();

  @override
  // FID tabanlı register() varsayılan kapalı ve sunucu klasik FCM belirteci bekler.
  // ignore: deprecated_member_use
  Future<String?> belirtecAl() => _fm.getToken();

  @override
  // ignore: deprecated_member_use
  Stream<String> get belirtecYenilenince => _fm.onTokenRefresh;

  @override
  Stream<BildirimMesaji> get onPlandaGelen => FirebaseMessaging.onMessage.map(_cevir);

  @override
  Stream<BildirimMesaji> get acilan => FirebaseMessaging.onMessageOpenedApp.map(_cevir);

  @override
  Future<BildirimMesaji?> ilkMesaj() async {
    final m = await _fm.getInitialMessage();
    return m == null ? null : _cevir(m);
  }

  @override
  Future<void> konuyaAboneOl(String konu) => _fm.subscribeToTopic(konu);

  @override
  Future<void> konudanCik(String konu) => _fm.unsubscribeFromTopic(konu);
}
