import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../data/beklentiler.dart';
import '../renkler.dart';
import '../util/format.dart';
import 'haberler_ekrani.dart' show disBaglantiAc;

/// Gereksiz sıfır yazmaz: 21 -> "21", 26.5 -> "26,5", 24.11 -> "24,11".
String beklentiSayisi(double v) {
  for (var basamak = 0; basamak < 2; basamak++) {
    final kat = v * math.pow(10, basamak);
    if ((kat - kat.round()).abs() < 1e-6) return sayi(v, basamak: basamak);
  }
  return sayi(v);
}

class BeklentilerListesi extends StatelessWidget {
  const BeklentilerListesi({super.key});

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          '2027 sonu için kim ne bekliyor?',
          style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 12),
        for (final g in beklentiGruplari) _Grup(grup: g),
        const SizedBox(height: 4),
        Text(
          'Bunlar kurumların tahminidir, bizim modelimizin değil. '
          'Satıra dokununca kaynağı açılır. Son kontrol: $beklentiKontrolTarihi',
          style: TextStyle(fontSize: 12, height: 1.45, color: r.soluk),
        ),
      ],
    );
  }
}

class _Grup extends StatelessWidget {
  const _Grup({required this.grup});
  final BeklentiGrubu grup;

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    final degerler = grup.beklentiler.map((b) => b.deger);
    final enAz = beklentiSayisi(degerler.reduce(math.min));
    final enCok = beklentiSayisi(degerler.reduce(math.max));
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 14, 14, 10),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    grup.baslik,
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                  ),
                ),
                Text(
                  '${grup.onEk}$enAz – ${grup.onEk}$enCok${grup.sonEk}',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: r.vurgu),
                ),
              ],
            ),
          ),
          for (final b in grup.beklentiler) _satir(r, b),
        ],
      ),
    );
  }

  Widget _satir(Renkler r, Beklenti b) => InkWell(
        onTap: () => disBaglantiAc(b.kaynakUrl),
        child: Container(
          constraints: const BoxConstraints(minHeight: 48),
          margin: const EdgeInsets.symmetric(horizontal: 14),
          decoration: BoxDecoration(
            border: Border(top: BorderSide(color: r.cizgi)),
          ),
          child: Row(
            children: [
              Expanded(child: Text(b.kurum, style: const TextStyle(fontSize: 14))),
              const SizedBox(width: 8),
              Text(b.tarih, style: TextStyle(fontSize: 12, color: r.soluk)),
              const SizedBox(width: 12),
              ConstrainedBox(
                constraints: const BoxConstraints(minWidth: 62),
                child: Text(
                  '${grup.onEk}${beklentiSayisi(b.deger)}',
                  textAlign: TextAlign.right,
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ),
      );
}
