import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app.dart';
import 'bildirim/bildirim_istemcisi.dart';
import 'bildirim/bildirim_servisi.dart';
import 'config.dart';
import 'data/repository.dart';
import 'data/tercihler.dart';
import 'providers.dart';
import 'routes.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (apiUrl.isEmpty) {
    runApp(const YapilandirmaHatasiEkrani());
    return;
  }
  final prefs = await SharedPreferences.getInstance();
  final router = yonlendiriciOlustur();
  DerinBaglantiKoprusu.baslat(router);
  final depo = ApiGramRepository(baseUrl: apiUrl, prefs: prefs, zamanAsimi: istekZamanAsimi);
  final tercihler = Tercihler(prefs);
  final bildirim = firebaseYapilandirildi
      ? BildirimServisi(
          depo: depo,
          istemci: FirebaseBildirimIstemcisi(),
          git: router.go,
          onPlanGosterici: snackBarGosterici(router.go),
          tercihler: tercihler,
        )
      : null;
  runApp(
    ProviderScope(
      // Otomatik yeniden deneme kapalı: hata/çevrimdışı durumu hemen gösterilir.
      retry: (_, _) => null,
      overrides: [
        repositoryProvider.overrideWithValue(depo),
        tercihlerProvider.overrideWithValue(tercihler),
        bildirimServisiProvider.overrideWithValue(bildirim),
      ],
      child: GramAltinUygulamasi(router: router, mesajAnahtari: mesajAnahtari),
    ),
  );
  // Hatalar serviste yakalanır; uygulama bildirimsiz de çalışır.
  bildirim?.baslat();
}
