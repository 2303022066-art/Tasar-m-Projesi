import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../config.dart';
import '../providers.dart';
import '../renkler.dart';

class AyarlarEkrani extends ConsumerWidget {
  const AyarlarEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final r = context.renkler;
    final secili = ref.watch(gorunumProvider);

    Widget dugme(ThemeMode mod, String metin) {
      final buMu = secili == mod;
      return Expanded(
        child: Semantics(
          selected: buMu,
          child: TextButton(
            onPressed: () => ref.read(gorunumProvider.notifier).ayarla(mod),
            style: TextButton.styleFrom(
              backgroundColor: buMu ? sariRenk : Colors.transparent,
              foregroundColor: buMu ? sariUstuYazi : r.yazi,
              minimumSize: const Size.fromHeight(46),
              padding: const EdgeInsets.symmetric(horizontal: 4),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
              textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
            ),
            child: Text(metin, textAlign: TextAlign.center),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Ayarlar')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _baslik(r, 'Görünüm'),
          Container(
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: r.kart,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              children: [
                dugme(ThemeMode.dark, 'Koyu'),
                const SizedBox(width: 4),
                dugme(ThemeMode.light, 'Açık'),
                const SizedBox(width: 4),
                dugme(ThemeMode.system, 'Telefona uy'),
              ],
            ),
          ),
          const SizedBox(height: 24),
          _baslik(r, 'Hakkında'),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14),
            decoration: BoxDecoration(
              color: r.kart,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Column(
              children: [
                _satir(r, 'Sürüm', uygulamaSurumu),
                Divider(height: 1, color: r.cizgi),
                _satir(r, 'Hesap', 'Gerekmez'),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _baslik(Renkler r, String metin) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Text(
          metin,
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: r.soluk),
        ),
      );

  Widget _satir(Renkler r, String ad, String deger) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 16),
        child: Row(
          children: [
            Expanded(child: Text(ad, style: const TextStyle(fontSize: 15))),
            Text(deger, style: TextStyle(fontSize: 15, color: r.soluk)),
          ],
        ),
      );
}
