-- API için en az yetkili rol (Neon'da BİR KEZ, sahibi olan rolle çalıştırılır).
-- Parola depoya girmez; psql değişkeniyle verilir:
--   psql "$NEON_SAHIP_URL" -v ON_ERROR_STOP=1 -v api_sifre="'<güçlü-parola>'" -f db/roller.sql
-- API: tüm tablolarda yalnızca SELECT; cihaz tablosunda ek olarak INSERT/UPDATE/DELETE.
-- ml/ hattı (GitHub Actions) sahip rolüyle yazmaya devam eder.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'api_okuyucu') THEN
        CREATE ROLE api_okuyucu LOGIN;
    END IF;
END
$$;

ALTER ROLE api_okuyucu WITH LOGIN PASSWORD :api_sifre;
ALTER ROLE api_okuyucu SET statement_timeout = '5s';

DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO api_okuyucu', current_database());
END
$$;
GRANT USAGE ON SCHEMA public TO api_okuyucu;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO api_okuyucu;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO api_okuyucu;
GRANT INSERT, UPDATE, DELETE ON cihaz TO api_okuyucu;
GRANT USAGE ON SEQUENCE cihaz_id_seq TO api_okuyucu;
