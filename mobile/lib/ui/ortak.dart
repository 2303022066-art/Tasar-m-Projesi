import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../config.dart';
import '../data/repository.dart';
import '../util/format.dart';

/// Sabit yasal uyarı: kaydırmayla kaybolmaz (ekranın altına sabitlenir).
class YasalUyariSeridi extends StatelessWidget {
  const YasalUyariSeridi({super.key});

  @override
  Widget build(BuildContext context) {
    final renk = Theme.of(context).colorScheme;
    return Semantics(
      container: true,
      label: yasalUyariMetni,
      child: Container(
        width: double.infinity,
        color: renk.secondaryContainer,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        child: ExcludeSemantics(
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.info_outline, size: 16, color: renk.onSecondaryContainer),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  yasalUyariMetni,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: renk.onSecondaryContainer,
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class GuncelDegilChip extends StatelessWidget {
  const GuncelDegilChip({super.key});

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'Veriler güncel değil',
      child: const Chip(
        avatar: Icon(Icons.schedule, size: 18),
        label: Text('güncel değil'),
        visualDensity: VisualDensity.compact,
      ),
    );
  }
}

class CevrimdisiBandi extends StatelessWidget {
  const CevrimdisiBandi({super.key, required this.kayitZamani});
  final DateTime? kayitZamani;

  @override
  Widget build(BuildContext context) {
    final saat = kayitZamani == null ? '-' : kayitSaati(kayitZamani!);
    final renk = Theme.of(context).colorScheme;
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: renk.tertiaryContainer,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Icon(Icons.cloud_off, size: 18, color: renk.onTertiaryContainer),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Çevrimdışı: son kayıtlı veriler gösteriliyor (saat $saat)',
              style: TextStyle(color: renk.onTertiaryContainer),
            ),
          ),
        ],
      ),
    );
  }
}

/// Yükleniyor göstergesi; > 5 sn sürerse sunucunun uyanıyor olabileceğini söyler.
class YukleniyorGostergesi extends StatefulWidget {
  const YukleniyorGostergesi({super.key});

  @override
  State<YukleniyorGostergesi> createState() => _YukleniyorState();
}

class _YukleniyorState extends State<YukleniyorGostergesi> {
  Timer? _zamanlayici;
  bool _uyanmaMesaji = false;

  @override
  void initState() {
    super.initState();
    _zamanlayici = Timer(uyanmaIpucuSuresi, () {
      if (mounted) setState(() => _uyanmaMesaji = true);
    });
  }

  @override
  void dispose() {
    _zamanlayici?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 48),
      child: Column(
        children: [
          const CircularProgressIndicator(semanticsLabel: 'Yükleniyor'),
          if (_uyanmaMesaji) ...[
            const SizedBox(height: 16),
            const Text(
              'Sunucu uyanıyor olabilir, bu bir dakika sürebilir…',
              textAlign: TextAlign.center,
            ),
          ],
        ],
      ),
    );
  }
}

class HataKutusu extends StatelessWidget {
  const HataKutusu({super.key, required this.hata, required this.yeniden});
  final Object hata;
  final VoidCallback yeniden;

  @override
  Widget build(BuildContext context) {
    final mesaj = hata is ApiHatasi ? (hata as ApiHatasi).mesaj : 'Beklenmeyen bir hata oluştu.';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 32),
      child: Column(
        children: [
          const Icon(Icons.error_outline, size: 40),
          const SizedBox(height: 12),
          Text(mesaj, textAlign: TextAlign.center),
          const SizedBox(height: 12),
          OutlinedButton(onPressed: yeniden, child: const Text('Yeniden dene')),
        ],
      ),
    );
  }
}

/// Her sekmenin ortak iskeleti: çekerek yenile, yükleniyor/hata/çevrimdışı durumları.
class SonucListesi<T> extends StatelessWidget {
  const SonucListesi({
    super.key,
    required this.deger,
    required this.yenile,
    required this.icerik,
    this.ust = const [],
  });

  final AsyncValue<Sonuc<T>> deger;
  final Future<void> Function() yenile;
  final List<Widget> Function(BuildContext, T) icerik;
  final List<Widget> ust;

  @override
  Widget build(BuildContext context) {
    final List<Widget> govde = deger.when(
      loading: () => [const YukleniyorGostergesi()],
      error: (e, _) => [HataKutusu(hata: e, yeniden: () => yenile())],
      data: (s) => [
        if (s.cevrimdisi) CevrimdisiBandi(kayitZamani: s.kayitZamani),
        ...icerik(context, s.veri),
      ],
    );
    return RefreshIndicator(
      onRefresh: yenile,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        children: [...ust, ...govde],
      ),
    );
  }
}

/// Yön: ikon + metin (renk tek başına anlam taşımaz).
class YonGostergesi extends StatelessWidget {
  const YonGostergesi({super.key, required this.yon, this.olasilik});
  final String yon;
  final double? olasilik;

  @override
  Widget build(BuildContext context) {
    final ikon = switch (yon) {
      'yukari' => Icons.arrow_upward,
      'asagi' => Icons.arrow_downward,
      _ => Icons.swap_vert,
    };
    final metin = yonMetni(yon);
    final tam = olasilik == null ? metin : '$metin (olasılık ${yuzdeOran(olasilik!)})';
    return Semantics(
      label: 'Yön: $tam',
      child: ExcludeSemantics(
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(ikon, size: 28),
            const SizedBox(width: 6),
            Text(
              'Yön: $tam',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ],
        ),
      ),
    );
  }
}
