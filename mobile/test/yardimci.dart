import 'dart:convert';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:gram_altin/app.dart';
import 'package:gram_altin/data/repository.dart';
import 'package:gram_altin/models/models.dart';
import 'package:gram_altin/providers.dart';
import 'package:gram_altin/routes.dart';
import 'package:material_ui/material_ui.dart';

String fixtureMetni(String ad) => File('test/fixtures/$ad.json').readAsStringSync();

Map<String, dynamic> fixture(String ad) =>
    jsonDecode(fixtureMetni(ad)) as Map<String, dynamic>;

/// Gerçek API çıktısından (test/fixtures) beslenen sahte depo.
class SahteDepo implements GramRepository {
  SahteDepo({
    Map<String, dynamic>? tahmin,
    Map<String, dynamic>? fiyatJson,
    Map<String, dynamic>? haberJson,
    Map<String, dynamic>? isabetJson,
  })  : _tahmin = tahmin ?? fixture('tahmin_guncel'),
        _fiyat = fiyatJson ?? fixture('fiyat'),
        _haber = haberJson ?? fixture('haberler_ornek'),
        _isabet = isabetJson ?? fixture('tahmin_isabet');

  final Map<String, dynamic> _tahmin, _fiyat, _haber, _isabet;
  String? istenenDil;

  @override
  Future<Sonuc<FiyatYaniti>> fiyat({int gun = 30}) async =>
      Sonuc(FiyatYaniti.fromJson(_fiyat));
  @override
  Future<Sonuc<HaberListesi>> haberler({int limit = 50, bool yalnizcaOnemli = false, String? dil}) async {
    istenenDil = dil;
    return Sonuc(HaberListesi.fromJson(_haber));
  }

  @override
  Future<Sonuc<GuncelTahmin>> guncelTahmin() async =>
      Sonuc(GuncelTahmin.fromJson(_tahmin));
  @override
  Future<Sonuc<IsabetKarnesi>> isabet({int n = 30, int ufuk = 1}) async =>
      Sonuc(IsabetKarnesi.fromJson(_isabet));
  @override
  Future<Sonuc<TakvimListesi>> takvim({int gun = 30}) async =>
      Sonuc(TakvimListesi.fromJson(fixture('takvim')));
  @override
  Future<Sonuc<OlayDetay>> olay(int id) async =>
      Sonuc(OlayDetay.fromJson(fixture('olay_274')));
  @override
  Future<Sonuc<void>> cihazKaydet(String belirtec) async => const Sonuc(null);
  @override
  Future<void> cihazSil(String belirtec) async {}
}

Widget uygulama(GramRepository depo, {String baslangic = '/fiyat'}) {
  return ProviderScope(
    retry: (_, _) => null,
    overrides: [repositoryProvider.overrideWithValue(depo)],
    child: GramAltinUygulamasi(router: yonlendiriciOlustur(baslangic: baslangic)),
  );
}

