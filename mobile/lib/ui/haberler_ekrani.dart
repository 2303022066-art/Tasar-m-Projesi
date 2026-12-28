import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/models.dart';
import '../providers.dart';
import '../renkler.dart';
import '../util/format.dart';
import 'beklentiler.dart';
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

class HaberlerEkrani extends StatefulWidget {
  const HaberlerEkrani({super.key});

  @override
  State<HaberlerEkrani> createState() => _HaberlerEkraniState();
}

class _HaberlerEkraniState extends State<HaberlerEkrani> {
  bool _beklentiler = false;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Haberler')),
      body: Column(
        children: [
          Container(
            margin: const EdgeInsets.fromLTRB(16, 4, 16, 0),
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: context.renkler.kart,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              children: [
                Expanded(child: _dugme('Son haberler', false)),
                const SizedBox(width: 4),
                Expanded(child: _dugme('Beklentiler', true)),
              ],
            ),
          ),
          Expanded(
            child: _beklentiler ? const BeklentilerListesi() : const _HaberAkisi(),
          ),
        ],
      ),
    );
  }

  Widget _dugme(String metin, bool beklentiler) {
    final secili = _beklentiler == beklentiler;
    return Semantics(
      selected: secili,
      child: TextButton(
        onPressed: () => setState(() => _beklentiler = beklentiler),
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

class _HaberAkisi extends ConsumerWidget {
  const _HaberAkisi();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final onemli = ref.watch(onemliFiltresiProvider);
    return SonucListesi<HaberListesi>(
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
    final r = context.renkler;
    final duygu = duyguMetni(haber.duyguEtiketi);
    final etiketler = <Widget>[
      if (haber.onemli)
        _Etiket(metin: 'Önemli', renk: r.vurgu, ikon: Icons.priority_high),
      if (duygu.isNotEmpty)
        _Etiket(
          metin: duygu,
          renk: _duyguRengi(r, haber.duyguEtiketi),
          ikon: _duyguIkonu(haber.duyguEtiketi),
        ),
      if (haber.aktor != null)
        _Etiket(metin: haber.aktor!.ad, renk: r.yazi, ikon: Icons.account_balance),
      if (haber.olayTuru != null) _Etiket(metin: haber.olayTuru!.ad, renk: r.yazi),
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
                style: TextStyle(fontSize: 12, color: r.soluk),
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
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 13, height: 1.4, color: r.soluk),
                ),
              ],
              if (etiketler.isNotEmpty) ...[
                const SizedBox(height: 12),
                Wrap(spacing: 6, runSpacing: 6, children: etiketler),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Color _duyguRengi(Renkler r, String? e) => switch (e) {
        'pozitif' => r.yukselis,
        'negatif' => r.dusus,
        _ => r.soluk,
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
    final r = context.renkler;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
      decoration: BoxDecoration(
        color: r.cizgi,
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