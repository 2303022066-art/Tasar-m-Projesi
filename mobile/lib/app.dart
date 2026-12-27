import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

/// Borsa gecesi renkleri.
const Color zeminRengi = Color(0xFF0B0E11);
const Color kartRengi = Color(0xFF181A20);
const Color cizgiRengi = Color(0xFF2B3139);
const Color yaziRengi = Color(0xFFEAECEF);
const Color solukYaziRengi = Color(0xFF9AA4B1);
const Color sariRenk = Color(0xFFF0B90B);
const Color yukselisRengi = Color(0xFF0ECB81);
const Color dususRengi = Color(0xFFF6465D);

ThemeData get uygulamaTemasi => ThemeData(
      colorScheme: const ColorScheme.dark(
        primary: sariRenk,
        onPrimary: zeminRengi,
        secondary: sariRenk,
        onSecondary: zeminRengi,
        secondaryContainer: cizgiRengi,
        onSecondaryContainer: sariRenk,
        tertiaryContainer: kartRengi,
        onTertiaryContainer: yaziRengi,
        error: dususRengi,
        surface: zeminRengi,
        onSurface: yaziRengi,
        onSurfaceVariant: solukYaziRengi,
        surfaceContainerLow: kartRengi,
        surfaceContainer: kartRengi,
        surfaceContainerHighest: cizgiRengi,
        outline: solukYaziRengi,
        outlineVariant: cizgiRengi,
        surfaceTint: Colors.transparent,
      ),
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