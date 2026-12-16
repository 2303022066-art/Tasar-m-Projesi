import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import 'ortak.dart';

Future<void> disBaglantiAc(String? url) async {
  final uri = url == null ? null : Uri.tryParse(url);
  if (uri == null) return;
  await launchUrl(uri, mode: LaunchMode.externalApplication);
}

class HaberlerEkrani extends ConsumerWidget {
  const HaberlerEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final onemli = ref.watch(onemliFiltresiProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Haberler')),
      body: SonucListesi<HaberListesi>(
        deger: ref.watch(haberlerProvider),
        yenile: () async {
          ref.invalidate(haberlerProvider);
          await ref.read(haberlerProvider.future);
        },
        ust: [
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Yalnızca önemli'),
            value: onemli,
            onChanged: (v) => ref.read(onemliFiltresiProvider.notifier).ayarla(v),
          ),
        ],
        icerik: (context, liste) => liste.ogeler.isEmpty
            ? [const Padding(padding: EdgeInsets.all(24), child: Text('Gösterilecek haber yok.'))]
            : [for (final h in liste.ogeler) HaberKarti(haber: h)],
      ),
    );
  }
}

class HaberKarti extends StatelessWidget {
  const HaberKarti({super.key, required this.haber});
  final Haber haber;

  void _ac(BuildContext context) {
    if (haber.olayId != null) {
      context.push('/olay/${haber.olayId}');
    } else {
      disBaglantiAc(haber.url);
    }
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context).textTheme;
    final duygu = duyguMetni(haber.duyguEtiketi);
    return Card(
      child: InkWell(
        onTap: () => _ac(context),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                spacing: 6,
                runSpacing: 0,
                children: [
                  if (haber.aktor != null)
                    Chip(
                      avatar: const Icon(Icons.account_balance, size: 16),
                      label: Text(haber.aktor!.ad),
                      visualDensity: VisualDensity.compact,
                    ),
                  if (haber.olayTuru != null)
                    Chip(
                      label: Text(haber.olayTuru!.ad),
                      visualDensity: VisualDensity.compact,
                    ),
                  if (duygu.isNotEmpty)
                    Chip(
                      avatar: Icon(_duyguIkonu(haber.duyguEtiketi), size: 16),
                      label: Text(duygu),
                      visualDensity: VisualDensity.compact,
                    ),
                  if (haber.onemli)
                    const Chip(
                      avatar: Icon(Icons.priority_high, size: 16),
                      label: Text('Önemli'),
                      visualDensity: VisualDensity.compact,
                    ),
                ],
              ),
              const SizedBox(height: 6),
              Text(haber.baslik, style: tema.titleSmall),
              if (haber.etkiYorumu != null) ...[
                const SizedBox(height: 4),
                Text(haber.etkiYorumu!, style: tema.bodySmall, maxLines: 3, overflow: TextOverflow.ellipsis),
              ],
              const SizedBox(height: 6),
              Text(
                '${haber.kaynak} · ${tsiTarihSaat(haber.yayinZamani)}',
                style: tema.labelSmall,
              ),
            ],
          ),
        ),
      ),
    );
  }

  IconData _duyguIkonu(String? e) => switch (e) {
        'pozitif' => Icons.add_circle_outline,
        'negatif' => Icons.remove_circle_outline,
        _ => Icons.radio_button_unchecked,
      };
}
