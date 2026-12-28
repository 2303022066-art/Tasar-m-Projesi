// Türkçe sayı/tarih biçimleri (ondalık virgül, binlik nokta; saat dilimi TSİ = UTC+3).

String _sabitOndalik(double v, int basamak) => v.toStringAsFixed(basamak);

/// 6539.1138 -> "6.539,11"
String sayi(double v, {int basamak = 2}) {
  final s = _sabitOndalik(v.abs(), basamak);
  final parcalar = s.split('.');
  final tam = parcalar[0];
  final grup = StringBuffer();
  for (var i = 0; i < tam.length; i++) {
    if (i > 0 && (tam.length - i) % 3 == 0) grup.write('.');
    grup.write(tam[i]);
  }
  final negatif = v < 0 && double.parse(s) != 0;
  final govde = parcalar.length > 1 ? '$grup,${parcalar[1]}' : grup.toString();
  return negatif ? '-$govde' : govde;
}

/// Kullanıcının yazdığı miktar: "2,5" ve "2.5" -> 2.5; "1.000" -> 1000; geçersiz ya da 0 -> null.
double? miktarOku(String metin) {
  var m = metin.trim();
  if (m.contains(',') || RegExp(r'^[1-9]\d{0,2}(\.\d{3})+$').hasMatch(m)) m = m.replaceAll('.', '');
  final v = double.tryParse(m.replaceAll(',', '.'));
  return v != null && v > 0 ? v : null;
}

/// Log getirisini yüzde olarak gösterir: 0.0123 -> "%1,23", -0.0235 -> "%-2,35".
String yuzdeGetiri(double logGetiri) => '%${sayi(logGetiri * 100)}';

/// Olasılık/oran (0-1) tam yüzde: 0.533 -> "%53".
String yuzdeOran(double oran) => '%${sayi(oran * 100, basamak: 0)}';

String _iki(int n) => n.toString().padLeft(2, '0');

DateTime tsi(DateTime t) => t.toUtc().add(const Duration(hours: 3));

/// "16.12.2026 22:12" (TSİ)
String tsiTarihSaat(DateTime t) {
  final x = tsi(t);
  return '${_iki(x.day)}.${_iki(x.month)}.${x.year} ${_iki(x.hour)}:${_iki(x.minute)}';
}

String saatDakika(DateTime t) {
  final x = tsi(t);
  return '${_iki(x.hour)}:${_iki(x.minute)}';
}

/// "2026-12-11" -> "11.12.2026"
String tarihGoster(String iso) {
  final p = iso.split('-');
  if (p.length != 3) return iso;
  return '${p[2]}.${p[1]}.${p[0]}';
}

const _aylar = [
  'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran',
  'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık',
];
const _gunler = [
  'Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar',
];

/// "2027-01-08" -> "8 Ocak 2027 Cuma"
String tarihUzun(String iso) {
  final d = DateTime.tryParse(iso);
  if (d == null) return iso;
  return '${d.day} ${_aylar[d.month - 1]} ${d.year} ${_gunler[d.weekday - 1]}';
}

/// "2026-12-25" -> "25 Aralık"
String gunAy(String iso) {
  final d = DateTime.tryParse(iso);
  return d == null ? iso : '${d.day} ${_aylar[d.month - 1]}';
}

/// "2026-12-28" -> "28 Ara Pzt"
String tarihKisa(String iso) {
  const gunler = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];
  final d = DateTime.tryParse(iso);
  return d == null ? iso : '${d.day} ${ayKisa(d.month)} ${gunler[d.weekday - 1]}';
}

/// 12 -> "Ara"
String ayKisa(int ay) => _aylar[ay - 1].substring(0, 3);

/// Tarih TSİ'ye göre bugün mü?
bool bugunMu(String iso, {DateTime? simdi}) {
  final d = DateTime.tryParse(iso);
  final s = tsi(simdi ?? DateTime.now());
  return d != null && d.year == s.year && d.month == s.month && d.day == s.day;
}

/// Çevrimdışı bandındaki saat: bugünse "HH:mm", değilse "dd.MM HH:mm" (TSİ).
String kayitSaati(DateTime kayit, {DateTime? simdi}) {
  final k = tsi(kayit);
  final s = tsi(simdi ?? DateTime.now());
  if (k.year == s.year && k.month == s.month && k.day == s.day) {
    return saatDakika(kayit);
  }
  return '${_iki(k.day)}.${_iki(k.month)} ${saatDakika(kayit)}';
}

String yonMetni(String yon) => switch (yon) {
      'yukari' => 'Yukarı',
      'asagi' => 'Aşağı',
      _ => 'Belirsiz',
    };

String duyguMetni(String? etiket) => switch (etiket) {
      'pozitif' => 'Pozitif',
      'negatif' => 'Negatif',
      'notr' => 'Nötr',
      _ => '',
    };

String kanalMetni(String? kanal) => switch (kanal) {
      'ons' => 'ons altın fiyatı',
      'kur' => 'dolar/TL kuru',
      'karma' => 'ons altın ve dolar/TL',
      _ => '-',
    };
