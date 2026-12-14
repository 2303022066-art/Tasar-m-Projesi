"""Tekrar denemeli (retry/backoff) HTTP oturumu."""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

KULLANICI_AJANI = "gram-altin-ai/0.1 (egitim projesi; acik kaynak)"


def oturum(deneme: int = 5, geri_cekilme: float = 1.5) -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=deneme,
        backoff_factor=geri_cekilme,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
        respect_retry_after_header=True,
    )
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = KULLANICI_AJANI
    return s
