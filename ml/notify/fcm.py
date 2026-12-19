"""FCM HTTP v1 gönderimi (giden kutusu): bildirim_log'daki gerçek ve henüz gönderilmemiş
kayıtları kayıtlı cihazlara yollar.

    python -m ml.notify.fcm [--kuru]
    python -m ml.notify.fcm --deneme   # uçtan uca deneme: son tahmine bağlı tek bildirim

* Servis hesabı JSON'u yalnızca FCM_SERVICE_ACCOUNT_JSON ortam değişkeninden okunur
  (GitHub Secret). Depoya, loga ve mobil uygulamaya girmez.
* Gönderim, kaydı yazan işlem commit edildikten SONRA yapılır: olay işlemi geri alınırsa
  bildirim gitmez; aynı kayıt iki kez gönderilmez (alici_sayisi > 0 olunca kapanır).
* Bekleyen = kuru_calistirma=false, alici_sayisi=0 ve son BEKLEME_SAAT içinde yazılmış.
  Kayıtlı cihaz yoksa kayıt bekler; pencere dolunca bayatlar (eski olay bildirilmez).
* FCM "UNREGISTERED" (404) ya da geçersiz belirteç (400) → belirteç cihaz tablosundan silinir.
* --deneme (yalnızca elle tetiklenen `bildirim_deneme.yml`): sahte olay ÜRETMEZ; en son
  yayımlanmış gerçek tahmine bağlı, "DENEME" etiketli bir kayıt yazar ve onu gönderir.
  Dokununca uygulama tahmin sayfasını açar ve veriyi API'den çeker (yönerge Faz 5 senaryosu).
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

import psycopg
import requests

from ml.common.ayarlar import ortam
from ml.common.db import baglan
from ml.common.durum import gunluk_ayarla

log = logging.getLogger("gram_altin.fcm")

KAPSAM = "https://www.googleapis.com/auth/firebase.messaging"
GONDER_URL = "https://fcm.googleapis.com/v1/projects/{proje}/messages:send"
BEKLEME_SAAT = 6
BASLIK = "Gram altın · olay uyarısı"
BASLIK_TAHMIN = "Gram altın · günlük tahmin"
YASAL = "Bu içerik yatırım tavsiyesi değildir."
ZAMAN_ASIMI = (10, 30)


@dataclass(frozen=True)
class Bekleyen:
    id: int
    olay_id: int | None
    tahmin_id: int | None
    mesaj: str


def mesaj_govdesi(belirtec: str, b: Bekleyen) -> dict:
    """FCM v1 mesajı. data alanı mobil `bildirimdenRota` ile uyumlu (tur, olay_id)."""
    veri = {"tur": "olay", "olay_id": str(b.olay_id)} if b.olay_id else {"tur": "tahmin"}
    return {
        "message": {
            "token": belirtec,
            "notification": {"title": BASLIK if b.olay_id else BASLIK_TAHMIN, "body": b.mesaj},
            "data": veri,
            "android": {"priority": "high"},
        }
    }


def gecersiz_belirtec_mi(durum_kodu: int, govde: dict | None) -> bool:
    """Belirteç kalıcı olarak geçersiz mi (silinmeli mi)? Geçici hatalar (5xx, 429) hayır."""
    hata = (govde or {}).get("error", {}) if isinstance(govde, dict) else {}
    kodlar = {d.get("errorCode") for d in hata.get("details", []) if isinstance(d, dict)}
    if "UNREGISTERED" in kodlar or durum_kodu == 404:
        return True
    if durum_kodu == 400 and "INVALID_ARGUMENT" in kodlar | {hata.get("status")}:
        return "registration token" in str(hata.get("message", "")).lower()
    return False


def erisim_belirteci(servis_hesabi: dict) -> str:
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    kimlik = service_account.Credentials.from_service_account_info(servis_hesabi, scopes=[KAPSAM])
    kimlik.refresh(Request())
    return kimlik.token


def bekleyenler(conn: psycopg.Connection) -> list[Bekleyen]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, olay_id, tahmin_id, mesaj FROM bildirim_log "
            "WHERE NOT kuru_calistirma AND alici_sayisi = 0 "
            "AND gonderim_t > now() - make_interval(hours => %s) ORDER BY id",
            (BEKLEME_SAAT,),
        )
        return [Bekleyen(*r) for r in cur.fetchall()]


def bekleyenleri_gonder(
    conn: psycopg.Connection,
    gonderici: Callable[[dict], tuple[int, dict | None]],
    kuru: bool = False,
) -> dict[str, int]:
    """Bekleyen her kaydı tüm cihazlara gönderir; sayaçları yazar. Commit çağırana aittir.

    gonderici(mesaj) → (HTTP durum kodu, JSON gövde). Testte sahte, canlıda FCM.
    """
    ozet = {"kayit": 0, "alici": 0, "basarili": 0, "silinen_belirtec": 0}
    liste = bekleyenler(conn)
    if not liste:
        return ozet
    with conn.cursor() as cur:
        cur.execute("SELECT bildirim_belirteci FROM cihaz ORDER BY id")
        belirtecler = [r[0] for r in cur.fetchall()]
    if not belirtecler:
        log.info("%d bildirim bekliyor ama kayıtlı cihaz yok", len(liste))
        return ozet
    silinecek: set[str] = set()
    for b in liste:
        basarili = 0
        hedef = [t for t in belirtecler if t not in silinecek]
        for t in hedef:
            if kuru:
                continue
            kod, govde = gonderici(mesaj_govdesi(t, b))
            if kod == 200:
                basarili += 1
            elif gecersiz_belirtec_mi(kod, govde):
                silinecek.add(t)
            else:
                log.warning("FCM gönderim hatası: HTTP %s", kod)  # belirteç loga yazılmaz
        ozet["kayit"] += 1
        ozet["alici"] += len(hedef)
        ozet["basarili"] += basarili
        if not kuru:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE bildirim_log SET alici_sayisi = %s, basarili_sayisi = %s, "
                    "gonderim_t = now() WHERE id = %s",
                    (len(hedef), basarili, b.id),
                )
    if silinecek and not kuru:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM cihaz WHERE bildirim_belirteci = ANY(%s)", (list(silinecek),))
            ozet["silinen_belirtec"] = cur.rowcount
    return ozet


def fcm_gondericisi(servis_hesabi: dict) -> Callable[[dict], tuple[int, dict | None]]:
    url = GONDER_URL.format(proje=servis_hesabi["project_id"])
    oturum = requests.Session()
    oturum.headers["Authorization"] = f"Bearer {erisim_belirteci(servis_hesabi)}"

    def gonder(mesaj: dict) -> tuple[int, dict | None]:
        try:
            r = oturum.post(url, json=mesaj, timeout=ZAMAN_ASIMI)
        except requests.RequestException as e:
            log.warning("FCM bağlantı hatası: %s", type(e).__name__)
            return 0, None
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, None

    return gonder


def servis_hesabi() -> dict | None:
    ham = ortam("FCM_SERVICE_ACCOUNT_JSON", zorunlu=False)
    if not ham:
        return None
    try:
        return json.loads(ham)
    except json.JSONDecodeError:
        raise RuntimeError("FCM_SERVICE_ACCOUNT_JSON geçerli JSON değil") from None


def deneme_metni(tarih) -> str:
    return (
        f"DENEME (uçtan uca test): {tarih:%d.%m.%Y} tarihli günlük tahmin yayımlandı; "
        f"ayrıntı için dokunun. {YASAL}"
    )


def deneme_kaydi_yaz(conn: psycopg.Connection) -> int:
    """En son gerçek tahmine bağlı bir deneme kaydı yazar; id döner. Commit çağırana aittir.

    UNIQUE(tahmin_id, h, kuru_calistirma) gereği tahmin başına ufuk başına bir deneme olur;
    ikisi de kullanıldıysa bir sonraki günlük tahmin beklenir.
    """
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, tarih, ufuk_gun FROM tahmin "
            "WHERE tarih = (SELECT max(tarih) FROM tahmin) ORDER BY ufuk_gun"
        )
        tahminler = cur.fetchall()
        if not tahminler:
            raise RuntimeError("Yayımlanmış tahmin yok; önce günlük hat çalışmalı")
        for tahmin_id, tarih, h in tahminler:
            cur.execute(
                "INSERT INTO bildirim_log (tahmin_id, h, kuru_calistirma, mesaj) "
                "VALUES (%s, %s, false, %s) "
                "ON CONFLICT (tahmin_id, h, kuru_calistirma) DO NOTHING RETURNING id",
                (tahmin_id, h, deneme_metni(tarih)),
            )
            r = cur.fetchone()
            if r:
                return r[0]
    raise RuntimeError(
        "Son tahmin için deneme bildirimleri zaten kullanıldı; yarınki tahmini bekleyin"
    )


def gonder_calistir(conn: psycopg.Connection, kuru: bool) -> dict[str, int] | None:
    """Servis hesabı yoksa None (bildirim kapalı); varsa bekleyenleri gönderir."""
    hesap = servis_hesabi()
    if hesap is None:
        log.info("FCM_SERVICE_ACCOUNT_JSON yok: bildirim gönderimi kapalı")
        return None
    return bekleyenleri_gonder(conn, fcm_gondericisi(hesap), kuru=kuru)


def main() -> int:
    gunluk_ayarla()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kuru", action="store_true", help="gönderme, yalnızca say")
    ap.add_argument(
        "--deneme", action="store_true", help="son tahmine bağlı deneme bildirimi yaz ve gönder"
    )
    a = ap.parse_args()
    if a.deneme and a.kuru:
        ap.error("--deneme ve --kuru birlikte kullanılamaz")
    with baglan() as conn:
        if a.deneme:
            if servis_hesabi() is None:
                ap.error("--deneme için FCM_SERVICE_ACCOUNT_JSON gerekli")
            kayit = deneme_kaydi_yaz(conn)
            conn.commit()  # giden kutusu: önce kayıt kalıcı olur, sonra gönderilir
            print(f"Deneme kaydı yazıldı: bildirim_log.id={kayit}")
        ozet = gonder_calistir(conn, a.kuru)
        conn.commit()
    print(f"FCM: {ozet}")
    if a.deneme and (ozet is None or ozet["basarili"] == 0):
        print("Deneme bildirimi hiçbir cihaza ulaşmadı (kayıtlı cihaz var mı?)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
