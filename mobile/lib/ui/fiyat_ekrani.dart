import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../providers.dart';
import '../renkler.dart';
import '../util/format.dart';
import 'ortak.dart';

/// Uygulamanın geri kalanı gibi log getirisi.
double _getiri(double yeni, double eski) => math.log(yeni / eski);

Color _degisimRengi(Renkler r, double d) => d < 0 ? r.dusus : r.yukselis;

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
    final r = context.renkler;
    final dolu = f.seri.where((p) => p.gramAltin != null).toList();
    final son = f.seri.isEmpty ? null : f.seri.last;
    final yeterli = dolu.length >= 2;
    final sonDolu = dolu.isEmpty ? null : dolu.last;
    final onceki = yeterli ? dolu[dolu.length - 2] : null;
    final degisim =
        yeterli ? _getiri(sonDolu!.gramAltin!, onceki!.gramAltin!) : null;
    final fiyatlar = dolu.map((p) => p.gramAltin!).toList();
    final etkiVar = sonDolu?.onsUsd != null &&
        sonDolu?.usdTry != null &&
        onceki?.onsUsd != null &&
        onceki?.usdTry != null;

    return [
      if (f.guncelDegil)
        const Align(alignment: Alignment.centerLeft, child: GuncelDegilChip()),
      Text(
        'Gram altın (prim hariç, teorik)',
        style: TextStyle(fontSize: 14, color: r.soluk),
      ),
      const SizedBox(height: 4),
      FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerLeft,
        child: Text(
          son?.gramAltin == null ? '-' : '${sayi(son!.gramAltin!)} TL/gr',
          style: TextStyle(
            fontSize: 38,
            fontWeight: FontWeight.w700,
            color: degisim == null ? r.yazi : _degisimRengi(r, degisim),
          ),
        ),
      ),
      if (degisim != null)
        Text(
          '${degisim < 0 ? '▼' : '▲'} %${sayi(degisim.abs() * 100)}  önceki güne göre',
          style: TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w600,
            color: _degisimRengi(r, degisim),
          ),
        ),
      const SizedBox(height: 18),
      Row(
        children: [
          Expanded(
            child: _deger(r, 'Ons altın',
                son?.onsUsd == null ? '-' : '${sayi(son!.onsUsd!)} USD'),
          ),
          Expanded(
            child: _deger(r, 'USD/TRY',
                son?.usdTry == null ? '-' : sayi(son!.usdTry!, basamak: 4)),
          ),
        ],
      ),
      if (yeterli) ...[
        const SizedBox(height: 14),
        Row(
          children: [
            Expanded(
              child: _deger(r, 'Dönemin en yükseği', sayi(fiyatlar.reduce(math.max))),
            ),
            Expanded(
              child: _deger(r, 'Dönemin en düşüğü', sayi(fiyatlar.reduce(math.min))),
            ),
          ],
        ),
      ],
      const SizedBox(height: 22),
      Text(
        'Son ${dolu.length} işlem günü (TL/gr)',
        style: TextStyle(fontSize: 13, color: r.soluk),
      ),
      const SizedBox(height: 8),
      if (!yeterli)
        const Text('Grafik için yeterli veri yok.')
      else ...[
        GramGrafigi(noktalar: dolu),
        const SizedBox(height: 16),
        Text(
          'Günlük değişim',
          style: TextStyle(fontSize: 13, color: r.soluk),
        ),
        const SizedBox(height: 8),
        GunlukDegisimCubuklari(fiyatlar: fiyatlar),
      ],
      if (etkiVar) ...[
        const SizedBox(height: 18),
        _etkiKutusu(
          r,
          _getiri(sonDolu!.onsUsd!, onceki!.onsUsd!),
          _getiri(sonDolu.usdTry!, onceki.usdTry!),
        ),
      ],
      const SizedBox(height: 14),
      Text(
        f.sonGuncelleme == null
            ? 'Son güncelleme: -'
            : 'Son güncelleme: ${tsiTarihSaat(f.sonGuncelleme!)} (TSİ)',
        style: TextStyle(fontSize: 12, color: r.soluk),
      ),
    ];
  }

  Widget _deger(Renkler r, String baslik, String deger) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(baslik, style: TextStyle(fontSize: 12, color: r.soluk)),
          const SizedBox(height: 4),
          Text(deger, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
        ],
      );

  Widget _etkiKutusu(Renkler r, double ons, double kur) => Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: r.kart,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          children: [
            Expanded(child: _etki(r, 'Ons etkisi', ons)),
            Expanded(child: _etki(r, 'Kur etkisi', kur)),
          ],
        ),
      );

  Widget _etki(Renkler r, String baslik, double d) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(baslik, style: const TextStyle(fontSize: 13)),
          const SizedBox(height: 2),
          Text(
            yuzdeGetiri(d),
            style: TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.w600,
              color: _degisimRengi(r, d),
            ),
          ),
        ],
      );
}

class GramGrafigi extends StatelessWidget {
  const GramGrafigi({super.key, required this.noktalar});
  final List<FiyatNoktasi> noktalar;

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    final eksenYazisi = TextStyle(fontSize: 10, color: r.soluk);
    final degerler = noktalar.map((p) => p.gramAltin!).toList();
    final en = degerler.reduce(math.min);
    final eb = degerler.reduce(math.max);
    final pay = (eb - en) * 0.1 + 1;
    final etiket =
        'Son ${noktalar.length} işlem günü gram altın çizgi grafiği. İlk değer '
        '${sayi(degerler.first)} TL, son değer ${sayi(degerler.last)} TL, en düşük '
        '${sayi(en)} TL, en yüksek ${sayi(eb)} TL.';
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
              gridData: FlGridData(
                show: true,
                drawVerticalLine: false,
                getDrawingHorizontalLine: (_) =>
                    FlLine(color: r.cizgi, strokeWidth: 1),
              ),
              extraLinesData: ExtraLinesData(
                horizontalLines: [
                  HorizontalLine(
                    y: degerler.last,
                    color: r.soluk,
                    strokeWidth: 1,
                    dashArray: [3, 4],
                  ),
                ],
              ),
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
                    getTitlesWidget: (v, meta) =>
                        Text(sayi(v, basamak: 0), style: eksenYazisi),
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
                      return Text('${p[2]}.${p[1]}', style: eksenYazisi);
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
                  color: r.vurgu,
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

/// Her günün değişimi: yukarı yeşil çubuk artış, aşağı kırmızı çubuk düşüş.
class GunlukDegisimCubuklari extends StatelessWidget {
  const GunlukDegisimCubuklari({super.key, required this.fiyatlar});
  final List<double> fiyatlar;

  @override
  Widget build(BuildContext context) {
    final degisimler = [
      for (var i = 1; i < fiyatlar.length; i++) _getiri(fiyatlar[i], fiyatlar[i - 1]),
    ];
    final artan = degisimler.where((d) => d > 0).length;
    final azalan = degisimler.where((d) => d < 0).length;
    return Semantics(
      label: 'Günlük değişim çubukları: $artan gün yükseliş, $azalan gün düşüş.',
      image: true,
      child: Padding(
        padding: const EdgeInsets.only(left: 52),
        child: SizedBox(
          height: 64,
          width: double.infinity,
          child: CustomPaint(painter: _CubukCizici(degisimler, context.renkler)),
        ),
      ),
    );
  }
}

class _CubukCizici extends CustomPainter {
  const _CubukCizici(this.degisimler, this.r);
  final List<double> degisimler;
  final Renkler r;

  @override
  void paint(Canvas canvas, Size size) {
    if (degisimler.isEmpty) return;
    final enBuyuk = degisimler.map((d) => d.abs()).reduce(math.max);
    final orta = size.height / 2;
    final adim = size.width / degisimler.length;
    for (var i = 0; i < degisimler.length; i++) {
      final d = degisimler[i];
      final boy = enBuyuk == 0 ? 1.0 : math.max(1.0, d.abs() / enBuyuk * orta);
      canvas.drawRect(
        Rect.fromLTWH(i * adim + adim * 0.15, d < 0 ? orta : orta - boy, adim * 0.7, boy),
        Paint()..color = _degisimRengi(r, d),
      );
    }
  }

  @override
  bool shouldRepaint(_CubukCizici eski) =>
      eski.degisimler != degisimler || eski.r != r;
}