"""Jeopolitik Risk Endeksi (günlük): GPRD, GPRD_THREAT, GPRD_ACT (Caldara & Iacoviello)."""

from __future__ import annotations

import argparse
import io
import logging
from datetime import date, timedelta

import pandas as pd

from ml.common.ayarlar import gostergeler
from ml.common.db import GostergeSatiri, baglan, gosterge_yaz, son_tarih
from ml.common.durum import KaynakDurumu, gunluk_ayarla
from ml.common.http import oturum

log = logging.getLogger("gram_altin.gpr")

KAYNAK = "gpr"
URL = "https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.dta"
VARSAYILAN_BASLANGIC = date(2015, 1, 1)


def gpr_tanimlari() -> dict[str, str]:
    """{gosterge kodu: dosyadaki sütun adı}."""
    return {k: g["kaynak_kodu"] for k, g in gostergeler().items() if g["kaynak"] == KAYNAK}


def _tarihler(df: pd.DataFrame) -> pd.Series:
    if "DAY" in df.columns:
        return pd.to_datetime(df["DAY"].astype("int64").astype(str), format="%Y%m%d")
    if "date" in df.columns:
        return pd.to_datetime(df["date"])
    raise KeyError(f"Tarih sütunu yok: {list(df.columns)}")


def cerceve_satirlari(
    df: pd.DataFrame, baslangic: date, bitis: date, sutunlar: dict[str, str] | None = None
) -> list[GostergeSatiri]:
    """GPR veri çerçevesi → satırlar ([baslangic, bitis] süzülür; hafta sonları korunur)."""
    sutunlar = sutunlar or gpr_tanimlari()
    tarih = _tarihler(df).dt.date
    sonuc = []
    for kod, sutun in sutunlar.items():
        if sutun not in df.columns:
            raise KeyError(f"GPR sütunu yok: {sutun} (mevcut: {list(df.columns)[:12]})")
        deger = pd.to_numeric(df[sutun], errors="coerce")
        for t, v in zip(tarih, deger, strict=True):
            if pd.notna(v) and baslangic <= t <= bitis:
                sonuc.append(GostergeSatiri(kod, t, float(v), KAYNAK))
    return sonuc


def cek(conn, baslangic: date, bitis: date, durum: KaynakDurumu) -> int:
    with durum.kaynak("GPR"):
        r = oturum(deneme=2).get(URL, timeout=(10, 120))
        r.raise_for_status()
        df = pd.read_stata(io.BytesIO(r.content))
        satirlar = cerceve_satirlari(df, baslangic, bitis)
        n = gosterge_yaz(conn, satirlar)
        log.info("GPR: %d satır işlendi", len(satirlar))
        return n
    return 0


def varsayilan_baslangic(conn, kodlar=None) -> date:
    kodlar = kodlar if kodlar is not None else gpr_tanimlari()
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
        bas = a.baslangic or varsayilan_baslangic(conn, gpr_tanimlari())
        n = cek(conn, bas, a.bitis, durum)
        conn.commit()
    log.info("Yazılan/değişen satır: %d (%s - %s)", n, bas, a.bitis)
    print(durum.ozet())
    raise SystemExit(1 if durum.hepsi_basarisiz else 0)


if __name__ == "__main__":
    main()
