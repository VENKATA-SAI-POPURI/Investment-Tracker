# Data map for a richer Holdings table

All paths under `d:/IT/Investment-Tracker`. Line numbers are from the working tree on 2026-12-28. Nothing was modified.

## 0. Where positions come from

- `backend/tracker/analytics/portfolio.py:177` `compute_portfolio(instruments, txns, usd_inr, targets, today, p2p_recovery, cash)` dispatches per `asset_class` (lines 194-213): `UNITISED` (equity, mutual_fund, commodity, nps) → `_tradable_position` (line 262); `p2p` → `_p2p_position` (line 377); `fixed_deposit` → `_fd_position` (line 500); `epf` → `_epf_position` (line 602); `cash` → `_wallet_position` (line 632). Synthetic "P2P wallet" rows (`id` negative, `status: "wallet"`) are appended by `_wallet_positions` (line 711).
- Every position starts with `_base(inst)` (lines 250-259), a straight copy of instrument columns:
  ```python
  "id","owner","name","asset_class","segment","group","market","currency","sector","market_cap","category",
  "sub_category","tax_class","symbol","price_source","platform","status","ref","ref2","rate",
  "tenure_months","maturity_date","notes","fmv_2018"
  ```
- Reaches the UI via `GET /start` → `backend/tracker/api/start_api.py:24-33`: `"portfolio": {k: v for k, v in port.items() if k != "realized_lots"}`. Frontend holds it in `data.portfolio()` (`frontend/src/app/data/data.ts:8`), typed by `Position` in `frontend/src/app/data/types.ts:9-20`.

## 1. Position fields and where each comes from

Instrument table (`backend/tracker/migrations.py:30-55`): `id, owner, asset_class, name, symbol, price_source, market, currency (DEFAULT 'INR'), sector, market_cap, category, sub_category, tax_class, platform, status (DEFAULT 'active'), ref, ref2, rate REAL, tenure_months REAL, maturity_date, notes, last_price, prev_close, last_price_at, created_at, updated_at, legacy_ref` plus `fmv_2018 REAL` added at `migrations.py:608`. Writable whitelist `INSTRUMENT_FIELDS` at `backend/tracker/ledger.py:27-29`.

| Position field (types.ts:10-19) | Source | Code |
|---|---|---|
| `id, owner, name, asset_class, market, currency, category, platform, notes, rate, maturity_date, tenure_months, tax_class, fmv_2018, ref, ref2, symbol, status` | instrument columns, copied | `portfolio.py:250-259 _base` |
| `group` | `d.group_of(inst)` → `SEGMENT_GROUP[segment_of(inst)]` | `domain.py:71-79, 94-99` |
| `segment` (not in TS type) | `d.segment_of`: equity + market in ("USA","US") → `"Equity (USA)"`, cash → `"Equity (USA)"`, else class map | `domain.py:71-79` |
| `status` | instrument.status; P2P: `"active" / "closed" / "defaulted"` (`ledger_api.py:701`); FD auto-synced `"closed"` when a MATURITY txn exists else `"active"` (`ledger.py:626-630`); synthetic P2P wallet rows: `"wallet"` (`portfolio.py:717`); everything else default `"active"` | |
| `market` | instrument.market: `"India"` or `"USA"` (tradebook `tradebook.py:118`, csv `csv_import.py:57`, typed entry `smart_api.py:280` via `px.market_of`, USD wallet `ledger_api.py:753`). Legacy data may hold `"US"` (domain checks both). Null for non-equity | |
| `category` | MF: `"ELSS" / "Equity" / "Debt" / "Hybrid"` from CAS (`cas_import.py:40-44`); commodity: `"Gold" / "Silver"` (tradebook BEES, `tradebook.py:119`), `"physical"`, `"gold bond"`, `"gold bond (exchange)"` (`domain.py:42-45`); EPF: `"PPF"` (`smart.py:283`, compared lower-case `d.CAT_PPF = "ppf"`); P2P: LenDen `lending_type` (`ledger_api.py:682`); NPS: `tier` (`ledger_api.py:489`); CSV free text | |
| `sub_category` (not in TS) | P2P: LenDen `order_id` (`ledger_api.py:682`); legacy MF `fund_type` (`migrations.py:226`) | |
| `quantity` | sum of open FIFO lots (`run_fifo`, line 80); P2P/FD/EPF `None`; cash = USD balance | `portfolio.py:264, 288` |
| `avg_cost`, `avg_cost_fc` | cost/qty of open lots | `288-289` |
| `cost` | tradable: open-lot cost; P2P: outstanding; FD: principal (0 if matured); EPF: net_in; cash: balance × avg deposit rate | `290, 397, 517, 616, 648` |
| `price` | `inst.last_price` (refreshed `ledger.py:863` by symbol; manual NAV via `update_instrument` `ledger.py:333-336`) | `268` |
| `has_price` | `bool(price) and (not usd or fx > 0) and qty > EPS`; always `False` for P2P/FD/EPF; cash: `bool(fx)` | `269` |
| `price_at` | `inst.last_price_at` (ISO timestamp) | `291` |
| `day_change` | `qty * (price - prev_close) * fx` when `has_price and prev`; `0.0` for every non-tradable class | `271-272` |
| `prev_close` (not in TS) | `inst.prev_close` | `291` |
| `value` | tradable: qty×price×fx else cost; P2P: outstanding less write-down; FD: quarterly-compounded `fd_value`; EPF: balance + accrued | `270, 383-386, 509-511, 611` |
| `unrealized, unrealized_pct, invested, proceeds, income, realized, total_return, xirr` | per-class, see each builder | |
| `first_date` | `ts[0]["date"]` — the instrument's earliest transaction by `(date, id)` (any type) ; wallet rows: first balance point | `283, 298, 405, 525, 622, 657, 731` |
| `last_date` (not in TS) | `ts[-1]["date"]` | same lines |
| `is_open` | tradable `qty > EPS`; P2P `status != "closed" and outstanding > 0.01`; FD `not matured and principal > 0`; EPF `value > EPS`; cash `abs(balance) > 0.01` | `299, 412, 532, 624, 659` |
| `open_lots` | `[{date, qty, cost, age_days: (today - lot.date).days}]` — tradable/NPS only; lot `date` is `acquired_on` if set else txn date (`run_fifo` line 88); bonus lots dated at allotment (line 93); splits keep lot dates (line 97-101) | `301-302` |
| `unmatched_sell_qty` (not in TS) | FIFO leftover, feeds check `unmatched-sells` | `300` |
| `txn_count` (not in TS) | `len(ts)` | `303` |
| `fx_gain, stock_gain` | USD positions with price | `306-308` |
| `elss` | only when `category.upper() == "ELSS"` and lots exist: `{unlocked_qty, locked_qty, unlocked_value, next_unlock}`; unlock = buy date + 3 years (`elss_unlock`, line 24) | `309-318` |
| `outstanding, interest, fees, principal_repaid, principal_loss, written_down, at_risk, last_repayment, overdue_days` | P2P from `p2p_repaid` (line 322) | `394-412` |
| `emis_total, emis_paid, emis_behind, next_due, data_as_of, overdue_days` | `_p2p_schedules` (line 428): `data_as_of` = min(latest repayment date across the owner's loans, today), set on every P2P loan of that owner (line 442); EMI fields only on active loans with maturity_date and tenure > 0 | `442-456` |
| `accrued_interest, days_to_maturity, maturity_value` | FD: `days_to_maturity = (maturity_date - today).days` (None once matured); `maturity_value` only with maturity_date and rate | `523-530` |
| `interest_credited, accrued_interest, rate` | EPF; `rate` here is overwritten with `rates.fund_rate(today, ppf, inst.rate)` | `616-618` |
| `balance_usd, deposited_usd, withdrawn_usd, avg_rate, current_rate` | cash wallet | `645-652` |
| `wallet, wallet_flows` | synthetic P2P wallet rows only | `727-728` |
| `weight` (not in TS) | `value / total × 100` | `221-223` |

## 2. Sub-line text per asset class, from real fields

What the importers and API routes actually store (grep of `platform` / `ref` / `ref2`):

| Class | `platform` | `ref` | `ref2` | `notes` | `symbol` | ISIN? |
|---|---|---|---|---|---|---|
| equity / commodity via Kite tradebook | `"Zerodha"` (`importers/tradebook.py:118`) | `"kite:<SYMBOL>"` (`api/ledger_api.py:287`) | – | txn notes `"Kite tradebook · N fills on NSE"` (`ledger_api.py:249`) | `"RELIANCE.NS"` / `".BO"`, `"-RR"`/`"-IV"` suffix for REIT/InvIT (`tradebook.py:115-118`) | parsed (`tradebook.py:96, 128`) but **not stored** on the instrument |
| equity via CSV / typed entry | – (CSV_INSTRUMENT_FIELDS = `symbol, market, sector, market_cap, category`, `ledger_api.py:153`; typed entry keeps `market, category, symbol, tax_class`, `smart_api.py:283`) | – | – | – | user/CSV | no |
| mutual_fund via CAS | AMC name `f["amc"]` (`ledger_api.py:445`) | – | – | `"Folio <number>"` (`ledger_api.py:445`), only on **new** instruments | `"AMFI:<code>"` (`ledger_api.py:444`) | parsed `sch.isin` (`cas_import.py:121`) but **not stored** |
| nps via NSDL CAS | `fund_manager` (`ledger_api.py:488`) | PRAN (`ledger_api.py:488`) | – | – | – (manual NAV, `price_source: "manual"`) | no |
| epf via passbook | `"EPFO"` (`ledger_api.py:356`) | `"epf:<UAN>"` or `"epf:account"` (`:357`) | UAN (12 digits, `:357`; match key at `:307`) | `"UAN <uan>"` (`:358`) | – | n/a |
| epf / ppf via typed entry | – | – | – | – | – | name `"EPF"`/`"PPF"`, category `"PPF"` (`smart.py:282-283`) |
| p2p manual `POST /p2p/loans` | `data.platform or "LenDen"` (`ledger_api.py:561`) | `"P2P-001"`-style running number or user ref (`:555`) | loan id, upper-cased (`:556`) | user | – | |
| p2p LenDen import | `"LenDen"` (`ledger_api.py:680`) | `"P2P-NNN"` (`:666-668`) | LenDen `loan_id` (`:680`) | `"Rate: 12%, Score: …, Order …"` (`importers/lenden.py:155-157`) | – | category = lending type, sub_category = order id (`:682`) |
| p2p legacy migration | legacy `platform` column (`migrations.py:260`) | `lending_id` | `loan_id` | remarks | | |
| fixed_deposit `POST /fixed-deposits` | `data.platform` (`ledger_api.py:723`) — **the Angular Add page sends no `platform` or `bank`** (`frontend/src/app/pages/add.component.ts:198` posts `name, rate, maturity_date` + entry); typed entry names it `"<BANK> FD"` (`smart.py:273`) | – | `data.ref2` (not sent by UI) | user | – | legacy rows: name = `bank_name`, platform = legacy platform (`migrations.py:281-283`) |
| cash (USD wallet) | – | – | – | – | – | name `"USD Wallet"`, market `"USA"`, currency `"USD"` (`ledger_api.py:752-753`) |

Buildable sub-lines (fields that really exist; fall back in the order shown):

- **India stocks / Global stocks (equity)**: `platform · symbol-without-suffix` → `"Zerodha · INFY"` when `platform` is set (only Kite imports set it); else `symbol` base (`tradebook.base_symbol` logic: `sym.split(".")[0]`, strip `-RR/-IV/-BE/-BZ/-SM/-ST`); else `market` (`"India"` / `"USA"`). Sector/market_cap available only from CSV (`sector`, `market_cap`). No broker name for non-Kite stocks, no ISIN anywhere.
- **Mutual funds**: `platform` = AMC (`"ICICI Prudential Mutual Fund"`), folio from `notes` matching `^Folio (\S+)` (set only at CAS create; notes are user-editable) → `"Folio 1234 · <AMC>"`; `category` (`ELSS/Equity/Debt/Hybrid`) as a chip; `symbol` `AMFI:<code>` gives the scheme code. ELSS: `elss.locked_qty` / `elss.next_unlock`.
- **Gold & silver (commodity)**: `category` (`Gold`, `Silver`, `physical`, `gold bond`, `gold bond (exchange)`) + `platform` (Zerodha for BEES ETFs) → `"Gold ETF · Zerodha"`, `"Physical · grams"` (unit label logic in `trace.py:56`: `"grams"` when `category.lower() == "physical"`).
- **P2P**: `platform` (`LenDen`) · `ref2` (loan id) · `ref` (`P2P-012`) · `category` (lending type) → `"LenDen · LOAN-ID · P2P-012"`; plus `rate`, `tenure_months`, `emis_paid/emis_total`, `next_due`, `overdue_days`, `status`. Wallet row: `name = "P2P wallet"`, `status = "wallet"`, `id < 0`.
- **FDs (others)**: no stored bank except via `name` (manual/typed/legacy: `"HDFC FD"`, `bank_name`) or `platform` if a client sends it → `"FD · <name> · 7.1% · matures 2027-03-31"` from `rate`, `maturity_date`, `days_to_maturity`, `maturity_value`. `ref2` is the deposit number when supplied.
- **EPF**: `platform` (`"EPFO"` only after a passbook import), `ref2` = UAN, `category = "PPF"` distinguishes PPF → `"EPF · EPFO · UAN 1001…"` / `"PPF"`; `rate` (effective fund rate), `interest_credited`, `accrued_interest`.
- **NPS**: `platform` = fund manager, `ref` = PRAN, `category` = tier → `"NPS · <PFM> · Tier I · PRAN …"`.
- **USD wallet (cash)**: `balance_usd`, `avg_rate`, `current_rate` → `"$1,234 · bought at ₹83.20"`.

Frontend currently reads none of `platform/ref/ref2` (grep: only `types.ts:11-12`).

## 3. Data checks (`backend/tracker/analytics/trace.py:213-278`)

Shape of each row (line 221-222): `{id, severity, title, detail, count, items: [...][:30], fix, link}`. Items carry `{instrument_id, name, detail}`, plus `txn_id` where noted. Sorted by severity (`bad` < `warn` < `info`) then `-count` (lines 276-277). Only emitted when `items` is non-empty (except `auto-cash-off`).

| id | severity | title | item condition / detail | fix |
|---|---|---|---|---|
| `unmatched-sells` (224) | `bad` | Sales with no buy behind them | positions with `unmatched_sell_qty`; detail `"<q> units unmatched"` | Add the missing buy, or fix the sale's quantity. |
| `missing-prices` (228) | `warn` | Holdings without a price | `is_open and asset_class in TRADABLE and not has_price`; detail `"counted at ₹…"` | Open the holding, then Details, and add its ticker or today's price. |
| `fd-past-maturity` (233) | `warn` | FDs past their maturity date | FD `is_open` and `days_to_maturity < 0`; detail `"matured N days ago"` | Mark each FD as matured with the amount received. |
| `p2p-no-split` (242) | `info` | P2P repayments without a principal split | REPAYMENT txns with `principal is None`; detail `"<date> · ₹…"`, carries `txn_id` | Edit each repayment and enter its interest; imports from LenDenClub fill this in. |
| `p2p-overdue` (247) | `warn` | P2P loans more than 30 days late | P2P `overdue_days > 30`; detail `"due <next_due or maturity_date>, not paid; ₹… left"` | Open the loan, then Details, and set its status. |
| `p2p-topups-missing` (253) | `info` | P2P loans with no wallet top-up recorded before them | wallet rows (`status == "wallet"`) with `wallet.topups > 1` | Under Add, choose P2P wallet and enter the money you moved into it. |
| `wallet-negative` (258) | `bad` | USD wallet below zero | cash positions with `balance_usd < -0.01`; detail `"$…"` | Add the missing USD transfer, or check the dollar amounts on US buys. |
| `duplicates` (267) | `info` | Entries that look duplicated | same `(instrument_id, date, type, amount, quantity)` > 1; detail `"<date> · <type> · ₹… × N"`, carries `txn_id` | Open the holding and delete the extra one. |
| `auto-cash-off` (273) | `info` | Automatic cash entries are off | when setting `autoCapitalFlows == "false"`; `items: []`, `count: 1`, `link: "/settings"` | Turn them back on in Settings. |

Route to UI: `services.py:372 Service.checks()` → `GET /start/more` (`start_api.py:36-47`, key `"checks"`) → `More.checks: Check[]` (`types.ts:66, 73`). The only consumer is `frontend/src/app/pages/history.component.ts:47` (`checks = computed(() => (this.data.more()?.checks ?? []).filter(x => x.severity !== 'info'))`), rendered at lines 20-21 with links to `['/h', i.instrument_id]`. `Check` TS type lacks `link` and `items[].txn_id`.

## 4. Expected entries (`backend/tracker/due.py:50-61` → `smart.expected` + `corporate.expected`)

Routes (`backend/tracker/api/smart_api.py`):
- `GET /smart/expected` (182) → `expected_view()` (187-190): `{due: [...], coming: [...]}`; each row is the entry minus `entry`/`options`, plus `wait, quantity, type` lifted from `entry`. Same object is embedded in `GET /start` as `"expected"` (`start_api.py:29`).
- `POST /smart/expected/confirm` (193) body `{ids: [...], amounts?: {id: real_amount}, types?: {id: "BONUS"|"SPLIT"}}` → `{saved, waiting: [names]}`; a `maturity` kind also closes the FD (`status_updates=(id,"closed")`, line 227-229); saved txns get `source = "expected"` (`smart.SOURCE`).
- `POST /smart/expected/skip` (233) body `{ids}` → `{skipped}`; stored in setting `expectedSkipped`, `split:*` ids kept forever, others for 200 days.

Row shape (`smart.py:106-108`, `corporate.py:92-94`): `{id: "<kind>:<instrument_id>:<ISO date>", kind, owner, instrument_id, name, asset_class, date, amount, due: bool, entry: {date, amount, type, ...}}`; `due.entries` adds `entry.wait`/`quantity`/`nav` for MF/NPS buys without units (`due.py:34-47`: `"Waiting for the NAV of this day"` or `"Enter the units"`). Frontend type `Expected` at `types.ts:44-45` (lacks `asset_class`).

| kind | source | entry.type | extra fields | window |
|---|---|---|---|---|
| `sip` | planned SIP (`sip_plans` rows, MF/EPF/NPS) with no BUY within gap days (`smart.py:116-124`); or detected monthly habit on MF (`_monthly_habit`, line 66: three consecutive months, one BUY each, amounts within 25%, days within 10) | `BUY` | amount = `plans.planned_amount` or habit amount | 100 days back (`BACK_DAYS`), 31 ahead (`AHEAD_DAYS`) |
| `epf` | monthly habit on EPF holding (`smart.py:131-137`) | `BUY` | | same |
| `interest` | FD/commodity with ≥2 INTEREST txns at 1/3/6/12-month gap (`_payout_habit`, line 82; add at 138-145) | `INTEREST` | next 3 payouts before maturity | same |
| `maturity` | open FD with `maturity_date` and `maturity_value` (151-153) | `MATURITY` | `entry.principal = invested` | same |
| `emi` | open P2P loan with `emis_total` and `emis_paid < emis_total` (154-162) | `REPAYMENT` | `entry.principal` from `emi_principal_paid` | same |
| `split` | `corporate.py:89-109`: stored Yahoo split events not matched by a SPLIT/BONUS txn (one at a time, oldest first) | `SPLIT` or `BONUS` | `choices: [{type, text: "1:2 bonus" / "3-for-2 split"}]`, `options: {BONUS: n, SPLIT: factor}` (stripped from the view), `before`, `after` (units), `amount: 0.0`, `quantity` | ex-date ≤ today; never expires |
| `dividend` | `corporate.py:111-135`: stored dividend events on equity with no DIVIDEND txn within the match window | `DIVIDEND` | USD: `amount_fc` (net), `tax_fc`, `entry.fees` (withholding), paid-date = ex + `PAID_AFTER`; INR when gross ≥ 1 | within `DIVIDEND_BACK` days |

`due.todo` (`due.py:96-112`) wraps them as one `{"id": "due", "title": "N entries to confirm", "link": "/add"}` todo. Frontend consumer: `frontend/src/app/pages/add.component.ts:149-179` (`ready` = due without wait; `coming` = due-with-wait + coming).

## 5. Months-held inputs

- `first_date` (`portfolio.py:283, 298, 405, 525, 622`): earliest transaction date of the instrument sorted by `(date[:10], id)` — includes dividends/interest, so it is the first *entry*, which for a holding is normally its first BUY; for units moved in via `acquired_on` the lot date can be earlier than `first_date` (`run_fifo` line 88 uses `t.acquired_on or date`).
- `open_lots[].date` and `open_lots[].age_days = (today - lot.date).days` (`portfolio.py:301-302`) — only on UNITISED positions (equity, MF, commodity, NPS); P2P/FD/EPF/cash have no `open_lots` (field absent from those `pos.update` dicts, so the TS type's non-optional `open_lots: Lot[]` is undefined at runtime for them).
- So: holding age for tradable rows = `max(age_days)` over `open_lots` (oldest open lot) or `today - first_date`; weighted age = `Σ(age_days × cost) / Σ cost`. For FD/P2P/EPF use `today - first_date`; FD also has `days_to_maturity`, `tenure_months` (P2P), `maturity_date`. `as_of` for "today" is `Portfolio.as_of` (`portfolio.py:235`). Existing frontend precedent: `holding.component.ts:118` (`Date.now() - new Date(x.first_date).getTime() > 90 * 864e5`) and `:127` (FD elapsed/remaining ring from `first_date` and `maturity_date`); `holding.component.ts:109` uses `open_lots.some(l => l.date <= '2018-01-31')`.
- Long-term threshold inputs: `analytics/tax.rule_for(tax_class, sell_date, buy_date)["lt_months"]` (`trace.py:190-191`), `tax_class` on the position (`domain.py:113-119`: `"equity" | "foreign_equity" | "debt" | "listed_other" | "physical" | "income" | "exempt"`).

## Other exact values worth knowing

- Transaction `source` values: `"manual"`, `"expected"`, `"import:kite"`, `"import:epf"`, `"import:cas"`, `"import:lenden"`, `"import:csv"`, `"migration"`.
- Transaction `type`: `BUY, SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY, FX_IN, FX_OUT, CREDIT, BONUS, SPLIT` (`domain.py:21-31`); `kind`: `buyback, redemption, demerger, merger, transfer` (`domain.py:35-39`).
- Group keys/labels (`domain.py:84-93`): `equity_india "India stocks"`, `equity_global "Global stocks"`, `mutual_funds "Mutual funds"`, `p2p "P2P"`, `commodities "Gold & silver"`, `epf "EPF"`, `others "FDs & NPS"`.
- `sip_plans` columns (`migrations.py:480-485`): `id, owner, instrument_id, name, segment, amount, frequency DEFAULT 'monthly', day_of_month DEFAULT 1, step_up_pct, start_date, end_date, active, notes, goal_id`; served raw via `/start/more` key `sips` (`start_api.py:45`).
- Gaps for the sub-lines: ISIN is parsed by both CAS and tradebook importers but never written to `instruments`; folio lives only in `notes` text; FD bank name lives only in `name`; broker name is only ever `"Zerodha"` from Kite imports.