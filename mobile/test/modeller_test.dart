import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/models/models.dart';

import 'yardimci.dart';

void main() {
  test('Saglik', () {
    final s = Saglik.fromJson(fixture('health'));
    expect(s.durum, 'ok');
    expect(s.veritabani, 'ok');
    expect(s.surum, '1.0.0');
    expect(s.zaman.isUtc, true);
  });

  test('FiyatYaniti / FiyatNoktasi', () {
    final f = FiyatYaniti.fromJson(fixture('fiyat'));
    expect(f.urun, 'XAUTRY');
    expect(f.gun, 30);
    expect(f.guncelDegil, false);
    expect(f.sonGuncelleme, isNotNull);
    expect(f.seri, isNotEmpty);
    expect(f.seri.first.tarih, '2026-11-04');
    expect(f.seri.first.gramAltin, closeTo(6539.11, 0.01));
    expect(f.seri.first.onsUsd, 4073.0);
    expect(f.seri.first.usdTry, 49.936);
  });

  test('HaberListesi gerçek çıktı (boş) ve örnek içerik', () {
    expect(HaberListesi.fromJson(fixture('haberler')).ogeler, isEmpty);
    final l = HaberListesi.fromJson(fixture('haberler_ornek'));
    expect(l.ogeler.length, 3);
    final h = l.ogeler.first;
    expect(h.aktor!.kod, 'fed');
    expect(h.aktor!.kategori, 'kurum');
    expect(h.olayTuru!.ustTur, 'para_politikasi_gevsek');
    expect(h.olayId, 274);
    expect(h.duyguEtiketi, 'pozitif');
    expect(h.duyguSkoru, 0.62);
    expect(h.onemli, true);
    final g = l.ogeler[1];
    expect(g.aktor, isNull);
    expect(g.olayTuru, isNull);
    expect(g.olayId, isNull);
    expect(g.etkiYorumu, isNull);
    expect(g.ozet, isNull);
  });

  test('GuncelTahmin / Tahmin / KanalAciklama / MotorSonucu / OlayOzet', () {
    final t = GuncelTahmin.fromJson(fixture('tahmin_guncel'));
    expect(t.urun, 'XAUTRY');
    expect(t.guncelDegil, false);
    expect(t.yasalUyari, 'Bu içerik yatırım tavsiyesi değildir.');
    expect(t.tahminler.length, 2);
    final h1 = t.ufuk(1)!;
    expect(h1.id, 1);
    expect(h1.yon, 'belirsiz');
    expect(h1.yonOlasiligi, closeTo(0.5334, 1e-4));
    expect(h1.altSinir, closeTo(-0.0235, 1e-4));
    expect(h1.tipikGetiri, closeTo(0.00172, 1e-5));
    expect(h1.ustSinir, closeTo(0.02985, 1e-5));
    expect(h1.hedefTarih, '2026-12-16');
    expect(h1.safModeliGecti, false);
    expect(h1.modelSurumu, 'v1-xgboost-volq');
    expect(h1.veriDurumu, {'guncellik': 'ok'});
    expect(h1.benzerOlaylar, isEmpty);
    expect(h1.ornekSayisi, isNull);
    expect(h1.kanalAciklama!.baskinKanal, 'ons');
    expect(h1.kanalAciklama!.pencereGun, 1);
    expect(h1.kanalAciklama!.toplam,
        closeTo(h1.kanalAciklama!.onsKatkisi + h1.kanalAciklama!.kurKatkisi, 1e-9));
    expect(t.ufuk(5)!.hedefTarih, '2026-12-22');
    expect(t.sonOlay!.id, 274);
    expect(t.sonOlay!.tur.kod, 'finansal_stres');
    expect(t.sonOlay!.aktor, isNull);
    final m = t.istatistik(1)!;
    expect(m.yeterliVeri, true);
    expect(m.ornekSayisi, 54);
    expect(m.kullanilanTur, 'finansal_stres');
    expect(m.ustTurKullanildi, false);
    expect(m.yonOrani, closeTo(0.537, 1e-3));
    expect(t.istatistik(5)!.ufukGun, 5);
  });

  test('IsabetKarnesi (degerlendirilen = 0) ve IsabetOgesi', () {
    final k = IsabetKarnesi.fromJson(fixture('tahmin_isabet'));
    expect(k.ufukGun, 1);
    expect(k.istenen, 30);
    expect(k.degerlendirilen, 0);
    expect(k.isabetOrani, isNull);
    expect(k.aralikKapsamaOrani, isNull);
    expect(k.ogeler, isEmpty);
    final o = IsabetOgesi.fromJson({
      'tarih': '2026-12-01', 'hedef_tarih': '2026-12-02', 'ufuk_gun': 1,
      'yon_olasiligi': 0.6, 'tahmin_yon': 'yukari', 'gerceklesen_getiri': 0.01,
      'gerceklesen_yon': 'yukari', 'isabetli': true, 'aralik_icinde': true,
    });
    expect(o.isabetli, true);
    expect(o.aralikIcinde, true);
  });

  test('OlayDetay', () {
    final o = OlayDetay.fromJson(fixture('olay_274'));
    expect(o.id, 274);
    expect(o.tur.ad, 'Finansal Stres');
    expect(o.aktor, isNull);
    expect(o.etkiliTarih, '2026-12-11');
    expect(o.olayZamani!.isUtc, true);
    expect(o.onayDurumu, 'otomatik');
    expect(o.kaynak, 'yfinance');
    expect(o.kaynakUrl, startsWith('https://'));
    expect(o.motor.length, 2);
    expect(o.benzerOlaylar.length, 3);
    expect(o.benzerOlaylar.first.olayId, 273);
    expect(o.benzerOlaylar.first.getiri1g, closeTo(-0.0243, 1e-4));
    expect(o.benzerOlaylar.first.getiri5g, closeTo(0.00804, 1e-5));
    expect(o.yasalUyari, 'Bu içerik yatırım tavsiyesi değildir.');
  });

  test('TakvimListesi / TakvimOgesi', () {
    final t = TakvimListesi.fromJson(fixture('takvim'));
    expect(t.ogeler.length, 6);
    expect(t.ogeler[0].tip, 'veri_aciklamasi');
    expect(t.ogeler[0].aktor, isNull);
    expect(t.ogeler[2].tip, 'toplanti');
    expect(t.ogeler[2].aktor!.kod, 'tcmb');
    expect(t.ogeler[2].zaman, isNotNull);
    expect(t.ogeler[2].kaynakUrl, startsWith('https://'));
  });

  test('Hata, Cihaz, CihazKayit', () {
    final h = Hata.fromJson({'hata': 'olay bulunamadı', 'ayrinti': null});
    expect(h.hata, 'olay bulunamadı');
    expect(h.ayrinti, isNull);
    expect(Hata.fromJson({'hata': 'x', 'ayrinti': [1]}).ayrinti, [1]);
    final c = Cihaz.fromJson({
      'bildirim_belirteci': 'x' * 20, 'platform': 'android',
      'kayit_t': '2026-12-16T10:00:00Z',
    });
    expect(c.platform, 'android');
    expect(const CihazKayit(bildirimBelirteci: 'abc').toJson(),
        {'bildirim_belirteci': 'abc', 'platform': 'android'});
  });
}
