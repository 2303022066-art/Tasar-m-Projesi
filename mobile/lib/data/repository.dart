import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../models/models.dart';

/// API'nin Hata {hata, ayrinti} yanıtı veya ağ/sunucu sorunu.
class ApiHatasi implements Exception {
  const ApiHatasi(this.mesaj, {this.durumKodu});
  final String mesaj;
  final int? durumKodu;

  /// 4xx (429 hariç) kalıcı sayılır; önbelleğe düşülmez.
  bool get kalici =>
      durumKodu != null && durumKodu! >= 400 && durumKodu! < 500 && durumKodu != 429;

  @override
  String toString() => mesaj;
}

/// Bir uç noktanın sonucu; çevrimdışıysa önbellekten gelmiştir.
class Sonuc<T> {
  const Sonuc(this.veri, {this.cevrimdisi = false, this.kayitZamani});
  final T veri;
  final bool cevrimdisi;
  final DateTime? kayitZamani;
}

abstract class GramRepository {
  Future<Sonuc<FiyatYaniti>> fiyat({int gun = 30});
  Future<Sonuc<HaberListesi>> haberler({int limit = 50, bool yalnizcaOnemli = false, String? dil});
  Future<Sonuc<GuncelTahmin>> guncelTahmin();
  Future<Sonuc<IsabetKarnesi>> isabet({int n = 30, int ufuk = 1});
  Future<Sonuc<TakvimListesi>> takvim({int gun = 30});
  Future<Sonuc<OlayDetay>> olay(int id);

  /// FCM belirtecini POST /devices ile kaydeder (200/201 başarı).
  Future<Sonuc<void>> cihazKaydet(String belirtec);

  /// Olay bildirimlerini kapatır: DELETE /devices/{belirteç} (kayıt yoksa da başarı).
  Future<void> cihazSil(String belirtec);
}

class ApiGramRepository implements GramRepository {
  ApiGramRepository({
    required String baseUrl,
    required SharedPreferences prefs,
    http.Client? client,
    this.zamanAsimi = const Duration(seconds: 90),
  })  : _base = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl,
        // ignore: prefer_initializing_formals
        _prefs = prefs,
        _client = client ?? http.Client();

  final String _base;
  final SharedPreferences _prefs;
  final http.Client _client;
  final Duration zamanAsimi;

  static String onbellekAnahtari(String yol, Map<String, String> sorgu) {
    final k = sorgu.keys.toList()..sort();
    final q = k.map((e) => '$e=${sorgu[e]}').join('&');
    return 'onbellek:$yol${q.isEmpty ? '' : '?$q'}';
  }

  Future<Sonuc<T>> _getir<T>(
    String yol,
    Map<String, String> sorgu,
    T Function(Map<String, dynamic>) coz,
  ) async {
    final anahtar = onbellekAnahtari(yol, sorgu);
    try {
      final uri = Uri.parse('$_base$yol').replace(queryParameters: sorgu.isEmpty ? null : sorgu);
      final yanit = await _client.get(uri, headers: {'Accept': 'application/json'}).timeout(zamanAsimi);
      final govde = utf8.decode(yanit.bodyBytes);
      if (yanit.statusCode != 200) {
        String mesaj = 'Sunucu hatası (${yanit.statusCode})';
        try {
          mesaj = Hata.fromJson(jsonDecode(govde) as Map<String, dynamic>).hata;
        } catch (_) {}
        throw ApiHatasi(mesaj, durumKodu: yanit.statusCode);
      }
      final veri = coz(jsonDecode(govde) as Map<String, dynamic>);
      await _prefs.setString(
        anahtar,
        jsonEncode({'t': DateTime.now().toUtc().toIso8601String(), 'v': govde}),
      );
      return Sonuc(veri);
    } catch (e) {
      if (e is ApiHatasi && e.kalici) rethrow;
      final onbellek = _prefs.getString(anahtar);
      if (onbellek != null) {
        try {
          final m = jsonDecode(onbellek) as Map<String, dynamic>;
          return Sonuc(
            coz(jsonDecode(m['v'] as String) as Map<String, dynamic>),
            cevrimdisi: true,
            kayitZamani: DateTime.parse(m['t'] as String),
          );
        } catch (_) {/* bozuk önbellek: asıl hatayı bildir */}
      }
      if (e is ApiHatasi) rethrow;
      if (e is TimeoutException) {
        throw const ApiHatasi('Sunucu zamanında yanıt vermedi. Lütfen tekrar deneyin.');
      }
      throw const ApiHatasi('Sunucuya ulaşılamıyor. Bağlantınızı kontrol edin.');
    }
  }

  @override
  Future<Sonuc<FiyatYaniti>> fiyat({int gun = 30}) =>
      _getir('/fiyat', {'gun': '$gun'}, FiyatYaniti.fromJson);

  @override
  Future<Sonuc<HaberListesi>> haberler({int limit = 50, bool yalnizcaOnemli = false, String? dil}) => _getir(
        '/haberler',
        {'limit': '$limit', if (yalnizcaOnemli) 'yalnizca_onemli': 'true', 'dil': ?dil},
        HaberListesi.fromJson,
      );

  @override
  Future<Sonuc<GuncelTahmin>> guncelTahmin() =>
      _getir('/tahmin/guncel', {}, GuncelTahmin.fromJson);

  @override
  Future<Sonuc<IsabetKarnesi>> isabet({int n = 30, int ufuk = 1}) =>
      _getir('/tahmin/isabet', {'n': '$n', 'ufuk': '$ufuk'}, IsabetKarnesi.fromJson);

  @override
  Future<Sonuc<TakvimListesi>> takvim({int gun = 30}) =>
      _getir('/takvim', {'gun': '$gun'}, TakvimListesi.fromJson);

  @override
  Future<Sonuc<OlayDetay>> olay(int id) => _getir('/olaylar/$id', {}, OlayDetay.fromJson);

  @override
  Future<Sonuc<void>> cihazKaydet(String belirtec) async {
    try {
      final yanit = await _client
          .post(
            Uri.parse('$_base/devices'),
            headers: {'Accept': 'application/json', 'Content-Type': 'application/json'},
            body: jsonEncode({'bildirim_belirteci': belirtec, 'platform': 'android'}),
          )
          .timeout(zamanAsimi);
      if (yanit.statusCode == 200 || yanit.statusCode == 201) return const Sonuc(null);
      String mesaj = 'Sunucu hatası (${yanit.statusCode})';
      try {
        mesaj = Hata.fromJson(jsonDecode(utf8.decode(yanit.bodyBytes)) as Map<String, dynamic>).hata;
      } catch (_) {}
      throw ApiHatasi(mesaj, durumKodu: yanit.statusCode);
    } on ApiHatasi {
      rethrow;
    } on TimeoutException {
      throw const ApiHatasi('Sunucu zamanında yanıt vermedi. Lütfen tekrar deneyin.');
    } catch (_) {
      throw const ApiHatasi('Sunucuya ulaşılamıyor. Bağlantınızı kontrol edin.');
    }
  }

  @override
  Future<void> cihazSil(String belirtec) async {
    try {
      final yanit = await _client
          .delete(Uri.parse('$_base/devices/${Uri.encodeComponent(belirtec)}'))
          .timeout(zamanAsimi);
      if (yanit.statusCode != 204) {
        throw ApiHatasi('Sunucu hatası (${yanit.statusCode})', durumKodu: yanit.statusCode);
      }
    } on ApiHatasi {
      rethrow;
    } catch (_) {
      throw const ApiHatasi('Sunucuya ulaşılamıyor. Bağlantınızı kontrol edin.');
    }
  }
}
