import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../app.dart';
import '../models/models.dart';
import '../providers.dart';
import '../util/format.dart';
import '../util/gruplama.dart';
import 'ayarlar_ekrani.dart';
import 'ortak.dart';

Future<void> disBaglantiAc(String? url) async {
  final uri = url == null ? null : Uri.tryParse(url);
  if (uri == null) return;
  await launchUrl(uri, mode: LaunchMode.externalApplication);
}

/// GDELT binlerce siteyi tarar; kaynak olarak "gdelt" yerine haberin sitesi gösterilir.
String _kaynakAdi(Haber haber) {
  if (haber.kaynak != 'gdelt') return haber.kaynak;
  final site = Uri.tryParse(haber.url ?? '')?.host ?? '';
  if (site.isEmpty) return haber.kaynak;
  return site.startsWith('www.') ? site.substring(4) : site;
}

class HaberlerEkrani extends ConsumerWidget {
  const HaberlerEkrani({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final suzgec = ref.watch(haberSuzgeciProvider);
    final ayarla = ref.read(haberSuzgeciProvider.notifier);
    return Scaffold(
      appBar: AppBar(title: const Text('Haberler'), actions: const [AyarlarDugmesi()]),
      body: SonucListesi<HaberListesi>(
        deger: ref.watch(haberlerProvider),
        yenile: () async {
          ref.invalidate(haberlerProvider);
          await ref.read(haberlerProvider.future);
        },
        ust: [
          Wrap(
            spacing: 8,
            children: [
              _suzgec('Yalnızca önemli', suzgec.onemli, ayarla.onemli),
              _suzgec('Türkçe', suzgec.turkce, ayarla.turkce),
              _suzgec('Altın', suzgec.altin, ayarla.altin),
            ],
          ),
          const SizedBox(height: 10),
        ],
        icerik: (context, liste) {
          final gruplar = haberleriGrupla([
            for (final h in liste.ogeler)
              if (!suzgec.altin || altinHaberiMi(h)) h,
          ]);
          if (gruplar.isEmpty) {
            return [
              const Padding(padding: EdgeInsets.all(24), child: Text('Gösterilecek haber yok.')),
            ];
          }
          return [
            for (final g in gruplar)
              HaberKarti(key: ValueKey(g.ana.id), haber: g.ana, benzerler: g.digerleri),
          ];
        },
      ),
    );
  }
}

Widget _suzgec(String ad, bool secili, void Function(bool) degistir) => FilterChip(
      label: Text(ad),
      selected: secili,
      onSelected: degistir,
    );

class HaberKarti extends StatefulWidget {
  const HaberKarti({super.key, required this.haber, this.benzerler = const []});
  final Haber haber;

  /// Aynı gelişmenin başka sitelerdeki haberleri; dokununca açılır.
  final List<Haber> benzerler;

  @override
  State<HaberKarti> createState() => _HaberKartiState();
}

class _HaberKartiState extends State<HaberKarti> {
  bool _acik = false;

  Haber get haber => widget.haber;

  void _ac(BuildContext context) {
    if (haber.olayId != null) {
      context.push('/olay/${haber.olayId}');
    } else {
      disBaglantiAc(haber.url);
    }
  }

  @override
  Widget build(BuildContext context) {
    // Duygu modeli yalnızca İngilizce bilir; Türkçe habere verdiği "nötr" bilgi taşımaz.
    final duygu = haber.dil == 'tr' ? '' : duyguMetni(haber.duyguEtiketi);
    final etiketler = <Widget>[
      if (haber.onemli)
        const _Etiket(metin: 'Önemli', renk: sariRenk, ikon: Icons.priority_high),
      if (duygu.isNotEmpty)
        _Etiket(
          metin: duygu,
          renk: _duyguRengi(haber.duyguEtiketi),
          ikon: _duyguIkonu(haber.duyguEtiketi),
        ),
      if (haber.aktor != null)
        _Etiket(metin: haber.aktor!.ad, renk: yaziRengi, ikon: Icons.account_balance),
      if (haber.olayTuru != null) _Etiket(metin: haber.olayTuru!.ad, renk: yaziRengi),
    ];
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: InkWell(
        onTap: () => _ac(context),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${_kaynakAdi(haber)} · ${tsiTarihSaat(haber.yayinZamani)}',
                style: const TextStyle(fontSize: 12, color: solukYaziRengi),
              ),
              const SizedBox(height: 6),
              Text(
                haber.baslik,
                style: const TextStyle(
                  fontSize: 16,
                  height: 1.35,
                  fontWeight: FontWeight.w600,
                ),
              ),
              if (haber.etkiYorumu != null) ...[
                const SizedBox(height: 6),
                Text(
                  haber.etkiYorumu!,
                  maxLines: 5,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 13, height: 1.4, color: solukYaziRengi),
                ),
              ],
              if (etiketler.isNotEmpty) ...[
                const SizedBox(height: 12),
                Wrap(spacing: 6, runSpacing: 6, children: etiketler),
              ],
              if (widget.benzerler.isNotEmpty) ..._benzerler(),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _benzerler() => [
        const SizedBox(height: 4),
        TextButton.icon(
          onPressed: () => setState(() => _acik = !_acik),
          style: TextButton.styleFrom(padding: EdgeInsets.zero, foregroundColor: solukYaziRengi),
          icon: Icon(_acik ? Icons.expand_less : Icons.expand_more, size: 18),
          label: Text('${widget.benzerler.length} benzer haber'),
        ),
        if (_acik)
          for (final b in widget.benzerler)
            InkWell(
              onTap: () => disBaglantiAc(b.url),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text(
                  '${_kaynakAdi(b)}: ${b.baslik}',
                  style: const TextStyle(fontSize: 13, height: 1.35, color: solukYaziRengi),
                ),
              ),
            ),
      ];

  Color _duyguRengi(String? e) => switch (e) {
        'pozitif' => yukselisRengi,
        'negatif' => dususRengi,
        _ => solukYaziRengi,
      };

  IconData _duyguIkonu(String? e) => switch (e) {
        'pozitif' => Icons.add_circle_outline,
        'negatif' => Icons.remove_circle_outline,
        _ => Icons.radio_button_unchecked,
      };
}

/// Küçük bilgi etiketi (önem, duygu, kurum, olay türü).
class _Etiket extends StatelessWidget {
  const _Etiket({required this.metin, required this.renk, this.ikon});
  final String metin;
  final Color renk;
  final IconData? ikon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
      decoration: BoxDecoration(
        color: cizgiRengi,
        borderRadius: BorderRadius.circular(4),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (ikon != null) ...[
            Icon(ikon, size: 14, color: renk),
            const SizedBox(width: 5),
          ],
          Flexible(
            child: Text(
              metin,
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: renk),
            ),
          ),
        ],
      ),
    );
  }
}