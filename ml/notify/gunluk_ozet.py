"""İsteğe bağlı günlük özet bildirimi: yeni tahminin TL aralığı, FCM konusuna tek mesaj.

    python -m ml.notify.gunluk_ozet [--kuru]

* Yalnızca uygulamada "Günlük özet"i açanlar alır: uygulama FCM `gunluk_ozet` konusuna abone
  olur. Sunucuda kişi başına tercih tutulmaz, veri tabanı şeması değişmez.
* Tahmin başına bir kez: `bildirim_log` UNIQUE(tahmin_id, h, kuru_calistirma). Hat hafta sonu
  aynı tahminle yeniden çalışsa da ikinci mesaj gitmez.
* Kayıt alici_sayisi=1 (konu) ile yazılır; 0 olsaydı olay giden kutusu (ml.notify.fcm) onu
  bütün cihazlara gönderirdi. Gönderim başarısızsa yeniden denenmez (en çok bir kez).
"""

from __future__ import annotations

import argparse
import logging
import math
from collections.abc import Callable
from datetime import date

import psycopg

from ml.common.ayarlar import yukle
from ml.common.db import baglan
from ml.common.durum import gunluk_ayarla
from ml.common.zaman import bugun_tsi
from ml.notify import fcm

log = logging.getLogger("gram_altin.ozet")

KONU = "gunluk_ozet"
UFUK = 1
AYLAR = (
    "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık"  # sıra = ay no
).split()


def tl(deger: float) -> str:
    """6032.97 → '6.033'."""
    return f"{deger:,.0f}".replace(",", ".")


def ozet_metni(hedef: date, son: float, alt: float, ust: float) -> str:
    """alt/ust log getiridir; TL'ye son kapanış üzerinden çevrilir."""
    s = yukle("yorum_sablonlari")
    return s["sablonlar"]["bildirim_ozet"].format(
        gun=f"{hedef.day} {AYLAR[hedef.month - 1]}",
        alt=tl(son * math.exp(alt)),
        ust=tl(son * math.exp(ust)),
        son=tl(son),
        bildirim_uyari=s["bildirim_uyari"],
    )


def mesaj_govdesi(metin: str) -> dict:
    return {
        "message": {
            "topic": KONU,
            "notification": {"title": fcm.BASLIK_TAHMIN, "body": metin},
            "data": {"tur": "tahmin"},
        }
    }


def ozet_gonder(
    conn: psycopg.Connection,
    gonderici: Callable[[dict], tuple[int, dict | None]] | None,
    bugun: date,
) -> str:
    """Kaydı yazıp commit eder, sonra gönderir. gonderici=None → kuru çalıştırma."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT t.id, t.hedef_tarih, t.alt_sinir, t.ust_sinir, f.kapanis FROM tahmin t "
            "JOIN gunluk_fiyat f ON f.urun_id = t.urun_id AND f.tarih = t.tarih "
            "WHERE t.ufuk_gun = %s ORDER BY t.tarih DESC LIMIT 1",
            (UFUK,),
        )
        r = cur.fetchone()
        if r is None:
            return "tahmin yok"
        tahmin_id, hedef, alt, ust, son = r
        if hedef < bugun:
            return f"tahmin bayat (hedef {hedef})"
        metin = ozet_metni(hedef, float(son), alt, ust)
        cur.execute(
            "INSERT INTO bildirim_log (tahmin_id, h, kuru_calistirma, mesaj, alici_sayisi) "
            "VALUES (%s, %s, %s, %s, 1) "
            "ON CONFLICT (tahmin_id, h, kuru_calistirma) DO NOTHING RETURNING id",
            (tahmin_id, UFUK, gonderici is None, metin),
        )
        kayit = cur.fetchone()
    conn.commit()
    if kayit is None:
        return "bu tahmin için özet zaten gönderildi"
    if gonderici is None:
        return f"kuru çalıştırma: {metin}"
    kod, _ = gonderici(mesaj_govdesi(metin))
    if kod != 200:
        return f"FCM hatası: HTTP {kod}"
    with conn.cursor() as cur:
        cur.execute("UPDATE bildirim_log SET basarili_sayisi = 1 WHERE id = %s", (kayit[0],))
    conn.commit()
    return f"gönderildi: {metin}"


def main() -> int:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kuru", action="store_true", help="gönderme, yalnızca kaydet")
    a = ap.parse_args()
    ayar = yukle("esikler")["bildirim"]
    if not ayar["gunluk_ozet"]:
        print("Günlük özet kapalı (esikler.yaml)")
        return 0
    gonderici = None
    if not (a.kuru or ayar["kuru_calistirma"]):
        hesap = fcm.servis_hesabi()
        if hesap is None:
            print("FCM_SERVICE_ACCOUNT_JSON yok: günlük özet gönderilmedi")
            return 0
        gonderici = fcm.fcm_gondericisi(hesap)
    with baglan() as conn:
        sonuc = ozet_gonder(conn, gonderici, bugun_tsi())
    print(f"Günlük özet: {sonuc}")
    return 1 if sonuc.startswith("FCM hatası") else 0


if __name__ == "__main__":
    raise SystemExit(main())
