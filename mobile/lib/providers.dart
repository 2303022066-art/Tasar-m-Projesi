import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'data/repository.dart';
import 'models/models.dart';

/// main.dart'ta (veya testlerde) override edilir.
final repositoryProvider = Provider<GramRepository>(
  (ref) => throw UnimplementedError('repositoryProvider override edilmedi'),
);

final fiyatProvider = FutureProvider.autoDispose<Sonuc<FiyatYaniti>>(
  (ref) => ref.watch(repositoryProvider).fiyat(gun: 30),
);

class OnemliFiltresi extends Notifier<bool> {
  @override
  bool build() => false;
  void ayarla(bool v) => state = v;
}

/// "Yalnızca önemli" anahtarı.
final onemliFiltresiProvider =
    NotifierProvider<OnemliFiltresi, bool>(OnemliFiltresi.new);

final haberlerProvider = FutureProvider.autoDispose<Sonuc<HaberListesi>>(
  (ref) => ref
      .watch(repositoryProvider)
      .haberler(limit: 100, yalnizcaOnemli: ref.watch(onemliFiltresiProvider)),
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
