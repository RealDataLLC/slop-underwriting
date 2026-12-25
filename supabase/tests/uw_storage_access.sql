-- Who can reach the underwriting buckets. Any wrong answer stops the run.
-- Set expect_open=1 to assert the old, open behaviour instead (a control run
-- before the migration, so a pass afterwards means something).
\set ON_ERROR_STOP on

INSERT INTO auth.users VALUES
    ('00000000-0000-0000-0000-00000000000a', 'owner@example.com'),
    ('00000000-0000-0000-0000-00000000000b', 'other@example.com'),
    ('00000000-0000-0000-0000-00000000000c', 'admin@example.com'),
    ('00000000-0000-0000-0000-00000000000d', 'another-app@example.com');
INSERT INTO profiles (id, role) VALUES
    ('00000000-0000-0000-0000-00000000000a', 'broker'),
    ('00000000-0000-0000-0000-00000000000b', 'broker'),
    ('00000000-0000-0000-0000-00000000000c', 'admin');
INSERT INTO uw_projects (id, name, created_by) VALUES
    ('10000000-0000-0000-0000-000000000000', 'P', '00000000-0000-0000-0000-00000000000a');
INSERT INTO uw_properties (id, project_id, name) VALUES
    ('20000000-0000-0000-0000-000000000000', '10000000-0000-0000-0000-000000000000', 'Prop');
INSERT INTO uw_deals (id, property_id, created_by) VALUES
    ('30000000-0000-0000-0000-000000000000', '20000000-0000-0000-0000-000000000000',
     '00000000-0000-0000-0000-00000000000a');

\set deal '20000000-0000-0000-0000-000000000000/30000000-0000-0000-0000-000000000000/'

-- Every action one caller can take on one object, as letters: r(ead) i(nsert)
-- u(pdate) d(elete). Each attempt is undone.
CREATE FUNCTION pg_temp.allowed(who text, uid text, bucket text, path text)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE result text := ''; n int; action text;
BEGIN
    FOREACH action IN ARRAY ARRAY['r', 'i', 'u', 'd'] LOOP
        n := 0;
        BEGIN
            IF action <> 'i' THEN
                INSERT INTO storage.objects (bucket_id, name) VALUES (bucket, path);
            END IF;
            PERFORM set_config('request.jwt.claims',
                CASE WHEN uid IS NULL THEN '' ELSE json_build_object('sub', uid)::text END, true);
            EXECUTE format('SET LOCAL ROLE %I', who);
            CASE action
                WHEN 'r' THEN SELECT count(*) INTO n FROM storage.objects WHERE name = path;
                WHEN 'i' THEN INSERT INTO storage.objects (bucket_id, name) VALUES (bucket, path); n := 1;
                WHEN 'u' THEN UPDATE storage.objects SET name = path || 'x' WHERE name = path;
                              GET DIAGNOSTICS n = ROW_COUNT;
                WHEN 'd' THEN DELETE FROM storage.objects WHERE name = path;
                              GET DIAGNOSTICS n = ROW_COUNT;
            END CASE;
            RAISE EXCEPTION USING ERRCODE = 'UW001';  -- undo
        EXCEPTION
            WHEN SQLSTATE 'UW001' OR insufficient_privilege THEN
                IF n > 0 THEN result := result || action; END IF;
        END;
    END LOOP;
    RETURN result;
END $$;

CREATE TEMP TABLE cases (label text, who text, uid text, bucket text, path text, want text);
INSERT INTO cases VALUES
  ('anonymous, deal file',        'anon', NULL, 'uw-source-documents', :'deal' || 'om.pdf', ''),
  ('anonymous, staging file',     'anon', NULL, 'uw-source-documents', 'staging/x/y/om.pdf', ''),
  ('anonymous, bucket root',      'anon', NULL, 'uw-source-documents', 'om.pdf', ''),
  ('anonymous, generated file',   'anon', NULL, 'uw-generated-outputs', :'deal' || 'memo.pdf', ''),
  ('other app user, deal file',   'authenticated', '00000000-0000-0000-0000-00000000000d', 'uw-source-documents', :'deal' || 'om.pdf', ''),
  ('other app user, own staging', 'authenticated', '00000000-0000-0000-0000-00000000000d', 'uw-source-documents', 'staging/00000000-0000-0000-0000-00000000000d/y/om.pdf', ''),
  ('app user, not their deal',    'authenticated', '00000000-0000-0000-0000-00000000000b', 'uw-source-documents', :'deal' || 'om.pdf', ''),
  ('app user, not their staging', 'authenticated', '00000000-0000-0000-0000-00000000000b', 'uw-source-documents', 'staging/00000000-0000-0000-0000-00000000000a/y/om.pdf', ''),
  ('owner, generated file',       'authenticated', '00000000-0000-0000-0000-00000000000a', 'uw-generated-outputs', :'deal' || 'memo.pdf', ''),
  ('owner, another app''s bucket','authenticated', '00000000-0000-0000-0000-00000000000a', 'another-app', :'deal' || 'om.pdf', ''),
  ('owner, bucket root',          'authenticated', '00000000-0000-0000-0000-00000000000a', 'uw-source-documents', 'om.pdf', ''),
  ('owner, deal file',            'authenticated', '00000000-0000-0000-0000-00000000000a', 'uw-source-documents', :'deal' || 'om.pdf', 'rid'),
  ('owner, own staging',          'authenticated', '00000000-0000-0000-0000-00000000000a', 'uw-source-documents', 'staging/00000000-0000-0000-0000-00000000000a/y/om.pdf', 'rid'),
  ('admin, someone''s deal file', 'authenticated', '00000000-0000-0000-0000-00000000000c', 'uw-source-documents', :'deal' || 'om.pdf', 'rid'),
  ('server key, deal file',       'service_role', NULL, 'uw-source-documents', :'deal' || 'om.pdf', 'riud'),
  ('server key, generated file',  'service_role', NULL, 'uw-generated-outputs', :'deal' || 'memo.pdf', 'riud');

\if :{?expect_open}
UPDATE cases SET want = CASE WHEN bucket LIKE 'uw-%' THEN 'riud' ELSE '' END;
\endif

CREATE TEMP TABLE results AS
SELECT label, want, pg_temp.allowed(who, uid, bucket, path) AS got FROM cases;
SELECT CASE WHEN got = want THEN 'ok  ' ELSE 'FAIL' END AS " ", label, got AS allowed, want FROM results;

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM results WHERE got <> want) THEN
        RAISE EXCEPTION 'storage access is wrong for at least one caller';
    END IF;
END $$;
