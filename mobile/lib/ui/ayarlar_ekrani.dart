import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../config.dart';
import '../providers.dart';
import '../renkler.dart';

class AyarlarEkrani extends ConsumerStatefulWidget {
  const AyarlarEkrani({super.key});

  @override
  ConsumerState<AyarlarEkrani> createState() => _AyarlarEkraniState();
}

class _AyarlarEkraniState extends ConsumerState<AyarlarEkrani> {
  bool _bekliyor = false;

  /// Anahtar yalnızca işlem başarılıysa değişir; sunucuya ulaşılamazsa eski hâlinde kalır.
  Future<void> _degistir(Future<bool> Function() islem) async {
    setState(() => _bekliyor = true);
    final tamam = await islem();
    if (!mounted) return;
    setState(() => _bekliyor = false);
    if (!tamam) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Ayar değiştirilemedi. Bağlantını kontrol edip yeniden dene.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = context.renkler;
    final secili = ref.watch(gorunumProvider);
    final servis = ref.watch(bildirimServisiProvider);
    final tercih = ref.watch(tercihlerProvider);
    final acik = servis != null && !_bekliyor;

    Widget dugme(ThemeMode mod, String metin) {
      final buMu = secili == mod;
      return Expanded(
        child: Semantics(
          selected: buMu,
          child: TextButton(
            onPressed: () => ref.read(gorunumProvider.notifier).ayarla(mod),
            style: TextButton.styleFrom(
              backgroundColor: buMu ? sariRenk : Colors.transparent,
              foregroundColor: buMu ? sariUstuYazi : r.yazi,
              minimumSize: const Size.fromHeight(46),
              padding: const EdgeInsets.symmetric(horizontal: 4),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
              textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
            ),
            child: Text(metin, textAlign: TextAlign.center),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Ayarlar')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _baslik(r, 'Görünüm'),
          _kutu(
            r,
            const EdgeInsets.all(4),
            Row(
              children: [
                dugme(ThemeMode.dark, 'Koyu'),
                const SizedBox(width: 4),
                dugme(ThemeMode.light, 'Açık'),
                const SizedBox(width: 4),
                dugme(ThemeMode.system, 'Telefona uy'),
              ],
            ),
          ),
          const SizedBox(height: 24),
          _baslik(r, 'Bildirimler'),
          _kutu(
            r,
            const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (_bekliyor) const LinearProgressIndicator(),
                _anahtar(
                  'Önemli olaylar',
                  'Fed ve TCMB faiz kararları, büyük askeri saldırılar ve geçmişte '
                      'altını belirgin biçimde etkilemiş türden olaylar. Ayda birkaç bildirim.',
                  servis != null && tercih.olayBildirimi,
                  acik ? (v) => _degistir(() => servis.olayBildirimi(v)) : null,
                ),
                Divider(height: 1, color: r.cizgi),
                _anahtar(
                  'Günlük özet',
                  'Yeni tahmin çıktığında beklenen fiyat aralığı. '
                      'Sabah 06.00–07.00 arasında, günde en çok bir bildirim.',
                  servis != null && tercih.gunlukOzet,
                  acik ? (v) => _degistir(() => servis.gunlukOzet(v)) : null,
                ),
                if (servis == null)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: Text(
                      'Bu sürümde bildirimler kapalı.',
                      style: TextStyle(fontSize: 13, color: r.soluk),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 24),
          _baslik(r, 'Hakkında'),
          _kutu(
            r,
            const EdgeInsets.symmetric(horizontal: 14),
            Column(
              children: [
                _satir(r, 'Sürüm', uygulamaSurumu),
                Divider(height: 1, color: r.cizgi),
                _satir(r, 'Hesap', 'Gerekmez'),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _anahtar(String ad, String aciklama, bool deger, ValueChanged<bool>? degisti) =>
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: Text(ad),
        subtitle: Text(aciklama),
        value: deger,
        onChanged: degisti,
      );

  /// Material (Container değil): anahtarların dokunma efekti kutunun üstünde görünür.
  Widget _kutu(Renkler r, EdgeInsets bosluk, Widget cocuk) => Material(
        color: r.kart,
        borderRadius: BorderRadius.circular(8),
        clipBehavior: Clip.antiAlias,
        child: Padding(padding: bosluk, child: cocuk),
      );

  Widget _baslik(Renkler r, String metin) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Text(
          metin,
          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: r.soluk),
        ),
      );

  Widget _satir(Renkler r, String ad, String deger) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 16),
        child: Row(
          children: [
            Expanded(child: Text(ad, style: const TextStyle(fontSize: 15))),
            Text(deger, style: TextStyle(fontSize: 15, color: r.soluk)),
          ],
        ),
      );
}
