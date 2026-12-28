import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/config.dart';
import 'package:gram_altin/data/beklentiler.dart';
import 'package:gram_altin/data/repository.dart';
import 'package:gram_altin/data/tercihler.dart';
import 'package:gram_altin/providers.dart';
import 'package:gram_altin/routes.dart';
import 'package:gram_altin/app.dart';
import 'package:gram_altin/util/format.dart';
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

  testWidgets('Fiyat: kapanış günü yazar; tatilde ons ve kur son bilinen değerle gelir', (t) async {
    final j = fixture('fiyat');
    final son = (j['seri'] as List).last as Map<String, dynamic>;
    final onceki = (j['seri'] as List).reversed.skip(1).first as Map<String, dynamic>;
    son['ons_usd'] = null;
    son['usd_try'] = null;
    await ac(t, SahteDepo(fiyatJson: j), '/fiyat');
    expect(find.text('${tarihUzun(son['tarih'] as String)} kapanışı. Anlık fiyat değildir.'), findsOneWidget);
    final not = gunAy(onceki['tarih'] as String);
    expect(find.text('Ons altın ($not)'), findsOneWidget);
    expect(find.text('USD/TRY ($not)'), findsOneWidget);
    expect(find.text('-'), findsNothing);
  });

  testWidgets('Fiyat: dönem seçimi ve gram hesaplayıcı', (t) async {
    await ac(t, SahteDepo(), '/fiyat');
    await t.tap(find.text('1 hafta'));
    await t.pumpAndSettle();
    expect(find.text('Son 6 işlem günü (TL/gr)'), findsOneWidget);
    expect(find.textContaining('≈'), findsNothing);
    await t.enterText(find.byType(TextField), '2,5');
    await t.pumpAndSettle();
    expect(find.text('≈ 15.372 TL'), findsOneWidget); // 2,5 x 6.148,93
    await t.enterText(find.byType(TextField), ',');
    await t.pumpAndSettle();
    expect(find.textContaining('≈'), findsNothing);
  });

  testWidgets('Ayarlar: bildirim yapılandırılmadıysa anahtarlar kapalı', (t) async {
    await ac(t, SahteDepo(), '/ayarlar');
    expect(find.text('Bu sürümde bildirimler kapalı.'), findsOneWidget);
    expect(find.text(yasalUyariMetni), findsOneWidget);
    for (final s in t.widgetList<SwitchListTile>(find.byType(SwitchListTile))) {
      expect(s.onChanged, isNull);
    }
  });

  testWidgets('Haberler: süzgeçler ve benzer haberler', (t) async {
    Map<String, dynamic> h(int id, String baslik) => {
          'id': id, 'kaynak': 'gdelt', 'baslik': baslik, 'url': 'https://x$id.com/a',
          'yayin_zamani': '2026-12-28T10:00:00Z', 'onemli': false,
          'dil': id == 3 ? 'tr' : 'en', 'duygu_etiketi': 'notr',
        };
    final depo = SahteDepo(haberJson: {
      'ogeler': [
        h(1, "Trump calls Federal Reserve the US's 'biggest, most dangerous enemy'"),
        h(2, "Trump calls Fed America's 'biggest and most dangerous enemy' over China"),
        h(3, 'Gram altın güne değer kaybederek başladı'),
      ],
    });
    await ac(t, depo, '/haberler');
    expect(find.text('1 benzer haber'), findsOneWidget);
    expect(find.textContaining('x2.com'), findsNothing);
    await t.tap(find.text('1 benzer haber'));
    await t.pumpAndSettle();
    expect(find.textContaining('x2.com'), findsOneWidget);

    await t.tap(find.text('Altın'));
    await t.pumpAndSettle();
    expect(find.textContaining('Trump'), findsNothing);
    expect(find.textContaining('Gram altın güne'), findsOneWidget);
    expect(find.text('Nötr'), findsNothing); // Türkçe haberde duygu etiketi yok
    expect(depo.istenenDil, isNull);
    await t.tap(find.text('Türkçe'));
    await t.pumpAndSettle();
    expect(depo.istenenDil, 'tr');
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

    expect(find.text('16 Ara Çar'), findsOneWidget); // düğmede gerçek hedef günü
    expect(find.text('Henüz değerlendirilmiş tahmin yok'), findsOneWidget); // karne açıkta

    await t.tap(find.text('22 Ara Sal'));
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
    expect(find.text('1 günlük tahmin (h=1)'), findsOneWidget);
    expect(find.textContaining('Tipik (Q50): %0,17'), findsOneWidget);
    expect(find.textContaining('Aralık (Q10–Q90): %-2,35 ile %2,98'), findsOneWidget);
    expect(find.textContaining('ons altın fiyatı ağırlıklı'), findsWidgets);
    expect(find.text('Son olay'), findsOneWidget);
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
        tercihlerProvider.overrideWithValue(Tercihler(prefs)),
      ],
      child: GramAltinUygulamasi(router: yonlendiriciOlustur(baslangic: '/ayarlar')),
    ));
    await t.pumpAndSettle();
    Brightness parlaklik() => Theme.of(t.element(find.text('Görünüm'))).brightness;
    expect(parlaklik(), Brightness.dark);
    await t.tap(find.text('Açık'));
    await t.pumpAndSettle();
    expect(parlaklik(), Brightness.light);
    expect(prefs.getString(Tercihler.gorunumAnahtari), 'light');
  });

  testWidgets('Açık görünümde bütün sekmeler açılır', (t) async {
    SharedPreferences.setMockInitialValues({Tercihler.gorunumAnahtari: 'light'});
    final prefs = await SharedPreferences.getInstance();
    t.view.physicalSize = const Size(800, 3000);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    for (final yol in ['/fiyat', '/haberler', '/tahmin', '/takvim', '/ayarlar']) {
      await t.pumpWidget(ProviderScope(
        retry: (_, _) => null,
        overrides: [
          repositoryProvider.overrideWithValue(SahteDepo()),
          tercihlerProvider.overrideWithValue(Tercihler(prefs)),
        ],
        child: GramAltinUygulamasi(router: yonlendiriciOlustur(baslangic: yol)),
      ));
      await t.pumpAndSettle();
      expect(find.text(yasalUyariMetni), findsOneWidget, reason: yol);
    }
  });

  test('Ayarlardaki sürüm pubspec ile aynı', () {
    final satir = File('pubspec.yaml').readAsLinesSync().firstWhere((s) => s.startsWith('version:'));
    final pubspec = satir.split(':')[1].trim().split('+').first;
    expect(uygulamaSurumu.split('.').take(3).join('.'), pubspec);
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