-- Limit the underwriting storage buckets to the people who can see the deal.
--
-- Object paths in uw-source-documents:
--   {property_id}/{deal_id}/{filename}   a deal's documents
--   staging/{user_id}/{uuid}/{filename}  a smart upload before its deal exists
--
-- "Can see the deal" is not restated here. The subquery on uw_deals runs as the
-- signed-in user, so the RLS on uw_deals decides (project owner, or admin).
--
-- This database is shared with other apps, so being signed in is not enough.
-- An app user is someone with a row in public.profiles.
--
-- There is no UPDATE policy: the app never overwrites or moves a file.
-- uw-generated-outputs gets no policy at all: nothing in the app uses it yet, so
-- only the service role can reach it.

BEGIN;

DROP POLICY IF EXISTS "uw_source_docs_all" ON storage.objects;
DROP POLICY IF EXISTS "uw_generated_all" ON storage.objects;
DROP POLICY IF EXISTS "uw_source_docs_select" ON storage.objects;
DROP POLICY IF EXISTS "uw_source_docs_insert" ON storage.objects;
DROP POLICY IF EXISTS "uw_source_docs_delete" ON storage.objects;

-- SECURITY INVOKER on purpose: it must see only what the caller can see.
CREATE OR REPLACE FUNCTION public.uw_can_access_source_object(object_name text)
RETURNS boolean
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = ''
AS $$
    SELECT CASE
        WHEN (storage.foldername(object_name))[1] = 'staging' THEN
            (storage.foldername(object_name))[2] = (SELECT auth.uid())::text
            AND EXISTS (
                SELECT 1 FROM public.profiles p WHERE p.id = (SELECT auth.uid())
            )
        ELSE EXISTS (
            SELECT 1 FROM public.uw_deals d
            WHERE d.property_id::text = (storage.foldername(object_name))[1]
              AND d.id::text = (storage.foldername(object_name))[2]
        )
    END
$$;

REVOKE ALL ON FUNCTION public.uw_can_access_source_object(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.uw_can_access_source_object(text) TO authenticated;

CREATE POLICY "uw_source_docs_select" ON storage.objects
    FOR SELECT TO authenticated
    USING (bucket_id = 'uw-source-documents' AND public.uw_can_access_source_object(name));

CREATE POLICY "uw_source_docs_insert" ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (bucket_id = 'uw-source-documents' AND public.uw_can_access_source_object(name));

CREATE POLICY "uw_source_docs_delete" ON storage.objects
    FOR DELETE TO authenticated
    USING (bucket_id = 'uw-source-documents' AND public.uw_can_access_source_object(name));

COMMIT;
