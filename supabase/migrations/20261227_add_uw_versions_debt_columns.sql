-- Every underwriting run inserts debt_schedule and debt_summary into
-- uw_versions (api/main.py), but the table lacked them, so the insert failed
-- and no run could be saved. Both are null when the run has no loan.

ALTER TABLE public.uw_versions
    ADD COLUMN IF NOT EXISTS debt_schedule jsonb,
    ADD COLUMN IF NOT EXISTS debt_summary  jsonb;

NOTIFY pgrst, 'reload schema';
