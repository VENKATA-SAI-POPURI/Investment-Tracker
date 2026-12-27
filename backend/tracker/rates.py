"""Every government rate the app uses, in one place and by date.

When a Budget or EPFO changes a rate, add a row here; nothing else needs to change. Rows are oldest first and each
applies from its date until the next row's.
"""
from __future__ import annotations

from datetime import date

# Capital gains by tax class: (sales from, months to be long-term, short-term rate, long-term rate).
# None for months = never long-term. None for a rate = your slab.
CAPITAL_GAINS = {
    "equity": [("2018-04-01", 12, 0.15, 0.10), ("2024-07-23", 12, 0.20, 0.125)],
    "foreign_equity": [("2018-04-01", 24, None, 0.20), ("2024-07-23", 24, None, 0.125)],
    "listed_other": [("2018-04-01", 36, None, 0.20), ("2024-07-23", 12, None, 0.125)],
    "physical": [("2018-04-01", 36, None, 0.20), ("2024-07-23", 24, None, 0.125)],
    # debt funds bought before 1 April 2023; later ones are always at slab
    "debt_old": [("2018-04-01", 36, None, 0.20), ("2024-07-23", 24, None, 0.125)],
}
EQUITY_EXEMPTION = [("2018-04-01", 100000.0), ("2024-04-01", 125000.0)]   # long-term equity gains free each year
SPECIFIED_FROM = "2023-04-01"        # s.50AA: units bought from this day are at slab
SPECIFIED_NARROWED = "2025-04-01"    # sales from this day: only debt funds stay in s.50AA
CARRY_YEARS = 8                      # a capital loss can be used in the eight years after its own
GRANDFATHER_DAY = "2018-01-31"       # equity bought by this day: cost is at least the price on it (long-term only)

# Buybacks: tax-free to you, then the whole amount was a dividend (cost became a capital loss), now a normal sale
BUYBACK = [("1900-01-01", "exempt"), ("2024-10-01", "dividend"), ("2026-04-01", "sale")]
GOLD_BOND_ORIGINAL_ONLY = "2026-04-01"   # redemption at maturity is tax-free only if you bought at issue

CESS = 0.04
# (total income above, rate) in the new regime; gains at special rates and dividends never pay more than the cap
SURCHARGE = [(0.0, 0.0), (5_000_000.0, 0.10), (10_000_000.0, 0.15), (20_000_000.0, 0.25)]
SURCHARGE_GAINS_CAP = 0.15

# Advance tax, s.408 of the Income-tax Act 2025: (month, day, share of the year's tax paid by then). Nothing is due
# when the tax left after TDS is under the minimum, or from a resident of 60 or more with no business income.
ADVANCE_TAX = [(6, 15, 0.15), (9, 15, 0.45), (12, 15, 0.75), (3, 15, 1.0)]
ADVANCE_TAX_MIN = 10_000.0
ADVANCE_TAX_AGE = 60
US_DIVIDEND_TAX = 0.25               # cut in the US before a dividend reaches you (India-US treaty); set off here

# Interest declared for the financial year starting 1 April of the year, % a year
EPF = {2015: 8.80, 2016: 8.65, 2017: 8.55, 2018: 8.65, 2019: 8.50, 2020: 8.50, 2021: 8.10, 2022: 8.15, 2023: 8.25,
       2024: 8.25, 2025: 8.25}
# PPF is set by quarter: (from, % a year). It was still 7.1 for October to December 2026
PPF = [("2015-04-01", 8.7), ("2016-04-01", 8.1), ("2016-10-01", 8.0), ("2017-04-01", 7.9), ("2017-07-01", 7.8), ("2018-01-01", 7.6),
       ("2018-10-01", 8.0), ("2019-07-01", 7.9), ("2020-04-01", 7.1)]
PPF_KNOWN_TO = "2026-12-31"


def on(rows: list[tuple], day: str) -> tuple:
    """The row in force on `day` (the first row before its start)."""
    best = rows[0]
    for r in rows:
        if r[0] <= day:
            best = r
    return best


def fund_rate(day: date, ppf: bool = False, own: float | None = None) -> float:
    """The EPF or PPF rate on `day`. Where none is declared yet: the rate saved on the account, else the latest one."""
    if ppf:
        return float(own) if own and day.isoformat() > PPF_KNOWN_TO else on(PPF, day.isoformat())[1]
    fy, last = day.year if day.month >= 4 else day.year - 1, max(EPF)
    return float(own) if own and fy > last else EPF[min(max(fy, min(EPF)), last)]


def fund_year(year: int, ppf: bool = False) -> float:
    """The rate for the whole financial year starting in `year`: the average of its months."""
    return sum(fund_rate(date(year + (m > 12), (m - 1) % 12 + 1, 1), ppf) for m in range(4, 16)) / 12


def surcharge(total_income: float) -> float:
    return max((r for floor, r in SURCHARGE if total_income > floor), default=0.0)
