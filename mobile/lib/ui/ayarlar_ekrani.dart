import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../app.dart';
import '../providers.dart';
import 'ortak.dart';

/// Sekmelerin sağ üstündeki ayarlar düğmesi.
class AyarlarDugmesi extends StatelessWidget {
  const AyarlarDugmesi({super.key});

  @override
  Widget build(BuildContext context) => IconButton(
        icon: const Icon(Icons.settings_outlined),
        tooltip: 'Ayarlar',
        onPressed: () => context.push('/ayarlar'),
      );
}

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
    final servis = ref.watch(bildirimServisiProvider);
    final tercih = ref.watch(tercihlerProvider);
    final acik = servis != null && !_bekliyor;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Ayarlar'),
        leading: BackButton(
          onPressed: () => context.canPop() ? context.pop() : context.go('/fiyat'),
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text('Bildirimler', style: TextStyle(fontSize: 13, color: solukYaziRengi)),
                if (_bekliyor) const LinearProgressIndicator(),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Önemli olaylar'),
                  subtitle: const Text('Fed ve TCMB faiz kararları ile geçmişte altını belirgin '
                      'biçimde etkilemiş türden olaylar. Ayda bir iki bildirim.'),
                  value: servis != null && tercih.olayBildirimi,
                  onChanged: acik ? (v) => _degistir(() => servis.olayBildirimi(v)) : null,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Günlük özet'),
                  subtitle: const Text('Yeni tahmin çıktığında beklenen fiyat aralığı. '
                      'Sabah 06.00–07.00 arasında, günde en çok bir bildirim.'),
                  value: servis != null && tercih.gunlukOzet,
                  onChanged: acik ? (v) => _degistir(() => servis.gunlukOzet(v)) : null,
                ),
                if (servis == null)
                  const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: Text(
                      'Bu sürümde bildirimler kapalı.',
                      style: TextStyle(fontSize: 13, color: solukYaziRengi),
                    ),
                  ),
              ],
            ),
          ),
          const SafeArea(top: false, child: YasalUyariSeridi()),
        ],
      ),
    );
  }
}
