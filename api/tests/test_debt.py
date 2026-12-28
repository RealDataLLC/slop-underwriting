"""Loan results, checked against a separate month-by-month amortization.

Run from the repo root: python3 -m unittest api.tests.test_debt
"""

import copy
import unittest

from api.underwriting.engine import run_underwriting

PRICE = 5_000_000
RATE = 0.06
DEAL = {
    "property": {"gla_sf": 9100, "year_built": 2015},
    "tenant": {"name": "Test Tenant", "credit_tier": "national_credit"},
    "lease": {
        "type": "NNN",
        "base_rent_annual": 300_000,
        "commencement_date": "2020-01-01",
        "expiration_date": "2060-01-01",
        "rent_bumps": [],
    },
    "financials_as_stated": {
        "asking_price": PRICE, "asking_cap_rate": 0.06, "noi_year1": 300_000,
    },
}


def underwrite(hold, **debt):
    # Field names as the deal page saves them.
    loan = {"loan_enabled": True, "ltv_pct": 0.55, "interest_rate": RATE, "dscr_constraint": 1.0}
    return run_underwriting(
        copy.deepcopy(DEAL), {"hold_period_years": hold, "debt": {**loan, **debt}}
    )


def amortize(loan, amortization_years, io_years, years, rate=RATE):
    """(debt service, ending balance) for each year."""
    monthly = rate / 12
    payment = loan * monthly / (1 - (1 + monthly) ** (-amortization_years * 12))
    balance, rows = loan, []
    for year in range(1, years + 1):
        paid = 0.0
        for _ in range(12):
            interest = balance * monthly
            principal = 0.0 if year <= io_years else min(payment - interest, balance)
            balance -= principal
            paid += interest + principal
        rows.append((paid, balance))
    return rows


class LoanResults(unittest.TestCase):
    def test_against_separate_math(self):
        terms = [(30, 0), (25, 0), (20, 0), (30, 2), (25, 5), (30, 10), (8, 0)]
        for hold in (3, 5, 7, 10):
            for amortization, io in terms:
                with self.subTest(hold=hold, amortization=amortization, io=io):
                    out = underwrite(hold, amortization_years=amortization, io_period_years=io)
                    summary, exit_ = out["debt_summary"], out["exit_analysis"]
                    want = amortize(summary["loan_amount_final"], amortization, io, hold)

                    for row, (service, balance) in zip(out["debt_schedule"], want, strict=True):
                        self.assertAlmostEqual(row["total_debt_service"], service, delta=1)
                        self.assertAlmostEqual(row["ending_balance"], balance, delta=1)
                    payoff = want[-1][1]
                    self.assertAlmostEqual(exit_["loan_payoff_at_exit"], payoff, delta=1)

                    cash = [cf["noi"] - s for cf, (s, _) in zip(out["cash_flow"], want)]
                    cash[-1] += exit_["net_proceeds"] - payoff
                    equity = summary["equity_required"]
                    self.assertAlmostEqual(
                        exit_["leveraged_equity_multiple"], sum(cash) / equity, delta=2e-4
                    )
                    irr = exit_["leveraged_irr"]
                    npv = sum(c / (1 + irr) ** t for t, c in enumerate([-equity, *cash]))
                    self.assertAlmostEqual(npv / equity, 0, delta=1e-4)

                    # The pro forma page reads both from the summary.
                    for key in ("leveraged_irr", "leveraged_equity_multiple"):
                        self.assertEqual(summary[key], exit_[key])

    def test_sensitivity_grid_uses_each_hold_period(self):
        for hold in (3, 5, 7, 10):
            out = underwrite(hold, amortization_years=20, io_period_years=2)
            for other in (3, 5, 7, 10):
                grid = underwrite(other, amortization_years=20, io_period_years=2)["sensitivity_grid"]
                self.assertEqual(out["sensitivity_grid"], grid)
            grid = out["sensitivity_grid"]
            row = grid["leveraged_em_matrix"][grid["hold_periods"].index(hold)]
            cap = grid["exit_cap_rates"].index(0.065)
            self.assertEqual(row[cap], out["exit_analysis"]["leveraged_equity_multiple"])

    def test_refinances_when_the_loan_matures(self):
        for hold, term, amortization, io in ((10, 5, 25, 0), (7, 5, 30, 2), (10, 3, 20, 0), (12, 10, 30, 10)):
            with self.subTest(hold=hold, term=term):
                out = underwrite(
                    hold, amortization_years=amortization, io_period_years=io,
                    loan_term_years=term, refinance_rate=0.08,
                )
                # Each loan runs its own term, then its balance starts the next.
                balance = out["debt_summary"]["loan_amount_final"]
                rate, want, refinances = RATE, [], []
                for start in range(0, hold, term):
                    if start:
                        rate, io = 0.08, 0
                        refinances.append((start + 1, balance))
                    want += amortize(balance, amortization, io, min(term, hold - start), rate)
                    balance = want[-1][1]
                for row, (service, ending) in zip(out["debt_schedule"], want, strict=True):
                    self.assertAlmostEqual(row["total_debt_service"], service, delta=1)
                    self.assertAlmostEqual(row["ending_balance"], ending, delta=1)
                self.assertAlmostEqual(
                    out["exit_analysis"]["loan_payoff_at_exit"], balance, delta=1
                )
                got = out["debt_summary"]["refinances"]
                self.assertEqual([r["year"] for r in got], [y for y, _ in refinances])
                for r, (_, amount) in zip(got, refinances, strict=True):
                    self.assertAlmostEqual(r["balance"], amount, delta=1)
                    self.assertEqual(r["rate"], 0.08)

    def test_no_refinance_when_sold_by_maturity(self):
        for hold in (3, 5):
            out = underwrite(hold, amortization_years=25, loan_term_years=5, refinance_rate=0.12)
            same = underwrite(hold, amortization_years=25, loan_term_years=30)
            self.assertEqual(out["debt_summary"], same["debt_summary"])
            self.assertEqual(out["exit_analysis"], same["exit_analysis"])

    def test_blank_refinance_rate_uses_the_loan_rate(self):
        blank = underwrite(10, amortization_years=25, loan_term_years=5, refinance_rate=None)
        same = underwrite(10, amortization_years=25, loan_term_years=5, refinance_rate=RATE)
        self.assertEqual(blank["debt_summary"], same["debt_summary"])

    def test_paid_off_loan_is_not_refinanced(self):
        out = underwrite(10, amortization_years=5, loan_term_years=5, refinance_rate=0.08)
        self.assertEqual(out["debt_summary"]["refinances"], [])
        self.assertEqual(out["debt_schedule"][5]["total_debt_service"], 0)

    def test_zero_refinance_rate(self):
        out = underwrite(10, amortization_years=20, loan_term_years=5, refinance_rate=0)
        rows = out["debt_schedule"]
        self.assertAlmostEqual(
            rows[5]["principal"], rows[5]["beginning_balance"] / 20, delta=0.01
        )


if __name__ == "__main__":
    unittest.main()
