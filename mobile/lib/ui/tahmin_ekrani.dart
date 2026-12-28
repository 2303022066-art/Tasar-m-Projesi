import 'dart:math' as math;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../config.dart';
import '../models/models.dart';
import '../providers.dart';
import '../renkler.dart';
import '../util/format.dart';
import 'istatistik.dart';
import 'ortak.dart';

/// Tahminin dayandığı günün fiyatı: tahmin tarihindeki ya da ondan önceki son değer.
double? _tabanFiyat(FiyatYaniti? f, String tarih) {
  if (f == null) return null;
  double? sonuc;
  for (final p in f.seri) {
    // Tarihler YYYY-AA-GG biçiminde ve sıralı olduğu için metin karşılaştırması yeterli.
    if (p.gramAltin != null && p.tarih.compareTo(tarih) <= 0) sonuc = p.gramAltin;
  }
  return sonuc;
}

class TahminEkrani extends ConsumerStatefulWidget {
  const TahminEkrani({super.key});

  @override
  ConsumerState<TahminEkrani> createState() => _TahminEkraniState();
}

class _TahminEkraniState extends ConsumerState<TahminEkrani> {
  int _ufuk = 1;

  @override
  Widget build(BuildContext context) {
    final FiyatYaniti? fiyat = ref.watch(fiyatProvider).when<FiyatYaniti?>(
          data: (s) => s.veri,
          loading: () => null,
          error: (_, _) => null,
        );
    return Scaffold(
      appBar: AppBar(title: const Text('Altın kaç TL olur?')),
      body: SonucListesi<GuncelTahmin>(
        deger: ref.watch(guncelTahminProvider),
        yenile: () async {
          ref.invalidate(guncelTahminProvider);
          ref.invalidate(isabetProvider);
          ref.invalidate(fiyatProvider);
          await ref.read(guncelTahminProvider.future);
        },
        icerik: (context, t) => _icerik(t, fiyat),
      ),
    );
  }

  List<Widget> _icerik(GuncelTahmin t, FiyatYaniti? fiyat) {
    // İki süre aynı ölçeği kullanır; 5 günün neden daha geniş olduğu görülür.
    var alt = 0.0;
    var ust = 0.0;
    for (final x in t.tahminler) {
      alt = math.min(alt, x.altSinir);
      ust = math.max(ust, x.ustSinir);
    }
    final secili = t.ufuk(_ufuk);
    return [
      if (t.guncelDegil)
        const Align(alignment: Alignment.centerLeft, child: GuncelDegilChip()),
      _sureSecici(t),
      const SizedBox(height: 24),
      if (t.tahminler.isEmpty)
        const Text('Henüz tahmin üretilmedi.')
      else if (secili == null)
        const Text('Bu süre için tahmin yok.')
      else ...[
        TahminOzeti(
          tahmin: secili,
          taban: _tabanFiyat(fiyat, secili.tarih),
          olcekAlt: alt,
          olcekUst: ust,
        ),
        const SizedBox(height: 16),
        const IsabetKarti(),
        const SizedBox(height: 16),
        _Ayrintilar(tahmin: secili, guncel: t),
      ],
      if (t.sonGuncelleme != null)
        Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Text(
            'Son güncelleme: ${tsiTarihSaat(t.sonGuncelleme!)} (TSİ)',
            style: TextStyle(fontSize: 12, color: context.renkler.soluk),
          ),
        ),
    ];
  }

  /// "1 gün sonra" hafta sonu ve akşam yanıltıyordu (pazartesi akşamı bugünü gösteriyordu);
  /// düğmede tahminin gerçek hedef günü yazar.
  String _sureMetni(GuncelTahmin t, int ufuk) {
    final hedef = t.ufuk(ufuk)?.hedefTarih;
    if (hedef == null) return '$ufuk iş günü';
    return bugunMu(hedef) ? 'Bugün, ${gunAy(hedef)}' : tarihKisa(hedef);
  }

  Widget _sureSecici(GuncelTahmin t) => Container(
        padding: const EdgeInsets.all(4),
        decoration: BoxDecoration(
          color: context.renkler.kart,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          children: [
            Expanded(child: _sureDugmesi(1, _sureMetni(t, 1))),
            const SizedBox(width: 4),
            Expanded(child: _sureDugmesi(5, _sureMetni(t, 5))),
          ],
        ),
      );

  Widget _sureDugmesi(int ufuk, String metin) {
    final secili = _ufuk == ufuk;
    return Semantics(
      selected: secili,
      child: TextButton(
        onPressed: () => setState(() => _ufuk = ufuk),
        style: TextButton.styleFrom(
          backgroundColor: secili ? sariRenk : Colors.transparent,
          foregroundColor: secili ? sariUstuYazi : context.renkler.yazi,
          minimumSize: const Size.fromHeight(46),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
        child: Text(metin),
      ),
    );
  }
}

/// Tahminin sade özeti. Fiyat bilinmiyorsa TL yerine yüzde gösterilir.
class TahminOzeti extends StatelessWidget {
  const TahminOzeti({
    super.key,
    required this.tahmin,
    required this.taban,
    required this.olcekAlt,
    required this.olcekUst,
  });
  final Tahmin tahmin;
  final double? taban;
  final double olcekAlt;
  final double olcekUst;

  /// Log getirisini fiyata çevirir: 0.026 ve 6058 TL -> 6218 TL.
  String _deger(double getiri) => taban == null
      ? yuzdeGetiri(getiri)
      : sayi(taban! * math.exp(getiri), basamak: 0);

  String _farkli(double getiri) {
    if (taban == null) return yuzdeGetiri(getiri);
    final fark = (taban! * math.exp(getiri)).round() - taban!.round();
    final isaret = fark < 0 ? '−' : '+';
    return '${_deger(getiri)} TL ($isaret${sayi(fark.abs().toDouble(), basamak: 0)} TL)';
  }

  Color _renk(Renkler r, double getiri) => getiri < 0 ? r.dusus : r.yukselis;

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    final (isaret, yonRengi) = switch (tahmin.yon) {
      'yukari' => ('▲', r.yukselis),
      'asagi' => ('▼', r.dusus),
      _ => ('◆', r.vurgu),
    };
    final gun = tahmin.tarih.split('-');
    final tabanEtiketi = taban == null || gun.length != 3
        ? 'Başlangıç'
        : '${gun[2]}.${gun[1]} fiyatı: ${sayi(taban!, basamak: 0)} TL';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '${tarihUzun(tahmin.hedefTarih)} için beklenen aralık',
          style: TextStyle(fontSize: 14, color: r.soluk),
        ),
        const SizedBox(height: 6),
        FittedBox(
          fit: BoxFit.scaleDown,
          alignment: Alignment.centerLeft,
          child: Text(
            '${_deger(tahmin.altSinir)} – ${_deger(tahmin.ustSinir)}${taban == null ? '' : ' TL'}',
            style: const TextStyle(fontSize: 34, fontWeight: FontWeight.w700),
          ),
        ),
        const SizedBox(height: 6),
        const Text(
          'Model, fiyatın yaklaşık 10 seferin 8’inde bu aralıkta kalmasını bekliyor.',
          style: TextStyle(fontSize: 15, height: 1.45),
        ),
        const SizedBox(height: 22),
        AralikCubugu(
          alt: tahmin.altSinir,
          ust: tahmin.ustSinir,
          olcekAlt: olcekAlt,
          olcekUst: olcekUst,
          etiket: tabanEtiketi,
        ),
        const SizedBox(height: 22),
        _satir(r, 'En olası', '${_deger(tahmin.tipikGetiri)}${taban == null ? '' : ' TL'}', r.yazi),
        _satir(r, 'Düşerse', _farkli(tahmin.altSinir), _renk(r, tahmin.altSinir)),
        _satir(r, 'Yükselirse', _farkli(tahmin.ustSinir), _renk(r, tahmin.ustSinir)),
        _satir(
          r,
          'Yön',
          '$isaret ${yonMetni(tahmin.yon)}, yükseliş ${yuzdeOran(tahmin.yonOlasiligi)}',
          yonRengi,
        ),
        if (tahmin.safModeliGecti == false)
          Padding(
            padding: EdgeInsets.only(top: 14),
            child: Text(
              'Yön zayıf bir bilgidir: model geçmişte “her gün yükselir” demekten '
              'daha iyi bilemedi. Aralığa bak.',
              style: TextStyle(fontSize: 13, height: 1.45, color: r.soluk),
            ),
          ),
      ],
    );
  }

  Widget _satir(Renkler r, String baslik, String deger, Color renk) => Container(
        padding: const EdgeInsets.symmetric(vertical: 14),
        decoration: BoxDecoration(
          border: Border(top: BorderSide(color: r.cizgi)),
        ),
        child: Row(
          children: [
            Text(baslik, style: const TextStyle(fontSize: 15)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                deger,
                textAlign: TextAlign.right,
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: renk),
              ),
            ),
          ],
        ),
      );
}

/// Beklenen aralık: başlangıç fiyatının altı kırmızı, üstü yeşil, başlangıç beyaz çizgi.
class AralikCubugu extends StatelessWidget {
  const AralikCubugu({
    super.key,
    required this.alt,
    required this.ust,
    required this.olcekAlt,
    required this.olcekUst,
    required this.etiket,
  });
  final double alt;
  final double ust;
  final double olcekAlt;
  final double olcekUst;
  final String etiket;

  @override
  Widget build(BuildContext context) {
    final pay = (olcekUst - olcekAlt) * 0.08;
    final bas = olcekAlt - pay;
    final genislik = olcekUst + pay - bas;
    final sifir = genislik <= 0 ? 0.5 : (0 - bas) / genislik;
    return Column(
      children: [
        // Sayılar satırlarda yazılı olduğu için çubuk ekran okuyucuda atlanır.
        ExcludeSemantics(
          child: SizedBox(
            height: 26,
            width: double.infinity,
            child: CustomPaint(painter: _AralikCizici(alt, ust, bas, genislik, context.renkler)),
          ),
        ),
        const SizedBox(height: 6),
        Align(
          alignment: FractionalOffset(sifir, 0),
          child: Text(
            etiket,
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }
}

class _AralikCizici extends CustomPainter {
  const _AralikCizici(this.alt, this.ust, this.bas, this.genislik, this.r);
  final double alt;
  final double ust;
  final double bas;
  final double genislik;
  final Renkler r;

  @override
  void paint(Canvas canvas, Size size) {
    if (genislik <= 0) return;
    double x(double v) => (v - bas) / genislik * size.width;
    const kalinlik = 14.0;
    final y = (size.height - kalinlik) / 2;

    void serit(double sol, double sag, Color renk) {
      if (sag <= sol) return;
      canvas.drawRect(
        Rect.fromLTRB(sol, y, sag, y + kalinlik),
        Paint()..color = renk,
      );
    }

    serit(0, size.width, r.cizgi);
    serit(x(alt), x(math.min(ust, 0.0)), r.dusus);
    serit(x(math.max(alt, 0.0)), x(ust), r.yukselis);
    canvas.drawRect(
      Rect.fromLTWH(x(0) - 1.5, 0, 3, size.height),
      Paint()..color = r.yazi,
    );
  }

  @override
  bool shouldRepaint(_AralikCizici eski) =>
      eski.alt != alt ||
      eski.ust != ust ||
      eski.bas != bas ||
      eski.genislik != genislik ||
      eski.r != r;
}

/// Teknik bilgiler: isteyen açar, istemeyen görmez.
class _Ayrintilar extends StatelessWidget {
  const _Ayrintilar({required this.tahmin, required this.guncel});
  final Tahmin tahmin;
  final GuncelTahmin guncel;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final k = tahmin.kanalAciklama;
    final r = context.renkler;
    return Container(
      decoration: BoxDecoration(
        border: Border(
          top: BorderSide(color: r.cizgi),
          bottom: BorderSide(color: r.cizgi),
        ),
      ),
      child: Material(
        type: MaterialType.transparency,
        child: ExpansionTile(
          title: const Text(
            'Neden böyle? Ayrıntılar',
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          ),
          shape: const Border(),
          collapsedShape: const Border(),
          tilePadding: EdgeInsets.zero,
          childrenPadding: const EdgeInsets.only(bottom: 16),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${tahmin.ufukGun} günlük tahmin (h=${tahmin.ufukGun})', style: tema.titleSmall),
            const SizedBox(height: 4),
            Text(
              'Aralık (Q10–Q90): ${yuzdeGetiri(tahmin.altSinir)} ile ${yuzdeGetiri(tahmin.ustSinir)}',
            ),
            Text('Tipik (Q50): ${yuzdeGetiri(tahmin.tipikGetiri)}'),
            if (k != null) ...[
              const SizedBox(height: 14),
              Text(
                'Etki kanalı: ${kanalMetni(k.baskinKanal)} ağırlıklı',
                style: tema.titleSmall,
              ),
              Text(
                'Ons katkısı ${yuzdeGetiri(k.onsKatkisi)}, kur katkısı '
                '${yuzdeGetiri(k.kurKatkisi)} (toplam ${yuzdeGetiri(k.toplam)})',
              ),
            ],
            const SizedBox(height: 14),
            Text('Benzer olaylar', style: tema.titleSmall),
            BenzerOlayListesi(olaylar: tahmin.benzerOlaylar),
            if (tahmin.safModeliGecti == false) ...[
              const SizedBox(height: 14),
              Text(
                safModeliNotu,
                style: TextStyle(fontSize: 13, height: 1.45, color: r.soluk),
              ),
            ],
            const SizedBox(height: 14),
            SonOlayKarti(olay: guncel.sonOlay, istatistik: guncel.sonOlayIstatistigi),
          ],
        ),
      ),
    );
  }
}

class SonOlayKarti extends StatelessWidget {
  const SonOlayKarti({super.key, required this.olay, required this.istatistik});
  final OlayOzet? olay;
  final List<MotorSonucu> istatistik;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final o = olay;
    if (o == null) return const SizedBox.shrink();
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: InkWell(
        onTap: () => context.push('/olay/${o.id}'),
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Son olay', style: tema.titleMedium),
              const SizedBox(height: 4),
              Wrap(spacing: 6, children: [
                Chip(label: Text(o.tur.ad), visualDensity: VisualDensity.compact),
                if (o.aktor != null)
                  Chip(label: Text(o.aktor!.ad), visualDensity: VisualDensity.compact),
              ]),
              Text(o.baslik, style: tema.titleSmall),
              Text(tarihGoster(o.tarih), style: tema.bodySmall),
              if (o.etkiYorumu != null) Text(o.etkiYorumu!),
              const SizedBox(height: 8),
              Text('Geçmiş benzer olay istatistiği', style: tema.titleSmall),
              if (istatistik.isEmpty)
                const Text('Yeterli geçmiş veri yok')
              else
                for (final m in istatistik) MotorSonucuKutusu(sonuc: m),
            ],
          ),
        ),
      ),
    );
  }
}

class IsabetKarti extends ConsumerWidget {
  const IsabetKarti({super.key});

  Widget _sonuc(Renkler r, String baslik, int tutan, int toplam) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$toplam tahminde $tutan',
            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
          ),
          Text(baslik, style: TextStyle(fontSize: 13, color: r.soluk)),
        ],
      );

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final r = context.renkler;
    final tema = Theme.of(context).textTheme;
    final deger = ref.watch(isabetProvider);
    final List<Widget> govde = deger.when(
      loading: () => [const Padding(padding: EdgeInsets.all(8), child: LinearProgressIndicator())],
      error: (e, _) => [const Text('İsabet karnesi şu an alınamadı.')],
      data: (s) {
        final k = s.veri;
        return [
          if (s.cevrimdisi) const Text('(Kayıtlı veri)'),
          if (k.degerlendirilen == 0)
            const Text('Henüz değerlendirilmiş tahmin yok')
          else ...[
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (k.aralikKapsamaOrani != null)
                  Expanded(
                    child: _sonuc(
                      r,
                      'Fiyat aralıkta kaldı',
                      (k.aralikKapsamaOrani! * k.degerlendirilen).round(),
                      k.degerlendirilen,
                    ),
                  ),
                Expanded(child: _sonuc(r, 'Yön doğru çıktı', k.isabetli, k.degerlendirilen)),
              ],
            ),
          ],
        ];
      },
    );
    return Card(
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Şimdiye kadar ne kadar tuttu?', style: tema.titleMedium),
            Text('Sonucu belli olan son 1 günlük tahminler', style: tema.bodySmall),
            const SizedBox(height: 8),
            ...govde,
          ],
        ),
      ),
    );
  }
}