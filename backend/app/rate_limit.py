"""Bellek içi kayan pencere istek sınırı (IP başına dakikada 60).

Tek örnek (tek süreç) için yeterlidir; çok örnekli dağıtımda sayaçlar paylaşılmaz.
"""

import math
import time
from collections import deque
from collections.abc import Callable

from starlette.requests import Request

from app.sabitler import ISTEK_PENCERESI_SN, ISTEK_SINIRI


class KayanPencere:
    def __init__(
        self,
        limit: int = ISTEK_SINIRI,
        pencere_sn: float = ISTEK_PENCERESI_SN,
        saat: Callable[[], float] = time.monotonic,
    ):
        self.limit = limit
        self.pencere = pencere_sn
        self.saat = saat
        self._kayitlar: dict[str, deque[float]] = {}
        self._temizlik_son = saat()

    def dene(self, anahtar: str) -> int | None:
        """İzin varsa None (ve sayar); aksi halde Retry-After saniyesi."""
        simdi = self.saat()
        self._temizle(simdi)
        kuyruk = self._kayitlar.setdefault(anahtar, deque())
        while kuyruk and kuyruk[0] <= simdi - self.pencere:
            kuyruk.popleft()
        if len(kuyruk) >= self.limit:
            return max(1, math.ceil(kuyruk[0] + self.pencere - simdi))
        kuyruk.append(simdi)
        return None

    def _temizle(self, simdi: float) -> None:
        if simdi - self._temizlik_son < self.pencere:
            return
        self._temizlik_son = simdi
        for anahtar in list(self._kayitlar):
            kuyruk = self._kayitlar[anahtar]
            while kuyruk and kuyruk[0] <= simdi - self.pencere:
                kuyruk.popleft()
            if not kuyruk:
                del self._kayitlar[anahtar]


def istemci_ip(request: Request, trust_proxy: bool, hops: int = 1, ip_basligi: str = "") -> str:
    """TRUST_PROXY açıksa istemci IP'si vekilin koyduğu bilgiden alınır.

    ip_basligi verilmişse (ör. cf-connecting-ip) önce o başlık okunur: Cloudflare bu başlığı
    her istekte kendisi yazar, istemcinin gönderdiği değeri ezer. Yoksa X-Forwarded-For'un
    sağdan hops. girdisi kullanılır; istemci en soldaki girdileri sahteleyebilir.
    """
    if trust_proxy and ip_basligi:
        deger = request.headers.get(ip_basligi, "").strip()
        if deger:
            return deger
    if trust_proxy:
        girdiler = [
            g.strip()
            for baslik in request.headers.getlist("x-forwarded-for")
            for g in baslik.split(",")
            if g.strip()
        ]
        if len(girdiler) >= hops:
            return girdiler[-hops]
    return request.client.host if request.client else "bilinmiyor"
