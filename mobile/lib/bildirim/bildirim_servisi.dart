import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../config.dart' as yapilandirma;
import '../data/repository.dart';
import '../data/tercihler.dart';
import '../routes.dart' show bildirimdenRota;
import 'bildirim_istemcisi.dart';

/// Ön planda gelen bildirimi kullanıcıya gösterir; [dokununca] rotaya gider.
typedef OnPlanGosterici = void Function(BildirimMesaji mesaj, String rota);

/// FCM belirtecini sunucuya kaydeder ve bildirim dokunuşlarını yönlendirir.
/// Yapılandırma yoksa hiçbir Firebase çağrısı yapılmaz.
class BildirimServisi {
  BildirimServisi({
    required this.depo,
    required this.istemci,
    required this.git,
    this.onPlanGosterici,
    Tercihler? tercihler,
    bool? yapilandirildi,
  })  : tercihler = tercihler ?? Tercihler(),
        yapilandirildi = yapilandirildi ?? yapilandirma.firebaseYapilandirildi;

  /// Sunucudaki ml/notify/gunluk_ozet.py KONU ile aynı olmalı.
  static const ozetKonusu = 'gunluk_ozet';

  final Tercihler tercihler;

  final GramRepository depo;
  final BildirimIstemcisi istemci;

  /// Rotaya gider (uygulamada `router.go`).
  final void Function(String rota) git;
  final OnPlanGosterici? onPlanGosterici;
  final bool yapilandirildi;

  final _abonelikler = <StreamSubscription<Object?>>[];

  /// false dönerse yapılandırma yok: hiçbir şey yapılmadı.
  /// Hiçbir koşulda istisna fırlatmaz.
  Future<bool> baslat() async {
    if (!yapilandirildi) return false;
    try {
      await istemci.baslat();
      await istemci.izinIste();
      _abonelikler
        ..add(istemci.belirtecYenilenince.listen(_kaydet, onError: _hata))
        ..add(istemci.acilan.listen(_ac, onError: _hata))
        ..add(istemci.onPlandaGelen.listen(_onPlan, onError: _hata));
      final belirtec = await istemci.belirtecAl();
      if (belirtec != null && belirtec.isNotEmpty) await _kaydet(belirtec);
      if (tercihler.gunlukOzet) await istemci.konuyaAboneOl(ozetKonusu);
      final ilk = await istemci.ilkMesaj();
      if (ilk != null) _ac(ilk);
      return true;
    } catch (e) {
      debugPrint('Bildirim servisi başlatılamadı: ${e.runtimeType}');
      return false;
    }
  }

  Future<void> durdur() async {
    for (final a in _abonelikler) {
      await a.cancel();
    }
    _abonelikler.clear();
  }

  /// Olay bildirimlerini açar/kapatır: cihaz kaydı eklenir ya da silinir. Başarısızsa false
  /// döner ve tercih değişmez (kullanıcı kapattığını sanıp bildirim almasın).
  Future<bool> olayBildirimi(bool acik) => _tercihDegistir(() async {
        final belirtec = await istemci.belirtecAl();
        if (belirtec == null || belirtec.isEmpty) throw StateError('belirteç yok');
        acik ? await depo.cihazKaydet(belirtec) : await depo.cihazSil(belirtec);
        await tercihler.olayBildirimiYaz(acik);
      });

  /// Günlük özet aboneliği (FCM konusu; sunucuda kişi başına kayıt yok).
  Future<bool> gunlukOzet(bool acik) => _tercihDegistir(() async {
        acik ? await istemci.konuyaAboneOl(ozetKonusu) : await istemci.konudanCik(ozetKonusu);
        await tercihler.gunlukOzetYaz(acik);
      });

  Future<bool> _tercihDegistir(Future<void> Function() islem) async {
    try {
      await islem();
      return true;
    } catch (e) {
      debugPrint('Bildirim tercihi değiştirilemedi: ${e.runtimeType}');
      return false;
    }
  }

  Future<void> _kaydet(String belirtec) async {
    if (!tercihler.olayBildirimi) return; // kullanıcı kapattı: yeniden kaydetme
    try {
      await depo.cihazKaydet(belirtec);
    } catch (e) {
      // Belirteç günlüğe yazılmaz; sunucu mesajı da (422 girdiyi yansıtabilir) yazılmaz.
      final kod = e is ApiHatasi ? ' (HTTP ${e.durumKodu})' : '';
      debugPrint('Cihaz kaydı başarısız: ${e.runtimeType}$kod');
    }
  }

  void _ac(BildirimMesaji m) {
    try {
      git(bildirimdenRota(m.data));
    } catch (e) {
      debugPrint('Bildirim yönlendirmesi başarısız: ${e.runtimeType}');
    }
  }

  void _onPlan(BildirimMesaji m) {
    try {
      onPlanGosterici?.call(m, bildirimdenRota(m.data));
    } catch (e) {
      debugPrint('Bildirim gösterilemedi: ${e.runtimeType}');
    }
  }

  void _hata(Object e) => debugPrint('Bildirim akışı hatası: ${e.runtimeType}');
}

/// Uygulama genelinde SnackBar göstermek için (MaterialApp.scaffoldMessengerKey).
final GlobalKey<ScaffoldMessengerState> mesajAnahtari =
    GlobalKey<ScaffoldMessengerState>(debugLabel: 'mesaj');

/// Ön plan bildirimi: başlık/gövde + "Aç" eylemi.
OnPlanGosterici snackBarGosterici(void Function(String rota) git) {
  return (mesaj, rota) {
    final m = mesajAnahtari.currentState;
    if (m == null) return;
    final metin = [mesaj.baslik, mesaj.govde].whereType<String>().where((s) => s.isNotEmpty).join('\n');
    if (metin.isEmpty) return;
    m
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text(metin),
        duration: const Duration(seconds: 8),
        action: SnackBarAction(label: 'Aç', onPressed: () => git(rota)),
      ));
  };
}
