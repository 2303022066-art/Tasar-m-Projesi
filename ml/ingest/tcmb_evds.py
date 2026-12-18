"""TCMB EVDS3 kur ve altın serileri → gosterge tablosu.

Anahtar yalnızca HTTP başlığında (`key`) gönderilir; URL'ye ve loga asla yazılmaz.
EVDS3 yanıt şeması doğrulanmadığı için ayrıştırıcı toleranslıdır.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from datetime import date, timedelta
from typing import Any

from ml.common.ayarlar import gostergeler, ortam
from ml.common.db import GostergeSatiri, baglan, gosterge_yaz, son_tarih
from ml.common.durum import KaynakDurumu, gunluk_ayarla
from ml.common.http import oturum

log = logging.getLogger("gram_altin.evds")

TABAN_URL = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
AYLIK_KODLAR = frozenset({"KULCE_ALTIN_AYLIK"})  # aylık seriler: ayrı istek, frequency=5
AYLIK_FREKANS = 5
PARCA_YIL = 2  # istek başına en fazla 1000 gözlem; EVDS günlük sıklıkta takvim günlerini sayar
# (3 yıl = ~1095 > 1000 → ilk ~95 gün kayboluyordu) → ≤ 2 takvim yılı
VARSAYILAN_BASLANGIC = date(2015, 1, 1)


def evds_serileri() -> dict[str, str]:
    """config'teki kaynak == evds göstergeleri → {kod: EVDS seri kodu}."""
    return {k: g["kaynak_kodu"] for k, g in gostergeler().items() if g["kaynak"] == "evds"}


def sutun_adi(seri_kodu: str) -> str:
    """EVDS yanıt sütun adı: noktalar alt çizgi olur."""
    return seri_kodu.replace(".", "_")


def parcalar(baslangic: date, bitis: date, yil: int = PARCA_YIL) -> list[tuple[date, date]]:
    """[baslangic, bitis] aralığını bitişik, çakışmayan ≤ `yil` takvim yıllık parçalara böler."""
    sonuc: list[tuple[date, date]] = []
    s = baslangic
    while s <= bitis:
        try:
            sonraki = s.replace(year=s.year + yil)
        except ValueError:  # 29 Şubat
            sonraki = s.replace(year=s.year + yil, day=28)
        e = min(sonraki - timedelta(days=1), bitis)
        sonuc.append((s, e))
        s = e + timedelta(days=1)
    return sonuc


def istek_url(
    seri_kodlari: list[str], baslangic: date, bitis: date, frekans: int | None = None
) -> str:
    """Yol-birleşik parametreli EVDS3 URL'si (anahtar içermez)."""
    url = (
        f"{TABAN_URL}series={'-'.join(seri_kodlari)}"
        f"&startDate={baslangic:%d-%m-%Y}&endDate={bitis:%d-%m-%Y}&type=json"
    )
    if frekans is not None:
        url += f"&frequency={frekans}"
    return url


def _sayi(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int | float):
        return float(v)
    s = str(v).strip()
    if s == "" or s.lower() in {"null", "none", "nan", "-"}:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


_AY = re.compile(r"^(\d{4})[-/.](\d{1,2})$")
_GUN_TERS = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$")
_GUN_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")


def tarih_ayristir(v: Any) -> date | None:
    """dd-mm-yyyy, yyyy-mm-dd ve aylık 'yyyy-m' biçimleri (ay → ayın ilk günü)."""
    s = str(v).strip()
    try:
        if m := _GUN_TERS.match(s):
            return date(int(m[3]), int(m[2]), int(m[1]))
        if m := _GUN_ISO.match(s):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _AY.match(s):
            return date(int(m[1]), int(m[2]), 1)
    except ValueError:
        return None
    return None


def ayristir(govde: Any, seri_kodlari: list[str]) -> dict[str, list[tuple[date, float]]]:
    """EVDS JSON gövdesi → {seri_kodu: [(tarih, değer)]}. Boş/geçersiz değerler atlanır."""
    if isinstance(govde, dict) and isinstance(govde.get("items"), list):
        kayitlar = govde["items"]
    elif isinstance(govde, list):
        kayitlar = govde
    else:
        anahtarlar = sorted(govde) if isinstance(govde, dict) else type(govde).__name__
        raise ValueError(f"Beklenmeyen EVDS yanıtı; üst anahtarlar: {anahtarlar}")
    sonuc: dict[str, list[tuple[date, float]]] = {k: [] for k in seri_kodlari}
    for kayit in kayitlar:
        if not isinstance(kayit, dict):
            continue
        t = tarih_ayristir(kayit.get("Tarih"))
        if t is None:
            continue
        for kod in seri_kodlari:
            v = _sayi(kayit.get(sutun_adi(kod)))
            if v is not None:
                sonuc[kod].append((t, v))
    return sonuc


def _istek(oturum_, url: str, anahtar: str) -> Any:
    # (bağlantı, okuma) sn; az deneme: erişilemezse hat iş sınırını doldurmadan sürer
    yanit = oturum_.get(url, headers={"key": anahtar}, timeout=(10, 60))
    yanit.raise_for_status()
    try:
        return yanit.json()
    except ValueError as e:
        raise ValueError("EVDS yanıtı JSON değil (anahtar/URL hatalı olabilir)") from e


def cek(conn, baslangic: date, bitis: date, durum: KaynakDurumu) -> int:
    """EVDS serilerini çekip gosterge'ye yazar; yazılan satır sayısını döndürür."""
    yazilan = 0
    with durum.kaynak("evds"):
        anahtar = ortam("TCMB_EVDS_API_KEY", zorunlu=False)
        if not anahtar:
            raise RuntimeError("TCMB_EVDS_API_KEY yok")
        seriler = evds_serileri()
        gunluk = {k: v for k, v in seriler.items() if k not in AYLIK_KODLAR}
        aylik = {k: v for k, v in seriler.items() if k in AYLIK_KODLAR}
        ters = {v: k for k, v in seriler.items()}
        s = oturum(deneme=2)
        satirlar: list[GostergeSatiri] = []

        def topla(govde, kodlar: list[str]) -> None:
            for seri_kodu, gozlemler in ayristir(govde, kodlar).items():
                satirlar.extend(GostergeSatiri(ters[seri_kodu], t, v, "evds") for t, v in gozlemler)

        if gunluk:
            kodlar = list(gunluk.values())
            # EVDS kuru geçerlilik tarihiyle damgalanır ve bir iş günü önce 15.30'da açıklanır.
            # Cuma satırı için pazartesi damgalı kur gerekir → bitişin 7 gün ötesine kadar sorgula.
            # (Yalnızca açıklanmış değerler döner; gelecek günler boş gelir ve atlanır.)
            for bas, bit in parcalar(baslangic, bitis + timedelta(days=7)):
                topla(_istek(s, istek_url(kodlar, bas, bit), anahtar), kodlar)
        if aylik:
            kodlar = list(aylik.values())
            # Aylık gözlem ayın ilk gününe yazılır; başlangıç ay başına çekilir.
            bas = baslangic.replace(day=1)
            topla(_istek(s, istek_url(kodlar, bas, bitis, AYLIK_FREKANS), anahtar), kodlar)
        yazilan = gosterge_yaz(conn, satirlar)
        log.info("EVDS: %d gözlem alındı, %d satır yazıldı", len(satirlar), yazilan)
    return yazilan


def seri_listesi(kod: str) -> None:
    """Hata ayıklama: bir veri grubundaki serileri listeler (kodları doğrulamak için)."""
    anahtar = ortam("TCMB_EVDS_API_KEY")
    govde = _istek(oturum(), f"{TABAN_URL}serieList/type=json&code={kod}", anahtar)
    kayitlar = govde if isinstance(govde, list) else govde.get("items", govde)
    if isinstance(kayitlar, list):
        for k in kayitlar:
            print(k)
    else:
        print(kayitlar)


def varsayilan_baslangic(conn) -> date:
    son = son_tarih(conn, "USDTRY")
    return son - timedelta(days=10) if son else VARSAYILAN_BASLANGIC


def main() -> None:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baslangic", type=date.fromisoformat)
    ap.add_argument("--bitis", type=date.fromisoformat)
    ap.add_argument("--seri-listesi", metavar="KOD", help="serieList çağır ve çık (hata ayıklama)")
    a = ap.parse_args()
    if a.seri_listesi:
        seri_listesi(a.seri_listesi)
        return
    durum = KaynakDurumu()
    with baglan() as conn:
        bas = a.baslangic or varsayilan_baslangic(conn)
        bit = a.bitis or date.today()
        n = cek(conn, bas, bit, durum)
        conn.commit()
    print(f"EVDS: {n} satır yazıldı")
    print(durum.ozet())
    sys.exit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
