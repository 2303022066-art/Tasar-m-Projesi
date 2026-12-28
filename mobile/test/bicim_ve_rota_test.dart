import 'package:flutter_test/flutter_test.dart';
import 'package:gram_altin/routes.dart';
import 'package:gram_altin/util/format.dart';

void main() {
  group('yüzde biçimi', () {
    test('log getirisi -> yüzde, Türkçe virgül', () {
      expect(yuzdeGetiri(0.0123), '%1,23');
      expect(yuzdeGetiri(0.0), '%0,00');
      expect(yuzdeGetiri(0.12345), '%12,35');
    });
    test('negatif işaret', () {
      expect(yuzdeGetiri(-0.0235), '%-2,35');
      expect(yuzdeGetiri(-0.000001), '%0,00');
    });
    test('oran tam yüzde', () => expect(yuzdeOran(0.5334), '%53'));
    test('sayı biçimi', () {
      expect(sayi(6539.1138), '6.539,11');
      expect(sayi(49.936, basamak: 4), '49,9360');
      expect(sayi(-1234567.891), '-1.234.567,89');
    });
    test('miktar okuma', () {
      expect(miktarOku('2,5'), 2.5);
      expect(miktarOku('2.5'), 2.5);
      expect(miktarOku('1.000'), 1000);
      expect(miktarOku('1.250,5'), 1250.5);
      expect(miktarOku('0.500'), 0.5);
      for (final m in ['', ',', '0', '1,2,3']) {
        expect(miktarOku(m), isNull, reason: m);
      }
    });
    test('TSİ', () {
      expect(tsiTarihSaat(DateTime.utc(2026, 12, 16, 19, 12)), '16.12.2026 22:12');
    });
  });

  group('bildirimdenRota', () {
    test('olay', () {
      expect(bildirimdenRota({'tur': 'olay', 'olay_id': '123'}), '/olay/123');
      expect(bildirimdenRota({'tur': 'olay', 'olay_id': 7}), '/olay/7');
    });
    test('tahmin', () => expect(bildirimdenRota({'tur': 'tahmin'}), '/tahmin'));
    test('geçersiz yük ana sekmeye düşer', () {
      expect(bildirimdenRota({'tur': 'olay'}), '/fiyat');
      expect(bildirimdenRota({'tur': 'olay', 'olay_id': 'abc'}), '/fiyat');
      expect(bildirimdenRota({}), '/fiyat');
    });
  });

  test('derin bağlantı', () {
    expect(derinBaglantidanRota('gramaltin://olay/123'), '/olay/123');
    expect(derinBaglantidanRota('gramaltin://tahmin'), '/tahmin');
    expect(derinBaglantidanRota('gramaltin://olay/x'), isNull);
    expect(derinBaglantidanRota('https://example.com/olay/1'), isNull);
  });
}
