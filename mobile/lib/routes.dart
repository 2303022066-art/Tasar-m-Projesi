import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'ui/ayarlar_ekrani.dart';
import 'ui/fiyat_ekrani.dart';
import 'ui/haberler_ekrani.dart';
import 'ui/olay_ekrani.dart';
import 'ui/ortak.dart';
import 'ui/tahmin_ekrani.dart';
import 'ui/takvim_ekrani.dart';

/// Bildirim yükünü (FCM data) uygulama rotasına çevirir.
///   {"tur":"olay","olay_id":"123"} -> "/olay/123"
///   {"tur":"tahmin"}               -> "/tahmin"
/// Tanınmayan yük ana sekmeye ("/fiyat") düşer.
String bildirimdenRota(Map<String, dynamic> data) {
  final tur = data['tur']?.toString();
  if (tur == 'olay') {
    final id = int.tryParse(data['olay_id']?.toString() ?? '');
    if (id != null && id > 0) return '/olay/$id';
  } else if (tur == 'tahmin') {
    return '/tahmin';
  }
  return '/fiyat';
}

/// gramaltin://olay/123 -> /olay/123 ; gramaltin://tahmin -> /tahmin ; aksi halde null.
String? derinBaglantidanRota(String baglanti) {
  final uri = Uri.tryParse(baglanti);
  if (uri == null || uri.scheme != 'gramaltin') return null;
  switch (uri.host) {
    case 'tahmin':
      return '/tahmin';
    case 'olay':
      final id = uri.pathSegments.isEmpty ? null : int.tryParse(uri.pathSegments.first);
      return (id != null && id > 0) ? '/olay/$id' : null;
  }
  return null;
}

final _kokAnahtar = GlobalKey<NavigatorState>(debugLabel: 'kok');

GoRouter yonlendiriciOlustur({String baslangic = '/fiyat'}) {
  return GoRouter(
    navigatorKey: _kokAnahtar,
    initialLocation: baslangic,
    routes: [
      GoRoute(path: '/', redirect: (_, _) => '/fiyat'),
      StatefulShellRoute.indexedStack(
        builder: (context, state, kabuk) => AnaIskelet(kabuk: kabuk),
        branches: [
          StatefulShellBranch(routes: [
            GoRoute(path: '/fiyat', builder: (_, _) => const FiyatEkrani()),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(path: '/haberler', builder: (_, _) => const HaberlerEkrani()),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(path: '/tahmin', builder: (_, _) => const TahminEkrani()),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(path: '/takvim', builder: (_, _) => const TakvimEkrani()),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(path: '/ayarlar', builder: (_, _) => const AyarlarEkrani()),
          ]),
        ],
      ),
      GoRoute(
        path: '/olay/:id',
        parentNavigatorKey: _kokAnahtar,
        redirect: (_, state) {
          final id = int.tryParse(state.pathParameters['id'] ?? '');
          return (id == null || id <= 0) ? '/fiyat' : null;
        },
        builder: (_, state) => OlayEkrani(id: int.parse(state.pathParameters['id']!)),
      ),
    ],
    errorBuilder: (context, state) => Scaffold(
      appBar: AppBar(title: const Text('Sayfa bulunamadı')),
      body: Center(
        child: FilledButton(
          onPressed: () => context.go('/fiyat'),
          child: const Text('Ana sayfaya dön'),
        ),
      ),
    ),
  );
}

/// Android derin bağlantı köprüsü (MainActivity.kt, kanal "gramaltin/deeplink").
///
/// FCM bildirimleri burada DEĞİL, lib/bildirim/bildirim_servisi.dart içinde
/// bağlanır: bildirime dokunma (onMessageOpenedApp ve getInitialMessage)
/// `router.go(bildirimdenRota(data))` çağırır, belirteç POST /devices ile
/// kaydedilir; servis main.dart'ta yalnızca FB_* tanımları doluysa başlar.
class DerinBaglantiKoprusu {
  static const _kanal = MethodChannel('gramaltin/deeplink');

  static Future<void> baslat(GoRouter router) async {
    _kanal.setMethodCallHandler((cagri) async {
      if (cagri.method == 'link') _git(router, cagri.arguments as String?);
    });
    try {
      final ilk = await _kanal.invokeMethod<String>('initialLink');
      _git(router, ilk);
    } on MissingPluginException {
      // Test/diğer platformlar: köprü yok.
    }
  }

  static void _git(GoRouter router, String? baglanti) {
    if (baglanti == null) return;
    final rota = derinBaglantidanRota(baglanti);
    if (rota != null) router.go(rota);
  }
}

class AnaIskelet extends StatelessWidget {
  const AnaIskelet({super.key, required this.kabuk});
  final StatefulNavigationShell kabuk;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: kabuk,
      // Yasal uyarı bütün sekmelerin hepsinde, alt menünün hemen üstünde sabit (yönerge Faz 5:
      // "yasal uyarı her yerde"). Olay ayrıntısı kabuk dışında; kendi şeridi var.
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const YasalUyariSeridi(),
          NavigationBar(
            selectedIndex: kabuk.currentIndex,
            onDestinationSelected: (i) =>
                kabuk.goBranch(i, initialLocation: i == kabuk.currentIndex),
            destinations: const [
              NavigationDestination(icon: Icon(Icons.show_chart), label: 'Fiyat'),
              NavigationDestination(icon: Icon(Icons.newspaper), label: 'Haberler'),
              NavigationDestination(icon: Icon(Icons.insights), label: 'Tahmin'),
              NavigationDestination(icon: Icon(Icons.calendar_month), label: 'Takvim'),
              NavigationDestination(icon: Icon(Icons.settings), label: 'Ayarlar'),
            ],
          ),
        ],
      ),
    );
  }
}
