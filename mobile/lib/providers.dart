import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart' show ThemeMode;

import 'bildirim/bildirim_servisi.dart';
import 'data/repository.dart';
import 'data/tercihler.dart';
import 'models/models.dart';

/// main.dart'ta (veya testlerde) override edilir.
final repositoryProvider = Provider<GramRepository>(
  (ref) => throw UnimplementedError('repositoryProvider override edilmedi'),
);

/// main.dart'ta telefonun kalıcı deposuyla override edilir.
final tercihlerProvider = Provider<Tercihler>((ref) => Tercihler());

/// Bildirimler yapılandırılmadıysa null.
final bildirimServisiProvider = Provider<BildirimServisi?>((ref) => null);

/// Yaklaşık bir yıllık işlem günü tek istekte alınır; dönem seçimi telefonda dilimlenir.
/// Böylece dönem değiştirmek beklemez ve çevrimdışı da çalışır.
const int fiyatGunSayisi = 250;

/// Koyu / açık / telefona uy seçimi. Varsayılan koyu.
class Gorunum extends Notifier<ThemeMode> {
  @override
  ThemeMode build() {
    final kayitli = ref.watch(tercihlerProvider).gorunum;
    return ThemeMode.values.firstWhere(
      (m) => m.name == kayitli,
      orElse: () => ThemeMode.dark,
    );
  }

  void ayarla(ThemeMode mod) {
    state = mod;
    ref.read(tercihlerProvider).gorunumYaz(mod.name);
  }
}

final gorunumProvider = NotifierProvider<Gorunum, ThemeMode>(Gorunum.new);

final fiyatProvider = FutureProvider.autoDispose<Sonuc<FiyatYaniti>>(
  (ref) => ref.watch(repositoryProvider).fiyat(gun: fiyatGunSayisi),
);

/// Haber süzgeçleri; önemli ve Türkçe sunucuda, altın telefonda süzülür.
typedef HaberSuzgeci = ({bool onemli, bool turkce, bool altin});

class HaberSuzgeciNotifier extends Notifier<HaberSuzgeci> {
  @override
  HaberSuzgeci build() => (onemli: false, turkce: false, altin: false);
  void onemli(bool v) => state = (onemli: v, turkce: state.turkce, altin: state.altin);
  void turkce(bool v) => state = (onemli: state.onemli, turkce: v, altin: state.altin);
  void altin(bool v) => state = (onemli: state.onemli, turkce: state.turkce, altin: v);
}

final haberSuzgeciProvider =
    NotifierProvider<HaberSuzgeciNotifier, HaberSuzgeci>(HaberSuzgeciNotifier.new);

final haberlerProvider = FutureProvider.autoDispose<Sonuc<HaberListesi>>(
  (ref) {
    final (onemli, turkce) =
        ref.watch(haberSuzgeciProvider.select((s) => (s.onemli, s.turkce)));
    return ref
        .watch(repositoryProvider)
        .haberler(limit: 200, yalnizcaOnemli: onemli, dil: turkce ? 'tr' : null);
  },
);

final guncelTahminProvider = FutureProvider.autoDispose<Sonuc<GuncelTahmin>>(
  (ref) => ref.watch(repositoryProvider).guncelTahmin(),
);

final isabetProvider = FutureProvider.autoDispose<Sonuc<IsabetKarnesi>>(
  (ref) => ref.watch(repositoryProvider).isabet(n: 30, ufuk: 1),
);

final takvimProvider = FutureProvider.autoDispose<Sonuc<TakvimListesi>>(
    (ref) => ref.watch(repositoryProvider).takvim(gun: 60),
);

final olayProvider = FutureProvider.autoDispose.family<Sonuc<OlayDetay>, int>(
  (ref, id) => ref.watch(repositoryProvider).olay(id),
);
