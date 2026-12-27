"""Moves over a trading week and month, one rule for every place that shows them. Pure."""
from __future__ import annotations

WEEK, MONTH = 5, 21        # trading days


def pct_text(v: float | None) -> str:
    """A signed percentage for a sentence ("+3.0%"), or an em dash when unknown."""
    return "—" if v is None else f"{v:+.1f}%"


# ── windows and signals ──

def windows(vals: list[float]) -> dict:
    """{w1, m1}: the percent change over the last 5 and 21 closes, 2 dp, None without enough closes.

    The exact rule `markets.metrics` uses (it calls this), so Markets and the outlook cannot drift."""
    last = vals[-1] if vals else None

    def chg(n):
        ref = vals[-1 - n] if len(vals) > n else None
        return round((last / ref - 1) * 100, 2) if ref and last is not None else None

    return {"w1": chg(WEEK), "m1": chg(MONTH)}
