"""FRED serileri (DGS10, DFF, T10YIE, DGS2). Anahtar varsa API, yoksa anahtarsız CSV."""

from __future__ import annotations

import argparse
import io
import logging
from datetime import date, timedelta

import pandas as pd
import requests

from ml.common.ayarlar import gostergeler, ortam
from ml.common.db import GostergeSatiri, baglan, gosterge_yaz, son_tarih
from ml.common.durum import ATLANDI, YEDEK, KaynakDurumu, gunluk_ayarla
from ml.common.http import oturum

log = logging.getLogger("gram_altin.fred")

KAYNAK = "fred"
VARSAYILAN_BASLANGIC = date(2015, 1, 1)
API_URL = "https://api.stlouisfed.org/fred/series/observations"
CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
# (bağlantı, okuma) saniye. fredgraph.csv bulut (GitHub Actions) adreslerinden yanıt
# vermeyebiliyor; uzun bekleme + çok deneme 30 dk'lık iş sınırını dolduruyordu.
ZAMAN_ASIMI = (10, 40)
DENEME = 2


def fred_tanimlari() -> dict[str, str]:
    """{gosterge kodu: FRED seri kimliği}."""
    return {k: g["kaynak_kodu"] for k, g in gostergeler().items() if g["kaynak"] == KAYNAK}


def json_satirlari(kod: str, yanit: dict) -> list[GostergeSatiri]:
    """FRED observations JSON'u → satırlar; '.' (eksik) atlanır."""
    sonuc = []
    for g in yanit.get("observations", []):
        v = str(g.get("value", ".")).strip()
        if v in (".", ""):
            continue
        try:
            sonuc.append(GostergeSatiri(kod, date.fromisoformat(g["date"]), float(v), KAYNAK))
        except ValueError:
            continue
    return sonuc


def csv_satirlari(kod: str, metin: str, seri_id: str | None = None) -> list[GostergeSatiri]:
    """fredgraph.csv metni → satırlar; '.' / boş değerler atlanır."""
    df = pd.read_csv(io.StringIO(metin), dtype=str, keep_default_na=False)
    tarih_sutun = df.columns[0]
    deger_sutun = seri_id if seri_id in df.columns else df.columns[1]
    sonuc = []
    for t, v in zip(df[tarih_sutun], df[deger_sutun], strict=True):
        v = (v or "").strip()
        if v in (".", "") or v == "nan":
            continue
        sonuc.append(GostergeSatiri(kod, date.fromisoformat(t.strip()), float(v), KAYNAK))
    return sonuc


def cek(conn, baslangic: date, bitis: date, durum: KaynakDurumu) -> int:
    anahtar = ortam("FRED_API_KEY", zorunlu=False)
    http = oturum(deneme=DENEME)
    toplam = 0
    erisilemez = False
    for kod, seri_id in fred_tanimlari().items():
        if erisilemez:
            # Sunucu bir seride yanıt vermediyse kalanları denemek yalnızca zaman yakar.
            durum.isaretle(kod, ATLANDI, "FRED erişilemedi (önceki seri zaman aşımı)")
            continue
        with durum.kaynak(kod):
            try:
                toplam += _seri_cek(conn, http, anahtar, kod, seri_id, baslangic, bitis, durum)
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                erisilemez = True
                # requests mesajı URL'yi (API anahtarı dahil) içerir: herkese açık loga yazılmaz.
                raise RuntimeError(f"FRED erişilemedi ({type(e).__name__})") from None
    return toplam


def _seri_cek(conn, http, anahtar, kod, seri_id, baslangic, bitis, durum) -> int:
    if anahtar:
        r = http.get(
            API_URL,
            params={
                "series_id": seri_id,
                "api_key": anahtar,
                "file_type": "json",
                "observation_start": baslangic.isoformat(),
                "observation_end": bitis.isoformat(),
            },
            timeout=ZAMAN_ASIMI,
        )
        if r.status_code != 200:  # URL (anahtar içerir) günlüğe yazılmaz
            raise RuntimeError(f"FRED API HTTP {r.status_code}")
        satirlar = json_satirlari(kod, r.json())
    else:
        r = http.get(
            CSV_URL,
            params={"id": seri_id, "cosd": baslangic.isoformat(), "coed": bitis.isoformat()},
            timeout=ZAMAN_ASIMI,
        )
        r.raise_for_status()
        satirlar = csv_satirlari(kod, r.text, seri_id)
        satirlar = [s for s in satirlar if baslangic <= s.tarih <= bitis]
        durum.isaretle(kod, YEDEK, "anahtarsız CSV")
    n = gosterge_yaz(conn, satirlar)
    log.info("%s: %d satır işlendi", kod, len(satirlar))
    return n


def varsayilan_baslangic(conn, kodlar=None) -> date:
    kodlar = kodlar if kodlar is not None else fred_tanimlari()
    sonlar = [son_tarih(conn, k) for k in kodlar]
    if not sonlar or any(s is None for s in sonlar):
        return VARSAYILAN_BASLANGIC
    return min(sonlar) - timedelta(days=10)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--baslangic", type=date.fromisoformat)
    p.add_argument("--bitis", type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    gunluk_ayarla()
    durum = KaynakDurumu()
    with baglan() as conn:
        bas = a.baslangic or varsayilan_baslangic(conn, fred_tanimlari())
        n = cek(conn, bas, a.bitis, durum)
        conn.commit()
    log.info("Yazılan/değişen satır: %d (%s - %s)", n, bas, a.bitis)
    print(durum.ozet())
    raise SystemExit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
