# Gram Altın AI API (backend)

Okuma ağırlıklı FastAPI hizmeti. Sözleşme: `openapi.yaml` (kilitli). ml/ paketini içe aktarmaz.
Veri tabanına yalnızca SELECT yapar; tek yazma yolu cihaz belirteci kaydı/silmedir.

## Ortam değişkenleri

| Değişken | Anlamı |
|---|---|
| `DATABASE_URL` | PostgreSQL bağlantı dizesi (zorunlu; yoksa `/health` 503 döner). Yerelde repo kökündeki `.env` okunur. |
| `API_CORS_ORIGINS` | Virgülle ayrılmış izinli origin listesi. Boşsa CORS ara katmanı yoktur. |
| `TRUST_PROXY` | `true` ise istemci IP'si `X-Forwarded-For`'dan alınır (varsayılan `false`: `request.client.host`). |
| `TRUST_PROXY_HOPS` | Güvenilir vekil sayısı (varsayılan 1): sağdan N. girdi kullanılır. Sol girdiler istemci tarafından sahtelenebildiği için kullanılmaz; girdi sayısı yetersizse `client.host`. |
| `FORCE_HTTPS` | `true` ise `X-Forwarded-Proto: http` istekleri 308 ile https'e yönlenir; her yanıta `Strict-Transport-Security` eklenir. |
| `PORT` | Docker çalıştırmasında dinlenen port (varsayılan 8000). |

## Çalıştırma

    pip install -r backend/requirements.txt
    python -m uvicorn app.main:app --app-dir backend --port 8000   # Windows: + --loop asyncio:SelectorEventLoop
    python -m pytest backend/tests -q          # DATABASE_URL yoksa DB testleri atlanır
    docker build -t gram-altin-api backend

Windows notu: psycopg async, ProactorEventLoop ile çalışmaz. Testler Selector döngüsü kullanır;
uvicorn'u Windows'ta `--loop asyncio:SelectorEventLoop` ile başlatın (Linux/Docker'da gerekmez).

## Uç noktalar

`GET /health`, `GET /fiyat?gun`, `GET /haberler?limit&aktor&tur&yalnizca_onemli`,
`GET /tahmin/guncel`, `GET /tahmin/isabet?n&ufuk`, `GET /olaylar/{id}`, `GET /takvim?gun`,
`POST /devices`, `DELETE /devices/{token}` (her zaman 204).

Hata gövdeleri her zaman `{"hata": ..., "ayrinti": ...}` biçimindedir (422'de ayrinti = `[{alan, mesaj}]`).

## Kararlar

* İstek sınırı: IP başına dakikada 60, kayan pencere, bellek içi (tek örnek varsayımı; çok örnekte
  sayaçlar paylaşılmaz). Aşılırsa 429 + `Retry-After`.
* `guncel_degil`: beklenen = D'den kesin önceki son TR iş günü, D = (TSİ şimdi - 9 saat).tarihi;
  iş günü = Pzt-Cum eksi `holidays` TR resmî tatilleri.
* `/fiyat` `usd_try` = `gram * 31,1035 / ons_usd` (gram türetiminde kullanılan, değer tarihine
  damgalı EVDS kurunun örtük değeri).
* `DELETE /devices/{token}` yol parametresini doğrulamaz (idempotent 204).
