import 'package:fl_chart/fl_chart.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'ortak.dart';

class FiyatEkrani extends ConsumerWidget {
  const FiyatEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(title: const Text('Fiyat')),
      body: SonucListesi<FiyatYaniti>(
        deger: ref.watch(fiyatProvider),
        yenile: () async {
          ref.invalidate(fiyatProvider);
          await ref.read(fiyatProvider.future);
        },
        icerik: (context, f) => _icerik(context, f),
      ),
    );
  }

  List<Widget> _icerik(BuildContext context, FiyatYaniti f) {
    final dolu = f.seri.where((p) => p.gramAltin != null).toList();
    final son = f.seri.isEmpty ? null : f.seri.last;
    final tema = Theme.of(context).textTheme;
    return [
      if (f.guncelDegil)
        const Align(alignment: Alignment.centerLeft, child: GuncelDegilChip()),
      Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Gram altın (prim hariç, teorik)', style: tema.titleSmall),
              const SizedBox(height: 4),
              Text(
                son?.gramAltin == null ? '-' : '${sayi(son!.gramAltin!)} TL/gr',
                style: tema.headlineMedium,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: _deger(context, 'Ons altın',
                        son?.onsUsd == null ? '-' : '${sayi(son!.onsUsd!)} USD'),
                  ),
                  Expanded(
                    child: _deger(context, 'USD/TRY',
                        son?.usdTry == null ? '-' : sayi(son!.usdTry!, basamak: 4)),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                f.sonGuncelleme == null
                    ? 'Son güncelleme: -'
                    : 'Son güncelleme: ${tsiTarihSaat(f.sonGuncelleme!)} (TSİ)',
                style: tema.bodySmall,
              ),
            ],
          ),
        ),
      ),
      const SizedBox(height: 8),
      Text('Son 30 gün (gram altın, TL/gr)', style: tema.titleSmall),
      const SizedBox(height: 8),
      if (dolu.length < 2)
        const Text('Grafik için yeterli veri yok.')
      else
        GramGrafigi(noktalar: dolu),
    ];
  }

  Widget _deger(BuildContext context, String baslik, String deger) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(baslik, style: Theme.of(context).textTheme.labelMedium),
          Text(deger, style: Theme.of(context).textTheme.titleMedium),
        ],
      );
}

class GramGrafigi extends StatelessWidget {
  const GramGrafigi({super.key, required this.noktalar});
  final List<FiyatNoktasi> noktalar;

  @override
  Widget build(BuildContext context) {
    final degerler = noktalar.map((p) => p.gramAltin!).toList();
    final en = degerler.reduce((a, b) => a < b ? a : b);
    final eb = degerler.reduce((a, b) => a > b ? a : b);
    final pay = (eb - en) * 0.1 + 1;
    final etiket =
        'Son ${noktalar.length} işlem günü gram altın çizgi grafiği. İlk değer '
        '${sayi(degerler.first)} TL, son değer ${sayi(degerler.last)} TL, en düşük '
        '${sayi(en)} TL, en yüksek ${sayi(eb)} TL.';
    final renk = Theme.of(context).colorScheme.primary;
    return Semantics(
      label: etiket,
      image: true,
      child: ExcludeSemantics(
        child: SizedBox(
          height: 220,
          child: LineChart(
            LineChartData(
              minY: en - pay,
              maxY: eb + pay,
              gridData: const FlGridData(show: true, drawVerticalLine: false),
              borderData: FlBorderData(show: false),
              titlesData: FlTitlesData(
                topTitles: const AxisTitles(),
                rightTitles: const AxisTitles(),
                leftTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    reservedSize: 52,
                    maxIncluded: false,
                    minIncluded: false,
                    getTitlesWidget: (v, meta) => Text(
                      sayi(v, basamak: 0),
                      style: const TextStyle(fontSize: 10),
                    ),
                  ),
                ),
                bottomTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    reservedSize: 24,
                    interval: (noktalar.length / 4).ceilToDouble().clamp(1, 100),
                    getTitlesWidget: (v, meta) {
                      final i = v.toInt();
                      if (i < 0 || i >= noktalar.length) return const SizedBox();
                      final p = noktalar[i].tarih.split('-');
                      return Text('${p[2]}.${p[1]}', style: const TextStyle(fontSize: 10));
                    },
                  ),
                ),
              ),
              lineBarsData: [
                LineChartBarData(
                  spots: [
                    for (var i = 0; i < noktalar.length; i++)
                      FlSpot(i.toDouble(), noktalar[i].gramAltin!),
                  ],
                  isCurved: false,
                  color: renk,
                  barWidth: 2,
                  dotData: const FlDotData(show: false),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
