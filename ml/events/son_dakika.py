"""Son dakika: yeni bir askeri saldırıyı çok sayıda site aynı anda yazınca bildirim kaydı.

Benzer olay motoru yön söyleyemediği günlerde susar (yön oranı %30-70 arası). Kullanıcı ise
büyük bir gelişmeyi yine de bilmek ister (28.12.2026, ABD'nin Küba saldırısı). Bildirim gelişmeyi,
geçmiş saldırılara göre ilk gün eğilimini ve dayanağını (ml.events.saldiri), bir de piyasanın o
anki hareketini yazar. Kural (config/son_dakika.yaml):

1. Son `pencere_saat` saatte aynı ülkeye yönelik gerçekleşmiş bir saldırıyı anlatan en az
   `en_az_farkli_baslik` FARKLI başlık olmalı (tehdit, ihtimal, afet, grev ve mecaz elenir).
   Site değil başlık sayılır: tek ajans haberini onlarca site aynen kopyalar.
2. Gelişme yeni olmalı: önceki `gecmis_saat` saatten örneklenen GKG dosyalarında aynı ülke için
   en çok `gecmis_en_cok_site` site olmalı. Süren savaşlar bu şartla elenir.
3. Aynı ülke `tekrar_gun` içinde bir kez bildirilir.

Başlıklar GDELT GKG dosyalarından, actor_watch'ın zaten indirdiği metinden okunur. Aktör ve
ekonomi süzgecinden ÖNCE sayılır: o süzgeç Küba haberini ilk siteden 2 saat 45 dk sonra görmüştü.
"""

from __future__ import annotations

import html
import json
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

import pandas as pd
import psycopg

from ml.common.ayarlar import yukle
from ml.common.zaman import TSI
from ml.events import saldiri
from ml.events.classifier import aktor_bul
from ml.events.event_engine import etkili_tarih
from ml.events.olay_isle import Baglam, olay_isle
from ml.events.templates import gelisme_metni
from ml.features.calendar_align import tr_is_gunleri

log = logging.getLogger("gram_altin")

ADIM = timedelta(minutes=15)
_BASLIK = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>")

# {ülke adı: {site: [başlık, bağlantı]}}
Sinyal = dict[str, dict[str, list[str]]]


def ayar() -> dict:
    return yukle("son_dakika")


@cache
def _desenler() -> tuple[re.Pattern[str], list[tuple[str, re.Pattern[str]]]]:
    a = ayar()
    haric = re.compile("|".join(a["haric_kaliplar"]))
    ulkeler = []
    for u in a["ulkeler"]:
        ulke = rf"(?<!\w)(?:{u['desen']})"
        kaliplar = (rf"(?<!\w)(?:{k.replace('{ulke}', ulke)})" for k in a["saldiri_kaliplari"])
        ulkeler.append((u["ad"], re.compile("|".join(kaliplar))))
    return haric, ulkeler


def saldirilan_ulkeler(baslik: str) -> list[str]:
    """Başlık gerçekleşmiş bir saldırıyı anlatıyorsa hedef ülke(ler); değilse boş."""
    haric, ulkeler = _desenler()
    m = re.sub(r"[\"'’‘“”]", "", baslik.lower())
    if haric.search(m):
        return []
    return [ad for ad, desen in ulkeler if desen.search(m)]


def sinyal_topla(basliklar: Iterable[tuple[str, str, str]]) -> Sinyal:
    """(site, başlık, bağlantı) → ülke başına site → ilk haber."""
    s: Sinyal = {}
    for site, baslik, url in basliklar:
        for ulke in saldirilan_ulkeler(baslik):
            s.setdefault(ulke, {}).setdefault(site, [baslik, url])
    return s


def gkg_basliklari(metin: str) -> Iterable[tuple[str, str, str]]:
    """GKG dosya metninden (site, başlık, bağlantı)."""
    for ham in metin.split("\n"):
        m = _BASLIK.search(ham)
        if m is None:
            continue
        s = ham.split("\t", 5)
        if len(s) == 6 and s[3]:
            yield s[3], " ".join(html.unescape(m.group(1)).split()), s[4]


def birlestir(parcalar: Iterable[Sinyal]) -> Sinyal:
    s: Sinyal = {}
    for p in parcalar:
        for ulke, siteler in p.items():
            for site, haber in siteler.items():
                s.setdefault(ulke, {}).setdefault(site, haber)
    return s


def _damga(t: datetime) -> str:
    return f"{t.astimezone(UTC):%Y%m%d%H%M%S}"


@dataclass
class Durum:
    """Çalışmalar arasında taşınan sinyaller (Actions önbelleği). Kaybolursa yalnızca pencere
    yeniden dolar; tekrar bildirimi veri tabanı engeller."""

    dosyalar: dict[str, Sinyal] = field(default_factory=dict)  # GKG damgası → sinyal
    eski_konu: dict[str, str] = field(default_factory=dict)  # ülke → "yeni değil" kararının anı

    @classmethod
    def oku(cls, yol: Path) -> Durum:
        try:
            d = json.loads(yol.read_text(encoding="utf-8"))
            return cls(d["dosyalar"], d["eski_konu"])
        except FileNotFoundError:
            return cls()
        except (ValueError, KeyError, TypeError):
            log.warning("Son dakika durum dosyası bozuk; boş başlanıyor")
            return cls()

    def yaz(self, yol: Path, simdi: datetime) -> None:
        alt = _damga(simdi - timedelta(hours=ayar()["pencere_saat"] + 1))
        gun = _damga(simdi - timedelta(hours=12))
        d = {
            "dosyalar": {k: v for k, v in self.dosyalar.items() if k >= alt},
            "eski_konu": {k: v for k, v in self.eski_konu.items() if v >= gun},
        }
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


@dataclass(frozen=True)
class Gelisme:
    ulke: str
    siteler: dict[str, list[str]]

    @property
    def farkli_baslik(self) -> int:
        """Site adı eki ("... | Fox News") atıldıktan sonra farklı başlık sayısı."""
        return len({re.split(r" [|–—-] ", b)[0].strip().lower() for b, _ in self.siteler.values()})

    @property
    def baslik(self) -> str:
        """Temsilî başlık: en çok tekrarlanan; eşitlikte ilk görülen."""
        b = [x for x, _ in self.siteler.values()]
        return max(b, key=b.count)

    @property
    def url(self) -> str | None:
        """Temsilî başlığın ilk bağlantısı."""
        u = next(u for b, u in self.siteler.values() if b == self.baslik)
        return u if u.startswith(("http://", "https://")) else None


def adaylar(durum: Durum, simdi: datetime) -> list[Gelisme]:
    """Penceredeki farklı başlık sayısı eşiği geçen ülkeler, çoktan aza."""
    a = ayar()
    alt, ust = _damga(simdi - timedelta(hours=a["pencere_saat"])), _damga(simdi)
    s = birlestir(v for k, v in sorted(durum.dosyalar.items()) if alt < k <= ust)
    liste = [Gelisme(u, x) for u, x in s.items()]
    liste = [g for g in liste if g.farkli_baslik >= a["en_az_farkli_baslik"]]
    return sorted(liste, key=lambda g: -g.farkli_baslik)


def gecmis_zamanlari(simdi: datetime) -> list[datetime]:
    """Pencereden önceki dönemden eşit aralıklı GKG dosya zamanları."""
    a = ayar()
    u = simdi.astimezone(UTC).replace(second=0, microsecond=0)
    son = u - timedelta(minutes=u.minute % 15) - timedelta(hours=a["pencere_saat"])
    aralik = timedelta(hours=a["gecmis_saat"]) / a["gecmis_ornek"]
    adim = max(1, round(aralik / ADIM))
    return [son - ADIM * adim * k for k in range(1, a["gecmis_ornek"] + 1)]


def yeni_gelismeler(
    durum: Durum, simdi: datetime, dosya_oku: Callable[[datetime], str | None]
) -> list[Gelisme]:
    """Adaylardan gerçekten yeni olanlar. dosya_oku(t) → GKG metni ya da None (okunamadı).

    Geçmişin en az yarısı okunamazsa yenilik bilinemez: bildirim üretilmez, sonra yeniden denenir.
    """
    bekleyen = [g for g in adaylar(durum, simdi) if g.ulke not in durum.eski_konu]
    if not bekleyen:
        return []
    metinler = [m for t in gecmis_zamanlari(simdi) if (m := dosya_oku(t)) is not None]
    a = ayar()
    if len(metinler) < a["gecmis_ornek"] / 2:
        log.warning("Son dakika: geçmiş okunamadı (%d dosya); karar ertelendi", len(metinler))
        return []
    gecmis = birlestir(sinyal_topla(gkg_basliklari(m)) for m in metinler)
    yeni = []
    for g in bekleyen:
        eski = len(gecmis.get(g.ulke, {}))
        if eski > a["gecmis_en_cok_site"]:
            durum.eski_konu[g.ulke] = _damga(simdi)
            log.info("Son dakika: %s süren konu (geçmiş örnekte %d site)", g.ulke, eski)
        else:
            yeni.append(g)
    return yeni


# --------------------------------------------------------------------------- veri tabanı

TUR = saldiri.TUR


def _bildirildi_mi(conn: psycopg.Connection, ulke: str, kuru: bool) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM bildirim_log WHERE kuru_calistirma = %s "
            "AND starts_with(mesaj, %s) AND gonderim_t > now() - make_interval(days => %s))",
            (kuru, gelisme_metni(ulke).split(":")[0] + ":", ayar()["tekrar_gun"]),
        )
        return bool(cur.fetchone()[0])


def _olay_bul_ya_da_yaz(
    conn: psycopg.Connection, g: Gelisme, simdi: datetime
) -> tuple[int, bool] | None:
    """Gelişmenin olayı: (id, yeni mi). Aynı gün/aktör/tür kaydı başka ülkeye aitse None."""
    gun = simdi.astimezone(TSI).date()
    etkili = etkili_tarih(simdi, tr_is_gunleri(gun, gun + pd.Timedelta(days=15))).date()
    for aktor in dict.fromkeys((aktor_bul(g.baslik), None)):
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO olay (tur_id, aktor_id, tarih, olay_zamani, etkili_tarih, baslik, "
                "kaynak, kaynak_url, onemli) SELECT t.id, (SELECT id FROM aktor WHERE kod = %s), "
                "%s, %s, %s, %s, 'gdelt', %s, TRUE FROM olay_turu t WHERE t.kod = %s "
                "ON CONFLICT ON CONSTRAINT uq_olay_gun_aktor_tur "
                "DO UPDATE SET guncelleme_t = now() RETURNING id, (xmax = 0), baslik",
                (aktor, gun, simdi, etkili, g.baslik[:500], g.url, TUR),
            )
            olay_id, yeni, baslik = cur.fetchone()
        if yeni or g.ulke in saldirilan_ulkeler(baslik):
            return olay_id, yeni
    return None


def _mesaj(conn: psycopg.Connection, ulke: str, simdi: datetime) -> str:
    """Bildirim metni. Yön ya da canlı fiyat hesaplanamazsa bildirim onsuz gider."""
    d = None
    try:
        with conn.transaction():
            d = saldiri.degerlendir(saldiri.seriler(conn), simdi)
    except Exception as e:  # noqa: BLE001 — hesap hatası bildirimi engellemez
        log.warning("Son dakika: yön hesaplanamadı (%s)", type(e).__name__)
    return gelisme_metni(ulke, d, saldiri.piyasa_simdi(simdi))


def kaydet(
    conn: psycopg.Connection,
    g: Gelisme,
    simdi: datetime,
    kuru: bool,
    baglam: Baglam | None = None,
) -> bool:
    """Olay, haber ve bildirim kaydını yazar; bildirim yazıldıysa True. Commit çağırana aittir."""
    if _bildirildi_mi(conn, g.ulke, kuru):
        return False
    sonuc = _olay_bul_ya_da_yaz(conn, g, simdi)
    if sonuc is None:
        log.warning("Son dakika: %s için olay kaydı açılamadı", g.ulke)
        return False
    olay_id, yeni = sonuc
    if yeni:
        olay_isle(conn, olay_id, kuru, baglam=baglam, bildirim=False)
    with conn.cursor() as cur:
        # Haberler sekmesinde de görünsün: aktör/ekonomi süzgeci bu başlığı elemiş olabilir.
        cur.execute(
            "INSERT INTO haber (kaynak, baslik, url, dil, yayin_zamani, aktor_id, tur_id, "
            "olay_id, onemli) SELECT 'gdelt', %s, %s, 'en', %s, o.aktor_id, o.tur_id, o.id, TRUE "
            "FROM olay o WHERE o.id = %s AND NOT EXISTS (SELECT 1 FROM haber h "
            "WHERE h.kaynak = 'gdelt' AND h.baslik = %s "
            "AND h.yayin_zamani > %s::timestamptz - interval '2 days')",
            (g.baslik, g.url, simdi, olay_id, g.baslik, simdi),
        )
        cur.execute(
            "INSERT INTO bildirim_log (olay_id, h, kuru_calistirma, mesaj, alici_sayisi) "
            "VALUES (%s, 1, %s, %s, 0) ON CONFLICT DO NOTHING RETURNING id",
            (olay_id, kuru, _mesaj(conn, g.ulke, simdi)),
        )
        return cur.fetchone() is not None
