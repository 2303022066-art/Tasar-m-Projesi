// backend/openapi.yaml şemalarının birebir Dart karşılıkları (alan adları Türkçe).
// Tüm getiriler doğal log getirisidir (0.006 ≈ +%0,6).

double? _d(Object? v) => v == null ? null : (v as num).toDouble();
int? _i(Object? v) => v == null ? null : (v as num).toInt();
DateTime? _t(Object? v) => v == null ? null : DateTime.parse(v as String);

T? _opt<T>(Object? v, T Function(Map<String, dynamic>) f) =>
    v == null ? null : f(v as Map<String, dynamic>);

List<T> _liste<T>(Object? v, T Function(Map<String, dynamic>) f) =>
    v == null
        ? <T>[]
        : (v as List<dynamic>).map((e) => f(e as Map<String, dynamic>)).toList();

/// Şema: Hata
class Hata {
  const Hata({required this.hata, this.ayrinti});
  final String hata;
  final Object? ayrinti;

  factory Hata.fromJson(Map<String, dynamic> j) =>
      Hata(hata: j['hata'] as String, ayrinti: j['ayrinti']);
}

/// Şema: Saglik
class Saglik {
  const Saglik({
    required this.durum,
    required this.veritabani,
    required this.zaman,
    required this.surum,
  });
  final String durum;
  final String veritabani;
  final DateTime zaman;
  final String surum;

  factory Saglik.fromJson(Map<String, dynamic> j) => Saglik(
        durum: j['durum'] as String,
        veritabani: j['veritabani'] as String,
        zaman: DateTime.parse(j['zaman'] as String),
        surum: j['surum'] as String,
      );
}

/// Şema: FiyatNoktasi
class FiyatNoktasi {
  const FiyatNoktasi({
    required this.tarih,
    this.gramAltin,
    this.onsUsd,
    this.usdTry,
  });
  final String tarih; // YYYY-MM-DD
  final double? gramAltin;
  final double? onsUsd;
  final double? usdTry;

  factory FiyatNoktasi.fromJson(Map<String, dynamic> j) => FiyatNoktasi(
        tarih: j['tarih'] as String,
        gramAltin: _d(j['gram_altin']),
        onsUsd: _d(j['ons_usd']),
        usdTry: _d(j['usd_try']),
      );
}

/// Şema: FiyatYaniti
class FiyatYaniti {
  const FiyatYaniti({
    required this.urun,
    required this.gun,
    required this.sonGuncelleme,
    required this.guncelDegil,
    required this.seri,
  });
  final String urun;
  final int gun;
  final DateTime? sonGuncelleme;
  final bool guncelDegil;
  final List<FiyatNoktasi> seri;

  factory FiyatYaniti.fromJson(Map<String, dynamic> j) => FiyatYaniti(
        urun: j['urun'] as String,
        gun: _i(j['gun'])!,
        sonGuncelleme: _t(j['son_guncelleme']),
        guncelDegil: j['guncel_degil'] as bool,
        seri: _liste(j['seri'], FiyatNoktasi.fromJson),
      );
}

/// Şema: AktorOzet
class AktorOzet {
  const AktorOzet({required this.kod, required this.ad, required this.kategori});
  final String kod;
  final String ad;
  final String kategori; // kurum | kisi

  factory AktorOzet.fromJson(Map<String, dynamic> j) => AktorOzet(
        kod: j['kod'] as String,
        ad: j['ad'] as String,
        kategori: j['kategori'] as String,
      );
}

/// Şema: OlayTuruOzet
class OlayTuruOzet {
  const OlayTuruOzet({
    required this.kod,
    required this.ad,
    required this.ustTur,
    required this.eylemYonu,
  });
  final String kod;
  final String ad;
  final String ustTur;
  final String eylemYonu;

  factory OlayTuruOzet.fromJson(Map<String, dynamic> j) => OlayTuruOzet(
        kod: j['kod'] as String,
        ad: j['ad'] as String,
        ustTur: j['ust_tur'] as String,
        eylemYonu: j['eylem_yonu'] as String,
      );
}

/// Şema: Haber
class Haber {
  const Haber({
    required this.id,
    required this.kaynak,
    required this.baslik,
    required this.yayinZamani,
    required this.onemli,
    this.ozet,
    this.url,
    this.dil,
    this.duyguSkoru,
    this.duyguEtiketi,
    this.aktor,
    this.olayTuru,
    this.olayId,
    this.etkiYorumu,
  });
  final int id;
  final String kaynak;
  final String baslik;
  final String? ozet;
  final String? url;
  final String? dil; // tr | en
  final DateTime yayinZamani;
  final double? duyguSkoru;
  final String? duyguEtiketi; // pozitif | negatif | notr
  final AktorOzet? aktor;
  final OlayTuruOzet? olayTuru;
  final int? olayId;
  final String? etkiYorumu;
  final bool onemli;

  factory Haber.fromJson(Map<String, dynamic> j) => Haber(
        id: _i(j['id'])!,
        kaynak: j['kaynak'] as String,
        baslik: j['baslik'] as String,
        ozet: j['ozet'] as String?,
        url: j['url'] as String?,
        dil: j['dil'] as String?,
        yayinZamani: DateTime.parse(j['yayin_zamani'] as String),
        duyguSkoru: _d(j['duygu_skoru']),
        duyguEtiketi: j['duygu_etiketi'] as String?,
        aktor: _opt(j['aktor'], AktorOzet.fromJson),
        olayTuru: _opt(j['olay_turu'], OlayTuruOzet.fromJson),
        olayId: _i(j['olay_id']),
        etkiYorumu: j['etki_yorumu'] as String?,
        onemli: j['onemli'] as bool,
      );
}

/// Şema: HaberListesi
class HaberListesi {
  const HaberListesi({required this.ogeler});
  final List<Haber> ogeler;

  factory HaberListesi.fromJson(Map<String, dynamic> j) =>
      HaberListesi(ogeler: _liste(j['ogeler'], Haber.fromJson));
}

/// Şema: KanalAciklama (toplam = ons_katkisi + kur_katkisi)
class KanalAciklama {
  const KanalAciklama({
    required this.pencereGun,
    required this.onsKatkisi,
    required this.kurKatkisi,
    required this.toplam,
    this.baskinKanal,
  });
  final int pencereGun;
  final double onsKatkisi;
  final double kurKatkisi;
  final double toplam;
  final String? baskinKanal; // ons | kur | karma

  factory KanalAciklama.fromJson(Map<String, dynamic> j) => KanalAciklama(
        pencereGun: _i(j['pencere_gun'])!,
        onsKatkisi: _d(j['ons_katkisi'])!,
        kurKatkisi: _d(j['kur_katkisi'])!,
        toplam: _d(j['toplam'])!,
        baskinKanal: j['baskin_kanal'] as String?,
      );
}

/// Şema: BenzerOlay
class BenzerOlay {
  const BenzerOlay({
    required this.tarih,
    required this.baslik,
    this.olayId,
    this.getiri1g,
    this.getiri5g,
  });
  final int? olayId;
  final String tarih;
  final String baslik;
  final double? getiri1g;
  final double? getiri5g;

  factory BenzerOlay.fromJson(Map<String, dynamic> j) => BenzerOlay(
        olayId: _i(j['olay_id']),
        tarih: j['tarih'] as String,
        baslik: j['baslik'] as String,
        getiri1g: _d(j['getiri_1g']),
        getiri5g: _d(j['getiri_5g']),
      );
}

/// Şema: MotorSonucu
class MotorSonucu {
  const MotorSonucu({
    required this.ufukGun,
    required this.yeterliVeri,
    required this.ornekSayisi,
    this.kullanilanTur,
    this.ustTurKullanildi = false,
    this.yonOrani,
    this.tipik,
    this.altSinir,
    this.ustSinir,
  });
  final int ufukGun;
  final bool yeterliVeri;
  final String? kullanilanTur;
  final bool ustTurKullanildi;
  final int ornekSayisi;
  final double? yonOrani;
  final double? tipik;
  final double? altSinir;
  final double? ustSinir;

  factory MotorSonucu.fromJson(Map<String, dynamic> j) => MotorSonucu(
        ufukGun: _i(j['ufuk_gun'])!,
        yeterliVeri: j['yeterli_veri'] as bool,
        kullanilanTur: j['kullanilan_tur'] as String?,
        ustTurKullanildi: (j['ust_tur_kullanildi'] as bool?) ?? false,
        ornekSayisi: _i(j['ornek_sayisi'])!,
        yonOrani: _d(j['yon_orani']),
        tipik: _d(j['tipik']),
        altSinir: _d(j['alt_sinir']),
        ustSinir: _d(j['ust_sinir']),
      );
}

/// Şema: Tahmin
class Tahmin {
  const Tahmin({
    required this.ufukGun,
    required this.tarih,
    required this.hedefTarih,
    required this.yon,
    required this.yonOlasiligi,
    required this.altSinir,
    required this.tipikGetiri,
    required this.ustSinir,
    required this.modelSurumu,
    this.id,
    this.kanalAciklama,
    this.ornekSayisi,
    this.yukariOrani,
    this.benzerOlaylar = const [],
    this.safModeliGecti,
    this.veriDurumu,
  });
  final int? id;
  final int ufukGun;
  final String tarih;
  final String hedefTarih;
  final String yon; // yukari | asagi | belirsiz
  final double yonOlasiligi;
  final double altSinir;
  final double tipikGetiri;
  final double ustSinir;
  final KanalAciklama? kanalAciklama;
  final int? ornekSayisi;
  final double? yukariOrani;
  final List<BenzerOlay> benzerOlaylar;
  final String modelSurumu;
  final bool? safModeliGecti;
  final Map<String, String>? veriDurumu;

  factory Tahmin.fromJson(Map<String, dynamic> j) => Tahmin(
        id: _i(j['id']),
        ufukGun: _i(j['ufuk_gun'])!,
        tarih: j['tarih'] as String,
        hedefTarih: j['hedef_tarih'] as String,
        yon: j['yon'] as String,
        yonOlasiligi: _d(j['yon_olasiligi'])!,
        altSinir: _d(j['alt_sinir'])!,
        tipikGetiri: _d(j['tipik_getiri'])!,
        ustSinir: _d(j['ust_sinir'])!,
        kanalAciklama: _opt(j['kanal_aciklama'], KanalAciklama.fromJson),
        ornekSayisi: _i(j['ornek_sayisi']),
        yukariOrani: _d(j['yukari_orani']),
        benzerOlaylar: _liste(j['benzer_olaylar'], BenzerOlay.fromJson),
        modelSurumu: j['model_surumu'] as String,
        safModeliGecti: j['saf_modeli_gecti'] as bool?,
        veriDurumu: (j['veri_durumu'] as Map<String, dynamic>?)
            ?.map((k, v) => MapEntry(k, v as String)),
      );
}

/// Şema: OlayOzet
class OlayOzet {
  const OlayOzet({
    required this.id,
    required this.tur,
    required this.tarih,
    required this.baslik,
    this.aktor,
    this.etkiYorumu,
  });
  final int id;
  final OlayTuruOzet tur;
  final AktorOzet? aktor;
  final String tarih;
  final String baslik;
  final String? etkiYorumu;

  factory OlayOzet.fromJson(Map<String, dynamic> j) => OlayOzet(
        id: _i(j['id'])!,
        tur: OlayTuruOzet.fromJson(j['tur'] as Map<String, dynamic>),
        aktor: _opt(j['aktor'], AktorOzet.fromJson),
        tarih: j['tarih'] as String,
        baslik: j['baslik'] as String,
        etkiYorumu: j['etki_yorumu'] as String?,
      );
}

/// Şema: GuncelTahmin
class GuncelTahmin {
  const GuncelTahmin({
    required this.urun,
    required this.guncelDegil,
    required this.yasalUyari,
    required this.tahminler,
    this.sonGuncelleme,
    this.sonOlay,
    this.sonOlayIstatistigi = const [],
  });
  final String urun;
  final DateTime? sonGuncelleme;
  final bool guncelDegil;
  final String yasalUyari;
  final List<Tahmin> tahminler;
  final OlayOzet? sonOlay;
  final List<MotorSonucu> sonOlayIstatistigi;

  Tahmin? ufuk(int h) {
    for (final t in tahminler) {
      if (t.ufukGun == h) return t;
    }
    return null;
  }

  MotorSonucu? istatistik(int h) {
    for (final m in sonOlayIstatistigi) {
      if (m.ufukGun == h) return m;
    }
    return null;
  }

  factory GuncelTahmin.fromJson(Map<String, dynamic> j) => GuncelTahmin(
        urun: j['urun'] as String,
        sonGuncelleme: _t(j['son_guncelleme']),
        guncelDegil: j['guncel_degil'] as bool,
        yasalUyari: j['yasal_uyari'] as String,
        tahminler: _liste(j['tahminler'], Tahmin.fromJson),
        sonOlay: _opt(j['son_olay'], OlayOzet.fromJson),
        sonOlayIstatistigi:
            _liste(j['son_olay_istatistigi'], MotorSonucu.fromJson),
      );
}

/// Şema: IsabetOgesi
class IsabetOgesi {
  const IsabetOgesi({
    required this.tarih,
    required this.hedefTarih,
    required this.ufukGun,
    required this.yonOlasiligi,
    required this.tahminYon,
    required this.gerceklesenGetiri,
    required this.gerceklesenYon,
    required this.isabetli,
    this.aralikIcinde,
  });
  final String tarih;
  final String hedefTarih;
  final int ufukGun;
  final double yonOlasiligi;
  final String tahminYon;
  final double gerceklesenGetiri;
  final String gerceklesenYon;
  final bool isabetli;
  final bool? aralikIcinde;

  factory IsabetOgesi.fromJson(Map<String, dynamic> j) => IsabetOgesi(
        tarih: j['tarih'] as String,
        hedefTarih: j['hedef_tarih'] as String,
        ufukGun: _i(j['ufuk_gun'])!,
        yonOlasiligi: _d(j['yon_olasiligi'])!,
        tahminYon: j['tahmin_yon'] as String,
        gerceklesenGetiri: _d(j['gerceklesen_getiri'])!,
        gerceklesenYon: j['gerceklesen_yon'] as String,
        isabetli: j['isabetli'] as bool,
        aralikIcinde: j['aralik_icinde'] as bool?,
      );
}

/// Şema: IsabetKarnesi
class IsabetKarnesi {
  const IsabetKarnesi({
    required this.ufukGun,
    required this.istenen,
    required this.degerlendirilen,
    required this.isabetli,
    required this.ogeler,
    this.isabetOrani,
    this.aralikKapsamaOrani,
  });
  final int ufukGun;
  final int istenen;
  final int degerlendirilen;
  final int isabetli;
  final double? isabetOrani;
  final double? aralikKapsamaOrani;
  final List<IsabetOgesi> ogeler;

  factory IsabetKarnesi.fromJson(Map<String, dynamic> j) => IsabetKarnesi(
        ufukGun: _i(j['ufuk_gun'])!,
        istenen: _i(j['istenen'])!,
        degerlendirilen: _i(j['degerlendirilen'])!,
        isabetli: _i(j['isabetli'])!,
        isabetOrani: _d(j['isabet_orani']),
        aralikKapsamaOrani: _d(j['aralik_kapsama_orani']),
        ogeler: _liste(j['ogeler'], IsabetOgesi.fromJson),
      );
}

/// Şema: OlayDetay
class OlayDetay {
  const OlayDetay({
    required this.id,
    required this.tur,
    required this.tarih,
    required this.etkiliTarih,
    required this.baslik,
    required this.onayDurumu,
    required this.kaynak,
    required this.motor,
    required this.benzerOlaylar,
    required this.yasalUyari,
    this.aktor,
    this.olayZamani,
    this.etkiYorumu,
    this.kaynakUrl,
  });
  final int id;
  final OlayTuruOzet tur;
  final AktorOzet? aktor;
  final String tarih;
  final DateTime? olayZamani;
  final String etkiliTarih;
  final String baslik;
  final String? etkiYorumu;
  final String onayDurumu; // otomatik | elle_onaylandi
  final String kaynak;
  final String? kaynakUrl;
  final List<MotorSonucu> motor;
  final List<BenzerOlay> benzerOlaylar;
  final String yasalUyari;

  factory OlayDetay.fromJson(Map<String, dynamic> j) => OlayDetay(
        id: _i(j['id'])!,
        tur: OlayTuruOzet.fromJson(j['tur'] as Map<String, dynamic>),
        aktor: _opt(j['aktor'], AktorOzet.fromJson),
        tarih: j['tarih'] as String,
        olayZamani: _t(j['olay_zamani']),
        etkiliTarih: j['etkili_tarih'] as String,
        baslik: j['baslik'] as String,
        etkiYorumu: j['etki_yorumu'] as String?,
        onayDurumu: j['onay_durumu'] as String,
        kaynak: j['kaynak'] as String,
        kaynakUrl: j['kaynak_url'] as String?,
        motor: _liste(j['motor'], MotorSonucu.fromJson),
        benzerOlaylar: _liste(j['benzer_olaylar'], BenzerOlay.fromJson),
        yasalUyari: j['yasal_uyari'] as String,
      );
}

/// Şema: TakvimOgesi
class TakvimOgesi {
  const TakvimOgesi({
    required this.id,
    required this.tarih,
    required this.tip,
    required this.baslik,
    this.zaman,
    this.aktor,
    this.kaynakUrl,
  });
  final int id;
  final String tarih;
  final DateTime? zaman;
  final String tip; // toplanti | veri_aciklamasi
  final String baslik;
  final AktorOzet? aktor;
  final String? kaynakUrl;

  factory TakvimOgesi.fromJson(Map<String, dynamic> j) => TakvimOgesi(
        id: _i(j['id'])!,
        tarih: j['tarih'] as String,
        zaman: _t(j['zaman']),
        tip: j['tip'] as String,
        baslik: j['baslik'] as String,
        aktor: _opt(j['aktor'], AktorOzet.fromJson),
        kaynakUrl: j['kaynak_url'] as String?,
      );
}

/// Şema: TakvimListesi
class TakvimListesi {
  const TakvimListesi({required this.ogeler});
  final List<TakvimOgesi> ogeler;

  factory TakvimListesi.fromJson(Map<String, dynamic> j) =>
      TakvimListesi(ogeler: _liste(j['ogeler'], TakvimOgesi.fromJson));
}

/// Şema: CihazKayit (FCM aşamasında kullanılacak)
class CihazKayit {
  const CihazKayit({required this.bildirimBelirteci, this.platform = 'android'});
  final String bildirimBelirteci;
  final String platform;

  Map<String, dynamic> toJson() =>
      {'bildirim_belirteci': bildirimBelirteci, 'platform': platform};
}

/// Şema: Cihaz
class Cihaz {
  const Cihaz({
    required this.bildirimBelirteci,
    required this.platform,
    required this.kayitT,
  });
  final String bildirimBelirteci;
  final String platform;
  final DateTime kayitT;

  factory Cihaz.fromJson(Map<String, dynamic> j) => Cihaz(
        bildirimBelirteci: j['bildirim_belirteci'] as String,
        platform: j['platform'] as String,
        kayitT: DateTime.parse(j['kayit_t'] as String),
      );
}
