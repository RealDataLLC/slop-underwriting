"""The sale is priced on the projected NOI of the year after the hold.

Run from the repo root: python3 -m unittest api.tests.test_exit_noi
"""

import copy
import unittest

from api.underwriting.engine import run_underwriting

DEAL = {
    "property": {"gla_sf": 9100, "year_built": 2015},
    "tenant": {"name": "Test Tenant", "credit_tier": "national_credit"},
    "lease": {"type": "NNN", "base_rent_annual": 300_000, "rent_bumps": []},
    "financials_as_stated": {
        "asking_price": 5_000_000, "asking_cap_rate": 0.06, "noi_year1": 300_000,
    },
}


def underwrite(hold, remaining_term):
    deal = copy.deepcopy(DEAL)
    deal["lease"]["remaining_term_years"] = remaining_term
    return run_underwriting(deal, {"hold_period_years": hold})


class ExitNoi(unittest.TestCase):
    def test_sale_uses_the_next_years_noi(self):
        # Leases that end before, during and after the hold, including a sale
        # in the last projected year (10) and beyond it (12).
        for hold in (1, 3, 5, 10, 12):
            for remaining in (2, 3, 4, 5, 9, 20):
                with self.subTest(hold=hold, remaining=remaining):
                    out = underwrite(hold, remaining)
                    next_noi = underwrite(hold + 1, remaining)["cash_flow"][hold]["noi"]
                    want = next_noi / out["assumptions"]["exit_cap_rate_final"]
                    self.assertAlmostEqual(out["exit_analysis"]["gross_sale_price"], want, delta=1)

    def test_output_still_covers_only_the_hold(self):
        out = underwrite(10, 3)
        self.assertEqual(len(out["cash_flow"]), 10)
        self.assertEqual(len(out["rent_schedule"]), 10)

    def test_sensitivity_grid_agrees_with_the_exit(self):
        for hold in (3, 5, 7, 10):
            out = underwrite(hold, 3)
            grid = out["sensitivity_grid"]
            cap = grid["exit_cap_rates"].index(0.065)
            self.assertEqual(
                grid["irr_matrix"][grid["hold_periods"].index(hold)][cap],
                out["exit_analysis"]["unleveraged_irr"],
            )


if __name__ == "__main__":
    unittest.main()
