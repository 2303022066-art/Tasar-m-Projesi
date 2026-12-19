import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../config.dart';
import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'istatistik.dart';
import 'ortak.dart';

class TahminEkrani extends ConsumerWidget {
  const TahminEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(title: const Text('Tahmin')),
      body: Column(
        children: [
          Expanded(
            child: SonucListesi<GuncelTahmin>(
              deger: ref.watch(guncelTahminProvider),
              yenile: () async {
                ref.invalidate(guncelTahminProvider);
                ref.invalidate(isabetProvider);
                await ref.read(guncelTahminProvider.future);
              },
              icerik: (context, t) => _icerik(context, t),
            ),
          ),
          // Yasal uyarı şeridi ana iskelette (routes.dart › AnaIskelet), burada tekrar yok.
        ],
      ),
    );
  }

  List<Widget> _icerik(BuildContext context, GuncelTahmin t) {
    final saf = t.tahminler.any((x) => x.safModeliGecti == false);
    return [
      if (t.guncelDegil)
        const Align(alignment: Alignment.centerLeft, child: GuncelDegilChip()),
      if (saf) const SafModeliNotu(),
      for (final h in const [1, 5])
        if (t.ufuk(h) != null) TahminKarti(tahmin: t.ufuk(h)!),
      if (t.tahminler.isEmpty) const Text('Henüz tahmin üretilmedi.'),
      if (t.sonGuncelleme != null)
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Text('Son güncelleme: ${tsiTarihSaat(t.sonGuncelleme!)} (TSİ)',
              style: Theme.of(context).textTheme.bodySmall),
        ),
      SonOlayKarti(olay: t.sonOlay, istatistik: t.sonOlayIstatistigi),
      const IsabetKarti(),
    ];
  }
}

class SafModeliNotu extends StatelessWidget {
  const SafModeliNotu({super.key});

  @override
  Widget build(BuildContext context) {
    final renk = Theme.of(context).colorScheme;
    return Card(
      color: renk.tertiaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.info_outline, color: renk.onTertiaryContainer),
            const SizedBox(width: 8),
            Expanded(
              child: Text(safModeliNotu, style: TextStyle(color: renk.onTertiaryContainer)),
            ),
          ],
        ),
      ),
    );
  }
}

class TahminKarti extends StatelessWidget {
  const TahminKarti({super.key, required this.tahmin});
  final Tahmin tahmin;

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final k = tahmin.kanalAciklama;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${tahmin.ufukGun} günlük tahmin (h=${tahmin.ufukGun})', style: tema.titleMedium),
            Text('Hedef tarih: ${tarihGoster(tahmin.hedefTarih)}', style: tema.bodySmall),
            const SizedBox(height: 8),
            YonGostergesi(yon: tahmin.yon, olasilik: tahmin.yonOlasiligi),
            const SizedBox(height: 8),
            Text('Tipik (Q50): ${yuzdeGetiri(tahmin.tipikGetiri)}'),
            Text('Aralık (Q10–Q90): ${yuzdeGetiri(tahmin.altSinir)} ile ${yuzdeGetiri(tahmin.ustSinir)}'),
            if (k != null) ...[
              const SizedBox(height: 8),
              Text(
                'Etki kanalı: ${kanalMetni(k.baskinKanal)} ağırlıklı',
                style: tema.titleSmall,
              ),
              Text(
                'Ons katkısı ${yuzdeGetiri(k.onsKatkisi)}, kur katkısı '
                '${yuzdeGetiri(k.kurKatkisi)} (toplam ${yuzdeGetiri(k.toplam)})',
                style: tema.bodySmall,
              ),
            ],
            const SizedBox(height: 8),
            Text('Benzer olaylar', style: tema.titleSmall),
            BenzerOlayListesi(olaylar: tahmin.benzerOlaylar),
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
      child: InkWell(
        onTap: () => context.push('/olay/${o.id}'),
        child: Padding(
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

  @override
  Widget build(BuildContext context, WidgetRef ref) {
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
            Text('Yön isabeti: ${k.isabetli}/${k.degerlendirilen}'
                '${k.isabetOrani == null ? '' : ' (${yuzdeOran(k.isabetOrani!)})'}'),
            if (k.aralikKapsamaOrani != null)
              Text('Gerçekleşen değerin Q10–Q90 aralığında kalma oranı: ${yuzdeOran(k.aralikKapsamaOrani!)}'),
          ],
        ];
      },
    );
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('İsabet karnesi', style: tema.titleMedium),
            Text('Son 30 tahmin, 1 günlük ufuk', style: tema.bodySmall),
            const SizedBox(height: 8),
            ...govde,
          ],
        ),
      ),
    );
  }
}
