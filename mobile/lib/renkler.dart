import 'package:material_ui/material_ui.dart';

/// Seçili düğmelerin dolgu rengi; koyu ve açık görünümde aynıdır.
const Color sariRenk = Color(0xFFF0B90B);

/// Sarı dolgunun üstündeki yazı.
const Color sariUstuYazi = Color(0xFF0B0E11);

/// Uygulamanın renk takımı. Ekranlar sabit renk yerine `context.renkler` kullanır;
/// böylece koyu ve açık görünüm aynı koddan çıkar.
class Renkler {
  const Renkler._({
    required this.zemin,
    required this.kart,
    required this.cizgi,
    required this.yazi,
    required this.soluk,
    required this.vurgu,
    required this.yukselis,
    required this.dusus,
  });

  final Color zemin;
  final Color kart;
  final Color cizgi;
  final Color yazi;
  final Color soluk;

  /// Sarı yazı, simge ve çizgiler. Açık zeminde okunması için koyu altın rengidir.
  final Color vurgu;
  final Color yukselis;
  final Color dusus;

  static const koyu = Renkler._(
    zemin: Color(0xFF0B0E11),
    kart: Color(0xFF181A20),
    cizgi: Color(0xFF2B3139),
    yazi: Color(0xFFEAECEF),
    soluk: Color(0xFF9AA4B1),
    vurgu: sariRenk,
    yukselis: Color(0xFF0ECB81),
    dusus: Color(0xFFF6465D),
  );

  static const acik = Renkler._(
    zemin: Color(0xFFF3F5F7),
    kart: Color(0xFFFFFFFF),
    cizgi: Color(0xFFD9DEE4),
    yazi: Color(0xFF16191E),
    soluk: Color(0xFF59626E),
    vurgu: Color(0xFF7D5C00),
    yukselis: Color(0xFF08784C),
    dusus: Color(0xFFC42B42),
  );
}

extension RenklerBaglami on BuildContext {
  Renkler get renkler =>
      Theme.of(this).brightness == Brightness.dark ? Renkler.koyu : Renkler.acik;
}

ThemeData temaOlustur(Brightness parlaklik) {
  final koyu = parlaklik == Brightness.dark;
  final r = koyu ? Renkler.koyu : Renkler.acik;
  return ThemeData(
    colorScheme: ColorScheme(
      brightness: parlaklik,
      primary: r.vurgu,
      onPrimary: koyu ? sariUstuYazi : Colors.white,
      secondary: r.vurgu,
      onSecondary: koyu ? sariUstuYazi : Colors.white,
      secondaryContainer: r.cizgi,
      onSecondaryContainer: koyu ? r.vurgu : r.yazi,
      tertiaryContainer: r.kart,
      onTertiaryContainer: r.yazi,
      error: r.dusus,
      onError: koyu ? sariUstuYazi : Colors.white,
      surface: r.zemin,
      onSurface: r.yazi,
      onSurfaceVariant: r.soluk,
      surfaceContainerLow: r.kart,
      surfaceContainer: r.kart,
      surfaceContainerHighest: r.cizgi,
      outline: r.soluk,
      outlineVariant: r.cizgi,
      surfaceTint: Colors.transparent,
    ),
    useMaterial3: true,
  );
}
