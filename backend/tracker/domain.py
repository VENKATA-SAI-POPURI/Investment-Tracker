"""Domain vocabulary shared by the ledger, analytics and API layers."""
from __future__ import annotations

import re

# ── Asset classes ──
EQUITY = "equity"
MUTUAL_FUND = "mutual_fund"
COMMODITY = "commodity"
P2P = "p2p"
FIXED_DEPOSIT = "fixed_deposit"
CASH = "cash"
EPF = "epf"            # Employees' Provident Fund: contributions + interest credited yearly
NPS = "nps"            # National Pension System: scheme units at a NAV you update

ASSET_CLASSES = (EQUITY, MUTUAL_FUND, COMMODITY, P2P, FIXED_DEPOSIT, CASH, EPF, NPS)
TRADABLE = (EQUITY, MUTUAL_FUND, COMMODITY)   # market-priced, taxed on sale
UNITISED = TRADABLE + (NPS,)                  # valued as units x price through FIFO lots

# ── Transaction types ──
BUY = "BUY"            # quantity, amount = INR cost (incl. charges), amount_fc = foreign-currency cost
SELL = "SELL"          # quantity, amount = INR proceeds
DIVIDEND = "DIVIDEND"  # amount = INR received
INTEREST = "INTEREST"  # amount = INR interest paid out (e.g. FD payout)
REPAYMENT = "REPAYMENT"  # P2P: amount = cash sent to the bank (principal + interest after fees); fees kept for reference
MATURITY = "MATURITY"  # FD: amount = total received, principal = deposit returned
FX_IN = "FX_IN"        # cash wallet: amount = INR sent, amount_fc = USD received
FX_OUT = "FX_OUT"      # cash wallet: amount = INR received, amount_fc = USD withdrawn
CREDIT = "CREDIT"      # EPF: interest credited to the account (stays invested, not a payout)
BONUS = "BONUS"        # corporate action: quantity = bonus shares received, amount = 0
SPLIT = "SPLIT"        # corporate action: quantity = new shares per old share (e.g. 5 for a 1:5 split)
CORPORATE_ACTIONS = (BONUS, SPLIT)
# What kind of BUY or SELL it is (transactions.kind), when it isn't an ordinary trade. The money and units work the same;
# the kind decides the tax and, for moves, that nothing was really bought or sold.
KIND_BUYBACK = "buyback"        # the company bought the shares back
KIND_REDEMPTION = "redemption"  # a gold bond repaid at maturity
KIND_DEMERGER = "demerger"      # part of the cost moves to a new share; the units stay
KIND_MERGER = "merger"          # every unit becomes units of another share or fund
KIND_TRANSFER = "transfer"      # units given to another family member, with their cost and purchase dates
MOVES = (KIND_DEMERGER, KIND_MERGER, KIND_TRANSFER)
KINDS = (KIND_BUYBACK, KIND_REDEMPTION, *MOVES)
CAT_PPF = "ppf"                                 # an EPF-class account with PPF's rates and rules
CAT_GOLD_BOND = "gold bond"                     # commodity: bought when issued (tax-free at maturity)
CAT_GOLD_BOND_MARKET = "gold bond (exchange)"   # commodity: bought from someone else on the exchange
CAT_PHYSICAL = "physical"                       # commodity: jewellery, coins and bars, in grams

TXN_TYPES_BY_CLASS = {
    EQUITY: (BUY, SELL, DIVIDEND, BONUS, SPLIT),
    MUTUAL_FUND: (BUY, SELL, DIVIDEND),
    COMMODITY: (BUY, SELL, INTEREST, SPLIT),     # INTEREST: a gold bond's half-yearly payout; SPLIT: a gold or silver ETF
    P2P: (BUY, REPAYMENT),
    FIXED_DEPOSIT: (BUY, INTEREST, MATURITY),
    CASH: (FX_IN, FX_OUT),
    EPF: (BUY, CREDIT, SELL),
    NPS: (BUY, SELL),
}

# ── Allocation segments (labels match the targetAllocation setting) ──
SEG_EQ_IN = "Equity (India)"
SEG_EQ_US = "Equity (USA)"
SEG_MF = "Mutual Funds"
SEG_COMMODITY = "Commodity"
SEG_P2P = "P2P"
SEG_FD = "Fixed Deposits"
SEG_EPF = "EPF"
SEG_NPS = "NPS"
SEGMENTS = (SEG_EQ_IN, SEG_EQ_US, SEG_MF, SEG_COMMODITY, SEG_P2P, SEG_FD, SEG_EPF, SEG_NPS)


def segment_of(inst: dict) -> str:
    ac = inst["asset_class"]
    if ac == EQUITY:
        return SEG_EQ_US if (inst.get("market") or "").upper() in ("USA", "US") else SEG_EQ_IN
    if ac == CASH:
        # USD broker wallet is uninvested cash inside the US broker account
        return SEG_EQ_US
    return {MUTUAL_FUND: SEG_MF, COMMODITY: SEG_COMMODITY, P2P: SEG_P2P, FIXED_DEPOSIT: SEG_FD,
            EPF: SEG_EPF, NPS: SEG_NPS}[ac]


# ── Groups: the seven parts the app shows (redesign) ──
# Each group is one or more segments. The USD broker wallet stays with Global stocks because it is the cash of the
# same broker account (its rupee transfers are that account's external cash flows).
GRP_EQ_IN = "equity_india"
GRP_EQ_GLOBAL = "equity_global"
GRP_MF = "mutual_funds"
GRP_P2P = "p2p"
GRP_COMMODITY = "commodities"
GRP_EPF = "epf"
GRP_OTHERS = "others"
GROUPS = (GRP_EQ_IN, GRP_EQ_GLOBAL, GRP_MF, GRP_P2P, GRP_COMMODITY, GRP_EPF, GRP_OTHERS)
GROUP_LABELS = {GRP_EQ_IN: "India stocks", GRP_EQ_GLOBAL: "Global stocks", GRP_MF: "Mutual funds", GRP_P2P: "P2P",
                GRP_COMMODITY: "Gold & silver", GRP_EPF: "EPF", GRP_OTHERS: "FDs & NPS"}
SEGMENT_GROUP = {SEG_EQ_IN: GRP_EQ_IN, SEG_EQ_US: GRP_EQ_GLOBAL, SEG_MF: GRP_MF, SEG_P2P: GRP_P2P,
                 SEG_COMMODITY: GRP_COMMODITY, SEG_EPF: GRP_EPF, SEG_FD: GRP_OTHERS, SEG_NPS: GRP_OTHERS}


def group_of(inst: dict) -> str:
    return SEGMENT_GROUP[segment_of(inst)]


def groups_from_segments(targets: dict | None) -> dict[str, float]:
    """A segment-keyed target mix (the old `targetAllocation`) summed into groups."""
    out: dict[str, float] = {}
    for seg, v in (targets or {}).items():
        g = SEGMENT_GROUP.get(seg)
        if g is not None and v not in (None, ""):
            out[g] = round(out.get(g, 0.0) + float(v), 4)
    return out


# ── Tax treatment ──
TAX_EQUITY = "equity"                  # listed Indian equity & equity-oriented MFs (STT paid)
TAX_FOREIGN = "foreign_equity"         # foreign stocks, overseas FoFs
TAX_DEBT = "debt"                      # specified MFs / debt — always slab
TAX_LISTED_OTHER = "listed_other"      # gold/silver ETFs and other listed units
TAX_PHYSICAL = "physical"              # gold and silver held as metal
TAX_INCOME = "income"                  # P2P / FD — interest taxed at slab
TAX_EXEMPT = "exempt"                  # EPF / NPS — outside capital gains and slab income

_CARRIED = re.compile(r"^(?:Opening balance|Carried into FY)\b|\bTRANSFER\b|\bPARA 57\b", re.I)


def carried_money(t: dict) -> bool:
    """An EPF entry for a balance brought in (an opening balance or a transfer between accounts), not a month's contribution."""
    return bool(_CARRIED.search(str(t.get("notes") or "")))


_FOREIGN_FUND = re.compile(r"\b(us|u\.s\.|global|international|overseas|nasdaq|world|fof)\b", re.I)


def default_tax_class(asset_class: str, market: str | None = None, category: str | None = None,
                      name: str | None = None) -> str:
    if asset_class == EQUITY:
        return TAX_FOREIGN if (market or "").upper() in ("USA", "US") else TAX_EQUITY
    if asset_class == MUTUAL_FUND:
        cat = (category or "").lower()
        if "debt" in cat or "liquid" in cat or "gilt" in cat:
            return TAX_DEBT
        if name and _FOREIGN_FUND.search(name):
            return TAX_FOREIGN
        return TAX_EQUITY
    if asset_class == COMMODITY:
        return TAX_PHYSICAL if (category or "").lower() == CAT_PHYSICAL else TAX_LISTED_OTHER
    if asset_class in (EPF, NPS):
        return TAX_EXEMPT
    return TAX_INCOME


def currency_for(asset_class: str, market: str | None) -> str:
    if asset_class == CASH:
        return "USD"
    if asset_class == EQUITY and (market or "").upper() in ("USA", "US"):
        return "USD"
    return "INR"


# ── Indian financial year helpers ──
def fy_of(date_str: str) -> str:
    """'2026-05-14' -> 'FY2026-27'."""
    y, m = int(date_str[:4]), int(date_str[5:7])
    start = y if m >= 4 else y - 1
    return f"FY{start}-{str(start + 1)[2:]}"


def fy_bounds(fy: str) -> tuple[str, str]:
    start = int(fy[2:6])
    return f"{start}-04-01", f"{start + 1}-03-31"


def inr(v: float) -> str:
    """₹12,34,567 in Indian grouping."""
    v = round(v)
    s, neg = str(abs(v)), v < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-₹" if neg else "₹") + s
