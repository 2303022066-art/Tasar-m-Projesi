"""GDELT: çalışma modu kararı ve GKG ham dosya okuyucusu (ağ yok)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ml.pipeline.actor_watch import gdelt_calissin_mi


def _t(dk: int) -> datetime:
    return datetime(2026, 12, 14, 9, dk, tzinfo=UTC)


@pytest.mark.parametrize(
    ("mod", "dk", "beklenen"),
    [
        ("otomatik", 5, True),
        ("otomatik", 0, True),
        ("otomatik", 29, True),
        ("otomatik", 30, False),
        ("otomatik", 35, False),
        ("her", 35, True),
        ("her", 5, True),
        ("yok", 5, False),
        ("yok", 35, False),
    ],
)
def test_gdelt_modu(mod, dk, beklenen):
    calissin, not_ = gdelt_calissin_mi(mod, _t(dk))
    assert calissin is beklenen
    assert not_


def _satir(baslik, *, ts="20261219150000", pub=None, url="https://x.test/a", ceviri=""):
    """GKG 2.1 satırı (27 sütun): 1=DATE, 4=URL, 25=TranslationInfo, 26=Extras."""
    s = [""] * 27
    s[0], s[1], s[3], s[4] = f"{ts}-1", ts, "x.test", url
    s[25] = ceviri
    extras = f"<PAGE_TITLE>{baslik}</PAGE_TITLE>"
    if pub:
        extras = f"<PAGE_PRECISEPUBTIMESTAMP>{pub}</PAGE_PRECISEPUBTIMESTAMP>" + extras
    s[26] = extras
    return "\t".join(s)


SIMDI = datetime(2026, 12, 19, 16, 0, tzinfo=UTC)
INGILIZCE = {"ad": "ingilizce", "onek": "", "dil": "en"}
CEVIRI = {"ad": "ceviri", "onek": "translation.", "diller": {"tur": "tr"}}


def _ayar():
    from ml.common.ayarlar import yukle

    return yukle("kaynaklar")["gdelt"]


def test_gkg_baslikta_aktor_ve_trump_icin_ekonomi_sarti():
    from ml.pipeline.actor_watch import gkg_satirlari

    metin = "\n".join(
        [
            _satir("Fed holds rates steady as Warsh signals patience", pub="20261219144500"),
            _satir("Trump plans to meet Kim Jong Un in 2027"),  # siyaset: alınmaz
            _satir("Trump threatens new tariffs on Chinese goods"),  # ekonomi: alınır
            _satir("Trump Says Inflation Is Over"),  # "I" büyük harf: yine ekonomi
            _satir("Doorbell camera catches fed-up FedEx driver"),  # "fed" Fed değil
            _satir("Local football club wins regional cup"),
            _satir("IMF boosts Congo loan programmes &#x2013; report"),  # HTML çözülür
            _satir("Fed holds rates steady as Warsh signals patience"),  # kopya
            _satir(""),
            "bozuk\tsatir",
        ]
    )
    h = gkg_satirlari(metin, INGILIZCE, _ayar(), SIMDI)
    assert [x.baslik for x in h] == [
        "Fed holds rates steady as Warsh signals patience",
        "Trump threatens new tariffs on Chinese goods",
        "Trump Says Inflation Is Over",
        "IMF boosts Congo loan programmes – report",
    ]
    assert {x.dil for x in h} == {"en"} and {x.kaynak for x in h} == {"gdelt"}
    # kesin yayın zamanı varsa o, yoksa GDELT'in gördüğü an
    assert h[0].yayin_zamani == datetime(2026, 12, 19, 14, 45, tzinfo=UTC)
    assert h[1].yayin_zamani == datetime(2026, 12, 19, 15, 0, tzinfo=UTC)


def test_gkg_ceviri_akisi_yalnizca_turkce():
    from ml.pipeline.actor_watch import gkg_satirlari

    metin = "\n".join(
        [
            _satir("Merkez Bankası faiz kararını açıkladı", ceviri="srclc:tur;eng:GT-TUR 1.0"),
            _satir("Trump'tan Çin'e yeni gümrük vergisi", ceviri="srclc:tur;eng:GT-TUR 1.0"),
            _satir("Trump İsrail'e gitti", ceviri="srclc:tur;eng:GT-TUR 1.0"),
            _satir(
                "Trump 7,8 milyar dolarlık silah satışını onayladı",  # tutar, ekonomi değil
                ceviri="srclc:tur;eng:GT-TUR 1.0",
            ),
            _satir("Trump: Dolar çok güçlü", ceviri="srclc:tur;eng:GT-TUR 1.0"),
            _satir("Lagarde: lo stipendio vola", ceviri="srclc:ita;eng:GT-ITA 1.0"),
            _satir("Merkez Bankası bilinmeyen dil", ceviri=""),
        ]
    )
    h = gkg_satirlari(metin, CEVIRI, _ayar(), SIMDI)
    assert [(x.baslik, x.dil) for x in h] == [
        ("Merkez Bankası faiz kararını açıkladı", "tr"),
        ("Trump'tan Çin'e yeni gümrük vergisi", "tr"),
        ("Trump: Dolar çok güçlü", "tr"),
    ]


def test_gkg_gelecek_zamanli_yayin_damgasi_kullanilmaz():
    from ml.pipeline.actor_watch import gkg_satirlari

    h = gkg_satirlari(_satir("Fed cuts rates", pub="20261220000000"), INGILIZCE, _ayar(), SIMDI)
    assert h[0].yayin_zamani == datetime(2026, 12, 19, 15, 0, tzinfo=UTC)


def test_gkg_zamanlari_ve_dosya_adi():
    from ml.pipeline.actor_watch import gkg_dosya_adi, gkg_zamanlari

    z = gkg_zamanlari(datetime(2026, 12, 19, 16, 7, 31, tzinfo=UTC), 1)
    assert [f"{t:%H%M}" for t in z] == ["1515", "1530", "1545", "1600"]
    assert gkg_dosya_adi("translation.", z[-1]) == "20261219160000.translation.gkg.csv.zip"
    assert gkg_dosya_adi("", z[0]) == "20261219151500.gkg.csv.zip"


def test_gkg_durum_dosyasi_eski_adlari_atar(tmp_path):
    from ml.pipeline.actor_watch import gkg_durum_oku, gkg_durum_yaz

    yol = tmp_path / "gdelt" / "islenen.txt"
    assert gkg_durum_oku(yol) == set()
    adlar = {"20261216000000.gkg.csv.zip", "20261219150000.gkg.csv.zip"}
    gkg_durum_yaz(yol, adlar, SIMDI)
    assert gkg_durum_oku(yol) == {"20261219150000.gkg.csv.zip"}


class _Yanit:
    def __init__(self, kod, icerik=b""):
        self.status_code, self.content = kod, icerik


def _zip(metin):
    import io
    import zipfile

    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.gkg.csv", metin)
    return b.getvalue()


def test_gkg_cek_islenenleri_atlar_404u_sonraya_birakir_kopyalari_eler():
    from ml.pipeline.actor_watch import gkg_cek

    ayar = dict(_ayar(), pencere_saat=0.5, akislar=[INGILIZCE])  # 2 dosya: 15.45, 16.00
    istenen = []

    class Http:
        def get(self, url, timeout):
            istenen.append(url.rsplit("/", 1)[1])
            if "1545" in url:
                return _Yanit(200, _zip(_satir("Fed cuts rates", ts="20261219154500")))
            return _Yanit(404)

    h, okunan, ist = gkg_cek(ayar, Http(), SIMDI, set())
    assert [x.baslik for x in h] == ["Fed cuts rates"]
    assert okunan == ["20261219154500.gkg.csv.zip"]  # 404 işlenmiş sayılmaz
    assert ist == {"indirilen": 1, "atlanan": 0, "henuz_yok": 1, "hata": 0}
    istenen.clear()
    h, okunan, ist = gkg_cek(ayar, Http(), SIMDI, set(okunan))
    assert istenen == ["20261219160000.gkg.csv.zip"] and h == [] and ist["atlanan"] == 1


def test_gkg_cek_hepsi_hataliysa_kaynak_atlanir():
    import pytest
    import requests

    from ml.pipeline.actor_watch import gkg_cek

    ayar = dict(_ayar(), pencere_saat=0.5, akislar=[INGILIZCE])

    class Http:
        def get(self, url, timeout):
            raise requests.ConnectionError("yok")

    with pytest.raises(RuntimeError, match="hiçbiri okunamadı"):
        gkg_cek(ayar, Http(), SIMDI, set())


@pytest.mark.parametrize(
    ("baslik", "beklenen"),
    [
        ("Altın fiyatları 19 Aralık 2026: Gram altın 6 bin liranın üzerinde", True),
        ("GRAM ALTIN REKOR KIRDI", True),
        ("Altın yeniden yükselişe geçti", True),
        ("Dolar/TL yeni haftaya nasıl başladı", True),
        ("Altın fiyatları ne zaman yükselecek", True),
        ("Yıllık enflasyon yüzde 30,08 oldu", True),
        ("Gold heads for third straight weekly loss on rate hike concerns", True),
        ("Spot gold slips below $3,800", True),
        ("BULLION SLIPS AS DOLLAR FIRMS", True),
        # her gün tekrarlanan fiyat listeleri
        ("Gram altın bugün ne kadar, çeyrek altın kaç TL?", False),
        ("24 ARALIK CANLI ALTIN FİYATLARI", False),
        ("Gold price today: 24 carat gold rate in Delhi", False),
        # başka ülkelerin yerel fiyatları (28.12.2026'da canlı listede görüldü)
        ("Bangladesh gold prices fall; 22-carat now Tk 200,504 per bhori", False),
        ("Dubai gold prices fall for third consecutive week, down Dh19 per gram", False),
        ("Gold prices drop by Rs3,600 per tola in Pakistan", False),
        ("Gold futures decline to Rs 1.25 lakh/10 grams", False),
        ("Gold prices fall in Syria as global bullion declines 1.3%", False),
        ("Gold falls below $3,600, heads for worst year since 2013", True),
        ("Why Gold Prices Are Facing Their Worst Year Since 2013", True),
        # ilgisiz anlamlar
        ("Milli güreşçi altın madalya kazandı", False),
        ("Sıcaklık sıfırın altında kalacak", False),
        ("Swimmer wins gold medal in record time", False),
        ("Golden retriever saves owner", False),
        ("Enflasyon farkı ile emekli maaşları", False),
    ],
)
def test_konu_haberi_suzgeci(baslik, beklenen):
    from ml.pipeline.actor_watch import gkg_satirlari, konu_haberi_mi

    assert konu_haberi_mi(baslik, _ayar()) is beklenen
    alinan = gkg_satirlari(_satir(baslik), INGILIZCE, _ayar(), SIMDI)
    assert bool(alinan) is beklenen


def test_konu_haberi_siniri_aktorluleri_atmaz():
    from ml.pipeline.actor_watch import gkg_cek

    ayar = dict(_ayar(), pencere_saat=0.25, akislar=[INGILIZCE], konu_en_fazla=2)
    metin = "\n".join(
        [_satir("Fed cuts rates", pub="20261219100000")]
        + [_satir(f"Gold rises {i}%", pub=f"202612191{i}0000") for i in range(1, 5)]
    )

    class Http:
        def get(self, url, timeout):
            return _Yanit(200, _zip(metin))

    h, _, _ = gkg_cek(ayar, Http(), SIMDI, set())
    # aktörlü haber en eski olsa da kalır; konu haberlerinin en yeni ikisi kalır
    assert [x.baslik for x in h] == ["Fed cuts rates", "Gold rises 3%", "Gold rises 4%"]
