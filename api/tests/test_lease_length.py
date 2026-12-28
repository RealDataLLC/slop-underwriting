"""The lease length read from a PDF reaches the engine.

Run from the repo root: python3 -m unittest api.tests.test_lease_length
"""

import os
import unittest
from datetime import date, timedelta

for name in ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_ANON_KEY", "ANTHROPIC_API_KEY"):
    os.environ.setdefault(name, "http://unused.invalid")

from api.extraction import llm_extractor
from api.underwriting.engine import run_underwriting


def in_years(years):
    return (date.today() + timedelta(days=round(years * 365.25))).isoformat()


def reconcile(**lease):
    confident = {"property": 0.9, "tenant": 0.9}
    return llm_extractor.reconcile(
        {
            "property": {
                "name": "P", "address": "1 Test St", "property_type": "QSR",
                "building_square_footage": 9100,
            },
            "tenant": {"name": "Test Tenant"},
            "confidence": confident,
        },
        {
            "lease": {"type": "NNN", "base_rent_annual": 300_000, **lease},
            "confidence": {"lease": 0.9},
        },
        {
            "financials_as_stated": {
                "asking_price": 5_000_000, "asking_cap_rate": 0.06, "noi_year1": 300_000,
            },
            "confidence": {"financials": 0.9},
        },
    )


class LeaseLength(unittest.TestCase):
    def remaining(self, **lease):
        return reconcile(**lease)["deal_schema"]["lease"]["remaining_term_years"]

    def test_long_lease_is_in_place_for_the_whole_hold(self):
        for lease in ({"expiration_date": in_years(12)}, {"remaining_term_years": 12}):
            with self.subTest(lease=lease):
                result = reconcile(commencement_date="2020-01-01", **lease)
                self.assertFalse(result["human_review_required"])
                years = run_underwriting(result["deal_schema"])["cash_flow"]
                self.assertEqual({y["lease_status"] for y in years}, {"in_place"})
                self.assertGreater(years[0]["noi"], 295_000)

    def test_lease_ending_during_the_hold(self):
        result = reconcile(expiration_date=in_years(3))
        years = run_underwriting(result["deal_schema"])["cash_flow"]
        self.assertEqual([y["lease_status"] == "in_place" for y in years], [True] * 3 + [False] * 2)

    def test_date_wins_over_the_stated_term(self):
        self.assertEqual(self.remaining(expiration_date=in_years(8), remaining_term_years=10), 8)

    def test_unusable_date_falls_back_to_the_stated_term(self):
        self.assertEqual(self.remaining(expiration_date="Dec 2035", remaining_term_years=9), 9)

    def test_ended_lease_is_zero(self):
        self.assertEqual(self.remaining(expiration_date="2020-01-01"), 0)

    def test_missing_length_goes_to_review(self):
        result = reconcile(expiration_date=None, remaining_term_years=None)
        self.assertTrue(result["human_review_required"])
        self.assertIn("Remaining lease term not found", [c["message"] for c in result["conflicts"]])

    def test_prompt_asks_for_the_names_the_app_reads(self):
        for name in ("commencement_date", "expiration_date", "remaining_term_years"):
            self.assertIn(f'"{name}"', llm_extractor._LEASE_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
