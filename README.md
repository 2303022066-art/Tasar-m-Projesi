# Gram Altın Yön Tahmini ve Olay Uyarıları

> **Projeye yeni katılıyorsan önce [Geliştirici Rehberi](docs/GELISTIRICI_REHBERI.md)'ni oku:** bağlı servisler, otomatik işler, yerel kurulum, güvenlik kuralları ve açık işler orada.

## Proje özeti

Bu proje, gram altın için kısa vadeli yön tahmini üreten ve belirli olaylar (ör. önemli aktörlerin açıklamaları) gerçekleştiğinde uyarı gönderen bir üniversite tasarım projesidir. Veriler zamanlanmış hatlarla toplanır, modeller günlük olarak çalıştırılır ve sonuçlar bir Android uygulamasında gösterilir. Çıktılar yalnızca akademik amaçlıdır.

## Mimari

```mermaid
flowchart LR
    GA1["GitHub Actions: daily_pipeline (TSİ 05.30)"] --> ML["ml/ CLI"]
    GA2["GitHub Actions: actor_watch (20 dakikada bir)"] --> ML
    ML --> DB[("PostgreSQL (barındırılan)")]
    ML -- "FCM bildirimi" --> FCM["Firebase Cloud Messaging"]
    API["FastAPI (salt okuma + /devices)"] --> DB
    APP["Flutter Android"] --> API
    FCM --> APP
```

## Klasör yapısı

| Klasör | Açıklama |
| --- | --- |
| `ml/` | Python ML CLI betikleri ve testleri |
| `backend/` | FastAPI uygulaması ve `openapi.yaml` |
| `mobile/` | Flutter Android uygulaması |
| `db/migrations/` | SQL migrasyonları |
| `config/` | YAML yapılandırma dosyaları |
| `docs/` | Dokümanlar ve faz raporları |
| `.github/workflows/` | CI ve zamanlanmış iş akışları |

## Kurulum

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
docker compose up -d db
docker compose exec -T db psql -U gram -d gram_altin -v ON_ERROR_STOP=1 -f /migrations/001_init.sql
```

Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
docker compose up -d db
docker compose exec -T db psql -U gram -d gram_altin -v ON_ERROR_STOP=1 -f /migrations/001_init.sql
```

Kontroller: `ruff check .`, `ruff format --check .`, `pytest`.

## Ortam değişkenleri

| Değişken | Açıklama |
| --- | --- |
| `DATABASE_URL` | PostgreSQL bağlantı adresi |
| `TCMB_EVDS_API_KEY` | TCMB EVDS API anahtarı |
| `FRED_API_KEY` | FRED API anahtarı |
| `FCM_SERVICE_ACCOUNT_JSON` | Firebase servis hesabı (JSON içeriği veya yol); asla commit edilmez |
| `API_CORS_ORIGINS` | İzin verilen CORS kaynakları (virgülle ayrılmış) |
| `BILDIRIM_KURU_CALISTIRMA` | `true` ise bildirim gönderilmez, yalnızca loglanır (üretimde `false`) |
| `POSTGRES_PASSWORD` | Yalnızca yerel docker veritabanı için |

## Ücretsiz katman sınırları

**Seçilen barındırılan veri tabanı: Neon (Free).** Bilgiler 2026-12-14'te resmî sayfalardan alınmıştır.

| Konu | Neon Free | Supabase Free (karşılaştırma) |
|---|---|---|
| Depolama | Proje başına 1 GB | Proje başına 500 MB |
| Hesaplama | Proje başına ayda 100 CU-saat | — |
| Uyku / duraklatma | 5 dk boşta kalınca uyur, ilk bağlantıda birkaç yüz ms içinde **kendiliğinden** uyanır | 7 günlük düşük etkinlikte proje duraklatılabilir; geri açma panelden **elle** yapılır |
| Veri çıkışı (egress) | Proje başına ayda 5 GB; aşılırsa bağlantılar dönem sonuna kadar reddedilir | 5 GB |
| Havuzlama | PgBouncer (transaction mode), `-pooler` uç noktası | Supavisor (paylaşımlı) |

Gerekçe: Hat 20 dakikada bir ve her gün yazıyor, ama kimse elle müdahale etmeyecek. Supabase'in elle geri açma gerektiren duraklatması bu kullanım için risk. Neon kendiliğinden uyanıyor. Tahmini kullanım (< 200 MB veri, 0,25 CU) sınırların çok altında.

Notlar:
- Neon projesi **PostgreSQL 18.7** ile çalışıyor (yeni projelerde varsayılan). Yerel `docker-compose` ve CI da aynı sürümü (`postgres:18.7-alpine`) kullanır. Şema `UNIQUE NULLS NOT DISTINCT` kullandığı için en az PG15 gerekir.
- API, bağlantı dizesinde `-pooler` uç noktasını kullanır. Migration'lar doğrudan (pooler olmayan) uç noktadan uygulanır.
- Uyuyan veri tabanının ilk sorgusu birkaç yüz ms gecikir. API'nin P95 ölçümü ısınmış sunucuda yapılır.

Kaynaklar: https://neon.com/docs/introduction/plans · https://neon.com/docs/introduction/auto-suspend · https://supabase.com/pricing · https://supabase.com/docs/guides/platform/going-into-prod

## GitHub Actions notları

- Cron ifadeleri UTC'dir; TSİ = UTC+3 (TSİ 05.30 = 02.30 UTC).
- Zamanlanmış çalıştırmalar gecikebilir; tam zamanında başlamaları garanti değildir.
- Genel (public) depolarda, 60 gün boyunca depo etkinliği olmazsa zamanlanmış iş akışları devre dışı bırakılır; Actions sekmesinden yeniden etkinleştirilmesi gerekir.
- Öneri (henüz karar verilmedi, uygulanmadı): bunu önlemek için aylık bir bakım iş akışı eklenebilir.

## Fazlar

| Faz | Durum |
| --- | --- |
| Faz 0 | tamamlandı |
| Faz 1 | tamamlandı |
| Faz 2 | tamamlandı |
| Faz 3 | tamamlandı |
| Faz 4 | tamamlandı (API Render'da, veri tabanı Neon'da) |
| Faz 5 | [rapor](docs/faz_raporlari/FAZ_5.md): teslimler canlıda, gerçek bildirim açık, uçtan uca senaryo geçti; 3 günlük log 21.12'de dolacak, 60 dk bildirim ölçütü 20 dk zamanlamayla yeniden ölçülüyor |

## Yasal uyarı

Bu içerik yatırım tavsiyesi değildir.
