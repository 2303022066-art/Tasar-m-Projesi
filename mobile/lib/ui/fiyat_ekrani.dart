import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/services.dart';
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

/// Grafik dönemleri: etiket -> işlem günü sayısı.
const _donemler = {'1 hafta': 6, '1 ay': 22, '1 yıl': fiyatGunSayisi};

class FiyatEkrani extends ConsumerStatefulWidget {
  const FiyatEkrani({super.key});

  @override
  ConsumerState<FiyatEkrani> createState() => _FiyatEkraniState();
}

class _FiyatEkraniState extends ConsumerState<FiyatEkrani> {
  String _donem = '1 ay';

  @override
  Widget build(BuildContext context) {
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
    final hepsi = f.seri.where((p) => p.gramAltin != null).toList();
    final dolu = hepsi.sublist(math.max(0, hepsi.length - _donemler[_donem]!));
    // Ons piyasası kapalıyken (ör. Noel) son bilinen değer, günüyle birlikte gösterilir.
    final sonOns = f.seri.where((p) => p.onsUsd != null).lastOrNull;
    final sonKur = f.seri.where((p) => p.usdTry != null).lastOrNull;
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
          sonDolu == null ? '-' : '${sayi(sonDolu.gramAltin!)} TL/gr',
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
      if (sonDolu != null)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(
            '${tarihUzun(sonDolu.tarih)} kapanışı. Anlık fiyat değildir.',
            style: TextStyle(fontSize: 13, color: r.soluk),
          ),
        ),
      const SizedBox(height: 18),
      Row(
        children: [
          Expanded(
            child: _deger(r, 'Ons altın${_gunNotu(sonOns, sonDolu)}',
                sonOns == null ? '-' : '${sayi(sonOns.onsUsd!)} USD'),
          ),
          Expanded(
            child: _deger(r, 'USD/TRY${_gunNotu(sonKur, sonDolu)}',
                sonKur == null ? '-' : sayi(sonKur.usdTry!, basamak: 4)),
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
      if (sonDolu != null) ...[
        const SizedBox(height: 18),
        GramHesaplayici(
          fiyat: sonDolu.gramAltin!,
          fark: onceki == null ? null : sonDolu.gramAltin! - onceki.gramAltin!,
        ),
      ],
      const SizedBox(height: 18),
      Wrap(
        spacing: 8,
        children: [
          for (final d in _donemler.keys)
            ChoiceChip(
              label: Text(d),
              selected: d == _donem,
              onSelected: (_) => setState(() => _donem = d),
            ),
        ],
      ),
      const SizedBox(height: 10),
      Text(
        'Son ${dolu.length} işlem günü (TL/gr)',
        style: TextStyle(fontSize: 13, color: r.soluk),
      ),
      const SizedBox(height: 8),
      if (!yeterli)
        const Text('Grafik için yeterli veri yok.')
      else ...[
        GramGrafigi(noktalar: dolu),
        // Bir yılda günlük çubuklar okunmayacak kadar incelir.
        if (dolu.length <= 60) ...[
          const SizedBox(height: 16),
          Text(
            'Günlük değişim',
            style: TextStyle(fontSize: 13, color: r.soluk),
          ),
          const SizedBox(height: 8),
          GunlukDegisimCubuklari(fiyatlar: fiyatlar),
        ],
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

  /// Değer gram fiyatından eski bir güne aitse " (24 Aralık)".
  String _gunNotu(FiyatNoktasi? deger, FiyatNoktasi? gram) =>
      deger == null || gram == null || deger.tarih == gram.tarih ? '' : ' (${gunAy(deger.tarih)})';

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

/// "Elimde şu kadar gram var": son kapanışa göre yaklaşık değer. Miktar telefonda saklanır.
class GramHesaplayici extends ConsumerStatefulWidget {
  const GramHesaplayici({super.key, required this.fiyat, required this.fark});
  final double fiyat;

  /// Önceki güne göre gram başına TL değişim.
  final double? fark;

  @override
  ConsumerState<GramHesaplayici> createState() => _GramHesaplayiciState();
}

class _GramHesaplayiciState extends ConsumerState<GramHesaplayici> {
  late final TextEditingController _metin;
  double? _gram;

  @override
  void initState() {
    super.initState();
    _gram = ref.read(tercihlerProvider).gram;
    _metin = TextEditingController(
      text: _gram == null ? '' : _gram.toString().replaceAll(RegExp(r'\.0$'), '').replaceAll('.', ','),
    );
  }

  @override
  void dispose() {
    _metin.dispose();
    super.dispose();
  }

  void _degisti(String v) {
    setState(() => _gram = miktarOku(v));
    ref.read(tercihlerProvider).gramYaz(_gram);
  }

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    final g = _gram;
    final fark = g == null || widget.fark == null ? null : g * widget.fark!;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: r.kart, borderRadius: BorderRadius.circular(8)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Text('Elimdeki altın', style: TextStyle(fontSize: 15)),
              const SizedBox(width: 12),
              Expanded(
                child: TextField(
                  controller: _metin,
                  onChanged: _degisti,
                  textAlign: TextAlign.right,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [
                    FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                    LengthLimitingTextInputFormatter(9),
                  ],
                  decoration: const InputDecoration(
                    isDense: true,
                    hintText: '0',
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Text('gram', style: TextStyle(fontSize: 15, color: r.soluk)),
            ],
          ),
          if (g != null) ...[
            const SizedBox(height: 12),
            Text(
              '≈ ${sayi(g * widget.fiyat, basamak: 0)} TL',
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
            if (fark != null)
              Text(
                '${fark < 0 ? '−' : '+'}${sayi(fark.abs(), basamak: 0)} TL önceki güne göre',
                style: TextStyle(fontSize: 13, color: _degisimRengi(r, fark)),
              ),
            const SizedBox(height: 4),
            Text(
              'Teorik değerdir; kuyumcu ve banka fiyatı farklı olur.',
              style: TextStyle(fontSize: 12, color: r.soluk),
            ),
          ],
        ],
      ),
    );
  }
}

class GramGrafigi extends StatelessWidget {
  const GramGrafigi({super.key, required this.noktalar});
  final List<FiyatNoktasi> noktalar;

  /// Grafikte dokunulan gün: "4 Aralık: 6.180 TL".
  static String dokunmaMetni(FiyatNoktasi p) =>
      '${gunAy(p.tarih)}: ${sayi(p.gramAltin!, basamak: 0)} TL';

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
              lineTouchData: LineTouchData(
                touchTooltipData: LineTouchTooltipData(
                  maxContentWidth: 200,
                  fitInsideHorizontally: true,
                  fitInsideVertically: true,
                  getTooltipColor: (_) => r.cizgi,
                  getTooltipItems: (noktalari) => [
                    for (final n in noktalari)
                      LineTooltipItem(
                        dokunmaMetni(noktalar[n.x.toInt()]),
                        TextStyle(
                          fontSize: 13,
                          color: r.yazi,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                  ],
                ),
              ),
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
                      // Bir yıllık grafikte gün yerine ay ve yıl: "Ara 26".
                      return Text(
                        noktalar.length > 60
                            ? '${ayKisa(int.parse(p[1]))} ${p[0].substring(2)}'
                            : '${p[2]}.${p[1]}',
                        style: eksenYazisi,
                      );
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