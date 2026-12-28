import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/config.dart';
import 'package:gram_altin/data/beklentiler.dart';
import 'package:gram_altin/data/repository.dart';
import 'package:gram_altin/providers.dart';
import 'package:gram_altin/routes.dart';
import 'package:gram_altin/app.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'yardimci.dart';

Future<void> ac(WidgetTester t, GramRepository depo, String yol) async {
  // Uzun ekran: listenin tamamı kaydırmadan görünür.
  t.view.physicalSize = const Size(800, 3000);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(uygulama(depo, baslangic: yol));
  await t.pumpAndSettle();
}

/// Tahmin ekranındaki teknik bilgiler kapalı gelir; dokununca açılır.
Future<void> ayrintilariAc(WidgetTester t) async {
  await t.tap(find.text('Neden böyle? Ayrıntılar'));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('Fiyat sekmesi', (t) async {
    await ac(t, SahteDepo(), '/fiyat');
    expect(find.text('Gram altın (prim hariç, teorik)'), findsOneWidget);
    expect(find.text('6.148,93 TL/gr'), findsOneWidget);
    expect(find.textContaining('USD'), findsWidgets);
    expect(find.textContaining('önceki güne göre'), findsOneWidget);
    expect(find.text('Günlük değişim'), findsOneWidget);
    expect(find.text('Ons etkisi'), findsOneWidget);
    expect(find.text('Kur etkisi'), findsOneWidget);
    expect(find.textContaining('Son güncelleme: 16.12.2026 22:12'), findsOneWidget);
    expect(find.text('güncel değil'), findsNothing);
  });

  testWidgets('Yasal uyarı beş sekmenin hepsinde tam bir kez görünür', (t) async {
    for (final yol in ['/fiyat', '/haberler', '/tahmin', '/takvim', '/ayarlar']) {
      await ac(t, SahteDepo(), yol);
      expect(find.text(yasalUyariMetni), findsOneWidget, reason: yol);
    }
  });

  testWidgets('Fiyat: güncel değil çipi', (t) async {
    final j = fixture('fiyat')..['guncel_degil'] = true;
    await ac(t, SahteDepo(fiyatJson: j), '/fiyat');
    expect(find.text('güncel değil'), findsOneWidget);
  });

  testWidgets('Haberler sekmesi', (t) async {
    await ac(t, SahteDepo(), '/haberler');
    expect(find.text('ABD Merkez Bankası (Fed)'), findsOneWidget);
    expect(find.text('Fed Faiz İndirimi'), findsOneWidget);
    expect(find.text('Pozitif'), findsOneWidget);
    expect(find.text('Negatif'), findsOneWidget);
    expect(find.text('Nötr'), findsOneWidget);
    expect(find.text('Yalnızca önemli'), findsOneWidget);
    // olay_id olan habere dokunmak olay ayrıntısını açar
    await t.tap(find.text('Fed faizi 25 baz puan indirdi'));
    await t.pumpAndSettle();
    expect(find.text('Olay ayrıntısı'), findsOneWidget);
    expect(find.text(yasalUyariMetni), findsOneWidget);
  });

  testWidgets('Haberler: Beklentiler bölümü', (t) async {
    await ac(t, SahteDepo(), '/haberler');
    expect(find.text('Merkez Bankası'), findsNothing);
    await t.tap(find.text('Beklentiler'));
    await t.pumpAndSettle();
    expect(find.text('2027 sonu için kim ne bekliyor?'), findsOneWidget);
    expect(find.text('Merkez Bankası'), findsOneWidget);
    expect(find.text('%21 – %26,5'), findsOneWidget);
    expect(find.text('61,7 – 61,89 TL'), findsOneWidget);
    expect(find.text('4.500 – 5.000 USD'), findsOneWidget);
    expect(find.textContaining('bizim modelimizin değil'), findsOneWidget);
    await t.tap(find.text('Son haberler'));
    await t.pumpAndSettle();
    expect(find.text('Yalnızca önemli'), findsOneWidget);
  });

  test('Her beklentinin kaynağı var', () {
    for (final g in beklentiGruplari) {
      for (final b in g.beklentiler) {
        expect(Uri.parse(b.kaynakUrl).isScheme('https'), isTrue, reason: b.kurum);
      }
    }
  });

  testWidgets('Tahmin: TL aralığı ve süre seçimi', (t) async {
    await ac(t, SahteDepo(), '/tahmin');
    expect(find.text('Altın kaç TL olur?'), findsOneWidget);
    expect(find.text('16 Aralık 2026 Çarşamba için beklenen aralık'), findsOneWidget);
    expect(find.text('6.006 – 6.335 TL'), findsOneWidget);
    expect(find.text('15.12 fiyatı: 6.149 TL'), findsOneWidget);
    expect(find.textContaining('Belirsiz, yükseliş %53'), findsOneWidget);

    await t.tap(find.text('5 gün sonra'));
    await t.pumpAndSettle();
    expect(find.text('22 Aralık 2026 Salı için beklenen aralık'), findsOneWidget);
    expect(find.text('5.875 – 6.643 TL'), findsOneWidget);
    expect(find.text('6.006 – 6.335 TL'), findsNothing);
  });

  testWidgets('Tahmin: ayrıntılar açılınca teknik bilgiler görünür', (t) async {
    await ac(t, SahteDepo(), '/tahmin');
    expect(find.textContaining('Q10–Q90'), findsNothing);
    // saf model uyarısı ayrıntılar kapalıyken de sade dille görünür
    expect(find.textContaining('Yön zayıf bir bilgidir'), findsOneWidget);

    await ayrintilariAc(t);
    expect(find.text(safModeliNotu), findsOneWidget);
    expect(find.textContaining('1 günlük tahmin'), findsOneWidget);
    expect(find.textContaining('Tipik (Q50): %0,17'), findsOneWidget);
    expect(find.textContaining('Aralık (Q10–Q90): %-2,35 ile %2,98'), findsOneWidget);
    expect(find.textContaining('ons altın fiyatı ağırlıklı'), findsWidgets);
    expect(find.text('Son olay'), findsOneWidget);
    expect(find.text('Henüz değerlendirilmiş tahmin yok'), findsOneWidget);
    expect(find.text(yasalUyariMetni), findsOneWidget);
  });

  testWidgets('Tahmin: saf_modeli_gecti=true iken not yok', (t) async {
    final j = fixture('tahmin_guncel');
    for (final x in j['tahminler'] as List) {
      (x as Map<String, dynamic>)['saf_modeli_gecti'] = true;
    }
    await ac(t, SahteDepo(tahmin: j), '/tahmin');
    await ayrintilariAc(t);
    expect(find.text(safModeliNotu), findsNothing);
    expect(find.textContaining('Yön zayıf bir bilgidir'), findsNothing);
  });

  testWidgets('Tahmin: güncel değil çipi', (t) async {
    final j = fixture('tahmin_guncel')..['guncel_degil'] = true;
    await ac(t, SahteDepo(tahmin: j), '/tahmin');
    expect(find.text('güncel değil'), findsOneWidget);
  });

  testWidgets('Tahmin: yeterli_veri=false', (t) async {
    final j = fixture('tahmin_guncel');
    for (final m in j['son_olay_istatistigi'] as List) {
      (m as Map<String, dynamic>)['yeterli_veri'] = false;
    }
    await ac(t, SahteDepo(tahmin: j), '/tahmin');
    await ayrintilariAc(t);
    expect(find.text('Geçmiş benzer olay istatistiği'), findsOneWidget);
    expect(find.text('Yeterli geçmiş veri yok'), findsWidgets);
  });

  testWidgets('Takvim sekmesi tarihe göre gruplar', (t) async {
    await ac(t, SahteDepo(), '/takvim');
    expect(find.text('8 Ocak 2027 Cuma'), findsOneWidget);
    expect(find.textContaining('TCMB PPK'), findsOneWidget);
  });

  testWidgets('Ayarlar: açık görünüm seçilir ve kaydedilir', (t) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    await t.pumpWidget(ProviderScope(
      retry: (_, _) => null,
      overrides: [
        repositoryProvider.overrideWithValue(SahteDepo()),
        tercihlerProvider.overrideWithValue(prefs),
      ],
      child: GramAltinUygulamasi(router: yonlendiriciOlustur(baslangic: '/ayarlar')),
    ));
    await t.pumpAndSettle();
    Brightness parlaklik() => Theme.of(t.element(find.text('Görünüm'))).brightness;
    expect(parlaklik(), Brightness.dark);
    await t.tap(find.text('Açık'));
    await t.pumpAndSettle();
    expect(parlaklik(), Brightness.light);
    expect(prefs.getString(Gorunum.anahtar), 'light');
  });

  testWidgets('Açık görünümde bütün sekmeler açılır', (t) async {
    SharedPreferences.setMockInitialValues({Gorunum.anahtar: 'light'});
    final prefs = await SharedPreferences.getInstance();
    t.view.physicalSize = const Size(800, 3000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    for (final yol in ['/fiyat', '/haberler', '/tahmin', '/takvim', '/ayarlar']) {
      await t.pumpWidget(ProviderScope(
        retry: (_, _) => null,
        overrides: [
          repositoryProvider.overrideWithValue(SahteDepo()),
          tercihlerProvider.overrideWithValue(prefs),
        ],
        child: GramAltinUygulamasi(router: yonlendiriciOlustur(baslangic: yol)),
      ));
      await t.pumpAndSettle();
      expect(find.text(yasalUyariMetni), findsOneWidget, reason: yol);
    }
  });

  test('Ayarlardaki sürüm pubspec ile aynı', () {
    final satir = File('pubspec.yaml').readAsLinesSync().firstWhere((s) => s.startsWith('version:'));
    expect(satir.split(':')[1].trim().split('+').first, uygulamaSurumu);
  });

  testWidgets('Olay ayrıntısı: yasal uyarı ve motor sonuçları', (t) async {
    await ac(t, SahteDepo(), '/olay/274');
    expect(find.text(yasalUyariMetni), findsOneWidget);
    expect(find.text('Finansal stres: VIX %+26.5, XLF %-2.7'), findsOneWidget);
    expect(find.textContaining('Örnek sayısı: 54'), findsNWidgets(2));
    expect(find.textContaining('Kullanılan tür: finansal_stres'), findsNWidgets(2));
  });

  testWidgets('Çevrimdışı: önbellek banner, fiyat yoksa yüzde gösterilir', (t) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    var cevrimdisi = false;
    final istemci = MockClient((istek) async {
      if (cevrimdisi) throw const SocketException('yok');
      final ad = switch (istek.url.path) {
        '/tahmin/guncel' => 'tahmin_guncel',
        '/tahmin/isabet' => 'tahmin_isabet',
        _ => 'fiyat',
      };
      return http.Response.bytes(File('test/fixtures/$ad.json').readAsBytesSync(), 200,
          headers: {'content-type': 'application/json'});
    });
    final depo = ApiGramRepository(baseUrl: 'http://x.test', prefs: prefs, client: istemci);
    // ilk çağrı önbelleği doldurur (fiyat bilerek doldurulmaz)
    await depo.guncelTahmin();
    await depo.isabet();
    cevrimdisi = true;
    await ac(t, depo, '/tahmin');
    expect(find.textContaining('Çevrimdışı: son kayıtlı veriler gösteriliyor (saat '), findsOneWidget);
    expect(find.text('%-2,35 – %2,98'), findsOneWidget);
  });

  testWidgets('Önbellek yokken hata metni gösterilir', (t) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final istemci = MockClient((_) async => throw const SocketException('yok'));
    final depo = ApiGramRepository(baseUrl: 'http://x.test', prefs: prefs, client: istemci);
    await ac(t, depo, '/tahmin');
    expect(find.textContaining('Sunucuya ulaşılamıyor'), findsOneWidget);
    expect(find.text(yasalUyariMetni), findsOneWidget);
  });

  test('API hata gövdesi (Hata şeması) gösterilir', () async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final istemci = MockClient((_) async => http.Response.bytes(
        utf8.encode('{"hata":"olay bulunamadı","ayrinti":null}'), 404));
    final depo = ApiGramRepository(baseUrl: 'http://x.test', prefs: prefs, client: istemci);
    expect(depo.olay(5), throwsA(isA<ApiHatasi>().having((e) => e.mesaj, 'mesaj', 'olay bulunamadı')));
  });
}