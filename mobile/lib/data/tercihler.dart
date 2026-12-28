import 'package:shared_preferences/shared_preferences.dart';

/// Yalnızca telefonda duran kullanıcı tercihleri; sunucuya gönderilmez.
/// [prefs] null ise (testler) bellekte tutulur.
class Tercihler {
  Tercihler([this._prefs]);
  final SharedPreferences? _prefs;
  final _bellek = <String, Object>{};

  static const _gram = 'tercih:gram';
  static const _olay = 'tercih:olay_bildirimi';
  static const _ozet = 'tercih:gunluk_ozet';

  /// Kullanıcının elindeki gram; girilmediyse null.
  double? get gram => _prefs?.getDouble(_gram) ?? _bellek[_gram] as double?;
  Future<void> gramYaz(double? v) async {
    if (v == null) {
      _bellek.remove(_gram);
      await _prefs?.remove(_gram);
    } else {
      _bellek[_gram] = v;
      await _prefs?.setDouble(_gram, v);
    }
  }

  bool get olayBildirimi => _oku(_olay, true);
  bool get gunlukOzet => _oku(_ozet, false);
  Future<void> olayBildirimiYaz(bool v) => _yaz(_olay, v);
  Future<void> gunlukOzetYaz(bool v) => _yaz(_ozet, v);

  bool _oku(String k, bool varsayilan) =>
      _prefs?.getBool(k) ?? _bellek[k] as bool? ?? varsayilan;

  Future<void> _yaz(String k, bool v) async {
    _bellek[k] = v;
    await _prefs?.setBool(k, v);
  }
}
