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

# Interest declared for the financial year starting 1 April of the year, % a year
EPF = {2015: 8.80, 2016: 8.65, 2017: 8.55, 2018: 8.65, 2019: 8.50, 2020: 8.50, 2021: 8.10, 2022: 8.15, 2023: 8.25,
       2024: 8.25, 2025: 8.25}
PPF = {2015: 8.7, 2016: 8.05, 2017: 7.75, 2018: 7.8, 2019: 7.95, 2020: 7.1, 2021: 7.1, 2022: 7.1, 2023: 7.1, 2024: 7.1, 2025: 7.1}


def on(rows: list[tuple], day: str) -> tuple:
    """The row in force on `day` (the first row before its start)."""
    best = rows[0]
    for r in rows:
        if r[0] <= day:
            best = r
    return best


def fund_rate(day: date, ppf: bool = False, own: float | None = None) -> float:
    """The EPF or PPF rate for `day`'s financial year. A year not declared yet uses the rate saved on the account,
    else the latest declared one."""
    table = PPF if ppf else EPF
    fy = day.year if day.month >= 4 else day.year - 1
    if fy in table:
        return table[fy]
    return float(own) if own and fy > max(table) else table[max(table)] if fy > max(table) else table[min(table)]


def surcharge(total_income: float) -> float:
    return max((r for floor, r in SURCHARGE if total_income > floor), default=0.0)
