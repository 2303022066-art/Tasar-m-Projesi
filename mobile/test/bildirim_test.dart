import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/bildirim/bildirim_istemcisi.dart';
import 'package:gram_altin/bildirim/bildirim_servisi.dart';
import 'package:gram_altin/config.dart';
import 'package:gram_altin/data/repository.dart';
import 'package:gram_altin/data/tercihler.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'yardimci.dart';

const _belirtec = 'sahte-belirtec-sahte-belirtec-0123456789';

class _SahteIstemci implements BildirimIstemcisi {
  int cagri = 0;
  String? token = _belirtec;
  BildirimMesaji? ilk;
  final yenile = StreamController<String>.broadcast();
  final acilanAkis = StreamController<BildirimMesaji>.broadcast();
  final onPlan = StreamController<BildirimMesaji>.broadcast();

  @override
  Future<void> baslat() async => cagri++;
  @override
  Future<void> izinIste() async => cagri++;
  @override
  Future<String?> belirtecAl() async {
    cagri++;
    return token;
  }

  @override
  Stream<String> get belirtecYenilenince => yenile.stream;
  @override
  Stream<BildirimMesaji> get onPlandaGelen => onPlan.stream;
  @override
  Stream<BildirimMesaji> get acilan => acilanAkis.stream;
  @override
  Future<BildirimMesaji?> ilkMesaj() async {
    cagri++;
    return ilk;
  }

  final konular = <String>{};
  @override
  Future<void> konuyaAboneOl(String konu) async => konular.add(konu);
  @override
  Future<void> konudanCik(String konu) async => konular.remove(konu);
}

class _KayitDepo extends SahteDepo {
  final kayitlar = <String>[];
  bool hata = false;
  @override
  Future<Sonuc<void>> cihazKaydet(String belirtec) async {
    kayitlar.add(belirtec);
    if (hata) throw const ApiHatasi('x');
    return const Sonuc(null);
  }

  final silinenler = <String>[];
  @override
  Future<void> cihazSil(String belirtec) async {
    if (hata) throw const ApiHatasi('x');
    silinenler.add(belirtec);
  }
}

Future<ApiGramRepository> _depo(http.Client c) async {
  SharedPreferences.setMockInitialValues({});
  return ApiGramRepository(
    baseUrl: 'http://api.test',
    prefs: await SharedPreferences.getInstance(),
    client: c,
  );
}

void main() {
  group('cihazKaydet', () {
    test('POST /devices tam gövde ile; 200 ve 201 başarı', () async {
      for (final kod in [200, 201]) {
        late http.Request istek;
        final depo = await _depo(MockClient((r) async {
          istek = r;
          return http.Response('{}', kod);
        }));
        await depo.cihazKaydet(_belirtec);
        expect(istek.method, 'POST');
        expect(istek.url.toString(), 'http://api.test/devices');
        expect(jsonDecode(istek.body), {'bildirim_belirteci': _belirtec, 'platform': 'android'});
      }
    });

    test('422 ve 429 başarısız (Hata gövdesi)', () async {
      for (final kod in [422, 429]) {
        final depo = await _depo(MockClient((_) async => http.Response(
            jsonEncode({'hata': 'sınır', 'ayrinti': null}), kod,
            headers: {'content-type': 'application/json; charset=utf-8'})));
        await expectLater(
            depo.cihazKaydet(_belirtec),
            throwsA(isA<ApiHatasi>().having((e) => e.durumKodu, 'kod', kod)));
      }
    });

    test('ağ hatası başarısız', () async {
      final depo = await _depo(MockClient((_) async => throw http.ClientException('yok')));
      await expectLater(depo.cihazKaydet(_belirtec), throwsA(isA<ApiHatasi>()));
    });
  });

  group('BildirimServisi', () {
    test('açılışta kaydeder, yenilemede tekrar kaydeder, açılan bildirimi yönlendirir', () async {
      final istemci = _SahteIstemci();
      final depo = _KayitDepo();
      final rotalar = <String>[];
      final servis = BildirimServisi(
          depo: depo, istemci: istemci, git: rotalar.add, yapilandirildi: true);
      expect(await servis.baslat(), isTrue);
      expect(depo.kayitlar, [_belirtec]);

      istemci.yenile.add('yeni-belirtec-yeni-belirtec-0123456');
      await Future<void>.delayed(Duration.zero);
      expect(depo.kayitlar.last, 'yeni-belirtec-yeni-belirtec-0123456');

      istemci.acilanAkis.add(const BildirimMesaji(data: {'tur': 'olay', 'olay_id': '42'}));
      await Future<void>.delayed(Duration.zero);
      expect(rotalar, ['/olay/42']);
      await servis.durdur();
    });

    test('ilk mesaj (soğuk başlangıç) yönlendirilir', () async {
      final istemci = _SahteIstemci()
        ..ilk = const BildirimMesaji(data: {'tur': 'olay', 'olay_id': '42'});
      final rotalar = <String>[];
      final servis = BildirimServisi(
          depo: _KayitDepo(), istemci: istemci, git: rotalar.add, yapilandirildi: true);
      await servis.baslat();
      expect(rotalar, ['/olay/42']);
      await servis.durdur();
    });

    test('ön plan mesajı göstericiye rota ile iletilir', () async {
      final istemci = _SahteIstemci();
      final gosterilen = <String>[];
      final servis = BildirimServisi(
        depo: _KayitDepo(),
        istemci: istemci,
        git: (_) {},
        onPlanGosterici: (m, rota) => gosterilen.add('${m.baslik}|$rota'),
        yapilandirildi: true,
      );
      await servis.baslat();
      istemci.onPlan.add(const BildirimMesaji(baslik: 'B', data: {'tur': 'tahmin'}));
      await Future<void>.delayed(Duration.zero);
      expect(gosterilen, ['B|/tahmin']);
      await servis.durdur();
    });

    test('kayıt hatası uygulamayı çökertmez', () async {
      final depo = _KayitDepo()..hata = true;
      final servis = BildirimServisi(
          depo: depo, istemci: _SahteIstemci(), git: (_) {}, yapilandirildi: true);
      expect(await servis.baslat(), isTrue);
      await servis.durdur();
    });

    test('olay bildirimi kapatılınca kayıt silinir ve açılışta yeniden eklenmez', () async {
      final depo = _KayitDepo();
      final tercih = Tercihler();
      BildirimServisi servis() => BildirimServisi(
          depo: depo, istemci: _SahteIstemci(), git: (_) {}, tercihler: tercih, yapilandirildi: true);
      final ilk = servis();
      await ilk.baslat();
      expect(await ilk.olayBildirimi(false), isTrue);
      expect(depo.silinenler, [_belirtec]);
      expect(tercih.olayBildirimi, isFalse);
      await ilk.durdur();

      final ikinci = servis();
      await ikinci.baslat();
      expect(depo.kayitlar, hasLength(1)); // yalnızca ilk açılıştaki kayıt
      expect(await ikinci.olayBildirimi(true), isTrue);
      expect(depo.kayitlar, hasLength(2));
      await ikinci.durdur();
    });

    test('sunucuya ulaşılamazsa tercih değişmez', () async {
      final tercih = Tercihler();
      final servis = BildirimServisi(
          depo: _KayitDepo()..hata = true,
          istemci: _SahteIstemci(), git: (_) {}, tercihler: tercih, yapilandirildi: true);
      expect(await servis.olayBildirimi(false), isFalse);
      expect(tercih.olayBildirimi, isTrue);
    });

    test('günlük özet konu aboneliğini açar ve kapatır', () async {
      final istemci = _SahteIstemci();
      final tercih = Tercihler();
      final servis = BildirimServisi(
          depo: _KayitDepo(), istemci: istemci, git: (_) {}, tercihler: tercih, yapilandirildi: true);
      expect(tercih.gunlukOzet, isFalse); // istenmeden bildirim yok
      await servis.gunlukOzet(true);
      expect(istemci.konular, {'gunluk_ozet'});
      expect(tercih.gunlukOzet, isTrue);
      await servis.gunlukOzet(false);
      expect(istemci.konular, isEmpty);
    });

    test('cihazSil DELETE /devices/{belirteç}; 204 dışı hata', () async {
      late http.Request istek;
      var kod = 204;
      final depo = await _depo(MockClient((r) async {
        istek = r;
        return http.Response('', kod);
      }));
      await depo.cihazSil('a:b/c');
      expect(istek.method, 'DELETE');
      expect(istek.url.toString(), 'http://api.test/devices/a%3Ab%2Fc');
      kod = 500;
      await expectLater(depo.cihazSil('x'), throwsA(isA<ApiHatasi>()));
    });

    test('FB_* tanımları boşsa yapılandırılmamış, hiçbir çağrı yok', () async {
      expect(firebaseYapilandirildi, isFalse); // testlerde define verilmez
      final istemci = _SahteIstemci();
      final depo = _KayitDepo();
      final servis = BildirimServisi(depo: depo, istemci: istemci, git: (_) {});
      expect(servis.yapilandirildi, isFalse);
      expect(await servis.baslat(), isFalse);
      expect(istemci.cagri, 0);
      expect(depo.kayitlar, isEmpty);
    });
  });
}
