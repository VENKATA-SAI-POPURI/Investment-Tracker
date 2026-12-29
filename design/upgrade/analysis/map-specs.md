# Next-gen spec, build state and redesign rules (planner brief)

Sources: `design/next-gen/SPEC.md` (1423 lines), `WAVES.md` (783), `AMENDMENTS.md` (3421; overrides SPEC/WAVES), `CRITIQUE.md` (58), `design/redesign/PROGRESS.md` (35). Repo state checked on `main` at 683658e.

## 0. State of the repo (read first)

- `feature/next-gen` (3af64d7, waves 1-7) **is merged into main** (`git merge-base --is-ancestor` true, 0 commits ahead).
- It was then **replaced**: 223917b "New app in the Layers style", d912d4d "Remove the old screens (23,300 lines)", 4f6c2c8 "Remove server code only the old screens used" (commit body: "Markets page, action list, brief, scenarios, stress test, optimiser, calendar, health score and AI text are gone; 336 responses compared, no figure changed"), 836d93f "New look: one ring", b3dcd8e "Open at once" (two reads `/start` and `/start/more`).
- Backend analytics modules deleted since 3af64d7: `actions.py, brief.py, calendar.py, calibration.py, health.py, insights.py, optimizer.py, quant.py, scenarios.py, story.py`. Added: `answers.py, cushion.py, overview.py, trace.py`. Kept: `assumptions.py, forecast.py, goals.py, history.py, mc.py, plans.py, portfolio.py, signals.py, simulate.py, tax.py, xirr.py`. `action_log`/`kpi_snapshots` remain only as migration text (`backend/tracker/migrations.py`, 3 hits; `ledger.py` 0 hits).
- Frontend feature folders deleted since 3af64d7: `actions cash-flows fixed-deposits forex holdings import login markets overview p2p performance plan recurring reports retirement risk settings tax transactions`. Now: `frontend/src/app/{data,pages,parts}` only (2,062 lines total).
- Backend tests now: 34 files, 356 `def test_` (memory note says 782 at wave-7 end).
- The user-memory file `next-gen-build-status.md` is stale on this point: it describes the pre-Layers state.

## 1. Next-gen page list and information architecture (SPEC §3, lines 233-343)

**Question ladder** (SPEC §1.2, lines 24-34): Q1 Am I OK? · Q2 Am I on track? · Q3 What should I do now? · Q4 Why? · Q5 Details. Every route/card/endpoint belongs to one rung; higher rung = higher on screen, larger, computed and fetched first. Features that cannot name a rung and tier go to P3.

**Tier grammar** (§1.3, lines 36-43): T0 Hero (navy, one per page; Home `.banner`, deep pages `.kpis .kpi.hero`; 40px/28px headline, verdict sentence with status icon, ≤4 stats) → T1 Primary (white `.card`, 4px status stripe, badge, one 24px number, one sentence, one CTA; `.vital .verdict .action-card`) → T2 Secondary (plain `.card`, 15px h2, charts ≤290px, ≤2 per row, names the T1 verdict it explains) → T3 Drill-down (`.card.flush` in `details.more`, or own route). AMENDMENTS A21 (line 262) adds a "T1 work surface": at most one plain `.card` tool per page (Performance chart+table; Risk profile→target→rebalance; Tax ways-to-save/what-if; Recurring this-month's-money).

**Admission to T1** (§1.4, lines 45-56): status watch/act AND (real ₹ ≥ max(₹1,000, 0.25% of value) OR days ≤ 30 OR plan at_risk/off_track or −10 pts vs 30-day snapshot OR Data vital act). `positive` never T1.

**Card budgets** (§1.5, lines 58-69): 5 fixed vitals (Data, Cushion, Risk, Mix, Money at risk); ≤3 "Do this now" cards, ≤1 per category; exactly 3 on-track verdicts (plan, market, habit); Home T2 3 rows; T3 4 link tiles; deep-page strip ≤2; ≤4 hero stats (≤2 on phones); ≤1 `.btn.primary` per section; ≤1 context line per page.

**Action ranking** (§1.7, lines 88-112): tier now/month/consider/good; `score = max(impact.amount, 1000) × U(days) × C(confidence)`; U: ≤3d 1.0, ≤7 .85, ≤14 .7, ≤31 .5, ≤90 .3, undated .25; C: fact 1.0, estimate .8, model .6, signal .3. Impact is a real ₹ amount per category table (tax, p2p, fd/cash, allocation, habit, goals, data, risk); none for performance/review.

**Status vocabulary** (§1.8, lines 114-129): good/watch/act/unset/info with tokens `--pos --warn --neg --border-strong --muted` and icons checkCircle/alert/alertOctagon/circleDashed; probability ≥75 good, ≥40 watch, else act (`STATUS_THRESHOLDS`). Colour never the only cue.

**Honesty copy** (§1.9, lines 131-142): p50 = "Typical — half of 1,000 simulated futures end higher" (never "Expected"/"Base"); p10/p90 = "1-in-10 bad/good case"; mean T3 only; probabilities whole numbers; every forward ₹ carries `est.` + assumption chip (`11.0% avg · 9.6% typical · ±12.4% · 6% inflation`, shows `book_hash`); signals "price pattern, not a forecast".

**Visual rules** (§1.10, lines 144-149): navy only T0; indigo primary button; gold brand/Add only; green/red only signed money and status; `--s1..--s8` segment identity; type scale 40/28/24/18/15/14/13/12; `.q-head` question eyebrows.

**Fetch priority** (§1.11, lines 151-160): `/brief` warm <50 ms, cold <800 ms, never builds history (`_peek`), `pending[]`; `/actions`,`/plan` warm <50 ms; `/performance` lazy; MC ≤1 s / 1,000 sims, guests 500. Home paints from `snapshotKey('brief', scopeKey)` then revalidates. AMENDMENTS A5 (line 58): budgets measured, not asserted; pytest asserts call counts.

**Page template** (§1.12): head (h1 = nav label; sub = scope · freshness) → T0 → T1 "Needs attention here" → T2 → T3. Tool pages (Settings, Import, Reports) head + content only. A22 (line 277): pages own the single h1; the shell renders none.

**Desktop top bar** (§3.1, lines 235-258): 1 Home `/` · 2 Portfolio `/holdings/all` (also `/holdings /holding/ /p2p /fixed-deposits /forex /epf /nps /performance /risk`) · 3 Plan `/plan` (red dot when act) · 4 Actions `/actions` (badge `count_now + count_month`) · 5 Markets `/markets` (amber dot in crash). More popover: Activity `/transactions` (also `/cash-flows /recurring /import`), Tax `/tax` ("N days left" Jan–Mar), Reports, Settings. Right: portfolio switcher, prices pill at every width (dot ≤1180px), bell, gold Add (Add sheet: "Due now" ≤3 instalments, 11 kind tiles, "Import a statement"), avatar.

**Mobile** (§3.2, lines 260-265): ≤760px bottom bar Home · Portfolio · (+) FAB · Plan · Actions; drawer ≤1000px via one `NavListComponent`; tab rows >4 get fade-edge overflow; hero shows value, pill, verdict, 2 stats; vitals 2-column sorted act→watch→unset→good; T2 charts 220px.

**Secondary navigation** (§3.3, lines 267-276, `?tab=` with `replaceUrl`): Portfolio Holdings|Performance|Risk & mix (class chips All · Stocks · Mutual funds · Gold & silver · P2P · FDs · USD wallet · EPF · NPS); Plan Overview|Goals|Retirement|Scenarios; Actions sections Now/This month/Planned/Worth considering/Good news/Done/Snoozed + filter chips `?filter=` + Review `?tab=review`; Markets Today|Ideas|Watchlist & IPOs; Activity Transactions|Cash flows|Recurring plans|Import; Settings anchor rail Profile & cushion · Alerts · Prices & tickers · Family · Assumptions · Appearance (Appearance cut by D10).

**Page list** (§3.4, lines 278-297):

| Route | Page | Rung |
|---|---|---|
| `/` | Home | Q1–Q3 |
| `/actions` | Actions (ranked list, deploy planner `#deploy`, tax moves, follow-through, review, AI) | Q3 |
| `/plan?tab=overview\|goals\|retirement\|scenarios` | Plan | Q2 |
| `/holdings/all`, `/holdings/:assetClass` | Portfolio › Holdings | Q1/Q5 |
| `/p2p`, `/fixed-deposits`, `/forex`, `/epf`, `/nps` | Class pages | Q1/Q5 |
| `/holding/:id` | Holding detail (verdict, strip, signals, lots, plan a sale) | Q1/Q4/Q5 |
| `/performance?range&segment` | Portfolio › Performance (XIRR/TWR vs benchmarks, attribution, assumptions check) | Q2/Q4 |
| `/risk` anchors `#profile #mix #rebalance #stress #risk #concentration` | Portfolio › Risk & mix | Q2/Q4 |
| `/tax?fy=&tab=save\|whatif\|gains\|estimate&whatif=<iid>` | Tax | Q3/Q4 |
| `/recurring` | Activity › Recurring plans | Q3/Q5 |
| `/cash-flows?view=past\|future\|both` | Activity › Cash flows | Q4/Q5 |
| `/transactions`, `/import` | Activity › Transactions, Import | Q5 |
| `/markets?tab=today\|ideas\|watchlist` | Markets | context |
| `/reports?r=` | Reports | Q5 tool |
| `/settings` (`#profile #cushion #alerts #prices #people #assumptions`) | Settings | Q5 tool |

**Home top to bottom** (§4, lines 346-451): 0 page head → 1 T0 hero "Am I OK?" (`.banner`) → 2 T1 vitals "Five checks" → 3 T1 "Do this now" (`.q-head` WHAT SHOULD I DO NOW?) → 4 T1 "Am I on track?" (grid-3: plan, market, habit) → 5 T2 "Why it moved" → 6 T2 "Where your money is" → 7 T2 "Coming up · next 90 days" → 8 T3 four link tiles.

**Removed/merged by the spec** (§3.5, lines 299-314): Forecast 7-tab container, Goals page, Insights page (→ Actions), Markets "Your performance" tab, Settings target editor (→ Risk & mix), Home asset-class table (→ `/holdings/all`), Home Markets today, Home "Where to put next money" (→ `deploy:idle` action), Home Money calendar, Home Habits, never-rendered health score, dead code (`StatComponent`, `ToranComponent`, `--sidebar-w`).

**Redirects** (§3.6, lines 316-343): `/insights`→`/actions`; `/goals`→`/plan?tab=goals`; `/forecast`→`/plan`; `/forecast?tab=retirement|cashflow|stress|risk|allocation|sips`→`/plan?tab=retirement`, `/cash-flows?view=future`, `/risk#stress`, `/risk#risk`, `/risk#profile`, `/recurring`; `/analytics`,`/markets?tab=performance`→`/performance`; `/markets?tab=ipos`→`/markets?tab=watchlist`; `/holdings`→`/holdings/all`; `/admin`→`/settings#people`. Backend link remaps in `insights.py`, `services.py`, `story.py`, `calendar.py` (A17).

**Endpoints the spec defined** (§7.2, lines 1057-1080): `GET /brief?since`, `GET /actions?status&category&instrument_id`, `POST /actions/<path:id>/status`, `POST /insights/<id>/dismiss`, `GET /plan` (`?detail=1`), `GET /assumptions` (`?mix=` per D2), `GET /tax/what-if?instrument_id&qty&price&date`, `GET /tax?fy` + `opportunities.harvest_plan`, `GET /sips` {plans, monthly_total, adherence, arriving[]}, `GET /forecast`,`/forecast/retirement`,`/forecast/cashflow`,`/risk` + `assumptions.hash`, `GET /markets` + `market_state`, `GET /portfolio` copy without `realized_lots`, `POST /plan/compare`, `GET /forecast/stress` + `plan_impact`, `GET /notifications` / `POST /notifications/seen`, `POST /jobs/daily-digest`, `GET /transactions?page&size&q&sort`, `GET /rebalance?net=deploy` (A15).

## 2. Priority tiers (SPEC §2, lines 170-231)

- **P0** (P0.1–P0.7): honest engines (retirement annuity-due/monthly path/status from probability; `project_portfolio` p10/p50/p90; `cash_flow_forecast` FD cut at maturity, dividends per share × qty; `portfolio_risk` v2 ballast/own-first-close/shrunk vol/proxies), `Services.context` memo + `_peek`, `actions.py` + `action_log` table (statuses open/planned/snoozed/done/dismissed/expired, own `actions_rev`, never `_bump`), `/brief` Home, priority grammar (`--st-good/watch/act/unset`, StatusBadge/VerdictCard/VitalChip/ActionCard, `ActionRunnerService`, `TxnDialogState` +amount/quantity/date/notes/actionId), navigation by question, data trust (`brief.freshness`; Data vital good ≤26 h, watch unpriced 0–5% or 1–4 days, act ≥5% or >4 days).
- **P1** (P1.1–P1.12): Plan hub `GET /plan`; Assumption Book (`assumptions.py`: ASSUMPTIONS, CORR, RISK_FREE 6.5%, INFLATION 6%, DEBT_MF, `mu_sigma`, `overrides`, `book_hash`, HONESTY, `status_for`); Portfolio hub; Risk & mix page; `calendar.upcoming()` 90 days + `inflow_90d/outflow_90d`; `plans.py` (`due_dates`, `sip_adherence`, `next_due`); `/tax/what-if` + `harvest_plan` (rebuy next trading day note); `kpi_snapshots(owner, date, data)`; `emergencyFund{months_target 3–24, monthly_expenses, instrument_ids, cash_amount}` vital; auto-done + follow-through (SIP BUY ≥80% in window, FD redeploy ≥80% in 45 days, harvest `remaining_exemption` < HARVEST_FLOOR 2000 per A12); needs-attention strips; `market_state` (correction ≤ −10% from 52-wk high, crash ≤ −20% or w1 ≤ −8%).
- **P2** (P2.1–P2.12): plan engine v2 (`simulate.py`, correlated factor MC, CRN, glide path, `probability_lasts`, `depletion_age_p10`), sensitivities + `planScenarios` (≤5; +`inflation_pct`, `mix` per D14), stress v2 + stress-to-plan, notifications + daily digest, quarterly review wizard + check-up, per-member settings, `sip_plans.goal_id`, tax-aware rebalancing, a11y (dark mode cut), editable assumptions (return −5..25, vol 0..60, inflation 0..15), ledger paging + atomic imports, one signal vocabulary (Wilder RSI).
- **P3 backlog** (lines 218-231): calibration display, net worth (bank + liabilities), per-holding expectations, advance tax + 80C, reports upgrades, AI on the brief, Home "Arrange" (`dashboardLayout`), `data/festivals.json`.
- **Non-goals** (§10.2, lines 1411-1423; A33 line 302): no price predictions/targets/calls; no automatic ledger writes from advice (every instalment/sale via a confirmed TxnDialog); no synthetic ₹ impacts; no 13-sleeve Book, `goal_links`, scenarios table, funded ratio, safe-spend solver; no multi-process cache; no fund/stock picks, expense-ratio, direct-vs-regular or overlap checks ("by asset class; you choose the fund").

## 3. What WAVES/AMENDMENTS mark done vs not done

**Done (all seven waves, per AMENDMENTS per-wave "builder decisions", "integrator decisions" and "review fixes", through the "Final pass" at line 3418; memory: finished 2026-11-14, 782 tests, commit 3af64d7):**
- W1: migration 005 (`action_log`, `kpi_snapshots`, `dismissedInsights` copy), ledger action store, `Services.context`/`_peek`, `/portfolio` copy, `^NSEI` quote; forecast/risk P0 fixes; insight link remap + `test_links`; `actions.py`; `brief.py`; frontend priority grammar, `tsconfig.check.json` + `npm run check` (A4), `fd-mature-dialog` (A19), `portfolio-tabs`.
- W2: `/brief`, `/actions`, `POST /actions/<id>/status`, `/insights/<id>/dismiss`; navigation by question, routes, redirects, prices pill, `NavListComponent`; Home from `/brief`; Actions page + rebalance planner; `/performance` page; Markets three tabs; `assumptions.py` + `mc.py`; `plans.py`.
- W3: `calendar.upcoming`, `markets.market_state`/`context_line`, `tax.what_if_sale`/`harvest_plan`, goals on the Book (`required_sip` at 75%, `funding_summary`), forecast on the Book, quant Book prior, insights P1 rules, Holdings hub + Reports `?r=`, `features/analytics` and `features/insights` deleted.
- W4: `/plan`, `/assumptions`, `/sips`, `/tax/what-if` wiring; `px.stored_history`; AssumptionChip + drawer, what-if modal; interim Plan/Risk/Recurring; Cash flows; P2P, FD, USD wallet, EPF, NPS class pages.
- W5: Plan hub (Overview/Goals/Retirement), Risk & mix, Recurring, Tax, Home P1, Holding detail, Settings (anchor rail, `#cushion`), Actions P1, Performance P1, Cash flows; `features/goals` and `features/forecast` removed.
- W6: migration 006 `goal_id`, ledger paging, atomic CSV/CAS via `bulk_add`; `simulate.py` (monthly 24 months then quarterly, D18); tax-aware `rebalance_plan`/`optimizer.suggest`; one signal vocabulary; calibration evaluator + festivals file; Markets banner + chips; P2 types.
- W7: `/plan/compare`, sensitivities, notifications (`seen_at` only, D15), digest (`PUBLIC_PATHS`, `market-scan.yml` 03:45 UTC), per-member settings (`Services.settings_who`), assumptions overrides, `after_tax=1`; bell, member banner, a11y; Plan P2 (needle, scenarios, money lasts, calibration); Risk P2; Actions review wizard `?tab=review`; Recurring goal link; Settings P2; Transactions paging + Import drop zones + Add-sheet "Import a statement" tile.
- Final pass (lines 3418-3421): goal-linked SIP plans excluded from retirement funding; `review:due` links to `/actions?tab=review`.

**Not done / cut / open at wave-7 end:**
- Cut by decision: dark mode (D10, line 326; P2.9 became "a11y"); `GET /timeline` (D7); holding benchmark overlay and FD maturity ladder (D8 → P3); frontend specs and CI (A4; "There is no CI and no frontend spec runner; nothing in this plan adds them", Part C line 358); after-tax toggle contingent on speed (D5).
- P3 never built (memory + §2): net worth classes, per-holding expectations ("Role in your plan"), advance tax + 80C, reports upgrades, AI on the brief, Home arrange, calibration display beyond the evaluator.
- R23 backlog, no owner (lines 3200-3214): `SortState.ariaSort` on Holdings/P2P; pages' copied hero rules; bar chart last-label clip; duplicate compact-card rule on Tax; optimizer `turnover`; festival dates for 2029; `LabelledSignal`/`OutlookWithSignals` cleanup; mu_sim/FD-release gap and σ* reporting; goal markers bunching; holding Transactions table at 390 px; Performance double fetch; K20 backlog (goal path from `simulate`; ninth optimizer variable for MF_DEBT; P2P EMI survival factor; global `prices:last_refresh` stamp; refreshing `market_state` on new ^NSEI close; `ctx['sips']` on cold `/brief`; P2P Overdue 7 vs 30 days).
- Unverified on real data (J19, line 1979): EPF monthly average, `nps:nav-stale`, MF_DEBT cone. Memory: "The UI was never smoke-tested in a browser against a real backend."

**Open decisions left to the user (memory file; AMENDMENTS lines 3401-3402, 3414-3415):**
1. Two goal-probability engines disagree: `goals.project_goal` (Goals tab, `/plan` cards) vs joint `simulate.run` (compare rows, stress `plan_impact`); one goal read 5.6% vs 0.8%. Same issue for retirement on the stress card (50.3% vs 54.0%). Aligning them changes an engine.
2. `simulate.py` misses the 3 s target (about 11–14 s cold for 4 scenarios); D18 fallback is 600 sims.
3. Dark mode cut (D10).

**All of the above next-gen UI and the engines listed in §0 were subsequently deleted from `main` by the Layers redesign.** Anything re-proposed from the next-gen page list is a rebuild, not a wiring job; only `assumptions.py, mc.py, plans.py, simulate.py, forecast.py (retirement_plan), goals.py, tax.py (what_if), cushion.py` survive on the backend, exposed via `/tax/what-if` (`analytics_api.py:78`), `/sips` (`forecast_api.py:34`), `/goals`, `/settings` keys `retirementPlan`, `emergencyFund`, `assumptions`, `groupTargets` (`analytics_api.py:16-17`), and `Services.retirement/what_if/emergency_suggest/book` (`services.py:454, 501, 526, 413`).

## 4. CRITIQUE.md (58 lines) — what it demanded, and where each landed

Verdict "REVISE BEFORE BUILD"; 19 missing, 21 contradictions, 6 not-buildable items. Every item has a decision in AMENDMENTS "Coverage" table (lines 376-397): A1 engine wiring by next wave's services owner; A2 no same-wave dependencies; A4 template type-check instead of specs; A5 measured budgets; A6 fixed contracts (`Brief`, `Vital`, `Cushion`, `Deploy`, `RiskEst`); A7 `link` = evidence page, `cta` = action; A8 insight ids frozen, period keys only in action ids; A9 one `sip:missed:<sid>:<due>`; A10 migrated snooze owner; A11 skip via `sip:due`/`sip:missed` dismissed reason `skipped`; A12 `HARVEST_FLOOR = 2000`; A13 deploy CTA `/actions?new_money=<amt>#deploy`; A14 `/settings#cushion`; A15 deploy netted by `held_value`; A16 vs-Nifty on ALL range, `statusFromExcess`; A18 interim routes; A20 guests capped on `/forecast` (sims 200–2000, guests ≤500); A21 work surface; A22 h1 rule; A23 `vitalOf`; A24 risk vital thresholds t+2 / t+5; A25 `cash_amount`; A26 attribution from `brief.why`; A27 strips assigned; A28 FD matured-unrecorded = `is_open and maturity_date < today`; A30 `services.portfolio` memoised; A31 `quote:^NSEI`; A32 CORR Cholesky repair rule; D1–D24 for waves 3–7 (lines 314-346). Part C timeline: P0 ≈ 4 wks, P1 ≈ 6, P2 ≈ 4.5, total ≈ 14–15 weeks for two developers.

## 5. Design rules the redesign fixed (`design/redesign/PROGRESS.md`, current `main`)

- Owner brief (PROGRESS lines 3-8): personal and family use, under five people, **mostly on a phone**; simple, few taps, all needed information, no walls of text, no flashy colours, no plain white, no heavy effects, everything aligned; calculations right in every case; future changes rare. Work goes to `claude/epic-euler-9h92ln`, no PR unless asked, never push to `main`.
- **Layers design** (lines 10-16): the portfolio is one picture, each group a layer over the years leading to its name; opening a layer turns the page that colour. Colours, type, spacing in `frontend/src/styles.scss`; group colours in `frontend/src/app/data/words.ts` lines 4-12 (`GROUPS`: epf, mutual_funds, equity_india, others "FDs & NPS", equity_global, commodities, p2p).
- **Three places: Home, Add, Review.** History, reports, family and Settings behind the name at the top (`parts/shell.component.ts:80` `links`; guests get Home · History · Review). Bottom bar on phones, top pills ≥960px (`shell.component.ts:49-56`). Sub-pages (`/g /h /own /history /settings`) show a Back button instead (`shell.component.ts:81`).
- **Text 14px or larger, tappable 44px or taller, no capitals-only labels** (PROGRESS line 13). In `styles.scss`: body `15px/1.4 'Geist Variable'` (line 12), h1 22px, h2 17px, h3 15px, `.big` 34px (line 26), `.field > span` 14px, `.in` 16px/46px; `.btn`, `.txt`, `.tick`, `.pick button`, menu rows all `min-height: 44px`; `details > summary` 46px; `.rows > *` 54px; no `text-transform` rule anywhere. One exception to the 14px rule in code: `small { font-size: 13.5px }` (styles.scss:18) and bottom-bar labels 13px (shell.component.ts:51).
- Palette (styles.scss:4-7): `--bg #1b1e22`, `--raised #282d33`, `--line`, `--edge`, `--text #edf0f2`, `--soft`, `--dim`, `--act #9fd3dc`, `--paper`, `--bad #ef9d8f`, `--good #8fcfae`; `--pad 20px` (32px ≥960), `--round 18px`; `prefers-reduced-motion` honoured; `:focus-visible` 3px outline.
- Checked widths: 320px, 390px, desktop; axe WCAG 2.2 AA clean on 20 states (PROGRESS line 25).
- Current routes (`frontend/src/app/app.routes.ts`): `login`, `''` Home, `add` (canWrite), `review`, `g/:key`, `h/:id`, `own`, `history`, `settings`; redirects `portfolio`→old-link resolver, `holding/:id`→`h/:id`, `tax|analysis`→`review`, `activity|transactions`→`history`, `import`→`add`, `p2p`→`g/p2p`, `epf`→`g/epf`, `**`→`''`.
- Current Home (`pages/home.component.ts`): `ring-dial` with worth, gain, XIRR; group list (worth, a year); "With bank, property and loans" → `/own`; one "next" job row; Review beside it ≥960px.
- Current Review (`pages/review.component.ts`): `<details class="g">` rings `#market` ("Against the market"), `#mix` ("Mix, furthest from plan/suggested", form `#money` "Where should new money go?"), `#tax` (harvest plan, loss harvest, "How the tax adds up"), `#goals`; then `#todo` "N things need you" from `parts/jobs.ts`.
- Jobs/todo ids the server emits (`parts/jobs.ts`; `backend/tracker/due.py:96 todo`, `analytics/answers.py:107 todo`): `due`, `premium:*`, `balance:*`, `fd:maturing*`, `p2p:overdue`, `tax:*`, `advance-tax:*`, `review:*`, `concentration:*`, `data:*`. Answers question ids (`answers.py:154 questions`): `flow:invest, data:checks, money, market, mix, goals, dragging, returns, tax, retirement`.
- Current reads: `GET /start` (portfolio, overview, answers, expected, net, series, settings, members) and `GET /start/more` (txns, cash, checks, taxes, goals, sips, reports, groups, lines, sales) in `backend/tracker/api/start_api.py:24,35`; other live routes listed in `overview_api.py` (`/overview`, `/overview/rebalance`, `/overview/group/<key>`, `/answers`), `smart_api.py` (`/smart/statement`, `/smart/expected`, `/smart/parse`, `/smart/entry`), `family_api.py` (`/networth`, `/assets`, `/backups`), `reports_api.py` (`/reports/<key>/export.xlsx`), `activity_api.py` (`/trace/txn/<tid>`, `/checks`).
- Done list on main (PROGRESS lines 18-27): calculation audit (demerger, merger, rights, buyback, family transfer); PPF, gold bonds, physical gold, bank, property, insurance, loans; tax loss carry-forward, surcharge, 31 Jan 2018 prices, dated rates table (`rates.py`); daily backups with restore; any-statement import, due entries, typed entries; accessibility scan; security review. Tax is an estimate (leaves out brokerage/STT, old-regime rebates, US estate/dividend credits). Google sign-in, push and live prices untestable in the sandbox.
- Mockups that preceded the Layers build: `design/redesign/mockups/1-home … 10-desktop-home.png`, `design/redesign/mockups-flow/1-home-how-am-i-doing … 7-explain-any-number.png`.
- Untracked reference capture of the external site: `design/reference/investapps-tracker/{README.md, desktop, mobile, screens/01-10*.md, states, text}`.
