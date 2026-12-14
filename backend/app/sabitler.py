"""Sabitler. ml paketi içe aktarılmaz (ayrı dağıtım); gereken küçük değerler burada çoğaltılır."""

from zoneinfo import ZoneInfo

SURUM = "1.0.0"
URUN_KODU = "XAUTRY"
ONS_KODU = "ONS_USD"

# Gram altın türetimindeki ons -> gram bölenidir (gram = ons_usd * usd_try / 31,1035).
# /fiyat'taki usd_try bu bölenle ters çevrilerek bulunan örtük kurdur:
# usd_try = gram * 31,1035 / ons  (türetimde kullanılan, değer tarihi damgalı EVDS kuru).
ONS_GRAM_BOLENI = 31.1035

YASAL_UYARI = "Bu içerik yatırım tavsiyesi değildir."

# Yön eşikleri (config/esikler.yaml bildirim.model_olasilik_ust / _alt)
YON_UST = 0.60
YON_ALT = 0.40

TSI = ZoneInfo("Europe/Istanbul")
# Günlük tahmin en geç 09:00 TSİ'de yayımlanır (esikler.yaml yayin_son_saat).
YAYIN_SON_SAAT = 9

ISTEK_SINIRI = 60
ISTEK_PENCERESI_SN = 60

STATEMENT_TIMEOUT_MS = 5000
HAVUZ_MIN = 1
HAVUZ_MAX = 10
HAVUZ_TIMEOUT_SN = 30
