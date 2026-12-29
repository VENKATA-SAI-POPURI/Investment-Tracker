# Backend engine map — `backend/tracker`

Paths are relative to `d:/IT/Investment-Tracker/backend/tracker/`. Line numbers are from the current tree.

## Wiring summary (who calls what)

| Route | File:line | Service method (`services.py`) | Engine |
|---|---|---|---|
| `GET /portfolio` | `api/analytics_api.py:39` | `Services.portfolio` L141 → `_portfolio` L164 | `analytics.portfolio.compute_portfolio` (strips `realized_lots`) |
| `GET /performance?range=&segment=` | `api/analytics_api.py:46` | `performance` L240 → `_performance` L249 | `analytics.history.build_history` + `prices.history_fast` |
| `GET /tax?fy=` | `api/analytics_api.py:55` | `tax` L376 → `_year_tax` L194 | `analytics.tax.compute_tax` / `family_tax` |
| `GET /tax/what-if?instrument_id&qty&price&date` | `api/analytics_api.py:78` | `what_if` L501 | `analytics.tax.what_if_sale` |
| `GET /instruments/<iid>/history` | `api/analytics_api.py:102` | `instrument_history` L544 | `prices.history_fast` |
| `GET/POST/PUT/DELETE /goals` | `api/analytics_api.py:121-140` | `goals` L391 → `_project_goals` L397 | `analytics.goals.project_goal` |
| `GET /settings`, `PUT /settings/<key>` | `api/analytics_api.py:149,227` | `emergency_suggest` L526 | `analytics.cushion.cushion_state`; `assumptions.validate_overrides` |
| `GET /overview` | `api/overview_api.py:15` | `overview` L295 | `analytics.overview.group_view` + `suggestions` |
| `GET /overview/rebalance?new_money&allow_sell=1&targets=mine|suggested` | `api/overview_api.py:20` | `group_rebalance` L344 | `overview.rebalance` + `tax.plan_sales` |
| `GET /overview/group/<key|all>` | `api/overview_api.py:35` | `group_explain` L327 | `overview.group_explain` + `trace.data_checks` |
| `GET /answers` | `api/overview_api.py:43` | `answers` L307 | `analytics.answers.build` + `due.todo` + `forecast.retirement_plan` (only when `settings.retirementPlan` has `retire_age` and `current_age`) |
| `GET /trace/txn/<tid>`, `GET /trace/txns?ids=` | `api/activity_api.py:11,16` | `trace` L360 | `analytics.trace.trace_txn` |
| `GET /checks` | `api/activity_api.py:25` | `checks` L372 | `analytics.trace.data_checks` |
| `GET /reports`, `/reports/<key>`, `/reports/<key>/export.xlsx` | `api/reports_api.py:26,40,47` | `ReportContext` | `reports.build_report`, `reports.to_xlsx` |
| `GET /networth`, `POST/PUT/DELETE /assets` | `api/family_api.py:37-60` | — | `assets.listing/save/delete` |
| `POST /instruments/<iid>/move/preview`, `/move` | `api/family_api.py:75,81` | — | `moves.plan` / `moves.record` |
| `GET/POST/PUT/DELETE /sips` | `api/forecast_api.py:34-53` | `sips_view` L521 | ledger only |
| `GET /smart/expected`, `POST /smart/expected/confirm|skip` | `api/smart_api.py:182,193,233` | — | `due.entries` (smart + corporate) |

Facts about reachability:
- `forecast.retirement_plan` and `simulate.run` have **no route of their own**; reached only via `Services.answers` → `Services.retirement` L454 (`build_history=False`). `api/forecast_api.py` docstring (L1-3) names projection/stress/cash-flow/plan hub/assumptions endpoints; only `/sips` routes exist.
- `analytics/forecast.py` docstring (L1-2) names "portfolio projection with SIPs, stress tests ... cash flows of the next twelve months"; the file defines only `monthly_sip_total`, `blended_assumptions`, `retirement_plan` and helpers (no `project_portfolio`, `stress_test`, `cash_flow_forecast`).
- `analytics/plans.py` docstring L9-11 names `sip_adherence` and `next_due`; neither is defined (defs end at `_monthly_equiv` L155).
- `analytics/goals.py` L15 and `mc.py` reference a `quant` module; there is no `analytics/quant.py`.
- `Services.base_book` L135 = `assumptions.effective_book(settings)`; `Services.book` L413 = `rated_book(positions, effective_book)` + `book_hash`.
- `Services._slab` L212: `settings.taxSlabRate` / 100, default `DEFAULT_SLAB`. `_income` L204: `settings.annualIncome` (surcharge only). `p2p_recovery` L149: `settings.p2pDefaultRecovery` %, default 0.
- Family tax (`scope is None`, >1 owner): `_year_tax` L194-201 computes each owner with their own settings and sums via `tax.family_tax`.
- Memoisation: `Services._memo` L231 keyed on ledger version; `context` L174 = `{port, data, fy, tax, goals, sips, adherence: None}`.

---

## `rates.py` — government rates by date

All rows `(from_date, ...)` oldest first; `on(rows, day)` L51 picks the row in force.

- `CAPITAL_GAINS` L12-19 `{tax_class: [(sales_from, lt_months, st_rate, lt_rate)]}`; `None` months = never long-term, `None` rate = slab. Keys: `equity` (12m; 15%/10% → from 2024-07-23 20%/12.5%), `foreign_equity` (24m; slab/20% → slab/12.5%), `listed_other` (36m→12m; slab/20% → slab/12.5%), `physical` (36m→24m), `debt_old` (36m→24m; debt bought before 2023-04-01).
- `EQUITY_EXEMPTION` L20: ₹1,00,000 from 2018-04-01, ₹1,25,000 from 2024-04-01.
- `SPECIFIED_FROM = "2023-04-01"` L21 (s.50AA slab), `SPECIFIED_NARROWED = "2025-04-01"` L22, `CARRY_YEARS = 8` L23, `GRANDFATHER_DAY = "2018-01-31"` L24.
- `BUYBACK` L27: exempt → 2024-10-01 "dividend" → 2026-04-01 "sale". `GOLD_BOND_ORIGINAL_ONLY = "2026-04-01"` L28.
- `CESS = 0.04` L30; `SURCHARGE` L32 `[(0,0),(50L,10%),(1Cr,15%),(2Cr,25%)]`; `SURCHARGE_GAINS_CAP = 0.15` L33.
- `ADVANCE_TAX` L37 `[(6,15,.15),(9,15,.45),(12,15,.75),(3,15,1.0)]`; `ADVANCE_TAX_MIN = 10_000` L38; `ADVANCE_TAX_AGE = 60` L39.
- `US_DIVIDEND_TAX = 0.25` L40.
- `EPF` L43-44 `{fy_start_year: %}` 2015..2025 (8.80 … 8.25). `PPF` L46-47 quarterly `[(from, %)]` 8.7 … 7.1 (from 2020-04-01); `PPF_KNOWN_TO = "2026-12-31"` L48.
- `fund_rate(day, ppf, own)` L60: rate on a day (own saved rate past the known horizon). `fund_year(year, ppf)` L68: FY average of monthly rates. `surcharge(total_income)` L73.

No market index rates here; benchmarks live in `prices.BENCHMARKS`.

## `prices.py` — market data

Sources: Yahoo Finance v8 chart API (stocks, ETFs, FX, indices; `_yahoo_quote` L48, `_yahoo_history` L99, `_yahoo_events` L163), AMFI via `api.mfapi.in` (`AMFI:<scheme code>` symbols; `_amfi_quote` L64, `_amfi_history` L117), SBI TT-buy USD card from GitHub CSV `sahilgupta/sbi-fx-ratekeeper` (`SBI_USD = "SBI:USDINR"` L131, `_sbi_history` L135; drops cards moving >5% L145).

- `USDINR = "USDINR=X"` L22. `BENCHMARKS` L23-28: `NIFTY50` `^NSEI`, `NIFTY500` `^CRSLDX`, `SP500` `^GSPC` (USD, "S&P 500 (in ₹)"), `GOLD` `GOLDBEES.NS`.
- `fetch_quotes(symbols, timeout=15)` L74 → `{symbol: {price, prev_close, currency, date} | None}`; 16 threads.
- `ensure_history(db, symbols, start, max_age_hours=12)` L327: fetch stale/missing and store in `price_history(symbol,date,close)` + `price_meta(symbol,fetched_at,first_date,last_date)`; returns `{symbol: [(iso, close)]}`.
- `history_fast(db, symbols, start, max_age_hours=12, on_refreshed)` L285: never blocks on the network for stored data; missing symbols fetched now, stale ones refreshed in a daemon thread (`_BG_RUNNING` L253).
- `_stored` L272 / `_kept` L256: in-process cache keyed on `db.rev("market")`.
- `refresh_events(db, starts, max_age_hours=20)` L190: splits/dividends into `price_events(symbol,date,kind,value)`; a new split nulls `price_meta` so closes refetch (Yahoo restates). `MAX_RATIO = 100` L160 filters demerger-like ratios. `stored_events(db, symbols)` L239.
- `market_of(symbol)` L375: `.NS/.BO` → "India", bare → "USA", else None. `search_symbols(query, asset_class)` L381: AMFI search then Yahoo search.
- Limits (comments): Yahoo dividends are per today's share (L164-165); AMFI has no events (L195).

## `corporate.py` — missing splits/bonuses/dividends

- `DIVIDEND_BACK = 100` days L19, `PAID_AFTER = {"INR": 30, "USD": 14}` L20, `FACE_VALUE = (5.0, 10.0)` L21.
- `expected(instruments, txns, events, closes, fx, usd_inr, today, skipped)` L76 → rows shaped like `smart.expected`: `{id "split:<iid>:<ex>"|"dividend:<iid>:<ex>", kind, owner, instrument_id, name, asset_class, date, due, amount, entry{date,type,amount,quantity|amount_fc,fees}, options{BONUS,SPLIT}, choices[], before, after, amount_fc, tax_fc}`. One missing split per share at a time (oldest first); dividends only for `EQUITY`; USD dividends net of `rates.US_DIVIDEND_TAX` at the FX rate on pay day.
- `_in_new_units` L47: detects purchases already entered in post-split shares via log-ratio of paid price to restated close. `_match` L33 pairs events with ledger entries within a day window. `ratio_text` L70.

## `due.py` — the owner's to-do list

- Constants L16-19: `TAX_NOTICE 14`, `PREMIUM_NOTICE 30`, `LAST_CALL 3`, `BALANCE_STALE 60`.
- `market_events(svc, scope)` L22 → `(events, closes, usd_inr_series)` from stored data only.
- `with_units(db, inst, e)` L34: fills MF/NPS units from the first NAV on/after the day less `smart.STAMP_DUTY`; else `wait`.
- `entries(svc, scope, settings, today)` L50: `smart.expected` + `corporate.expected`, skipping `settings.expectedSkipped`.
- `advance_tax(tax, settings, today)` L64: next instalment within 14 days, per person ≥ ₹10,000, skipped at age ≥ 60 (from `settings.retirementPlan.current_age`). Row `{id "advance-tax:<date>", title, detail, link "/tax", value}`.
- `owned(ledger, scope, today)` L80: insurance premiums due ≤ 30 days (`keys` with `:last` at ≤ 3 days) and bank balances stale > 60 days.
- `todo(svc, scope, settings, tax, found, today)` L96: order = advance tax, premiums, "N entries to confirm" (`id "due"`, link `/add`), the `answers.todo` items minus `review:`/`concentration:` for shares with an unentered split, stale balances.

## `moves.py` — demerger / merger / transfer

- `ACTIONS = (demerger, merger, transfer)` L15.
- `plan(ledger, scope, iid, data{action, date, ratio, cost_pct, quantity, to_owner, new{name,symbol,sector}})` L18 → `{entries [for bulk_add], preview{action, from, to, date, units_before, units_received, cost_moved, cost_left, lots[{acquired_on, quantity, cost}]}}`. Validations L23-55. Lots moved FIFO with `acquired_on` and `link` uuid; SELL side carries `kind=action`.
- `record(ledger, scope, iid, data)` L86 → `bulk_add(..., check_holdings=False)`, returns preview.

## `assets.py` — net worth outside investments

- `KINDS` L14: bank, property, insurance, other, loan.
- `value_on(a, day)` L17: loans with `emi` amortise monthly at `rate`/1200 from `as_of`. `loan_ends(a)` L29. `listing(ledger, scope, today)` L40 → `{rows[{id, owner, kind, name, as_of, rate, emi, cover, due_date, notes, kind_label, value, saved_value, ends, stale_days}], owned, owed}`. `save` L50 (writes `assets` + `asset_values`), `delete` L82.
- Never in returns/targets/market comparison (docstring L3-4).

## `foreign.py` — Schedule FA

- `COUNTRY = "United States of America"`, `CODE = "2"` L18.
- `dividend_usd(t, rate)` L29: net + US tax (`fees`).
- `share_rows(inst, txns, closes, sbi, dep_rate, first, last)` L35: one row per purchase date `{bought, initial, peak, closing, income, proceeds}`; rupees at SBI rate of the day; quantities carried in today's shares via split factors; `peak/closing = None` when no closes.
- `account_row(owner, instruments, txns, sbi, dep_rate, first, last)` L107: US broker cash (table A2).
- `schedule(svc, scope, settings, year, today)` L136 → `{rows[{..., id, owner, table "A3"|"A2", name, nature}], until, rate "sbi"|"mixed"|"market", missing[], unsure[]}`. SBI rates known from Jan 2020; market rate before (L151-153). `unsure` = shares with an unanswered split in `due.entries`.

## `reports.py` — report centre

- Labels L14-23. `CATALOG` L26-43 keys: `summary` (group), `holdings` (asset), `performance` (view periods|monthly|quarterly|yearly), `capital_gains` (fy, asset), `schedule_112a` (fy), `foreign_assets` (fy), `income` (fy), `transactions` (period, asset).
- `ReportContext(svc, scope, settings, names, params)` L55: lazy `port/data` (`svc.portfolio`), `tax(fy)` (`svc.tax`), `perf` (`svc.performance(scope,"ALL",every_day=True)`), `family` L64, `fy()` L95, `period()` L98, `asset()` L102.
- Builders: `r_summary` L112 (by segment or by member via `compute_portfolio` per owner), `r_holdings` L152, `_window` L175 (period gain, TWR from `index`, XIRR only ≥365 days, Nifty-50 same-money gain from the `NIFTY50` column of the series), `r_performance` L208, `r_capital_gains` L263, `r_schedule_112a` L284 (BE/AE, FMV 31-01-2018, ISINs not stored), `r_foreign_assets` L308, `r_income` L333 (dividend gross of US tax, FD/P2P/EPF interest), `r_transactions` L367.
- `BUILDERS` L392, `build_report(key, ctx)` L400 → `{...meta, columns, rows, totals, note, subtitle, generated_at}`. `to_xlsx(report, label)` L415 (openpyxl; formulas neutralised L460-463).

---

## `analytics/xirr.py`

- `xirr(flows: [(date, amount)])` L16 → annualised fraction or None. Needs ≥1 negative, ≥1 positive, span ≥ 1 day. Grid scan L30-31 (−0.9999 … 1e6) + bisection; returns the root nearest 10% (Excel convention) L59.

## `analytics/portfolio.py` — positions, FIFO, returns

- `EPS = 1e-9` L16, `ELSS_LOCK_YEARS = 3` L17, `elss_unlock` L24, `EPF_DEFAULT_RATE` L78.
- `Lot(date, qty, cost, cost_fc, txn_id, entered)` L45; `RealizedLot(... intraday, sell_txn_id, kind)` L55 with `.gain`, `.holding_days`.
- `run_fifo(instrument_id, txns)` L81 → `(open lots, realized lots, unmatched sell qty)`. Order `_ORDER` L77 SPLIT→BUY/BONUS→SELL; BONUS = zero-cost lot dated allotment; SPLIT scales qty; demerger SELL (`kind=demerger`) moves cost only L106-113; same-day buys matched first (intraday); unmatched sells become zero-cost realized lots L136-140.
- `usd_of` L144, `deposit_rates` L150 (owner's weighted FX_IN rate), `latest_fx_from_txns` L166.
- `compute_portfolio(instruments, txns, usd_inr, targets, today, p2p_recovery, cash)` L174 → `{as_of, usd_inr, p2p_recovery, totals, segments, positions, realized_lots}` (moves excluded from `realized_lots` L241-242).
- Position builders: `_tradable_position` L259 (value = qty×price×fx or cost when no price; `fx_gain`/`stock_gain` for USD L300-303; `elss{unlocked_qty, locked_qty, unlocked_value, next_unlock}` L304-313; `open_lots[{date,qty,cost,age_days}]`), `_p2p_position` L375 (status active/closed/defaulted; write-down by recovery %; `overdue_days`, `at_risk`), `_p2p_schedules` L425 (EMI status via `emi_principal_paid` L413; `emis_total/paid/behind`, `next_due`, `data_as_of`), `fd_accrued` L456 (quarterly compounding), `fd_value` L462, `_fd_position` L493 (`days_to_maturity`, `maturity_value`), `epf_balance` L524, `epf_year_end` L535, `fund_effective` L541, `is_ppf` L552, `epf_accrued` L556 (monthly on balance, credited 31 March, PPF 5th-of-month rule), `_epf_position` L586, `_wallet_position` L613 (USD wallet at average deposit rate; `balance_usd`, `avg_rate`, `current_rate`, fx realised), `p2p_wallets` L666 / `_wallet_positions` L707 (synthetic "P2P wallet" position id −n, `status "wallet"`), `is_wallet_cash` L659.
- `p2p_repaid` L317, `with_principal` L343 (fills principal for legacy repayments/maturities; shared with tax/reports).
- `position_flows` L644, `external_flows(p, ts, owners_with_wallet, today)` L732 — the single flow rule: USD wallet = FX_IN/FX_OUT; P2P loan = repayments only; US stock with wallet = none; P2P wallet = its `wallet_flows`.
- `_segments` L751: per segment value/cost/invested/unrealized/realized/income/day_change/open_count, `pct`, `target`, `mix_pct`, `drift` (targets from `settings.targetAllocation`; classes without a target excluded from the mix L768-770), `xirr`. `_totals` L798: `value, cost, unrealized(_pct), realized, income, total_gain, day_change(_pct), xirr, open_positions, missing_prices`.

## `analytics/tax.py` — Indian capital gains

Rules in docstring L1-20 (calendar-month holding periods; s.111A/112A; foreign 24m; listed_other 12m with s.50AA window; debt from 2023-04-01 at slab; intraday = speculative; ST losses vs any gain, LT losses vs LTCG; 8-year carry; cess 4%; surcharge only with `annualIncome`; no indexation; no marginal relief).

- Constants L43-52: `WAIT_WINDOW_DAYS 90`, `MAX_AHEAD_DAYS 365`, `HARVEST_BUFFER 1000`, `HARVEST_LT_RATE 0.125`, `CHARGES_NOTE`, `REBUY_NOTE`, `PLAN_MIN_SELL 500`. `WhatIfError` L55 (→ 400).
- `rule_for(tax_class, sell_date, buy_date)` L59 → `{lt_months, st_rate, lt_rate, exempt}`. `long_term_from` L74. `exemption_for(fy)` L85. `classify` L89 → `(term "LTCG"|"STCG"|"Intraday", rate|None, exempt_eligible)`. `tax_cost` L99 (grandfathering via `inst.fmv_2018`). `gold_bond` L106, `buyback_as` L110.
- `realized_lots(portfolio, inst, fy)` L115 → `[{instrument_id, name, asset_class, tax_class, buy_date, sell_date, holding_days, qty, cost, paid, proceeds, fmv_2018, gain, term, rate, exempt_eligible}]`.
- `set_off(lots, slab_rate, pool)` L146 → `{gains, buckets, st_loss, lt_loss, st_left, lt_left}`; buckets keyed `(group ST|LT|SP, rate, exempt, slab)`. `losses_before(portfolio, inst, fy, slab_rate)` L178 → carried pool `[{fy, st, lt}]`.
- `compute_tax(portfolio, txns, instruments, fy, slab_rate, today, *, with_opportunities, other_income, pool)` L190 → `{fy, start, end, slab_rate, realized, summary{equity_ltcg, equity_stcg, foreign_*, other_*, debt_*, *_intraday}, total_realized, set_off{st_loss, lt_loss, brought_forward_st/lt, carry_forward_st/lt}, equity_exemption{limit, used, remaining}, tax_lines[{group, rate, taxable, tax, slab}], income{dividends, gold_bond_interest, p2p_interest, fd_interest}, income_total, estimate{capital_gains_tax, income_tax, surcharge, surcharge_rate, cess, foreign_tax?, total}, opportunities}`. Foreign tax credit L261.
- `family_tax(parts)` L290 → same shape summed + `people[{owner, total, exempt_left}]`.
- `open_lot_view(portfolio, instruments, today)` L327 → per open lot `{instrument_id, name, tax_class, date, qty, cost, value, gain, held_days, term, lt_on, days_to_lt, st_rate, lt_rate, locked_until}`.
- `harvesting(...)` L357 → `{loss_harvest[{instrument_id, name, st_loss, lt_loss, qty}], loss_harvest_total, loss_harvest_offsettable, ltcg_harvest{unrealized_lt_equity_gain, remaining_exemption, suggested_booking, future_tax_saved, lots[≤20]}, upcoming_long_term[≤20, +tax_saving], open_lots, harvest_plan}`; plan only in the current FY.
- `harvest_plan(port, instruments, remaining_exemption, today, *, lots)` L432 → `{rows[{instrument_id, name, qty, proceeds, gain, lots[{date, qty, cost, proceeds, gain, partial}]}], total_gain, future_tax_saved, note}`; best gain/value first, FIFO prefix, one partial lot, stops at exemption − ₹1,000.
- `what_if_sale(port, txns, instruments, instrument_id, qty, price, sell_date, slab_rate, *, today, shared)` L524 → `{instrument_id, name, qty, price, currency, sell_date, fy, proceeds, cost, gain, lots[{date, qty, cost, proceeds, gain, term, rate_pct, lt_on}], st_gain, lt_gain, exemption_used, exemption_left, tax_now, net_cash, effective_pct, wait{date, days, tax_then, saving}|None, note, amount_fc?, usd_inr?}`. Tax = `compute_tax` with − without the synthetic SELL (`_price_sale` L636). Limits in note L627-628: surcharge, carry-forward, exit loads, charges not modelled.
- `plan_sales(port, txns, instruments, legs[{segment, amount}], *, slab_rate, today, max_per_leg=5)` L738 → `{legs[{segment, amount, covered, sells[{instrument_id, name, qty, proceeds, gain, st_gain, lt_gain, tax, order loss|lt_exempt|other}], tax}], tax_total, exemption_used, note}`. Helpers `_sellable_queues` L685, `_fifo_take` L703, `_sale_class` L718, `_hypo_lots` L731.

## `analytics/history.py` — daily value history, TWR, risk, benchmarks

- `RANGES` L15: 1M 30, 3M 91, 6M 182, 1Y 365, 3Y 1095, 5Y 1826; plus YTD, FY, ALL (`_range_start` L33).
- `Series(points)` L18: forward-filled lookup `.at(iso)`.
- `build_history(instruments, txns, price_hist, fx_hist, bench_hist, today, rng, usd_inr, p2p_recovery, cash, every_day)` L43 → `{series, metrics, benchmarks, contributors, monthly}`.
  - Daily walk L269-280 valuing each instrument with the same helpers as `compute_portfolio` (`inst_value` L185; no-price days interpolate from avg cost to today's price L203-211; split/bonus back-adjustment L104-113).
  - Daily returns L285-293 (flows in at day start, out at day end); `index` chained L294-301.
  - `metrics` L327-336: `range, start, end, days, start_value, end_value, net_flows, gain, twr, twr_annualised (≥365d), xirr, volatility (√252, >10 trading days), max_drawdown, current_drawdown, sharpe (vs assumptions.RISK_FREE), best_day, worst_day, positive_days_pct`.
  - `benchmarks` L339-364: PME — same flows into each `bench_hist` key (USD ones × FX): `{key, label, symbol, end_value, xirr, index_return, excess_xirr}`; values go into `series[i][key]`.
  - `contributors` L368-389: per holding `{id, name, group, asset_class, start_value, end_value, gain}`.
  - `monthly` L392-395 `[{month, return}]` (TWR chained per month).
  - `series` L398-416 thinned to ~400 points unless `every_day`: `{date, value, cost, net_invested, index, groups{group: value}, <BENCH_KEY>...}`.
- Benchmark keys passed by `Services._performance` L260-264: `NIFTY50, NIFTY500, SP500, GOLD` (US segment: `SP500, NIFTY50`; commodity: `GOLD, NIFTY50`).

## `analytics/assumptions.py` — the Assumption Book

- Constants L25-32: `RISK_FREE 0.065`, `INFLATION 0.06`, `P2P_LOSS 0.03`, `P2P_MU_CAP 0.12`, `STATUS_THRESHOLDS {on_track 75, at_risk 40}`, `EPF_DEFAULT 0.0825`, `MF_DEBT = "MF_DEBT"`, `DEBT_MF_RE`.
- `ASSUMPTIONS` L35-45 `(mu, sigma)`: Equity (India) .12/.18, Equity (USA) .11/.17, Mutual Funds .11/.15, Commodity .08/.15, P2P .10/.06 (gross), Fixed Deposits .07/.01, EPF .0825/.005, NPS .10/.12, MF_DEBT .07/.03. `KEYS` L46, `RATE_KEYS = (FD, EPF, P2P)` L47.
- `CORR` L50-61 9×9 matrix (smallest Cholesky pivot 0.186 per docstring L13).
- `HONESTY` L65-75 copy strings (`p50`, `p10`, `p90`, `mean`, `probability`, `estimate`, `signal`, `cone`, `disclaimer`). `NO_HOLDINGS_MIX` L79, `NO_HOLDINGS_BASIS` L80.
- `book_key(position)` L91 (CASH → Equity (USA); debt MF by `tax_class == debt` or category regex → MF_DEBT).
- `effective_book(settings)` L128 → `{segments{key: {return_pct, vol_pct, source default|override|holding rates, capped?}}, inflation_pct}`; overrides from `settings.assumptions`. `OVERRIDE_RETURN (−5, 25)`, `OVERRIDE_VOL (0, 60)`, `OVERRIDE_INFLATION (0, 15)` L159-161; `validate_overrides(value)` L164 (raises ValueError).
- `book_hash(book)` L209 (SHA-1[:10]). `rated_book(positions, book)` L228 (FD/EPF/P2P μ from holding rates, P2P net of loss, capped). `weights_from_positions` L255. `mu_sigma(w, book, *, notes)` L279 (μ = Σwμ, σ via CORR). `typical(mu, sigma)` L306 (log-normal median). `status_for(prob, achieved)` L314 → achieved|on_track|at_risk|off_track|None.

## `analytics/goals.py` — goal projection, funding, (rebalance via tax.plan_sales)

- `ASSUMPTIONS` L30 re-export (8 segments). `parse_allocation(raw)` L46 (`{segment: pct}` JSON or dict).
- `_goal_weights(alloc, seg_val, positions)` L70 → `(Book-key weights, basis text)`.
- `linked_contribution(linked_sips, today)` L137 → `([{id, name, amount, frequency, monthly_equiv}], total)`.
- `project_goal(goal, segments, today, sims=1000, *, positions, linked_sips, book)` L149 → `{current, progress_pct, months_left, expected_return, volatility, projected, shortfall, required_sip, required_sip_typical, probability, status, p10, p50, p90, path[{date, projected, contributed}], assumptions{return_pct, typical_pct, volatility_pct, inflation_pct, basis, hash}, honesty, note, linked_sips, linked_monthly, contribution_source linked|goal}`. `current` = Σ segment value × pct; MC monthly log-normal seeded with goal id L211-222; `goal.expected_return` overrides μ L184-186; required SIP via `mc.required_sip_for`.
- `funding_summary(goals, segments, positions, emergency)` L270 → `{total, cushion{amount, cash_amount, instrument_ids}, earmarked[{goal_id, name, amount, unscaled?}], free, over_allocated[{segment, claimed_pct, goals[{goal_id, name, pct}]}]}`; claims over 100% scaled.
- Goal rebalance plan named in docstring L9-11 is not in this file; group rebalance is `overview.rebalance`.

## `analytics/mc.py` — required SIP by Monte Carlo

- `SIMS = 400` L17. `annual_shocks(seed, sims, years)` L20. `_terminal_parts` L33 (terminal = A + sip×B per path, yearly log-normal, partial last year scaled by √f). `_sip_typical` L49 (deterministic at `typical(μ,σ)`).
- `required_sip_for(pv, months, mu, sigma, target, prob=0.75, step_up=0.0, seed=0, *, sims)` L57 → `{sip_75, sip_typical}` (₹1 ceil; `{0,0}` if reached; `{None,None}` if no months; `sip_75 ≥ sip_typical`).

## `analytics/plans.py` — SIP schedule

- `SIP_PER_MONTH` L31 `{monthly 1, quarterly 1/3, weekly 52/12, yearly 1/12}`.
- `step_up_factor(plan, due)` L100, `planned_amount(plan, due)` L109, `due_dates(plan, start, end)` L116 (rules in docstring L13-22: anchor = `start_date` else `created_at`; `end_date`; `active`; day clamped), `_monthly_equiv(plan, today)` L155.

## `analytics/simulate.py` — plan engine v2 (correlated MC)

- Keys: `STOCH = (Equity (India), Equity (USA), Mutual Funds, MF_DEBT, Commodity, NPS)` L55; `LADDERS = (FD, P2P, EPF)` L56; `EQUITY_KEYS` L57.
- Constants L61-73: `MONTHLY_STEPS 24`, `QUARTER 3`, `RELEND_CAP 0.10`, `CESS`, `LTCG_RATE` (from rates), `LTCG_EXEMPTION`, `ANNUITY_SHARE 0.40`, `ANNUITY_RATE 0.06`, `GLIDE_DEFAULTS {start_age 45, floor .30, step .01}`, `AFTER_TAX_NOTE`, `SEED_STRIDE`, `EPF_WINDOW_DAYS 120`, `EPF_MONTHS 3`.
- `add_months` L95, `month_index(today, day)` L102, `cholesky` L122, `stochastic_cholesky()` L140, `_pctl` L149, `epf_monthly_average(txns, today)` L158.
- `build_state(positions, *, book, today, txns, instruments, targets)` L184 → `{today, book, values{stoch key}, basis, fds[{id, value, rate, month, maturity_value}], loans[{id, outstanding, rate, months}], p2p_pool, stuck, release0, epf{value, rate, monthly, from_ledger}, inst_key, targets, total, notes}`.
- `plan_key(plan, state)` L289, `flows_from_sips(sips, *, state, today, horizon_months, stop_month)` L297 → `[{key, months{m: amount}, id, goal_id, label}]`, `adjust_flows(flows, *, scale, step_up_pct, weights)` L329, `stochastic_weights(state)` L350, `lump_flow(monthly, *, state, step_up_pct, today, horizon_months, stop_month, weights)` L357.
- `grid(horizon_months, start_month)` L380 (monthly→24, quarterly, yearly after withdrawals). `_dest` L408 (routing of released ladder money to the segment furthest under target, else MF_DEBT). `_det_pass(layer, ctx)` L425 (deterministic routing/glide fixed once; CRN).
- `run(state, flows, book, *, horizon_months, sims=1000, seed=42, real, inflation, after_tax, slab_rate, shock, glide, withdrawals{start_month, annual, growth, until_month, annuity}, goals, milestones, sample_months, keep_paths, probe)` L604 → `{years[{year, month, p10, p25, p50, p75, p90, contributed, by_key_p50}], expected, no_flow_p50, milestones[{amount, probability, median_months}], prob_below_contributed_3y, max_drawdown_p50, at, paths?{m: {total, state, probe?}}, depletion{lasts_pct, ages}, goals[{id, probability, p10, p50, p90}], after_tax{p10, p50, p90, note}, routes[{month, from, to, amount}], annuity{share, rate, income_p50}, sims, seed, steps, grid, notes}`. Antithetic pairs L871-; after-tax rule L1132-1146.

## `analytics/forecast.py` — blended assumptions and retirement

- Constants L45-50: `MAX_YEARS 40`, `REQUIRED_PROB 0.75`, `RETIREMENT_SEED 7`, `OWN_RECORD_DAYS 730`, `OWN_WEIGHT 0.3`, `SIGMA_FLOOR 0.02`. Re-exports `INFLATION`, `P2P_LOSS`, `HONESTY`, `SIP_PER_MONTH`, `epf_monthly_average` L37-43.
- `monthly_sip_total(sips, today)` L61.
- `blended_assumptions(segments, perf_metrics, *, positions, book)` L160 → `{mu, sigma, basis, mix, weights, rows[{segment, weight_pct, return_pct, volatility_pct}], own{return_pct, volatility_pct}|None, typical_pct, hash, book}`; blends 30% toward own TWR/vol after ≥730 days (μ clamped −5..25%, σ 2..35%).
- `_calibrate` L222 (shift δ ≤ ±5pts, scale σ 0.5–2 so the mix matches headline μ*, σ*), `_simulated_mu` L245, `_plan_weights` L261, `_extra_flows` L279, `_extra_fv` L303, `annuity_due_factor` L318, `_drawdown` L328.
- `RETIREMENT_DEFAULTS` L340: current_age 30, retire_age 60, life_expectancy 85, monthly_expenses 50000, inflation 6, post_return 7, monthly_sip 0, step_up 0, return_pct None, other_income_monthly 0. `GLIDE` L343, `NPS_ANNUITY` L344.
- `_retirement_basics(params, inflation_default)` L347 → W₁, corpus_needed = W₁ × ä_n. `_funded_positions(positions, funding)` L373 → EPF + NPS + goal-free share. `_order_stat` L406.
- `retirement_plan(port, perf_metrics, params, today, sims=1000, *, funding, txns, instruments, sips, book, extra_flows, sip_weights, plans_scale, plans_step_pct)` L412 → `{inputs{...params, return_pct, volatility_pct, return_basis, monthly_sip, requested_return_pct, return_note}, assumptions{...block, requested_return_pct, return_note}, flows_basis plans|input, years_to_retire, retirement_years, current, monthly_expenses_at_retirement, first_year_withdrawal, corpus_needed, projected, gap, required_sip, required_sip_typical, probability, probability_lasts, depletion_age_p10, path_bands[{age, p10, p50, p90}], sources{epf, nps, free, excluded}|None, annuity, engine "simulate"|None, sims, status, fire{number, progress_pct, years_to_fi, fi_age, coast_amount_now, coasting}, runs_out_at, path[{age, year, phase saving|retired, corpus, expenses}], honesty, note}`. FIRE at 3.5% real withdrawal L561. Raises ValueError when retire_age ≤ current_age.

## `analytics/overview.py` — groups, market comparison (PME), targets, rebalance, suggestions

- `FD_RATE 7.0` L25, `DIV_YIELD {NIFTY500 1.2, SP500 1.4, GOLD 0}` L26, `LEG_NAME` L27, `LEGS` L30 (NPS = 50% NIFTY500 + 50% FD), `EQUIVALENT_PP 0.1` L32.
- `market_name(weights)` L35, `bench_key(p)` L46 (equity India→NIFTY500, US/CASH→SP500, MF by tax class FD|SP500|NIFTY500, commodity→GOLD, EPF→EPF|PPF, NPS→NPS, else FD).
- `Prices(bench_hist, fx_hist, fd_rate)` L63: `.price(key, day)` L98 — index closes (USD × FX) with dividend yield compounded in, fixed FD rate from 2000-01-01, EPF/PPF via `rates.fund_year` L85-96.
- `_pme(routed, prices, today)` L121, `pme_series` L140, `month_ends` L165.
- Targets: `PROFILE_MIX` L186 (conservative 35/10/0, balanced 55/10/3, growth 70/8/4, aggressive 85/5/5), `EQUITY_SPLIT` L189 (35/15/50), `AGE_TAPER_FROM 45` L190, `suggested_mix(profile, age, current_pct)` L193 → `{profile, age, equity, mix{group: pct}, how}`, `my_targets(settings)` L213 (`groupTargets` else `targetAllocation` summed).
- `group_view(port, txns, settings, bench_hist, fx_hist, today)` L224 → `{as_of, totals{value, put_in, gain, gain_pct, xirr, day_change, day_change_pct, unrealized, realized, income, missing_prices, monthly_in}, market{xirr, end_value, diff, groups_ahead, groups_compared, series[{date, market}], note}, targets{mine, suggested, has_mine}, groups[{key, label, value, pct, put_in, gain, unrealized, gain_pct, xirr, day_change, count, target, suggested, gap, bench{key, where, xirr, end_value, diff, verdict same|ahead|behind, estimate}}]}`. `monthly_in` = last 182 days money-in / 6 excluding EPF L291.
- `rebalance(groups, targets, new_money, allow_sell, *, plan_sales)` L332 → `{rows[{key, label, current, target_pct, action buy|sell|hold, amount, sells?, tax?, let_mature?, locked?, current_pct, after_pct}], total, new_money, allow_sell, sells_total, tax_total, tax_note, not_sold, shortfall}`. `SELLABLE` L327, `LET_MATURE (p2p, others)` L328, `NOT_BUYABLE (epf)` L329.
- `suggestions(view, port, tax, today, slab, limit=5)` L405: ids `p2p:overdue`, `fd:maturing:<id>`, `tax:ltcg-harvest` (≥ ₹5,000, months 1-3 and 10-12), `tax:loss-harvest`, `mix:under:<group>`, `review:<id>` (≤ −20%, ≥180 days), `concentration:<id>` (>15%), `data:missing-prices`; rows `{id, rank, tone, icon, title, detail, impact, value, cta, link, group?, instrument_id?}`.
- `group_explain(port, txns, key, bench_hist, fx_hist, today)` L485 → `{key, label, as_of, value, put_in, taken_out, gain, first_date, years, times_in, times_out, xirr, simple_pct, market{where, end_value, xirr, diff_pts, dividend_yield, how}, by_year[{year, put_in, taken_out}], holdings[{id, name, is_open, put_in, taken_out, value, gain, xirr, market, flows, first}]}`.

## `analytics/trace.py` — one entry's path, data checks

- `TYPE_LABEL` L16. `trace_txn(t, inst, inst_txns, port, linked_cash, rule, auto_enabled, today)` L50 → `{txn{id, date, type, quantity, amount, amount_fc, principal, source, notes, type_label}, instrument{id, name, asset_class, group}, steps[{key, title, text, tone, icon, formula, code, items}]}`; step keys `saved, cash, lots, gain, move, after, split, xirr, tax, now`; each names the code path (`code` field).
- `data_checks(port, txns, instruments, settings, today)` L213 → `[{id, severity bad|warn|info, title, detail, count, items[≤30 {instrument_id, name, detail, txn_id?}], fix, link}]`; ids: `unmatched-sells`, `missing-prices`, `fd-past-maturity`, `p2p-no-split`, `p2p-overdue` (>30 days), `p2p-topups-missing`, `wallet-negative`, `duplicates`, `auto-cash-off`.

## `analytics/answers.py` — question-led Home/Analysis

- `MIX_BAND 2.0` L18, `LOSS_PCT −10` L19, `MIN_RUPEES 1000` L20, `ON_TRACK` L21. `round_up` L39.
- `dragging(view, port)` L45 → ≤6 `{kind group|holding|p2p, key|id, group, name, amount, text, why less|loss|owed, cta, link}`.
- `goal_rows(goals, retirement)` L74 → `{id, kind goal|retirement, name, target, date, current, projected, status, probability, monthly_now, monthly_needed, extra, progress_pct, allocation}` sorted off_track first.
- `todo(view, port, tax, checks, today, slab)` L107: `flow:invest` (amount from `monthly_in` rounded, min ₹5,000, default ₹25,000; link `/flow/invest?amount=`), the overview suggestions (minus `mix:under:`; `fd:maturing` → invest flow with `from=`), `data:checks`.
- `questions(view, drag, goals, tax)` L154: ids `money`, `market`, `mix`, `goals`, `dragging`, `returns`, `tax` with `{q, answer, detail, tone, icon, link, badge}`.
- `build(view, port, tax, checks, goals, retirement, today, slab)` L242 → `{as_of, questions, todo, dragging, goals, monthly_in}`.

## `analytics/cushion.py` — emergency fund

- `DEFAULT_CUSHION_TARGET 6` L10, `CUSHION_FD_DAYS 365` L11, `_LIQUID_MF` L12. `cushion_state(port, settings, today)` L29 → `{set, months, target_months, monthly_expenses, amount, cash_amount, instrument_ids, candidates[{instrument_id, name, value, kind usd|mf_debt|fd}], candidates_amount}` from `settings.emergencyFund {instrument_ids, cash_amount, monthly_expenses, months_target}`.

## `analytics/signals.py`

- `WEEK 5`, `MONTH 21` trading days L4. `pct_text` L7. `windows(vals)` L14 → `{w1, m1}` % change over 5/21 closes; used by `markets.metrics` (`markets.py:22`, returns `{price, d1, w1, m1, vol, high_1m, low_1m, spark}`).

## Settings keys read by these engines (`api/analytics_api.py:15-18`)

`targetAllocation`, `groupTargets`, `taxSlabRate`, `annualIncome`, `p2pDefaultRecovery`, `riskProfile`, `retirementPlan`, `emergencyFund`, `assumptions`, `expectedSkipped`, `autoCapitalFlows`, `marketAlerts`, `lastReviewDate`, `reviewSnapshot`, `dismissedInsights`, `baseCurrencyDisplay`, `dashboardLayout`, `advancedFeatures`. `GET /settings` adds `segments`, `groups`, `settings_owner`, `inherited`, `emergencyFundSuggest` (L154-171).

## Domain constants referenced (`domain.py`)

Asset classes L7-16 (`equity, mutual_fund, commodity, p2p, fixed_deposit, cash, epf, nps`; `TRADABLE` L17, `UNITISED` L18); txn types L21-32; kinds L35-41; categories L42-45; segments L59-67; groups L84-91 (`equity_india, equity_global, mutual_funds, p2p, commodities, epf, others`); tax classes L113-119; `default_tax_class` L124; `fy_of` L151, `fy_bounds` L158, `inr` L163.
