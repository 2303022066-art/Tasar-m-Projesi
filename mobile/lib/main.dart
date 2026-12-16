import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app.dart';
import 'config.dart';
import 'data/repository.dart';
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
  runApp(
    ProviderScope(
      // Otomatik yeniden deneme kapalı: hata/çevrimdışı durumu hemen gösterilir.
      retry: (_, _) => null,
      overrides: [
        repositoryProvider.overrideWithValue(
          ApiGramRepository(baseUrl: apiUrl, prefs: prefs, zamanAsimi: istekZamanAsimi),
        ),
      ],
      child: GramAltinUygulamasi(router: router),
    ),
  );
}
