import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'providers.dart';
import 'renkler.dart';

class GramAltinUygulamasi extends ConsumerWidget {
  const GramAltinUygulamasi({super.key, required this.router, this.mesajAnahtari});
  final GoRouter router;
  final GlobalKey<ScaffoldMessengerState>? mesajAnahtari;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(
      title: 'Gram Altın',
      theme: temaOlustur(Brightness.light),
      darkTheme: temaOlustur(Brightness.dark),
      themeMode: ref.watch(gorunumProvider),
      routerConfig: router,
      scaffoldMessengerKey: mesajAnahtari,
      debugShowCheckedModeBanner: false,
    );
  }
}

/// API_URL verilmediğinde gösterilen açık yapılandırma hatası.
class YapilandirmaHatasiEkrani extends StatelessWidget {
  const YapilandirmaHatasiEkrani({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Gram Altın',
      theme: temaOlustur(Brightness.dark),
      debugShowCheckedModeBanner: false,
      home: const Scaffold(
        body: Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.settings_suggest, size: 48),
                SizedBox(height: 16),
                Text('Yapılandırma hatası',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                SizedBox(height: 12),
                Text(
                  'API adresi tanımlı değil. Uygulamayı şu şekilde derleyin:\n'
                  '--dart-define=API_URL=https://...',
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}