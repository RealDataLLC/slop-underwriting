"""Rent increases and lease type read from a PDF reach the engine.

Run from the repo root: python3 -m unittest api.tests.test_rent
"""

import unittest
from datetime import date

from api.tests.test_lease_length import in_years, llm_extractor, reconcile
from api.underwriting.engine import run_underwriting

RENT = 300_000


def underwrite(**lease):
    result = reconcile(expiration_date=in_years(12), **lease)
    return result, run_underwriting(result["deal_schema"])


def rents(*bumps, **lease):
    _, out = underwrite(rent_bumps=list(bumps), **lease)
    return [round(year["scheduled_rent"]) for year in out["rent_schedule"]]


def messages(*bumps, **lease):
    result, _ = underwrite(rent_bumps=list(bumps), **lease)
    flagged = result["deal_schema"]["extraction_metadata"]["flagged_fields"]
    assert result["human_review_required"] == bool(flagged)
    return flagged


class RentIncreases(unittest.TestCase):
    def test_each_kind_starts_in_its_year(self):
        # Two years away: years 1 and 2 at today's rent, year 3 on at the new one.
        for bump in (
            {"bump_type": "Fixed-Pct", "bump_value": 0.10},
            {"bump_type": "CPI", "bump_value": 0.10},
            {"bump_type": "Flat", "bump_value": 30_000},
            {"new_annual_rent": 330_000},
            {"new_rent_monthly": 27_500},
        ):
            with self.subTest(bump=bump):
                bump = {"effective_date": in_years(2), **bump}
                self.assertEqual(rents(bump), [RENT] * 2 + [330_000] * 3)

    def test_increases_compound(self):
        got = rents(*(
            {"effective_date": in_years(n), "bump_type": "Fixed-Pct", "bump_value": 0.02}
            for n in range(1, 5)
        ))
        self.assertEqual(got, [round(RENT * 1.02 ** n) for n in range(5)])

    def test_past_percentage_is_not_applied_again(self):
        past = {"effective_date": in_years(-3), "bump_type": "Fixed-Pct", "bump_value": 0.10}
        self.assertEqual(rents(past), [RENT] * 5)
        coming = {"effective_date": in_years(1), "bump_type": "Fixed-Pct", "bump_value": 0.10}
        self.assertEqual(rents(past, coming), [RENT] + [330_000] * 4)

    def test_lease_year_becomes_a_date(self):
        today = date.today()
        start = today.replace(year=today.year - 3, day=min(today.day, 28)).isoformat()
        # Lease year 6 starts five years after commencement, two years from now.
        bump = {"year_number": 6, "bump_type": "Fixed-Pct", "bump_value": 0.10}
        self.assertEqual(rents(bump, commencement_date=start), [RENT] * 2 + [330_000] * 3)

    def test_leap_day_commencement(self):
        bump = {"year_number": 2, "bump_value": 0.1}
        self.assertEqual(messages(bump, commencement_date="2024-02-29"), [])

    def test_unusable_increases_are_flagged(self):
        self.assertEqual(
            messages({"bump_type": "Fixed-Pct", "bump_value": 0.10}), ["Rent increase 1 has no date"]
        )
        self.assertEqual(
            messages({"effective_date": in_years(1), "bump_type": "CPI"}),
            ["Rent increase 1 has no amount"],
        )
        self.assertEqual(messages({"effective_date": in_years(1), "new_annual_rent": 310_000}), [])

    def test_prompt_asks_for_the_names_the_engine_reads(self):
        for name in ("effective_date", "bump_type", "bump_value", "new_annual_rent"):
            self.assertIn(f'"{name}"', llm_extractor._LEASE_SYSTEM_PROMPT)


class LeaseType(unittest.TestCase):
    def test_absolute_net_has_no_landlord_costs(self):
        for lease_type in ("absolute_net", "Absolute Net", "Absolute NNN"):
            with self.subTest(lease_type=lease_type):
                _, out = underwrite(type=lease_type)
                self.assertEqual([y["noi"] for y in out["cash_flow"]], [RENT] * 5)

    def test_other_types_keep_their_costs(self):
        for lease_type, noi in (("NNN", 299_090), ("NN", 291_725), ("gross", 286_450)):
            with self.subTest(lease_type=lease_type):
                _, out = underwrite(type=lease_type)
                self.assertEqual(out["cash_flow"][0]["noi"], noi)


if __name__ == "__main__":
    unittest.main()
