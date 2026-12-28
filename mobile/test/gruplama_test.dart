import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/models/models.dart';
import 'package:gram_altin/ui/fiyat_ekrani.dart';
import 'package:gram_altin/util/format.dart';
import 'package:gram_altin/util/gruplama.dart';

Haber _h(int id, String baslik, {bool onemli = false, int? olay}) => Haber(
      id: id,
      kaynak: 'gdelt',
      baslik: baslik,
      yayinZamani: DateTime.utc(2026, 12, 28),
      onemli: onemli,
      olayId: olay,
    );

void main() {
  // Başlıklar 28.12.2026 tarihli canlı listeden.
  test('aynı gelişmenin haberleri tek grupta, farklı haberler ayrı', () {
    final g = haberleriGrupla([
      _h(1, "Trump calls Federal Reserve the US's 'biggest, most dangerous enemy'"),
      _h(2, "Trump calls Fed America's 'biggest and most dangerous enemy' over China and Russia as he demands lower rates"),
      _h(3, "Trump condemns the Federal Reserve as the United States' 'most dangerous enemy'"),
      _h(4, 'Gold falls below \$3,600, heads for worst year since 2013'),
      _h(5, 'Gold prices drop below \$3,600, heading for worst year since 2013'),
      _h(6, 'US bank earnings fall from five-year high, St. Louis Fed says'),
      _h(7, 'Gram altın güne değer kaybederek başladı'),
      _h(8, 'Ons altın değer kaybetmeye devam etti'),
      _h(9, 'Trump could hike tariffs on Canadian vehicles and auto parts Jan. 1'),
    ]);
    expect([for (final x in g) x.ana.id], [1, 4, 6, 7, 8, 9]);
    expect([for (final x in g.first.digerleri) x.id], [2, 3]);
  });

  test('ortak site adı ilgisiz haberleri birleştirmez', () {
    const site = 'Güncel Haberler, Son Dakika Haberleri, Turktime Haber Portalı';
    final g = haberleriGrupla([
      _h(1, "Trump: Ülkemizin en büyük ve en tehlikeli düşmanı Fed'dir – $site"),
      _h(2, 'Gümüş ve altın yükseldi mi, düştü mü? – $site'),
    ]);
    expect(g, hasLength(2));
  });

  test('önemli haber öne geçer; farklı olaylar birleşmez', () {
    const b = 'Trump announces new tariffs on Canada auto imports';
    final g = haberleriGrupla([_h(1, b), _h(2, '$b today', onemli: true, olay: 5)]);
    expect(g.single.ana.id, 2);
    expect(g.single.digerleri.single.id, 1);
    expect(haberleriGrupla([_h(1, b, olay: 4), _h(2, b, olay: 5)]), hasLength(2));
  });

  test('altın süzgeci', () {
    for (final b in ['Gram altın düştü', 'ALTIN rekor kırdı', 'Gold slips', 'Bullion steady']) {
      expect(altinHaberiMi(_h(1, b)), isTrue, reason: b);
    }
    for (final b in ['Golden State wins', 'Fed holds rates', 'Goldman Sachs raises target']) {
      expect(altinHaberiMi(_h(1, b)), isFalse, reason: b);
    }
  });

  test('grafik dokunma metni ve kısa tarihler', () {
    final p = FiyatNoktasi.fromJson({'tarih': '2026-12-04', 'gram_altin': 6180.121921998454});
    expect(GramGrafigi.dokunmaMetni(p), '4 Aralık: 6.180 TL');
    expect(tarihKisa('2026-12-28'), '28 Ara Pzt');
    expect(bugunMu('2026-12-28', simdi: DateTime.utc(2026, 12, 27, 21, 30)), isTrue); // TSİ 00.30
    expect(bugunMu('2026-12-28', simdi: DateTime.utc(2026, 12, 28, 21, 30)), isFalse);
  });
}
