"""Türkiye iş günü takvimine hizalama — veri sızıntısı önlemenin çekirdeği.

Zaman modeli
------------
* Satır `t`, bir TR iş günüdür. Bu satır için tahmin t'den sonraki ilk kesme anında
  (TSİ 06.00) üretilir. Satırdaki her özellik o kesmeden önce kesinleşmiş olmalıdır.
* Kaynak gözlemi `s` tarihlidir (kaynağın kendi takvimi). Gözlemin "erişilebilir
  olduğu satır" şöyle bulunur:
      erisim(s) = s + ek_gecikme iş günü (Pzt–Cum)
  Bir gözlem, `erisim(s) <= t` olan satırlarda kullanılabilir.
  - ABD piyasaları (yfinance): s günü kapanışı TSİ ~00.00'da kesinleşir, yani
    kesmeden önce → ek_gecikme = 0.
  - FRED: s günü değeri s+1 iş günü yayımlanır → ek_gecikme = 1.
  - EVDS kurları: d tarihli (geçerlilik) kur d-1 iş günü 15.30'da açıklanır → ek_gecikme = -1.
  - Diğerleri: config/gostergeler.yaml `ek_gecikme_is_gunu`.
* Tatil ve eksik günler yalnızca GEÇMİŞ değerle doldurulur (as-of / forward-fill).
  Geriye doğru doldurma YOKTUR: serinin ilk erişilebilir gözleminden önceki satırlar NaN kalır.
"""

from __future__ import annotations

from datetime import date

import holidays
import pandas as pd


def tr_tatilleri(baslangic: int, bitis: int) -> set[date]:
    """TR resmî tatil günleri (tam gün). Arife yarım günleri iş günü sayılır."""
    tatiller = holidays.country_holidays("TR", years=range(baslangic, bitis + 1))
    return set(tatiller.keys())


def tr_is_gunleri(baslangic: date | str, bitis: date | str) -> pd.DatetimeIndex:
    """[baslangic, bitis] aralığındaki TR iş günleri (hafta sonu ve resmî tatil hariç)."""
    gunler = pd.bdate_range(baslangic, bitis)
    tatil = tr_tatilleri(gunler[0].year, gunler[-1].year) if len(gunler) else set()
    return pd.DatetimeIndex([g for g in gunler if g.date() not in tatil], name="tarih")


def erisim_tarihi(gozlem_tarihi: pd.DatetimeIndex, ek_gecikme_is_gunu: int) -> pd.DatetimeIndex:
    """Gözlemin kullanılabilir olduğu ilk satır tarihi (Pzt–Cum iş günü kaydırması).

    Hafta sonuna düşen bir gözlem (ör. GPR) önce sonraki iş gününe yuvarlanır.
    """
    idx = pd.DatetimeIndex(gozlem_tarihi).normalize()
    yuvarlanmis = idx + pd.offsets.BDay(0)  # hafta sonu → pazartesi; iş günü aynen kalır
    if ek_gecikme_is_gunu == 0:
        return yuvarlanmis
    # Negatif gecikme: gözlem kendi tarihinden ÖNCE açıklanır (ör. EVDS kuru geçerlilik
    # tarihiyle damgalanır; d tarihli kur d-1 günü 15.30'da açıklanır).
    return yuvarlanmis + pd.offsets.BDay(ek_gecikme_is_gunu)


def hizala(seri: pd.Series, takvim: pd.DatetimeIndex, ek_gecikme_is_gunu: int = 0) -> pd.Series:
    """Ham seriyi (index = gözlem tarihi) TR takvimine as-of hizalar.

    Satır t'nin değeri: erisim(s) <= t olan en GEÇ gözlem. Geriye doldurma yapılmaz.
    """
    s = seri.dropna().sort_index()
    if s.empty:
        return pd.Series(index=takvim, dtype="float64", name=seri.name)
    # pandas 3: farklı kaynaklar farklı zaman birimi (us/ns) üretebilir → ns'ye sabitle
    erisim = erisim_tarihi(pd.DatetimeIndex(s.index), ek_gecikme_is_gunu).as_unit("ns")
    sol = pd.DataFrame({"tarih": pd.DatetimeIndex(takvim).as_unit("ns")})
    sag = pd.DataFrame({"tarih": erisim, "deger": s.to_numpy(dtype="float64")})
    # Aynı erişim gününe düşen birden çok gözlemde en geç gözlem (sıralı olduğu için son) kalır.
    sag = sag.groupby("tarih", as_index=False).last()
    sonuc = pd.merge_asof(sol, sag, on="tarih", direction="backward")
    return pd.Series(sonuc["deger"].to_numpy(), index=takvim, name=seri.name)


def hizali_panel(
    gozlemler: dict[str, pd.Series],
    gecikmeler: dict[str, int],
    takvim: pd.DatetimeIndex,
) -> pd.DataFrame:
    """Birden çok ham seriyi aynı takvime hizalar → sütun başına bir gösterge."""
    return pd.DataFrame(
        {kod: hizala(s, takvim, gecikmeler.get(kod, 0)) for kod, s in gozlemler.items()},
        index=takvim,
    )
