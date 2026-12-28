import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'haberler_ekrani.dart' show disBaglantiAc;
import 'istatistik.dart';
import 'ortak.dart';

class OlayEkrani extends ConsumerWidget {
  const OlayEkrani({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Olay ayrıntısı'),
        leading: BackButton(
          onPressed: () => context.canPop() ? context.pop() : context.go('/fiyat'),
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: SonucListesi<OlayDetay>(
              deger: ref.watch(olayProvider(id)),
              yenile: () async {
                ref.invalidate(olayProvider(id));
                await ref.read(olayProvider(id).future);
              },
              icerik: (context, o) => _icerik(context, o),
            ),
          ),
          const SafeArea(top: false, child: YasalUyariSeridi()),
        ],
      ),
    );
  }

  List<Widget> _icerik(BuildContext context, OlayDetay o) {
    final tema = Theme.of(context).textTheme;
    return [
      Text(o.baslik, style: tema.titleLarge),
      const SizedBox(height: 8),
      Wrap(spacing: 6, children: [
        Chip(label: Text(o.tur.ad), visualDensity: VisualDensity.compact),
        if (o.aktor != null)
          Chip(label: Text(o.aktor!.ad), visualDensity: VisualDensity.compact),
      ]),
      Text('Tarih: ${tarihGoster(o.tarih)}'),
      if (o.etkiYorumu != null) ...[
        const SizedBox(height: 8),
        Text(o.etkiYorumu!),
      ],
      const SizedBox(height: 16),
      Text('Geçmiş benzer olay motoru', style: tema.titleMedium),
      if (o.motor.isEmpty)
        const Text('Yeterli geçmiş veri yok')
      else
        for (final m in o.motor) MotorSonucuKutusu(sonuc: m),
      const SizedBox(height: 16),
      Text('Benzer olaylar', style: tema.titleMedium),
      BenzerOlayListesi(olaylar: o.benzerOlaylar),
      const SizedBox(height: 16),
      Text('Kaynak: ${o.kaynak}', style: tema.bodySmall),
      if (o.kaynakUrl != null)
        TextButton.icon(
          onPressed: () => disBaglantiAc(o.kaynakUrl),
          icon: const Icon(Icons.open_in_new, size: 18),
          label: const Text('Kaynağı aç'),
        ),
    ];
  }
}
