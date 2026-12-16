import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/app.dart';
import 'package:gram_altin/data/repository.dart';
import 'package:gram_altin/models/models.dart';

import 'yardimci.dart';

class _YavasDepo extends SahteDepo {
  final tamamlayici = Completer<Sonuc<FiyatYaniti>>();
  @override
  Future<Sonuc<FiyatYaniti>> fiyat({int gun = 30}) => tamamlayici.future;
}

void main() {
  testWidgets('5 sn sonra "sunucu uyanıyor" mesajı çıkar', (t) async {
    final depo = _YavasDepo();
    await t.pumpWidget(uygulama(depo));
    await t.pump(const Duration(seconds: 1));
    expect(find.textContaining('Sunucu uyanıyor olabilir'), findsNothing);
    await t.pump(const Duration(seconds: 5));
    expect(find.text('Sunucu uyanıyor olabilir, bu bir dakika sürebilir…'), findsOneWidget);
    depo.tamamlayici.complete(Sonuc(FiyatYaniti.fromJson(fixture('fiyat'))));
    await t.pumpAndSettle();
  });

  testWidgets('API_URL boşsa yapılandırma hatası ekranı', (t) async {
    await t.pumpWidget(const YapilandirmaHatasiEkrani());
    expect(find.text('Yapılandırma hatası'), findsOneWidget);
  });
}
