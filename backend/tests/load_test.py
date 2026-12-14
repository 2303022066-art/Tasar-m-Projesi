"""Yük testi (FOG-01: 50 eşzamanlı istekte P95 < 2 sn) ve soğuk başlangıç ölçümü.

pytest tarafından toplanmaz (dosya adı test_ ile başlamaz); elle çalıştırılır.

Kip 1 — patlama (barındırılan sunucu için varsayılan):
  python backend/tests/load_test.py --url https://<api> --eszamanli 50 --tekrar 3 --ara 61
  Her turda 50 istek AYNI ANDA gönderilir. Tek IP'den gelindiği için istek sınırı
  (60/dk) aşılmasın diye turlar arasında 61 sn beklenir. Ölçüm ısınmış sunucuda yapılır:
  ölçümden önce bir ısınma isteği atılır ve ölçüme katılmaz.

Kip 2 — yerel yoğun test (yalnızca TRUST_PROXY=true ile çalışan YEREL sunucu):
  python backend/tests/load_test.py --url http://127.0.0.1:8000 \
      --eszamanli 50 --istek 1000 --sahte-ip
  Her sanal kullanıcı farklı bir X-Forwarded-For IP'si taşır (kullanıcı başına ≤ 60/dk).

Soğuk başlangıç:
  python backend/tests/load_test.py --url https://<api> --soguk
  Sunucu ≥ 15 dk boşta kaldıktan sonra tek /health isteğinin süresi (ısınma YOK).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import sys
import time

import httpx

UC_NOKTALAR = [
    "/health",
    "/fiyat?gun=30",
    "/haberler?limit=50",
    "/tahmin/guncel",
    "/tahmin/isabet?n=30",
    "/takvim?gun=30",
]


def yuzdelik(degerler: list[float], p: float) -> float:
    s = sorted(degerler)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p
    a, b = int(k), min(int(k) + 1, len(s) - 1)
    return s[a] + (s[b] - s[a]) * (k - a)


async def _istek(istemci: httpx.AsyncClient, yol: str, ip: str | None) -> tuple[str, int, float]:
    basliklar = {"X-Forwarded-For": ip} if ip else {}
    t0 = time.perf_counter()
    try:
        r = await istemci.get(yol, headers=basliklar)
        kod = r.status_code
    except httpx.HTTPError:
        kod = -1
    return yol, kod, time.perf_counter() - t0


async def patlama(url: str, eszamanli: int, tekrar: int, ara: float, olay_id: int | None):
    yollar = UC_NOKTALAR + ([f"/olaylar/{olay_id}"] if olay_id else [])
    sonuclar = []
    limits = httpx.Limits(max_connections=eszamanli, max_keepalive_connections=eszamanli)
    async with httpx.AsyncClient(base_url=url, timeout=30, limits=limits) as c:
        await c.get("/health")  # ısınma (ölçüme katılmaz)
        for i in range(tekrar):
            if i:
                await asyncio.sleep(ara)
            secim = [yollar[j % len(yollar)] for j in range(eszamanli)]
            sonuclar += await asyncio.gather(*(_istek(c, y, None) for y in secim))
    return sonuclar


async def yogun(url: str, eszamanli: int, istek: int, olay_id: int | None):
    yollar = UC_NOKTALAR + ([f"/olaylar/{olay_id}"] if olay_id else [])
    kuyruk: asyncio.Queue = asyncio.Queue()
    for j in range(istek):
        kuyruk.put_nowait(yollar[j % len(yollar)])
    sonuclar = []
    limits = httpx.Limits(max_connections=eszamanli, max_keepalive_connections=eszamanli)
    async with httpx.AsyncClient(base_url=url, timeout=30, limits=limits) as c:
        await c.get("/health")

        async def kullanici(no: int):
            ip = f"10.{no // 250}.{no % 250}.{random.randint(1, 250)}"
            while not kuyruk.empty():
                sonuclar.append(await _istek(c, kuyruk.get_nowait(), ip))

        await asyncio.gather(*(kullanici(n) for n in range(eszamanli)))
    return sonuclar


async def soguk(url: str) -> float:
    async with httpx.AsyncClient(base_url=url, timeout=120) as c:
        _, kod, sure = await _istek(c, "/health", None)
    print(f"Soğuk başlangıç /health: {sure:.3f} sn (HTTP {kod})")
    return sure


def raporla(sonuclar, esik: float) -> dict:
    sureler = [s for _, k, s in sonuclar if k == 200]
    kodlar: dict[int, int] = {}
    for _, k, _ in sonuclar:
        kodlar[k] = kodlar.get(k, 0) + 1
    ozet = {
        "istek": len(sonuclar),
        "basarili_200": len(sureler),
        "durum_kodlari": kodlar,
        "p50_sn": round(statistics.median(sureler), 4) if sureler else None,
        "p95_sn": round(yuzdelik(sureler, 0.95), 4) if sureler else None,
        "maks_sn": round(max(sureler), 4) if sureler else None,
    }
    uc = {}
    for y in sorted({y for y, _, _ in sonuclar}):
        s = [t for yy, k, t in sonuclar if yy == y and k == 200]
        if s:
            uc[y.split("?")[0]] = round(yuzdelik(s, 0.95), 4)
    ozet["uc_nokta_p95_sn"] = uc
    ozet["fog01_gecti"] = bool(sureler and ozet["p95_sn"] < esik and len(sureler) == len(sonuclar))
    return ozet


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--eszamanli", type=int, default=50)
    ap.add_argument("--tekrar", type=int, default=3)
    ap.add_argument("--ara", type=float, default=61.0)
    ap.add_argument("--istek", type=int, default=0, help=">0 ise yoğun kip (sahte IP gerekir)")
    ap.add_argument("--sahte-ip", action="store_true")
    ap.add_argument("--olay-id", type=int, default=None)
    ap.add_argument("--esik", type=float, default=2.0)
    ap.add_argument("--soguk", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if a.soguk:
        asyncio.run(soguk(a.url))
        return
    if a.istek > 0:
        if not a.sahte_ip:
            ap.error("--istek için --sahte-ip gerekir (tek IP 60/dk sınırına takılır)")
        sonuclar = asyncio.run(yogun(a.url, a.eszamanli, a.istek, a.olay_id))
    else:
        sonuclar = asyncio.run(patlama(a.url, a.eszamanli, a.tekrar, a.ara, a.olay_id))
    print(json.dumps(raporla(sonuclar, a.esik), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
