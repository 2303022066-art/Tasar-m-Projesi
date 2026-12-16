import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'haberler_ekrani.dart' show disBaglantiAc;
import 'ortak.dart';

class TakvimEkrani extends ConsumerWidget {
  const TakvimEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(title: const Text('Takvim')),
      body: SonucListesi<TakvimListesi>(
        deger: ref.watch(takvimProvider),
        yenile: () async {
          ref.invalidate(takvimProvider);
          await ref.read(takvimProvider.future);
        },
        icerik: (context, liste) {
          if (liste.ogeler.isEmpty) {
            return [const Padding(padding: EdgeInsets.all(24), child: Text('Önümüzdeki 30 günde kayıtlı etkinlik yok.'))];
          }
          final gruplar = <String, List<TakvimOgesi>>{};
          for (final o in liste.ogeler) {
            gruplar.putIfAbsent(o.tarih, () => []).add(o);
          }
          final tarihler = gruplar.keys.toList()..sort();
          final tema = Theme.of(context).textTheme;
          return [
            for (final t in tarihler) ...[
              Padding(
                padding: const EdgeInsets.only(top: 12, bottom: 4),
                child: Text(tarihUzun(t), style: tema.titleSmall),
              ),
              for (final o in gruplar[t]!) _Oge(oge: o),
            ],
          ];
        },
      ),
    );
  }
}

class _Oge extends StatelessWidget {
  const _Oge({required this.oge});
  final TakvimOgesi oge;

  @override
  Widget build(BuildContext context) {
    final toplanti = oge.tip == 'toplanti';
    final altBilgi = [
      toplanti ? 'Toplantı' : 'Veri açıklaması',
      if (oge.aktor != null) oge.aktor!.ad,
      if (oge.zaman != null) '${saatDakika(oge.zaman!)} (TSİ)',
    ].join(' · ');
    return Card(
      child: ListTile(
        leading: Icon(toplanti ? Icons.groups : Icons.bar_chart),
        title: Text(oge.baslik),
        subtitle: Text(altBilgi),
        trailing: oge.kaynakUrl == null ? null : const Icon(Icons.open_in_new, size: 18),
        onTap: oge.kaynakUrl == null ? null : () => disBaglantiAc(oge.kaynakUrl),
      ),
    );
  }
}
