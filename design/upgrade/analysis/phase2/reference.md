# Phase 2 map: Holdings, Transactions, Active SIPs, Import

Sources read: `design/reference/investapps-tracker/README.md`, `screens/02-holdings.md`, `screens/03-import.md`, `screens/04-sips-transactions.md`; `design/upgrade/analysis/gaps.md` (sections `## holdings` L52-90, `## import` L91-126, `## sips-transactions` L127-167, `# Critique` L394-465); `design/upgrade/THEME.md`; `design/upgrade/PLAN.md` L21-26 (Phase 2); built pages `frontend/src/app/pages/dashboard.component.ts`, `holdings.component.ts`; plus `words.ts`, `types.ts`, `theme.ts`, `nav.ts`, `app.routes.ts`, `styles.scss`, and the backend routes the four screens will call.

---

## 0. Shared house-style conventions (apply to all four screens)

**Routes and nav** (`frontend/src/app/parts/nav.ts` L6-27, `app.routes.ts` L19-39)
- `/holdings` → `HoldingsComponent` (built, L21). Nav match also `/g/`, `/h/`.
- `/transactions` → currently `HistoryComponent` (`history.component.ts`, L24). Nav match also `/history`.
- `/sips` → currently `soon('sips', …)` placeholder (L25). Replace with a real page.
- `/import` → currently `AddComponent` (`add.component.ts`, L26) behind `canActivate: [canWrite]`; nav flag `write: true`. Nav match also `/add`.
- Old redirects already exist: `add→import`, `history→transactions`, `review→tax`, `own→assets` (L39).
- Bottom bar on phones: `['/', '/holdings', '/transactions', '/goals']` (`nav.ts` L30).

**Page skeleton** (dashboard L23-37, holdings L18-32)
```html
<div class="page stack">
  <section class="panel">
    <div class="panel-head"><div><span class="eyebrow">Eyebrow</span><h2>Sentence-case heading</h2></div> …right-side control… </div>
    …
  </section>
</div>
```
- `.panel` = glass recipe (`styles.scss` L54-56; THEME.md "Glass recipe"); `.panel-head` is flex space-between (L65); `.eyebrow` is the only upper-case text (12/700, `.08em`, `--muted`, L63); `h2` 17/600 (L40).
- Multi-column rows: `<div class="cols-3">` with `.span2` on the wide panel (dashboard L48-50, L157); `.cols-2` also exists (L88). Collapses to one column under 900 px.
- `.lead` for a 13.5 px explanatory sentence under the head (L67); `.note` for 13.5 px muted footnote (L68).

**Stat tiles** (`styles.scss` L71-75; dashboard L29-36; holdings L20-25)
```html
<div class="tiles"><div class="tile"><span class="label">Worth now</span><span class="value">{{ money(x) }}</span><span class="sub">…</span></div>…</div>
```
- `.tiles` auto-fit `minmax(140px,1fr)`; tile label 12.5/600 muted, value 26/700, sub 13.5 `--text-2`. Dashboard adds local `.tiles.six` / `.tiles.four` and `.value.sm` (21 px) (L155-156). Colour via `[class.good]` / `[class.bad]` on `.value` and `.sub`. Gap list sips-transactions #20 asks for a `.tiles` 2-column rule on phones in `styles.scss` (not yet added; current rule is auto-fit).

**Segmented control** `.seg` (`styles.scss` L104-107): `<div class="seg" role="group" aria-label="…"><button [class.on]="…">Nominal</button>…</div>`; `.seg.tabs` variant uses glass highlight instead of accent fill (dashboard L28, L52). Use `.seg` for sub-tabs (All / Mutual funds / Demat / Other), FY chips, Buys/Sells direction.

**Pill filters** `.pick` (`styles.scss` L162-164; holdings L33-36): `<div class="pick filters"><button [class.on]><i class="dot" [style.background]="g.color"></i>{{ g.name }} <small>{{ g.count }}</small></button>` — 44 px buttons with counts in `<small>`; holdings overrides to 38 px in local styles (L75). History uses `.pick.tabs` for Entries / Cash (history L22).

**Chips** `.chip` (L110-115): neutral glass; variants `.chip.accent` (teal soft, for goal chips), `.chip.good`, `.chip.bad`, `.chip.warn`. 26 px min height, 13/600. Dashboard uses them for goal status (L98).

**Notices** `.notice` + `.warn|.bad|.good|.accent` (L118-122): the amber "not earmarked" callout should be `<div class="notice warn">` with an icon and a word (THEME rule: status pairs colour with icon and word).

**Tables** `table.grid` inside `.table-wrap` (L138-147; holdings L37-65):
- `th` upper-case 12/700; sortable header = `<th class="r"><button (click)="sortBy('x')">Label @if (sort()==='x') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>`.
- `td.r` right-aligned nowrap; `td b` and `td small` are `display:block` so a cell naturally stacks "main line / sub-line" (L145) — this is how the reference's two-line cells (name + folio, current + 1D, monthly + "on the 28th") are built.
- Name cell pattern: `<a class="name" [routerLink]="['/h', p.id]"><i class="dot" [style.background]="group(p.group).color"></i><span><b>{{ p.name }}</b><small>sub-line</small></span></a>` (holdings L51; dashboard L88, L142).
- `tfoot` totals row (holdings L61-63); `.hide-sm` hides a column under 640 px (holdings L79). `@empty` row with `<p class="empty">` text (holdings L59).
- Rows list alternative `.rows` (L132-136): `<div><span class="l"><b>..</b><small>..</small></span><span class="r"><b>..</b><small>..</small></span></div>` used for short lists (dashboard L68-72, L110).

**Bars and legends**: `.bar` stacked segment bar (`<div class="bar"><i [style.flex]="n" style="background: var(--s1)"></i>…`, L126-128, dashboard L73) with `.legend` + `.swatch` (L181-182, dashboard L74). `.meter` 8 px progress (L129). Charts: `<time-chart [dates] [series] label>` (`parts/chart.component.ts`, `Series {name,color,values,dash?,thin?}`) and `<ring-donut [parts] [lit] (picked)>` (`parts/donut.component.ts`).

**Formatting helpers** (`frontend/src/app/data/words.ts`)
- `money(v)` L27: `₹16.21 L` / `₹1.2 Cr` / `₹86,790`, `–` for null, dots when hidden. `rupees(v)` L34: full Indian grouping. `pct(v, d=1)` L35: `+`-less, minus sign `−`, `–` for null. `num(v, d=2)` L38. `price(v, cur)` L39. `day(iso)` L43 ("5 Jan" / "5 Jan 2025"), `month(iso)` L48, `clock` L49, `today()` L54. `plain(s)` L56 and `mask(s)` L59 dot amounts inside server sentences. `some(n, one, many)` L60 → "3 holdings". `did(t)` L65 maps txn `type`/`kind`/`asset_class` to words (`BUY`→"Bought", EPF BUY→"Contribution", P2P BUY→"Lent", FD BUY→"Deposited", `SELL`→"Sold", `DIVIDEND`, `INTEREST`, `REPAYMENT`, `MATURITY`→"Matured", `FX_IN/OUT`, `CREDIT`→"Interest added", `BONUS`, `SPLIT`). `holds(p)` L76 (quantity/state sub-line), `grew(p)` L90 (gain text, "no price yet").
- Privacy: `hidden` signal L5, `DOTS = '₹ ••••'` L6; percentages are never masked (matches reference). Every amount must go through `money()`/`rupees()` (PLAN working rule).
- Groups: `GROUPS` L9-17 keyed `equity_india` (s1 "India stocks"), `mutual_funds` (s2 "Mutual funds"), `equity_global` (s3 "Global stocks"), `commodities` (s4 "Gold & silver"), `p2p` (s5 "P2P"), `epf` (s6 "EPF"), `others` (s7 "FDs & NPS"); `group(k).color` / `.name` L20; `shade(color,i,n)` L19. Effective allocation uses `var(--s1)` equity, `var(--s7)` debt, `var(--s4)` alternate (THEME.md Charts).
- Theme/toggles: `ThemeService` (`data/theme.ts`) `theme()`, `hide` (= `hidden`), `real()`, `narrow()`; `setReal()`. Dashboard's Nominal/Real formula `rate(r)` L183: `((1+r/100)/(1+INFLATION/100)-1)*100` with `INFLATION = 6` (L13).
- Data: `Data` service (`data/data.ts`) signals `positions()` L35, `overview()`, `answers()`, `net()`, `series()`, `settings()`, `more()` L29 (`More = { txns, cash, checks, taxes, goals, sips, reports{reports,years}, groups, lines, sales }`, `types.ts` L72-75), `busy()`, `problem()`, `version()`, `hasAny()`; `saved(now?)` L91 reloads; `dropTxn`, `fixTxn` L93-94.
- Open-holdings filter used everywhere: `positions().filter(p => p.is_open && p.asset_class !== 'cash' && p.status !== 'wallet')` (dashboard L185, holdings L92).
- Icons: `<app-icon name="…" [size]>` (`parts/icon.component.ts`), names include `search chevronDown chevronUp eye eyeOff plus check alert info edit trash more table chart download lock calendar trend layers`.
- Types (`data/types.ts`): `Position` L9-20 (`asset_class`, `group`, `symbol`, `category`, `platform`, `notes`, `quantity`, `price`, `has_price`, `value`, `day_change`, `unrealized_pct`, `total_return`, `xirr`, `is_open`, `first_date`, `open_lots[{date,qty,cost,age_days}]`, `invested`, `elss?`); `Txn` L51-55 (`id, instrument_id, date, type, quantity, amount, amount_fc, principal, fees, notes, source, kind, acquired_on, link, instrument_name, asset_class, currency`); `Sip` L69 (`id, name, amount, frequency, day_of_month, active` — no `goal_id`, `instrument_id`, `start_date`, `end_date`, `step_up_pct` yet); `AssetClass` L3 = `'equity'|'mutual_fund'|'commodity'|'p2p'|'fixed_deposit'|'cash'|'epf'|'nps'`.

THEME rules to keep: text ≥ 14 px, tappable ≥ 44 px, `tabular-nums` in tables, motion 120-200 ms, status = colour + icon + word, every chart has legend/tooltip/table view.

---

## 1. Holdings (`/holdings`)

### 1.1 Reference layout (`screens/02-holdings.md`), top to bottom, all in one card
1. **Toolbar line**: segmented sub-tabs `All investments · Mutual funds · Demat · Other investments` (active teal fill); search input placeholder `"Search fund, folio, ISIN..."`; static text `Prices as of today`; grey buttons `🔀 Corporate actions`, `🧬 Duplicates`; second line teal `Sign in to add` (= our Add a holding).
2. **Five filter dropdowns** (label above native select; every option carries a count `(n)`, recomputed per sub-tab; `(0)` options still listed): `Category` (Real Estate, Debt, Equity, International, Hybrid, Gold/Silver, Crypto) · `Sub-category` (Flexi Cap, Index/ETF, Balanced Advantage, Arbitrage, Short Term, Long Term, Small Cap, ELSS, Gold, Stocks, EPF, PPF, NPS, Fixed deposits, Crypto, REITs / InvITs, …) · `Fund house` (AMC; covers MFs and ETFs; **removed** on the Other sub-tab) · `Held at` (custodian: `Not recorded`, `CAS — mutual funds`, `EPFO`, `Zerodha`, bank…) · `Goal` (`Not mapped to any goal`, `Partly mapped`, each goal with emoji).
3. **Summary line** (one sentence, amounts coloured): `23 holdings · ₹1,52,01,329 current · ₹1,17,94,000 invested · +₹34,07,329 (+28.9%) · 1D +₹13,311 (+0.34%)`. The `1D` segment is omitted when no holding in the view has a daily price.
4. **Table** columns: `NAME ▾ · CATEGORY ▾ · GOALS (not sortable) · UNITS ▾ · INVESTED ▾ · CURRENT ▼ (default, desc) · GAIN ▾ · XIRR ▾ · [actions]`. No grouping, no pagination, no totals row (totals live in the summary line).
   - **Name**: bold name (wraps); muted sub-line by source: MF `Folio 55512345` (may contain `/`); demat `Zerodha · SGBMAR28` (broker · ticker); manual `EPF · EPFO`, `PPF · SBI`, `NPS · SBI Pension Funds`, `FD · HDFC Bank`, `Crypto · CoinDCX`, `REIT · Zerodha`, `International · Morgan Stanley` (type · institution); pledge appended `Zerodha · RELIANCE · 40.00 pledged`.
   - **Category**: coloured dot + sub-category label; top-level category only in filter.
   - **Goals**: vertical chip stack: outlined teal `🌏 Retirement 100%` (split allowed `60%` + `40%`), grey `30% free` when < 100 %, grey bucket chip `🪣 Core`/`🪣 Growth`, muted `unassigned` when none.
   - **Units**: 2 dp (`1,480.36`); `—` for unit-less (EPF, PPF, NPS, FD, property, crypto, REIT, RSU).
   - **Invested**: ₹ Indian grouping.
   - **Current**: bold ₹; beneath, for priced holdings only, `1D +₹3,025 (+0.40%)` green / `1D −₹1,079 (−0.20%)` red.
   - **Gain**: absolute % (green/red); short holdings annotated muted `abs · 9 mo`.
   - **XIRR**: bold annualised %; `—` without dated cash flows (property, RSU, FD, crypto, REIT); EPF/PPF/NPS do have XIRR.
   - **Actions**: 3-4 icon buttons (edit / assign goal / …; real labels not captured).
5. **Modals**: `Corporate actions & dividends` — subtitle `Nothing needs a decision.`, body `Nothing outstanding. Everything the exchange records for your shares is already reflected in your book.`, `Close`. `Duplicate check` — subtitle `Nothing to review`; paragraph: "Each pair below is the **same security, for the same person, brought in by two different statements** (for example your CAS and a broker's holdings file), where the units or the amount invested agree. Counted twice, it inflates your portfolio. A fund that is in both your CAS and a demat statement under the same ISIN is already kept once automatically — those never show here."; `✅ No likely duplicates found.`
6. **Interactions**: sub-tabs recompute every count and the summary; header sort; privacy masks units `••••` and ₹ as `₹ ••••` while all % stay visible; row click → detail (unverified).
7. **Mobile 390**: sub-tabs wrap to two lines, search full-width, filters stack, summary wraps; table clipped to NAME + CATEGORY (sideways scroll). Our rule (gaps #28, sips #20): phone rows, not sideways tables.

### 1.2 Gap items (gaps.md `## holdings`, L56-85), status · effort · value
| # | Item | Status | Effort | Value |
|---|---|---|---|---|
| 1 | Sub-tabs All / Mutual funds / Demat / Other | partial | S | medium |
| 2 | Search over name, folio, ISIN (needs `isin` column, migration 12; folio is in `instruments.notes` "Folio …") | missing | S | medium |
| 4 | Corporate actions & dividends queue with empty state (data: `corporate.expected` → `GET /smart/expected`, kinds `split`/`dividend`; confirm/skip at `smart_api.py:193,233`) | partial | S | medium |
| 5 | Duplicate check (have `trace.data_checks` id `duplicates` at `analytics/trace.py:267`; missing cross-instrument/ISIN check) | partial | M | medium |
| 7 | Two-level taxonomy + filters with counts (`taxonomy(position)` in `domain.py`) | partial | M | medium |
| 8 | Fund-house filter on `platform` | partial | S | low |
| 9 | Held-at filter on `platform`, "Not recorded" when null | partial | S | low |
| 10 | Goal filter (needs `goal_holdings` — Phase 3) | missing | L | high |
| 11 | Goals chips in row | missing | S after 10 | medium |
| 12 | Per-row assign goal | missing | M | medium |
| 13 | Bucket tag (`instruments.bucket`) | missing | S | low |
| 14 | Summary line with 1D dropped when no `has_price` | partial | S | medium |
| 15 | Sortable columns, default Current desc | missing → **done** in `holdings.component.ts` L40-46, L106 | S | medium |
| 16 | Name sub-line by source (folio from `notes`, `platform · symbol`) | partial | S | medium |
| 17 | Pledged qty (`instruments.pledged_qty`) | missing | M | low |
| 18 | Category dot + sub-category text | partial | S | low |
| 20 | Invested per row | partial → **done** (holdings L53) | S | low |
| 21 | 1D ₹ + % sub-line under Current when `has_price` | partial (Today column exists L56 but as its own column, no %) | S | medium |
| 22 | Gain % with `abs · N mo` when held < 365 d | partial (% shown L55, no flag) | S | medium |
| 23 | XIRR per row | have engine / partial list → **done** (L57) | S | medium |
| 24 | Row actions (edit/txns/delete) — all on `/h/:id` | partial | S | low |
| 25 | Privacy mask | missing → **done** (`words.ts` L5-6, `theme.ts`) | S | high |
| 27 | Real estate/crypto/REIT/RSU holding kinds | partial | L | low |
Have already: #3 price stamp (`portfolio.prices.last_refresh`, shell "Updated {clock}"), #6 add holding (`POST /smart/entry`), #19 units, #26 row click → `/h/:id`, #28 phone layout.

### 1.3 Critique corrections that apply
- **#22 "abs · N mo"**: do not add `held_days`; `Position.first_date` and `open_lots[].age_days` already ship (`analytics/portfolio.py:294-297`; `types.ts` L15). Compute months on the client.
- **#5 duplicates**: the CSV preview also dedupes on `(instrument, date, type, qty, amount)` at `api/ledger_api.py:113-121`; `trace.py:267` id confirmed.
- **#10/11/12 goal mapping** is one backend change (`goal_holdings`, per-holding %), scheduled Phase 3 (PLAN L30). Holdings in Phase 2 should leave a slot for goal chips, nothing more.
- **#25 / theme / Nominal-Real** were "missing at baseline" but are now built; do not build twice (`theme.ts`, `words.ts hidden`).
- **#27 crypto/RSU** duplicates the import row "Crypto and RSU kinds" (M vs L) — one job, backlog (PLAN L50).
- 1-day change: one data source (`totals.day_change`, `Position.day_change`, `portfolio.py:270, 813`) with four placements; collapse rows 14 and 21.

### 1.4 House-style notes for the remaining work
- Current `holdings.component.ts` already has: four tiles (Worth now / Put in / Gain / Today, L20-25), `.pick.filters` group chips with counts (L33-36), search `.find` (L31), sortable `table.grid` with `Holding · Units · Put in · Worth · Gain · Today · A year`, tfoot totals, past-holdings disclosure (L66-69).
- Sub-tabs: add a `.seg` (All / Mutual funds / Demat / Other) above the group pills; Demat = `asset_class in ('equity','commodity') && symbol`, Mutual funds = `asset_class === 'mutual_fund'`, Other = the rest (gaps #1).
- Sub-line (gaps #16): replace `group(...).name · holds(p)` on L51 with source line: MF → `Folio …` parsed from `p.notes` (`ledger_api.py:444-445` writes "Folio NNNN"); equity/commodity → `${p.platform} · ${p.symbol}`; others → `${group name} · ${p.platform ?? 'Not recorded'}`; keep `holds(p)` for state.
- Summary line (gaps #14): `some(n,'holding') · money(value) · money(invested) · gain (pct) · 1D` with the `1D` segment only when `shown().some(p => p.has_price)`.
- Gain cell: keep `money(total_return)` + `<small>pct</small>`; append `abs · N mo` when `first_date` < 12 months ago.
- Corporate actions / Duplicates: `button.txt` or `.btn.sm` in the panel head opening a `.scrim > .modal` (`styles.scss` L172-176) fed by `GET /smart/expected` (`{due:[], coming:[]}`, rows `{id, kind, owner, instrument_id, name, asset_class, date, amount, due, wait, quantity, type}`) filtered `kind in ('split','dividend')`, and `data.more().checks` id `duplicates`. Empty-state copy in our words, same meaning as the reference.

---

## 2. Transactions (`/transactions`)

### 2.1 Reference layout (`screens/04-sips-transactions.md` "Transactions")
1. **Four tiles**: `TRANSACTIONS 319` sub `all time` · `INVESTED ₹35,44,000` sub `Buys, SIPs & switch-ins` · `REDEEMED ₹0` sub `Sells & switch-outs` · `NET INVESTED ₹35,44,000` (green) sub `Invested − redeemed`.
2. **ALL TRANSACTIONS card**, subtitle: "Every purchase and redemption from your imports and hand entries, newest first. Edit or delete a row and the holding's units, cost and XIRR are recomputed from what remains."
3. **Filter bar** (one row desktop): `FROM` date, `TO` date, `HOLDINGS` select (`All holdings / Mutual Funds (SoA) / DEMAT / Other investments`), `DIRECTION` select (`Buys & sells / Buys only / Sells only`), right-aligned quick chips `FY 2026-27`, `FY 2025-26`.
4. **Table** (sortable, DATE default desc): `DATE` (`28 Nov 2026`) · `HOLDING` (bold name; sub-line `Category · Source`, source ∈ {CAS, Zerodha, Manual}) · `TYPE` pill (`SIP` green outline, `Purchase`, `Contribution` grey, `Interest`) · `UNITS` (2 dp, `—` non-unitised) · `PRICE` (₹ per unit, whole rupees, `—`) · `VALUE`.
5. **Footer**: `319 shown` left, `Net ₹35,44,000` right. Footnote: "Value is units × price for each trade. "Net invested" is what you put in less what you took out over the shown period — it is not a gain; your return is on the Holdings tab and the tax on Capital Gains."
6. **Semantics**: Invested = buys + SIPs + switch-ins; Redeemed = sells + switch-outs; Net = invested − redeemed, "not a gain". Inferred: Contribution (EPF/NPS/PPF) and Interest rows count in the total but **not** in Invested. Types observed: SIP, Purchase, Contribution, Interest.
7. **Mobile**: tiles 2×2; filters stack (FROM/TO side by side, then selects, then FY chips); table scrolls sideways (we do rows instead).
8. **Interactions**: FY chips set FROM/TO; "N shown" and Net follow the filter; per-row edit/delete recomputes; no add button on this tab.

### 2.2 Gap items (gaps.md `## sips-transactions` #13-20, L148-156)
| # | Item | Status | Effort | Value |
|---|---|---|---|---|
| 13 | Stat tiles count / invested / redeemed / net ("not a gain"); decide whether EPF/NPS/FD BUYs count as invested | partial | S | medium |
| 14 | Filter bar FROM/TO, holdings bucket (MF / Demat / Other), direction | partial (only free-text search, `history.component.ts` L24) | S | medium |
| 15 | FY quick chips (`domain.fy_of`/`fy_bounds` at `domain.py:151-158`; `more().reports.years` lists FYs) | missing | S | medium |
| 16 | Row: date; holding + `Category · Source`; type pill SIP/Purchase/Contribution/Interest; units; price; value | partial | S | medium |
| 10 | Sortable headers (server `GET /transactions?page&sort` supports `date,-date,amount,-amount,name,-name`) | missing | S | low |
| 20 | Phone layout: 2-col tiles, stacked filters, rows not sideways tables | missing (deliberately different) | S | medium |
Have: #17 edit/delete with FIFO guards (`PUT/DELETE /transactions/:id`; `entries.component.ts` "Correct it"/"Delete" L32-33 + trace `GET /trace/txn/:id`), #18 ledger is source of truth, #19 paging ("Show older" 40 then +100, history L26).

### 2.3 Critique corrections that apply
- None directly on #13-16. Noted in section A: `GET /sips` route exists (`forecast_api.py:34`) — irrelevant here. Keep: `history.component.ts` confirmed to have only free-text search (critique "Everything else…" paragraph).

### 2.4 Backend shapes to use
- `GET /transactions` (`api/ledger_api.py` L63-73): filters `asset_class, instrument_id, type, from, to`; with `?page=` returns `transactions_page` = `{rows, total, page, size, pages, sums:{count,out,in,net}, months:[{month,count,out,in}]}` (`ledger.py` L236-284; `q` matches name/symbol/type/notes; `size` 10-200). Without `page`, the full list newest first — which is what `data.more().txns` already holds.
- Direction split constants (`ledger.py` L39-40): `TXN_OUT_TYPES = (BUY, FX_IN)`; `TXN_IN_TYPES = (SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY, FX_OUT)`; `net = out − in`. Mirror client-side over `more().txns`.
- `Txn.source` values: `import:cas`, `import:kite`, `manual`, `expected` (gaps #14/#16). Type pill: `did(t)` already yields "Contribution" for EPF BUY; "SIP" needs a flag (BUY on an instrument with an active plan, or `source === 'expected'`).
- Holdings bucket: MF = `asset_class === 'mutual_fund'`; Demat = `equity|commodity`; Other = `p2p|fixed_deposit|epf|nps|cash`.
- Price per unit = `amount / quantity` (as `reports.r_transactions:384`), via `num(..., 0)` or `rupees()`.

### 2.5 House-style notes
- Build as `page stack`: `.panel` with `.tiles` (four), then `.panel` with `panel-head` (eyebrow `Transactions`, h2 e.g. `319 entries, newest first`), filter row using `.seg` for direction, `.seg.tabs` or `.pick` for FY chips, two `<input class="in" type="date">` in `.pair` (`styles.scss` L157), `select.in` for holdings bucket (L156). Keep the search `.find` pattern from holdings L31.
- Rows: reuse `<entry-list [rows] [named]="true">` (`parts/entries.component.ts`) which already gives name, `did(t)`, date, units, "confirmed by you", amount and the expand-to-trace/edit/delete; extend its sub-line with price-per-unit and source word. Or a `table.grid` with `.hide-sm` on Units/Price for ≥ 640 px and the `.rows` list under it.
- Footer `tfoot`: `N shown` · `Net money(…)`; `.note` with the "not a gain" sentence in our words.
- Keep the `checks` disclosure (`<details class="look">`, history L20-21) and the Cash tab (history L27-31) — things the reference lacks (gaps L164-166).

---

## 3. Active SIPs (`/sips`)

### 3.1 Reference layout (`screens/04-sips-transactions.md` "Active SIPs")
1. **Five tiles**: `MONTHLY SIP ₹51,000` sub `6 active SIPs` · `A YEAR ₹6.12 L` sub `At today's instalment, no step-up` · `BUYING EQUITY 87%` sub `₹44,250/mo effective` · `MANUAL BUYS —` sub `None in the last 3 months — every purchase was a SIP` · `NOT EARMARKED ₹10,500` (red) sub `Per month, funding no goal`.
2. **WHERE THE MONTHLY INSTALMENT REALLY GOES**: subtitle "Effective, not nominal: each fund's SIP is decomposed into the equity and debt it actually holds. A balanced-advantage SIP counts 55% equity, and an arbitrage SIP counts as debt."; one horizontal stacked bar Equity / Debt / Alternate; legend `Equity 86.8% ₹44,250 · Debt 13.2% ₹6,750 · Alternate 0.0% ₹0`.
3. **Warning callout** (amber ⚠️): "₹10,500/mo of your SIPs isn't mapped to any goal. That money is compounding, but nothing is counting on it — map those holdings on the Goals tab and the rebalance and glide-path screens will start including them."
4. **ACTIVE SIPS card**: subtitle "Detected from purchases in the last 100 days. **Monthly** is the instalment that *repeats* — the SIP you set up. A one-off buy you made because the market dipped is a decision, not a commitment, so it is counted separately rather than averaged into this column. Wrong amount or date, or a SIP that stopped? Use ✎ on its row — what you set is locked and the statement can't change it." Top-right button `Add a SIP`.
   - Table (sortable; MONTHLY default desc): `FUND` (bold; sub `Folio NNNN`) · `CATEGORY` (sub-category over asset class) · `MONTHLY` (bold; sub `on the 28th`) · `LAST INSTALMENT` (date; `3 instalments`; `next 28 Dec 2026`) · `EQUITY` ₹ · `DEBT` ₹ or `—` · `FUNDS WHICH GOAL` (chips `🏠 House Down Payment 70% · 30% unassigned`, or `Nothing`) · row actions ✎ and `…`.
   - Total row: `₹51,000 · equity ₹44,250 · debt ₹6,750`.
   - Footnote: "These are the schemes your own statement shows are already running, and the ones you set yourself. Listing them is a record, not a recommendation — this app never suggests a fund to buy or sell."
5. **Two-column bottom row**: `BY CATEGORY` (subtitle "Nominal categories, before hybrids are decomposed."; rows `Balanced Advantage 29% · ₹15,000/mo` …) · `BY GOAL` (subtitle "A fund split across two goals contributes each goal its own percentage."; rows `🌏 Retirement 34% ₹17,200 … Not earmarked 21% ₹10,500`).
6. **Rules**: active SIP = repeating purchases in last 100 days; next date = last + 1 month same day; lump-sum buys excluded from Monthly and counted as "Manual buys" over last 3 months; user-edited amount/date/stopped are locked against re-imports; balanced advantage 55/45, arbitrage 100 % debt, international = equity; "A year" = monthly × 12 no step-up; by-category is nominal; by-goal uses per-fund goal splits; no-advice stance.
7. **Mobile**: tiles 2-col (fifth alone), bar/callout/by-cards stack; table scrolls sideways (we do cards).

### 3.2 Gap items (gaps.md `## sips-transactions` #1-12, L136-147)
| # | Item | Status | Effort | Value |
|---|---|---|---|---|
| 1 | Monthly total + "N active SIPs" tile (`forecast.monthly_sip_total` at `forecast.py:61`; `ledger.sips` in `/start/more` and `GET /sips`) | partial | S | medium |
| 2 | "A year" = monthly × 12 (client) | missing | S | low |
| 3 | Effective equity/debt/alternate split + stacked bar + legend (needs category→equity-share table, new `analytics/sips.py`; CAS stores only Equity/Debt/Hybrid/ELSS, `cas_import.py` L40-44) | missing | M | medium |
| 4 | Detection from repeating purchases, instalment count, last/next date, manual buys separated (`smart._monthly_habit` `smart.py:67-80`; `plans.due_dates`/`planned_amount` `plans.py:109-116`; add `last_instalment`, `instalments_100d`, `next_due`, `detected[]`, `manual_buys_3m` to `sips_view`) | partial | M | **high** |
| 5 | Not-earmarked tile + warning (single goal per plan via `sip_plans.goal_id`; `goals.linked_contribution` `goals.py:137`) | partial | S (single goal) / L (% split) | medium |
| 6 | Active SIPs table/cards with per-row edit (amount/date/stopped) via `PUT /sips/:id` (`active:0`, `end_date`) | partial | M | **high** |
| 7 | User-set values locked against re-import | have | S | low |
| 8 | By-category (nominal) breakdown; "Uncategorised" when none | missing | S | low |
| 9 | By-goal breakdown incl. Not earmarked (add `by_goal[]` to `sips_view`) | partial | S | medium |
| 10 | Sortable headers | missing | S | low |
| 11 | Add a SIP (`POST /sips`; Settings form L41-42) | have | S | – |
| 12 | "Record, not a recommendation" copy | have | S | low |
Suggested order (gaps L158-162): SIPs page (#1, #4, #6, #9, #5 single-goal) first; then hybrid decomposition (#3) and by-category (#8) once MF categories are filled (manual entry form has no category field).

### 3.3 Critique corrections that apply
- **#1**: a dedicated `GET /sips` exists (`api/forecast_api.py:34`) returning `{"plans": …}` from `Services.sips_view` (`services.py:521`); target for new fields is that method.
- **#5 / not-earmarked** is duplicated across dashboard "Nudge banner", goals-buckets "Unassigned value tile" and here — one data source (`goals.funding_summary`, `goals.py:270`).
- **#3 effective decomposition** is one of five duplicate rows (dashboard, sips, goals, rebalance, family), all M, all hanging off one `equity_pct`/category-share change in `assumptions.book_key` (`assumptions.py:91-104`). Build it once, as shared data.
- **#4 detection** duplicates goals-buckets "Two SIP figures" and rebalance "Monthly SIP detected" — one "detected vs planned" engine.
- Confirmed missing at baseline: `Sip` type lacks `goal_id` (`types.ts:69`); Settings SIP form never sets `goal_id` and has no edit/PUT (`settings.component.ts:38-43,129-133`).

### 3.4 Backend shapes to use
- `GET /sips` → `{"plans": [...]}` (`services.py` L521-523); plan fields = `SIP_FIELDS` (`ledger.py` L34-35): `instrument_id, name, segment, amount, frequency, day_of_month, step_up_pct, start_date, end_date, active, notes, goal_id`. `POST /sips` (201), `PUT /sips/<sid>`, `DELETE /sips/<sid>` (`forecast_api.py` L34-57), all `@write_required`; `save_sip` validates `goal_id` against the owner's goals (`ledger.py` L785-800).
- `smart._monthly_habit(ts, today)` (`smart.py` L67-80): last three months each with exactly one BUY, amounts within ×1.25, days within 10 → `(amount, day_of_month)`. `smart.expected()` L92+: window `BACK_DAYS` (100) / `AHEAD_DAYS` (31); `recorded(i, day, before, after)` is the "BUY within the due window" test to reuse for separating SIP instalments from manual buys; habits only for `MUTUAL_FUND`/`EPF` instruments without a plan.
- Settings today: `POST /sips` body `{ instrument_id, amount, day_of_month, frequency: 'monthly', start_date: today(), active: 1 }` (settings L132); stop = `DELETE` (L133). Dashboard "Monthly plans" panel (dashboard L106-112) already computes `monthly()` with frequency divisors `{monthly:1, quarterly:3, yearly:12, annual:12}` (L218) and `nth()` (L219) for "On the 28th".

### 3.5 House-style notes
- Tiles: `.tiles` five (`Monthly SIPs`, `A year`, `Buying equity`, `Manual buys`, `Not earmarked` with `[class.bad]` and a `.sub`). Phone: two columns (gaps #20).
- Effective bar: `.bar` with `var(--s1)` equity, `var(--s7)` debt, `var(--s4)` alternate + `.legend` swatches with `pct()` and `money()/mo` (THEME Charts: effective allocation slots). Provide a table view toggle (`.seg.tabs` Chart / Table) per the chart rule.
- Callout: `<div class="notice warn"><app-icon name="alert" /> …</div>` linking to `/goals`.
- Active SIPs: `.panel` with `panel-head` (eyebrow `Active SIPs`, h2 `money(monthly) a month across N plans`) and a `.btn.sm` "Add a SIP" (`auth.canWrite()`); `table.grid` on wide screens (Fund + `Folio` sub-line from `notes`; Monthly + `on the 28th` sub-line via `nth()`; Last / count / next stacked `<small>`s; goal `.chip.accent` or muted `Nothing yet`), `.rows` cards under 640 px; `tfoot` totals; `.note` footnote in our words.
- Edit sheet: `.sheet` (same glass as `.panel`, `styles.scss` L54) with `.field`/`.pair` inputs; `Stop` with the two-tap confirm pattern (`sure()` signal, settings L133).
- By category / By goal: `cols-2` of two `.panel`s with `.rows` (`b` name, `small` pct, `.r b` money/mo); category label from `p.category` or "Uncategorised"; goal names from `answers().goals`.

---

## 4. Import (`/import`)

### 4.1 Reference layout (`screens/03-import.md`), top to bottom
1. **WHERE YOUR DATA LIVES** card, subtitle `Read this once.` — one truthful paragraph on parsing/storage (ours: server parses, SQLite/Turso, Google sign-in — write our own sentence; gaps import row "Client-side parsing…" S copy).
2. **Sign-in banner** (purple strip, lock icon, `Sign in to import`) — ours is `canWrite` gating; guests see nothing.
3. **2×2 grid of import cards**, each = emoji + upper-case heading, grey one-line subtitle, body paragraphs, primary button:
   - **CAS statement (CAMS / KFintech)** — sub "Every mutual fund you own, from one PDF." Accepts detailed CAS PDF from CAMS or KFintech (links). Rules: "Ask for the detailed statement, not the summary…"; "Set the period to Since inception — a CAS import replaces a fund's history rather than adding to it…"; "under Folio Listing, choose With zero balance folios: a fund you fully exited is otherwise left out… it stays at its last known units, and both its own return and your portfolio return are solved as though you still held it."
   - **NPS statement** — CRA Transaction Statement; lands in other investments next to EPF/PPF; E/C/G/A split folded into allocation; revalued at daily NAV. Collapsible `How to download your NPS transaction statement`.
   - **EPF passbook** — member passbook PDF from EPFO member portal (link) or UMANG; "Each passbook covers one financial year. Import more than one and the contributions accumulate; the value always reflects the most recent year. The pension (EPS) balance is shown separately…"
   - **Broker holdings** — `.csv/.xlsx/.pdf`, segmented `🇮🇳 Indian broker | 🇺🇸 US broker`, broker strip (Zerodha · Groww · Upstox · Kotak · HDFC · Fyers · IIFL · Angel One · 5Paisa · Wint Wealth · GoldenPi); rules "Export the holdings report — not the tradebook… keyed by BROKER:ISIN… Mutual funds and ETFs (any ISIN starting INF) are left for your CAS… You'll see exactly what changes before anything is written."; "A holdings export carries no cashflows, so demat XIRR reads '—'."; buttons `Sign in to import` · `⬇️ Excel template`; small print on the template's Holdings sheet.
4. **Trade book (buy/sell history)** full-width — Zerodha, Kotak Neo, ICICI Direct; Vested/INDmoney in dollars; name-only tradebooks hand back a spreadsheet with ISIN column to fill; Wint Wealth Master Report; "A tradebook is a period export…"; buttons `Sign in to import` · `➕ Add a single trade` · `⬇️ Excel template`.
5. **Add it yourself** full-width — "EPF, PPF, a fixed deposit, the flat, physical gold, crypto, RSUs — and any fund or stock whose statement never arrived."; button `Add a holding`.
6. **Backup & export** full-width — restore/carry vault/export.
7. **Try it with sample data** full-width — `Load sample portfolio` · `Clear everything`.
8. **Mobile**: grid → one stacked column in the same order; button rows wrap; Indian/US toggle stays side by side.

### 4.2 Gap items (gaps.md `## import`, L97-123)
| Item | Status | Effort | Value |
|---|---|---|---|
| Pre-write change preview as per-holding rows (new / already here / qty diff) — `smart_api._preview` L38-94 flattens to `lines[{text,value,fresh}]` | partial | M | medium |
| CAS guidance: detailed not summary, since inception, with zero-balance folios; preview note "CAS shows 0 units, app still holds X" (extend cas branch `smart_api.py:44-58` or `trace.py:213` data check) | missing | S | medium |
| Per-folio XIRR (two folios merge via `_match_fund` `AMFI:<code>`) | partial | S | low |
| NPS CRA statement import + NAV source | partial | L | medium |
| NPS E/C/G/A split into allocation | missing | L | low |
| EPS pension balance shown separately (parser reads `pension` at `epf_passbook.py:83-90` then drops it) | missing | S | low |
| Broker holdings report import (BROKER:ISIN upsert, pledged, skip INF) | missing | XL (L for Zerodha+Groww+template) | medium |
| Excel template download `GET /import/template.xlsx` + xlsx read in `csv_import.parse` | partial | S | medium |
| Other broker tradebooks (Kotak Neo, ICICI Direct; name-only ISIN sheet) | missing | L | low |
| US order books (Vested, INDmoney) at per-date FX | missing | M | medium |
| Bonds (Wint Wealth, GoldenPi) | missing | L | low |
| Tradebook period caveat copy | partial | S | low |
| Crypto / RSU kinds | partial | M | low |
| Sample portfolio signed out | missing | M | low |
| **Per-kind guidance cards with links (CAMS, KFintech, EPFO portal, NPS how-to)** — replace one-line "Choose any statement" (`add.component.ts:43`) with collapsible list | missing | S | medium |
| "Where your data lives" paragraph | missing | S (copy) | low |
Have: one drop zone with auto-detect (`smart.detect`), CAS/EPF/Zerodha tradebook/LenDen imports, add-by-hand (`/smart/entry`, `/fixed-deposits`, `/p2p/loans`, `/forex`, `/assets`), backups (`/backups*`, admin only, `family_api.py:216-255`), sign-in gating. Phase 2 scope per PLAN L26: guidance cards, change preview, template download + xlsx import, CAS caveats, EPS pension; the big importers are backlog.

### 4.3 Critique corrections that apply
- **Excel template**: `smart.detect` already branches on `PK` bytes for LenDen and Kite (`smart.py` L40-47), so the xlsx template path is a small extra branch, not a new detector. Effort S stands.
- Crypto/RSU: duplicate of holdings #27, backlog.
- Backups: duplicate of discover-settings "Vault file" — same `/backups` routes, admin-only.
- Sample mode: three statuses for one thing; the guest role (`security.py:173-176`) is the "have", a seeded public portfolio is the "missing" (backlog).

### 4.4 Backend shapes to use
- `POST /smart/statement` body `{ files: [{name, file_data (base64 data URL)}], password? }` → `{kind, label, new, lines:[{text,value,fresh}], questions:[{id,text,action}], notes:[]}` or `{locked:true, wrong:bool}` (`smart_api.py` L117-124). `kind` ∈ `cas | epf | kite | lenden | csv | locked` (`smart.detect`, `smart.py` L27-52); `LABELS` L16: `cas: "Mutual fund statement (CAS)", epf: "EPF passbook", kite: "Zerodha tradebook", lenden: "LenDen report", csv: "App template"`. Mixed kinds in one drop → 400 "add one kind at a time" (L111-112).
- `POST /smart/statement/save` (L127) re-reads files with `accept` ids. `GET /smart/expected` → `{due, coming}`; `POST /smart/expected/confirm|skip`; `POST /smart/parse`; `POST /smart/entry` (L182-263).
- CAS preview raw per fund has `name, new_count, matched_id`; `nps[{name, action: 'update_nav'|…}]`; `demat[{name, status: match|differs|missing}]`; `warnings`, `period` (L44-58) — the material for a per-holding preview table.
- Accepted file types on the current drop zone: `.pdf,.xlsx,.xls,.csv,.zip` (`add.component.ts` L44).

### 4.5 House-style notes
- Keep `add.component.ts` sections (drop zone L26-47, "Did these happen?" L49-65, "Or type it" L67-80) but wrap each in `.panel` with `eyebrow + h2` (e.g. eyebrow `Import`, h2 `Drop any statement`).
- Guidance cards: a `cols-2` (or `cols-3`) of `.panel`s, each `eyebrow` (CAS statement / EPF passbook / Zerodha tradebook / LenDen report / NPS from CAS) + `h2` one-liner + `<details>` (summary styled by `styles.scss` L167-168) with the where-to-get-it steps and external links (`app-icon name="external"`); only kinds we really read today, plus "Add it yourself" (links `#typed` and `/assets`) and "Backups" (admin, links `/settings`).
- Template download: `.btn.line` with `app-icon name="download"` once `GET /import/template.xlsx` exists.
- Preview: the `read()` block becomes a `table.grid` (Holding · What · New?) with `plain()` on values; `r.notes` as `.notice.warn` when they describe a CAS/zero-balance caveat.
- All copy in our voice (short, no capitals, says what a number is not), amounts through `money()`/`rupees()`.
