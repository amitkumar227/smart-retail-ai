-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Create a restricted application role that CANNOT bypass Row-Level Security
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'smartretail_app') THEN
        CREATE ROLE smartretail_app WITH LOGIN PASSWORD 'smartretail_app_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE smartretail TO smartretail_app;
GRANT USAGE ON SCHEMA public TO smartretail_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO smartretail_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO smartretail_app;
