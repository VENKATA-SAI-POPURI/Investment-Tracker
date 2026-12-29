# Phase 4 contract

The foundation agent writes this verbatim; every builder codes against it.

## A. Schema

Migration 13 "tds" (m013_tds in backend/tracker/migrations.py): transactions ADD COLUMN tds REAL (tax deducted at source on a DIVIDEND or INTEREST entry; null = none). Ledger: TXN_FIELDS += tds, NUMERIC += tds (0 or more), transaction_rows carries tds, /start/more TXN tuple in start_api.py += tds. Meaning: amount stays what was received (net); gross = amount + tds; the estimate taxes gross and credits tds.

## B. Analytics signatures

(foundation adds stubs or keyword parameters; builders implement)

- analytics/tax.py compute_tax(...) output gains the keys in section D (unrealised, positions, income_rows, income_entries, income_totals, estimate.tds_credit); open_lot_view(portfolio, instruments, today, txns=None) marks a lot term 'UNKNOWN' (lt_on None, days_to_lt 0) when its buy transaction's notes start with 'Opening balance'; rate_card(today) -> RateCard.
- analytics/after_tax.py view(port, txns, instruments, settings_slab, surcharge_rate, today, sales_by_id) -> AfterTax (new module; foundation stub returns {rows: [], ...zeros}).
- analytics/history.py build_history(..., benchmark=None) output gains metrics keys and top-level rolling per section E; series points gain drawdown and bench_index.

## C. Services and routes

- Services.tax(scope, settings, fy) unchanged; compute_tax now receives txns (it already does) and today.
- Services.after_tax(scope, settings) -> AfterTax, memoised on ('after_tax', scope, settings, today); uses self.what_if for tax_if_sold per holding exactly as start_api.sale() does (same qty rule), passed in as sales_by_id {instrument_id: Sale|None}.
- Services.performance(scope, rng, segment, every_day, benchmark=None) passes benchmark through to build_history.
- GET /tax/after-tax -> AfterTax. GET /tax/rates -> RateCard. GET /performance?range=1M|3M|6M|1Y|3Y|5Y|ALL&segment=&benchmark=NIFTY50|NIFTY500|SP500|GOLD -> Perf (existing route, new benchmark param; unknown key -> 400).
- /start/more gains "after_tax": AfterTax and "rates": RateCard.
- Routes: 'tax' loads pages/tax.component.ts (TaxComponent, selector page-tax); 'risk' loads pages/risk.component.ts (RiskComponent, selector page-risk) replacing the soon('risk', ...) line; pages/review.component.ts is deleted once nothing imports it (the 'review' and 'analysis' redirects to 'tax' stay).

## D. Tax JSON additions

(per FY dict from compute_tax; same keys on family_tax by summing where numeric and concatenating lists)

unrealised = { gain, lt_gain, lt_lots, st_gain, st_lots, unknown_gain, unknown_lots, tax_if_sold, slab_base, exemption_used, note } where tax_if_sold nets gains and losses within each (tax class, term) like set_off does, applies the current FY's remaining 112A exemption once to long-term equity, adds 4% cess, and leaves slab-rated gains out of tax_if_sold but reports them as slab_base; note is one sentence saying it is a liquidation estimate, not a bill.

positions = [{ instrument_id, name, asset_class, tax_class, class_label, term: 'Long-term'|'Short-term'|'Unclassified', deemed_short (bool: debt fund units bought on or after 2023-04-01), bought_from, bought_to, purchases, qty, cost, value, gain, gain_pct, rate (fraction or null when slab), tax (null when slab or when gain <= 0 -> 0), lots: [{ date, qty, cost, value, gain, held_days, term, lt_on, days_to_lt, locked_until }] }] one row per (instrument, term), sorted by gain desc; a row's tax is on its own net gain with no 112A share (the footnote explains why rows do not sum to the tile). class_label from tax_class: equity -> 'Equity — listed shares, equity funds, ETFs, arbitrage & business trusts', foreign_equity -> 'Non-equity funds — India-listed international, multi-asset, fund-of-funds', listed_other -> 'Listed bonds, NCDs & sovereign gold bonds', physical -> 'Gold & silver, physical and unlisted', debt -> 'Debt mutual funds'.

income_entries = [{ txn_id, instrument_id, name, asset_class, date, kind: 'dividend'|'interest'|'p2p_interest'|'maturity_interest'|'gold_bond_interest', gross, tds, net, source }] for the FY; income_rows = one per payer (instrument): { instrument_id, name, asset_class, entries, dividends, interest, gross, tds, net, source } sorted by gross desc; income_totals = { dividends, interest, gross, tds, net, entries, payers }. income (the existing dict) and income_total now use gross. estimate.tds_credit = Σ tds, and estimate.total subtracts it (never below 0).

RateCard = { as_of (today ISO), rows: [{ key, asset, note, lt_after_months (null = never long-term), ltcg_rate, stcg_rate (null = slab), exemption }] } built from rates.CAPITAL_GAINS at today: equity (exemption note: 'Section 112A: the first ₹1,25,000 of long-term gains each financial year is exempt, one pool shared across listed shares, equity funds and REIT/InvIT units'), foreign_equity, listed_other, physical, debt_old (bought before 1 April 2023), debt_new (bought on or after: slab always, lt_after_months null), plus mandate_note: 'Tax reads a scheme's mandate, not its risk: an arbitrage fund is taxed as equity because it is fully hedged equity; balanced-advantage and equity-savings funds likewise.' Rates as fractions.

AfterTax = { slab_rate, surcharge_rate, cess: 0.04, portfolio_xirr, after_tax_xirr, drag_pts, tax_if_sold_today, rows: [{ instrument_id, name, asset_class, group, value, xirr, after_tax, drag_pts, tax_if_sold, note }], note }. Rules: for each tradable holding, flows = the position's own flows (BUY = −amount, SELL/DIVIDEND/INTEREST/REPAYMENT/MATURITY = +amount) with (a) each realised lot's tax subtracted on its sell date: gain × the rate rule_for gives at the sale (slab for slab-rated; the FY's 112A exemption shared pro-rata across that FY's long-term equity gains over all holdings), (b) dividends/interest taxed at slab on receipt, (c) the holding's value today less its tax_if_sold (sales_by_id[id].tax_now, scaled so the current FY's remaining exemption is shared pro-rata by long-term equity gain across holdings instead of claimed whole by each) as the final inflow; cess 4% and the surcharge rate apply to every tax. EPF and NPS rows: after_tax = xirr, drag 0, tax null, note 'Tax-exempt (EEE)'. FD and P2P rows: interest and repayment-interest flows × (1 − slab × (1 + cess)), note 'Interest taxed at your slab every year'. Portfolio figures pool all rows' flows. drag_pts = xirr − after_tax. note: today's rates throughout; a holding's loss offsets only its own gains; sales before 23 July 2024 at the older 10%/15% rates are approximate; pre-tax XIRR stays the figure every projection uses.

## E. Perf JSON (build_history output)

metrics gains { sortino (downside stdev of trading-day returns below 0, annualised, same ret_for_sharpe numerator), risk_free (RISK_FREE as %), worst_fall: { depth_pct, peak (date), trough (date), recovered (date | null) }, beta, alpha_pct (yearly, = ann − (risk_free + beta × (bench_ann − risk_free)) using the benchmark's own annualised return over the window; null without a benchmark), r2_pct, capture: { up: { pct, months }, down: { pct, months } } on monthly returns (portfolio month return ÷ benchmark month return summed over months where the benchmark rose / fell, as percentages), coverage: { priced, total, value, total_value, value_pct, left_out: [{ id, name }] } over open positions (priced = has daily history in price_hist; EPF/FD/P2P/NPS without a symbol count as left out), benchmark_key (the one used for beta/alpha/capture: the benchmark param, else the first in bench_hist order) }. Top-level rolling = [{ period: '1 year'|'3 years'|'5 years', years, portfolio: { worst, average, best, made_money_pct, beat_risk_free_pct, starts }, benchmark: same | null }] for each period where the window spans the period plus 30 days, computed by sliding the holding period across every trading day using the daily index chain (annualised for periods over a year). series points gain drawdown (pct, <= 0) and bench_index (the benchmark's price index rebased to 1 at the window's first day, null without one). benchmarks[] unchanged plus annualised (yearly % over the window).

## F. TypeScript (frontend/src/app/data/types.ts; foundation adds, builders do not edit)

```ts
export interface TaxLot { date: string; qty: number; cost: number; value: number; gain: number; held_days: number; term: string; lt_on: string | null; days_to_lt: number; locked_until: string | null; }
export interface TaxPosition { instrument_id: number; name: string; asset_class: AssetClass; tax_class: string; class_label: string; term: 'Long-term' | 'Short-term' | 'Unclassified'; deemed_short: boolean; bought_from: string; bought_to: string; purchases: number; qty: number; cost: number; value: number; gain: number; gain_pct: number | null; rate: number | null; tax: number | null; lots: TaxLot[]; }
export interface IncomeEntry { txn_id: number; instrument_id: number; name: string; asset_class: AssetClass; date: string; kind: string; gross: number; tds: number; net: number; source: string; }
export interface IncomeRow { instrument_id: number; name: string; asset_class: AssetClass; entries: number; dividends: number; interest: number; gross: number; tds: number; net: number; source: string; }
export interface Unrealised { gain: number; lt_gain: number; lt_lots: number; st_gain: number; st_lots: number; unknown_gain: number; unknown_lots: number; tax_if_sold: number; slab_base: number; exemption_used: number; note: string; }
```

Tax gains: unrealised: Unrealised; positions: TaxPosition[]; income_entries: IncomeEntry[]; income_rows: IncomeRow[]; income_totals: { dividends: number; interest: number; gross: number; tds: number; net: number; entries: number; payers: number }; estimate.tds_credit?: number; opportunities.open_lots?: unknown[]; opportunities.upcoming_long_term[] gains qty: number; st_rate: number | null; lt_rate: number | null; tax_class: string; date: string.

```ts
export interface RateRow { key: string; asset: string; note: string; lt_after_months: number | null; ltcg_rate: number | null; stcg_rate: number | null; exemption: string | null; }
export interface RateCard { as_of: string; rows: RateRow[]; mandate_note: string; }
export interface AfterTaxRow { instrument_id: number; name: string; asset_class: AssetClass; group: GroupKey; value: number; xirr: number | null; after_tax: number | null; drag_pts: number | null; tax_if_sold: number | null; note: string | null; }
export interface AfterTax { slab_rate: number; surcharge_rate: number; cess: number; portfolio_xirr: number | null; after_tax_xirr: number | null; drag_pts: number | null; tax_if_sold_today: number; rows: AfterTaxRow[]; note: string; }
export interface PerfPoint { date: string; value: number; cost: number; net_invested: number; index: number; drawdown: number; bench_index: number | null; groups: Record<string, number>; [bench: string]: unknown; }
export interface RollingSide { worst: number; average: number; best: number; made_money_pct: number; beat_risk_free_pct: number; starts: number; }
export interface Rolling { period: string; years: number; portfolio: RollingSide; benchmark: RollingSide | null; }
export interface PerfMetrics { range: string; start: string; end: string; days: number; start_value: number; end_value: number; net_flows: number; gain: number; twr: number | null; twr_annualised: number | null; xirr: number | null; volatility: number | null; max_drawdown: number | null; current_drawdown: number | null; sharpe: number | null; sortino: number | null; risk_free: number; best_day: number | null; worst_day: number | null; positive_days_pct: number | null;
  worst_fall: { depth_pct: number; peak: string; trough: string; recovered: string | null } | null; beta: number | null; alpha_pct: number | null; r2_pct: number | null; capture: { up: { pct: number | null; months: number }; down: { pct: number | null; months: number } } | null;
  coverage: { priced: number; total: number; value: number; total_value: number; value_pct: number; left_out: { id: number; name: string }[] }; benchmark_key: string | null; }
export interface Bench { key: string; label: string; symbol: string; end_value: number; xirr: number | null; index_return: number | null; excess_xirr: number | null; annualised: number | null; }
export interface Perf { series: PerfPoint[]; metrics: PerfMetrics | Record<string, never>; benchmarks: Bench[]; rolling: Rolling[]; monthly: { month: string; return: number | null }[]; contributors?: unknown[]; }
```

Txn gains tds?: number | null. More gains after_tax: AfterTax; rates: RateCard.
