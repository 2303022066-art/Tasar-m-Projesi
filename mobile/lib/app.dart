import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

ThemeData get uygulamaTemasi => ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFB8860B)),
      useMaterial3: true,
    );

class GramAltinUygulamasi extends StatelessWidget {
  const GramAltinUygulamasi({super.key, required this.router, this.mesajAnahtari});
  final GoRouter router;
  final GlobalKey<ScaffoldMessengerState>? mesajAnahtari;

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'Gram Altın',
      theme: uygulamaTemasi,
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
      theme: uygulamaTemasi,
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
