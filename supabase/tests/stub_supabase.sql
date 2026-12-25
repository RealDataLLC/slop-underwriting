-- The parts of a Supabase database that the underwriting migrations rely on,
-- for a plain local Postgres. Test use only.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;

CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY, email text);
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT (NULLIF(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid
$$;

CREATE SCHEMA storage;
CREATE TABLE storage.buckets (id text PRIMARY KEY, public boolean NOT NULL DEFAULT false);
CREATE TABLE storage.objects (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    bucket_id text REFERENCES storage.buckets(id),
    name text,
    UNIQUE (bucket_id, name)
);
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
CREATE FUNCTION storage.foldername(name text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
    SELECT (string_to_array(name, '/'))[1 : array_length(string_to_array(name, '/'), 1) - 1]
$$;

-- Supabase grants these broadly and relies on RLS.
GRANT USAGE ON SCHEMA public, auth, storage TO anon, authenticated, service_role;
GRANT ALL ON storage.objects, storage.buckets TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon, authenticated, service_role;

INSERT INTO storage.buckets (id) VALUES
    ('uw-source-documents'), ('uw-generated-outputs'), ('another-app');

-- The development policies that 20261225_restrict_uw_storage.sql replaces.
CREATE POLICY "uw_source_docs_all" ON storage.objects
    FOR ALL USING (bucket_id = 'uw-source-documents')
    WITH CHECK (bucket_id = 'uw-source-documents');
CREATE POLICY "uw_generated_all" ON storage.objects
    FOR ALL USING (bucket_id = 'uw-generated-outputs')
    WITH CHECK (bucket_id = 'uw-generated-outputs');
