import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/models.dart';
import '../providers.dart';
import '../renkler.dart';
import '../util/format.dart';
import '../util/gruplama.dart';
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
    final suzgec = ref.watch(haberSuzgeciProvider);
    final ayarla = ref.read(haberSuzgeciProvider.notifier);
    return SonucListesi<HaberListesi>(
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
    final r = context.renkler;
    // Duygu modeli yalnızca İngilizce bilir; Türkçe habere verdiği "nötr" bilgi taşımaz.
    final duygu = haber.dil == 'tr' ? '' : duyguMetni(haber.duyguEtiketi);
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
                  maxLines: 5,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 13, height: 1.4, color: r.soluk),
                ),
              ],
              if (etiketler.isNotEmpty) ...[
                const SizedBox(height: 12),
                Wrap(spacing: 6, runSpacing: 6, children: etiketler),
              ],
              if (widget.benzerler.isNotEmpty) ..._benzerler(r),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _benzerler(Renkler r) => [
        const SizedBox(height: 4),
        TextButton.icon(
          onPressed: () => setState(() => _acik = !_acik),
          style: TextButton.styleFrom(padding: EdgeInsets.zero, foregroundColor: r.soluk),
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
                  style: TextStyle(fontSize: 13, height: 1.35, color: r.soluk),
                ),
              ),
            ),
      ];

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