import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../app.dart';
import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'ayarlar_ekrani.dart';
import 'haberler_ekrani.dart' show disBaglantiAc;
import 'ortak.dart';

/// "Bugün", "Yarın" ya da "5 gün kaldı"; geçmiş veya okunamayan tarihte boş.
String _kalanGun(String iso) {
  final d = DateTime.tryParse(iso);
  if (d == null) return '';
  final simdi = tsi(DateTime.now());
  final fark = DateTime.utc(d.year, d.month, d.day)
      .difference(DateTime.utc(simdi.year, simdi.month, simdi.day))
      .inDays;
  if (fark < 0) return '';
  if (fark == 0) return 'Bugün';
  if (fark == 1) return 'Yarın';
  return '$fark gün kaldı';
}

class TakvimEkrani extends ConsumerWidget {
  const TakvimEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(title: const Text('Takvim'), actions: const [AyarlarDugmesi()]),
      body: SonucListesi<TakvimListesi>(
        deger: ref.watch(takvimProvider),
        yenile: () async {
          ref.invalidate(takvimProvider);
          await ref.read(takvimProvider.future);
        },
        icerik: (context, liste) {
          if (liste.ogeler.isEmpty) {
            return [const Padding(padding: EdgeInsets.all(24), child: Text('Önümüzdeki 60 günde kayıtlı etkinlik yok.'))];
          }
          final gruplar = <String, List<TakvimOgesi>>{};
          for (final o in liste.ogeler) {
            gruplar.putIfAbsent(o.tarih, () => []).add(o);
          }
          final tarihler = gruplar.keys.toList()..sort();
          return [
            for (final t in tarihler) ...[
              Padding(
                padding: const EdgeInsets.only(top: 14, bottom: 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        tarihUzun(t),
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                      ),
                    ),
                    Text(
                      _kalanGun(t),
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: sariRenk,
                      ),
                    ),
                  ],
                ),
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
      margin: const EdgeInsets.only(bottom: 8),
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: InkWell(
        onTap: oge.kaynakUrl == null ? null : () => disBaglantiAc(oge.kaynakUrl),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: cizgiRengi,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Icon(
                  toplanti ? Icons.groups : Icons.bar_chart,
                  size: 22,
                  color: toplanti ? sariRenk : yaziRengi,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      oge.baslik,
                      style: const TextStyle(
                        fontSize: 15,
                        height: 1.35,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      altBilgi,
                      style: const TextStyle(
                        fontSize: 12,
                        height: 1.4,
                        color: solukYaziRengi,
                      ),
                    ),
                  ],
                ),
              ),
              if (oge.kaynakUrl != null) ...[
                const SizedBox(width: 8),
                const Icon(Icons.open_in_new, size: 18, color: solukYaziRengi),
              ],
            ],
          ),
        ),
      ),
    );
  }
}