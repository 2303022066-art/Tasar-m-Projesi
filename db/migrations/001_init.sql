-- =====================================================================
-- 001_init.sql — Gram Altın AI veri sözleşmesi (Faz 0'da kilitlendi)
-- Hedef: PostgreSQL 16+ (UNIQUE NULLS NOT DISTINCT için PG15+ gerekir)
-- Kural: Bu dosya değiştirilmez. Şema değişikliği = yeni migration
--        (002_*.sql) + faz raporunda gerekçe.
-- Birimler:
--   * Tüm getiriler doğal log getiridir (0.006 = yaklaşık +%0,6).
--   * Tüm zaman damgaları TIMESTAMPTZ (UTC saklanır); "tarih" alanları
--     Türkiye iş günü takvimindeki işlem günüdür (DATE).
--   * Şema ürün bağımsızdır; güz döneminde yalnızca XAUTRY uygulanır.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- urun: tahmin edilen ürünler
-- ---------------------------------------------------------------------
CREATE TABLE urun (
    id          SMALLSERIAL PRIMARY KEY,
    kod         VARCHAR(16) NOT NULL UNIQUE,
    ad          TEXT        NOT NULL,
    aktif       BOOLEAN     NOT NULL DEFAULT TRUE,
    olusturma_t TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Referans verisi (sahte veri değildir): tek uygulanan ürün.
INSERT INTO urun (kod, ad) VALUES ('XAUTRY', 'Gram Altın (TL)');

-- ---------------------------------------------------------------------
-- gunluk_fiyat: ürünün günlük kapanış fiyatı (gram altın TL/gr)
-- ---------------------------------------------------------------------
CREATE TABLE gunluk_fiyat (
    id           BIGSERIAL PRIMARY KEY,
    urun_id      SMALLINT         NOT NULL REFERENCES urun (id),
    tarih        DATE             NOT NULL,
    kapanis      DOUBLE PRECISION NOT NULL CHECK (kapanis > 0),
    kaynak       TEXT             NOT NULL,          -- ör. 'evds', 'turetilmis:ONS_USD*USDTRY/31.1035'
    guncelleme_t TIMESTAMPTZ      NOT NULL DEFAULT now(),
    CONSTRAINT uq_gunluk_fiyat UNIQUE (urun_id, tarih)
);

-- ---------------------------------------------------------------------
-- gosterge: ürün bağımsız makro/piyasa göstergeleri (ham, kaynak takvimi)
--   kod listesi config/gostergeler.yaml'da sabittir.
--   yayin_t: değerin kesinleşip erişilebilir olduğu an (sızıntı denetimi).
-- ---------------------------------------------------------------------
CREATE TABLE gosterge (
    id           BIGSERIAL PRIMARY KEY,
    kod          VARCHAR(32)      NOT NULL,
    tarih        DATE             NOT NULL,          -- gözlem tarihi (kaynağın kendi takvimi)
    deger        DOUBLE PRECISION NOT NULL,
    kaynak       TEXT             NOT NULL,          -- 'yfinance' | 'evds' | 'fred' | 'gpr' | 'turetilmis'
    yayin_t      TIMESTAMPTZ,                        -- biliniyorsa; yoksa ek_gecikme kuralı uygulanır
    guncelleme_t TIMESTAMPTZ      NOT NULL DEFAULT now(),
    CONSTRAINT uq_gosterge UNIQUE (kod, tarih)
);

-- ---------------------------------------------------------------------
-- olay_turu: 14 yönlü olay türü (config/olay_turleri.yaml'dan seed)
-- ---------------------------------------------------------------------
CREATE TABLE olay_turu (
    id         SMALLSERIAL PRIMARY KEY,
    kod        VARCHAR(48) NOT NULL UNIQUE,
    ad         TEXT        NOT NULL,
    ust_tur    VARCHAR(48) NOT NULL,
    eylem_yonu VARCHAR(32) NOT NULL,
    aktif      BOOLEAN     NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------
-- aktor: izlenen kurum ve kişiler (config/aktorler.yaml'dan seed)
-- ---------------------------------------------------------------------
CREATE TABLE aktor (
    id                SERIAL PRIMARY KEY,
    kod               VARCHAR(48) NOT NULL UNIQUE,
    ad                TEXT        NOT NULL,
    kategori          VARCHAR(16) NOT NULL CHECK (kategori IN ('kurum', 'kisi')),
    unvan             TEXT,
    kurum_id          INTEGER REFERENCES aktor (id),
    anahtar_kelimeler TEXT[]      NOT NULL DEFAULT '{}',
    aktif             BOOLEAN     NOT NULL DEFAULT TRUE,
    guncelleme_t      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- olay: tarihsel katalog + canlı tespit edilen olaylar
--   tarih        : olayın gerçekleştiği/açıklandığı gün (yerel)
--   olay_zamani  : biliniyorsa kesin an (ör. FOMC 21.00 TSİ)
--   etkili_tarih : t_b — olayın etkilediği İLK XAUTRY kapanışı
--                  (kapanış sonrası açıklanan olay ertesi iş gününe aittir)
--   motor_sonucu : olay motoru çıktısı (h=1 ve h=5); API yalnızca okur
-- Aynı gün + aynı aktör + aynı tür = tek olay (aktörsüz olaylar dahil).
-- ---------------------------------------------------------------------
CREATE TABLE olay (
    id           BIGSERIAL PRIMARY KEY,
    tur_id       SMALLINT    NOT NULL REFERENCES olay_turu (id),
    aktor_id     INTEGER     REFERENCES aktor (id),
    tarih        DATE        NOT NULL,
    olay_zamani  TIMESTAMPTZ,
    etkili_tarih DATE        NOT NULL,
    baslik       TEXT        NOT NULL,
    etki_yorumu  TEXT,
    onay_durumu  VARCHAR(16) NOT NULL DEFAULT 'otomatik'
                 CHECK (onay_durumu IN ('otomatik', 'elle_onaylandi')),
    kaynak       TEXT        NOT NULL,               -- ör. 'fomc_arsiv', 'tcmb_ppk', 'gpr_sicrama', 'gdelt', 'rss:fed'
    kaynak_url   TEXT,
    onemli       BOOLEAN     NOT NULL DEFAULT FALSE,
    motor_sonucu JSONB,
    olusturma_t  TIMESTAMPTZ NOT NULL DEFAULT now(),
    guncelleme_t TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_olay_etkili_tarih CHECK (etkili_tarih >= tarih),
    CONSTRAINT uq_olay_gun_aktor_tur UNIQUE NULLS NOT DISTINCT (tur_id, aktor_id, tarih)
);

CREATE INDEX ix_olay_tur_etkili  ON olay (tur_id, etkili_tarih);
CREATE INDEX ix_olay_aktor_tarih ON olay (aktor_id, tarih) WHERE aktor_id IS NOT NULL;
CREATE INDEX ix_olay_tarih       ON olay (tarih DESC);

-- ---------------------------------------------------------------------
-- haber: RSS/GDELT başlıkları (tam metin YOK: başlık + özet + bağlantı)
--   duygu_skoru = P(pozitif) - P(negatif), ProsusAI/finbert, [-1, 1]
-- ---------------------------------------------------------------------
CREATE TABLE haber (
    id            BIGSERIAL PRIMARY KEY,
    kaynak        TEXT        NOT NULL,
    baslik        TEXT        NOT NULL,
    ozet          TEXT,
    url           TEXT,
    dil           VARCHAR(8),
    yayin_zamani  TIMESTAMPTZ NOT NULL,
    cekilme_t     TIMESTAMPTZ NOT NULL DEFAULT now(),
    duygu_skoru   DOUBLE PRECISION CHECK (duygu_skoru BETWEEN -1 AND 1),
    duygu_etiketi VARCHAR(8) CHECK (duygu_etiketi IN ('pozitif', 'negatif', 'notr')),
    aktor_id      INTEGER  REFERENCES aktor (id),
    tur_id        SMALLINT REFERENCES olay_turu (id),
    olay_id       BIGINT   REFERENCES olay (id) ON DELETE SET NULL,
    onemli        BOOLEAN     NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_haber UNIQUE (kaynak, baslik, yayin_zamani)
);

CREATE INDEX ix_haber_yayin ON haber (yayin_zamani DESC);
CREATE INDEX ix_haber_aktor ON haber (aktor_id, yayin_zamani DESC) WHERE aktor_id IS NOT NULL;
CREATE INDEX ix_haber_tur   ON haber (tur_id, yayin_zamani DESC)   WHERE tur_id IS NOT NULL;
CREATE INDEX ix_haber_olay  ON haber (olay_id) WHERE olay_id IS NOT NULL;

-- ---------------------------------------------------------------------
-- tahmin: günlük yön + aralık tahmini (h = 1 ve 5 iş günü)
--   tarih         : tahminin dayandığı son kesinleşmiş XAUTRY kapanışı (t)
--   hedef_tarih   : t + h iş günü
--   yon_olasiligi : P(log getiri > 0)
--   alt/tipik/ust : Q10 / Q50 / Q90 log getiri
--   ornek_sayisi, yukari_orani, benzer_olaylar_json : tahmin günündeki en
--                   son önemli olayın olay motoru istatistiği (yoksa NULL)
--   kanal_aciklama: {"pencere_gun":1|5,"ons_katkisi":..,"kur_katkisi":..,"toplam":..}
--   gerceklesen_getiri: hedef_tarih kapanışı oluşunca doldurulur (isabet karnesi)
--   veri_durumu   : kaynak bazında durum, ör. {"evds":"ok","fred":"atlandi"}
-- ---------------------------------------------------------------------
CREATE TABLE tahmin (
    id                  BIGSERIAL PRIMARY KEY,
    urun_id             SMALLINT         NOT NULL REFERENCES urun (id),
    tarih               DATE             NOT NULL,
    ufuk_gun            SMALLINT         NOT NULL CHECK (ufuk_gun IN (1, 5)),
    hedef_tarih         DATE             NOT NULL,
    yon_olasiligi       DOUBLE PRECISION NOT NULL CHECK (yon_olasiligi BETWEEN 0 AND 1),
    alt_sinir           DOUBLE PRECISION NOT NULL,
    tipik_getiri        DOUBLE PRECISION NOT NULL,
    ust_sinir           DOUBLE PRECISION NOT NULL,
    ornek_sayisi        INTEGER CHECK (ornek_sayisi >= 0),
    yukari_orani        DOUBLE PRECISION CHECK (yukari_orani BETWEEN 0 AND 1),
    benzer_olaylar_json JSONB,
    kanal_aciklama      JSONB,
    gerceklesen_getiri  DOUBLE PRECISION,
    model_surumu        TEXT             NOT NULL,
    saf_modeli_gecti    BOOLEAN,                     -- NULL: değerlendirilmedi
    veri_durumu         JSONB,
    olusturma_t         TIMESTAMPTZ      NOT NULL DEFAULT now(),
    CONSTRAINT ck_tahmin_aralik CHECK (alt_sinir <= tipik_getiri AND tipik_getiri <= ust_sinir),
    CONSTRAINT ck_tahmin_hedef  CHECK (hedef_tarih > tarih),
    CONSTRAINT uq_tahmin UNIQUE (urun_id, tarih, ufuk_gun)
);

CREATE INDEX ix_tahmin_urun_tarih ON tahmin (urun_id, tarih DESC);

-- ---------------------------------------------------------------------
-- takvim: Fed / TCMB / PBOC toplantıları ve önemli ABD veri açıklamaları
-- ---------------------------------------------------------------------
CREATE TABLE takvim (
    id           BIGSERIAL PRIMARY KEY,
    tarih        DATE        NOT NULL,
    zaman        TIMESTAMPTZ,
    tip          VARCHAR(24) NOT NULL CHECK (tip IN ('toplanti', 'veri_aciklamasi')),
    baslik       TEXT        NOT NULL,
    aktor_id     INTEGER REFERENCES aktor (id),
    kaynak_url   TEXT,
    guncelleme_t TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_takvim UNIQUE (tarih, baslik)
);

CREATE INDEX ix_takvim_tarih ON takvim (tarih);

-- ---------------------------------------------------------------------
-- cihaz: FCM token kaydı (hesap yok; yalnızca Android)
-- ---------------------------------------------------------------------
CREATE TABLE cihaz (
    id                 BIGSERIAL PRIMARY KEY,
    bildirim_belirteci TEXT        NOT NULL UNIQUE CHECK (length(bildirim_belirteci) BETWEEN 20 AND 4096),
    platform           VARCHAR(16) NOT NULL DEFAULT 'android' CHECK (platform IN ('android')),
    kayit_t            TIMESTAMPTZ NOT NULL DEFAULT now(),
    son_gorulme_t      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- bildirim_log: mükerrer bildirim engeli (ER diyagramına eklenen tablo)
--   Ya olay bildirimi (olay_id) ya da günlük tahmin bildirimi (tahmin_id).
--   kuru_calistirma kayıtları gerçek gönderimi engellemez.
-- ---------------------------------------------------------------------
CREATE TABLE bildirim_log (
    id              BIGSERIAL PRIMARY KEY,
    olay_id         BIGINT   REFERENCES olay (id)   ON DELETE CASCADE,
    tahmin_id       BIGINT   REFERENCES tahmin (id) ON DELETE CASCADE,
    h               SMALLINT NOT NULL CHECK (h IN (1, 5)),
    kuru_calistirma BOOLEAN  NOT NULL,
    mesaj           TEXT     NOT NULL,
    alici_sayisi    INTEGER  NOT NULL DEFAULT 0,
    basarili_sayisi INTEGER  NOT NULL DEFAULT 0,
    gonderim_t      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_bildirim_hedef CHECK ((olay_id IS NULL) <> (tahmin_id IS NULL)),
    CONSTRAINT uq_bildirim_olay   UNIQUE (olay_id, h, kuru_calistirma),
    CONSTRAINT uq_bildirim_tahmin UNIQUE (tahmin_id, h, kuru_calistirma)
);

COMMIT;
