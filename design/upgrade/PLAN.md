# Upgrade plan: Investment Tracker → InvestApps-class app, improved

Written 28 Dec 2026 from the reference capture in `design/reference/investapps-tracker/` and the gap analysis in `design/upgrade/analysis/` (five code maps, 244 gap items, one critique). Decisions already taken: sidebar app shape with Portfolio / Planning / Support groups and a drawer + bottom bar on phones; full parity in phases; liquid-glass look per `THEME.md`; phone rules kept (text ≥ 14px, taps ≥ 44px). Nothing is committed until asked.

## What we keep that the reference lacks

Google sign-in with admin / member / viewer roles and a family switcher; a server-side ledger (Flask + SQLite/Turso) so several devices see one book; statement imports that already read CAS, EPF passbook, Zerodha tradebook, LenDen and bank CSVs; P2P lending, fixed deposits and US stocks with FX; "did these happen?" expected-entry confirmation; price refresh from the server; push reminders; reports (Schedule FA, summaries). The reference is browser-local and single-user; ours stays multi-user and server-backed.

## Phase 1 — Shell, theme, Dashboard (built 28 Dec 2026, uncommitted)

Done in the working tree (uncommitted):
- `styles.scss` rewritten to the liquid-glass tokens; dark default, `[data-theme=light]`; `.panel`, `.tiles`, `.seg`, `.chip`, `.notice`, `table.grid`, `.in` field styles.
- `data/theme.ts`: dark/light (follows the system until chosen), privacy mask (`hidden` signal consumed by `money()` and `rupees()`), nominal/real flag, sidebar narrow; all in localStorage.
- `parts/nav.ts`: one list of places; `parts/icon.component.ts`: stroke icons; `parts/shell.component.ts`: sidebar (≥ 900px, collapsible to 72px), drawer + 5-slot bottom bar (phone), top bar with page title, price stamp, family switcher, eye, theme, refresh, sign out.
- Routes for every place: `/`, `/holdings` (new table page), `/g/:key`, `/h/:id`, `/transactions`, `/sips`, `/import`, `/assets`, `/goals`, `/buckets`, `/rebalance`, `/risk`, `/tax`, `/family`, `/settings`, `/help`; old names redirect. Unbuilt places show a "Soon" page saying what will be there.

Also done (28 Dec, evening): `pages/dashboard.component.ts` replaces the ring-only Home (KPI row with coverage counts, needs-you list, you-vs-market tiles + `parts/chart.component.ts` line chart with crosshair, legend and table view, net worth card, where-your-money-sits donut + table, goals, SIPs, tax, income, top 8 holdings; Nominal/Real toggle with the client-side 6% formula); group colours moved to the validated chart slots; old page headings dropped where the top bar shows them; privacy mask covers server sentences too; both themes and 390px checked on the dev DB with no console errors.

Still open in Phase 1 (need backend work): **Net worth over time** (monthly points of assets + investments − loans) and the **health score** ring (rebuild `health.py`). Both move to the start of Phase 3 unless asked sooner.

## Phase 2 — Holdings, Transactions, SIPs, Import (built 28 Dec 2026, uncommitted)

Done in the working tree: `holdings.component.ts` (tabs, group pills, search, source sub-lines, 1D and "abs · N mo" sub-lines, corporate-actions and duplicates modals), `transactions.component.ts` (replaces history; tiles, filters, FY chips, sortable table, edit/delete, phone layout folds date and type into the name line), `sips.component.ts` + `analytics/sips.py` (GET /sips view: plans, detected habits, manual buys, effective split, by category/goal), `add.component.ts` Import page (guidance panels, Excel template download, xlsx import, CAS caveat, EPS pension note). Verified: `ng build`, `npm run check`, pytest 526 passed; privacy mask holds on all four pages; screenshots at 1440 and 390 in both themes. Still open: goal chips on holdings wait for Phase 3 mapping; broker holdings reports, other tradebooks, US order books, bonds, NPS CRA importers stay backlog.

Original scope:

- Holdings table (started): add sub-tabs All / Mutual funds / Demat / Other, search over name/folio/ISIN, sortable columns (done), name sub-line by source (folio, broker, bank), 1-day sub-line, "abs · N mo" flag for < 1 year, corporate-actions review queue (from `expected`), duplicate check surface (`trace.data_checks`), goal chips once Phase 3 lands.
- Transactions: stat tiles (count, invested, redeemed, net invested), filter bar (from/to, MF/Demat/Other, buys/sells), FY quick chips, type pills, sortable headers, edit/delete (have), phone layout.
- SIPs page: monthly total and active count, "a year" tile, detection from repeating purchases (backend M, high), active SIPs table with last/count/next, by-category and by-goal breakdowns, not-earmarked tile, add/edit (edit = new PUT).
- Import: keep the one-drop entry; add per-kind guidance cards (CAMS, KFintech, EPFO, NPS), pre-write change preview, Excel template download + xlsx import (S), CAS caveats, EPS pension shown separately. Larger importers (broker holdings reports, other tradebooks, US order books, bonds, NPS CRA) are a later backlog, ranked by the user's own sources.

## Phase 3 — Goals, Buckets, Rebalance (built 28 Dec 2026, uncommitted)

Done in the working tree: migration 12 `planning_v2` (goal kind/status/inflation/today_money/step_up, `goal_holdings`, `buckets`, `bucket_members`, `instruments.equity_pct`); holding-level goal mapping with the free-percentage cap in `Ledger.save_goal`; `analytics/goals.py` projection v2 (inflated target, step-up, return needed, scenarios, more years, low/high path, effective mix, per-goal XIRR, detected SIP, overrides via GET /goals/<id>/project) and holding-aware funding (GET /goals/funding); `analytics/buckets.py` + `api/buckets_api.py`; `analytics/drift.py` (SIP redirect, market shocks, per-goal glide drift) folded into GET /overview/rebalance; `analytics/health.py` five-part score in /overview; `analytics/networth.py` monthly net worth in /start net.history and GET /networth/history. Pages: `goals.component.ts` (cards, analysis sheet with what-ifs, mapper, edit, Nominal/Real), `buckets.component.ts` (table, manage modal, member sheet), `rebalance.component.ts` (targets sheet, three ways, sells with tax, SIP plan, shocks, goal drift); Dashboard net-worth chart and Health card; Assets & loans chart; Holdings goal chips. Contract: design/upgrade/analysis/phase3/contract.md. Verified: `ng build`, `npm run check`, pytest 593 passed; privacy mask holds; screenshots at 1440 and 390 in both themes. Still open: per-goal glide path with a stored start mix (today's mix is the start), goal-scoped buckets, after-tax goal return, measured goal volatility.

Original scope:

- Goal mapping at holding level with per-holding % (one backend change: `goal_holdings`, cap = 100 − claimed elsewhere); this one change unblocks the Holdings goal filter/chips, Goals "map holdings", Rebalance "inside the goal", Capital-gains goals column.
- Goals page: CRUD (have), target in today's money inflated per goal (M, high), progress, two SIP figures (detected vs planned), step-up, return needed, Monte Carlo tiles (already computed in `goals.py`), scenario chart, what-if inputs, glide path (L, later), honesty copy.
- Buckets: user-defined buckets (name, expected return, order), table metrics, expand to holdings, VS EXPECTED verdict; effective mix bar per bucket.
- Rebalance: group drift vs target with the three costed ways (new money only / allow sells / mix: `allow_sell=1` is already on the API, S), tax on rebalancing (S for group level), SIP allocation advice (M, high), market-shock table (S), per-goal drift once mapping exists.
- Nominal / Real toggle: the client-side definition ((1+x)/(1+i)−1 from `assumptions.INFLATION`), shown on Dashboard, Goals, Risk; the CPI-restated version is out of scope.

## Phase 4 — Capital gains, Risk (built 28 Dec 2026, uncommitted)

Done in the working tree: migration 13 `tds` (`transactions.tds`, accepted on DIVIDEND/INTEREST/REPAYMENT/MATURITY; amount stays what was received, gross = amount + TDS, the estimate taxes gross and credits the TDS); `analytics/tax.py` v2 (unrealised LT/ST/unclassified view with tax-if-sold, per-position lots with UNKNOWN term for "Opening balance" lots, dividend and interest entries/rows/totals with TDS, `estimate.tds_credit`, six-row rate card as of today, family merge); `analytics/after_tax.py` (per-holding after-tax XIRR and drag at a chosen slab and surcharge, EEE and FD notes; GET /tax/after-tax, GET /tax/rates, both also on /start/more); `analytics/history.py` risk metrics (Sortino, worst fall with dates and recovery, beta/alpha/R², up and down capture, coverage of priced holdings, rolling 1/3/5-year runs, drawdown series, benchmark index rebased with the portfolio; `/performance?benchmark=` with 400 on an unknown key). Pages: `tax.component.ts` (FY picker, tiles, 112A meter with harvest tips, crossing into long-term within 90 days, income with TDS and per-payer rows, open book of positions and lots with goal/term filters, after-tax returns with slab and surcharge selects, ITR-ready panel, rate card), `risk.component.ts` (Over/Against controls, seven tiles, coverage note, comparison sentences with capture bars, rolling table, ₹100 rebased chart, drawdown chart, worked example, closing note); entry form and transactions carry TDS. Contract: design/upgrade/analysis/phase4/contract.md. Verified: `ng build`, `npm run check`, pytest 643 passed; privacy mask holds (only statutory copy keeps its rupees); screenshots at 1440 and 390 in both themes. Still open: `Tax.opportunities.ltcg_harvest`/`harvest_plan.note` are typed locally in the tax page rather than in types.ts; "No benchmark" is client-side only (the server still measures against its first benchmark); a 37% surcharge band; SGB coupon income.

Original scope:

- Capital gains (from Review): FY picker (have), unrealised LT/ST tiles with lot counts, 112A meter (have), "crossing into long-term within 90 days" table, dividends & interest card with TDS, per-holding open lots on the holding page (data already in `/start/more.taxes`), rate card as of date, ITR-ready panel, data-completeness callout reading "Opening balance" notes. After-tax returns and the portfolio-wide lots table are backlog (L).
- Risk: controls (measure / over / against), tiles (volatility, return, Sharpe, Sortino), worst fall with dates and recovery, coverage note, ₹100 rebased chart, drawdown chart, rolling returns table (M), beta/alpha in plain words (M, low), health score link.

## Phase 5 — Insurance, Family, Settings, Help (built 28 Dec 2026, uncommitted)

Done in the working tree: migration 14 `household` (policy fields on `assets`: type, insurer, policy_no, covers, nominee, premium, frequency, ends, status; `allowlist` name, relation, login; a `feedback` table); `assets.py` policy validation, `insurance_view` (cover tiles count active policies only, premiums a year by frequency, due within 60 days) and `mark_paid` (rolls the due date one period from the old due date); `analytics/family.py` (who owns what per person with pooled XIRR, share, effective equity/debt/alternate mix, household row); people as labels or logins (`Directory.can_login`, label people get `<slug>@family.invalid`, sign-in refused, removal refused while they own anything); feedback (POST open to every role, admin inbox, push to admins); `GET /assumptions` (defaults vs used per class with `PUT /settings/assumptions`); new blueprint `api/household_api.py`; `/start/more` carries insurance, family, assumptions. Pages: `insurance.component.ts` (tiles, premiums due with Mark paid, all-policies table, add/edit sheet; Assets & loans hands insurance off), `family.component.ts` (summary line, who-owns-what table with household footer, add/edit person inline, where-the-risk-sits bars), `settings.component.ts` rebuilt as always-open panels with the assumptions editor, members with name/relation/login, feedback inbox, "Where your data lives" and "Clear this device's copy", `help.component.ts` + `data/faq.ts` (60 questions in 10 sections written against the code, search, feedback form that sends only the message, page and browser string). Contract: design/upgrade/analysis/phase5/contract.md. Verified: `ng build`, `npm run check`, pytest 697 passed; privacy mask holds; screenshots at 1440 and 390 in both themes. Still open: a label person's holdings are added by an admin while viewing them (no importer picks the owner yet); the Family table on a phone still scrolls for XIRR and Share; `Asset.ends` is one field used for a loan's payoff month and a policy's cover-until date.

Original scope:

- Insurance as a kind of asset record (policy fields, premiums due in 60 days with "mark paid" rolling the due date, header tiles, kept out of net worth).
- Family: who-owns-what table from `GET /reports/summary?group=member` (S), household header, where the risk sits (after effective allocation), add a person as a label (M).
- Settings: assumptions tables (editable house view, `PUT /settings/assumptions` exists), storage card, backups (have), danger zone, members, SIP plans, reports.
- Help: FAQ page built from our own words (searchable sections), feedback form (S).

## Declutter pass (29 Dec 2026, uncommitted)

The structure, menu, routes and features stay; the pages say less. Fixed: the "Same money in the market" line on the Dashboard (month-end points are carried to daily dates per rupee put in), Holdings totals (they now include the USD and P2P wallets and use the overview totals), Transactions' net put in (trades inside a US account are no longer counted on top of the money sent there), the to-do badge (on Dashboard, not Capital gains). Decluttered: Dashboard, Holdings (one filter row, one group-or-goal picker, two-line rows), Capital gains, Risk, Goals and Settings (one line per section, opens on a tap). Shared pieces in styles.scss: `details.why` for explanations, `details.panel.fold` for whole panels. Phone: page titles fit the top bar, the theme switch is in the menu, tables fit the width.

Sidebar (same day): Dashboard on top, then three groups that open and close (Portfolio, Planning, Tax & risk), then Family, Settings and Help. The group of the page on screen opens by itself, open groups are remembered on the device (`menu_open`), and the narrow sidebar lists a group beside its icon. Routes are unchanged; the list is `NAV` in parts/nav.ts.

## Backlog (not scheduled)

Broker holdings report importers (XL), other tradebooks, US order books, bonds, NPS CRA, crypto/RSU kinds, client-side encryption, fund discovery (AMFI search, per-fund analysis, fund groups), sample read-only portfolio, "All apps" menu, goal-scoped buckets, glide-path chart.

## Working rules

- Each phase ends with `npx ng build`, backend `pytest`, and screenshots at 1440 and 390 in both themes on the dev DB (`backend/dev-local.db`, API on :5002, `ng serve --port 4310 --proxy-config proxy.conf.json`).
- Charts: dataviz skill procedure; the palette in THEME.md is validated; every chart has a legend or direct labels, a tooltip layer and a table view.
- Every amount on screen goes through `money()`/`rupees()` so the privacy mask holds.
- No commit, push or PR until the user says so.

- Holdings (29 Dec 2026): the group split is back. Buttons for each group (coloured dot, count) replace All / Mutual funds / Demat / Other, and the table has a heading per group with the Dashboard's figures for it. Headings fold; a group of more than 10 starts folded. "Show as one list" gives the plain table for sorting across groups.

- EPF (1 Jan 2027): passbooks can arrive one year at a time, in any order; `importers/epf_passbook.py` checks each opening balance and transfer against the ledger and replaces its own earlier rows (`Opening balance…`, `Carried into FY…`, `Moved into…`; do not reword these notes, they are matched). Tests: `tests/test_epf_joining.py`.
