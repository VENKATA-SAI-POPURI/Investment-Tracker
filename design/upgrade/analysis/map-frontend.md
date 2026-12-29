# Frontend map: d:/IT/Investment-Tracker/frontend

Angular 22, standalone components, signals, OnPush everywhere, inline templates and styles (no .html/.scss per component). Files: `src/app/app.routes.ts`, `app.config.ts`, `app.component.ts`, `data/{api,auth,cache,data,push,types,words}.ts`, `pages/{add,group,history,holding,home,login,own,review,settings}.component.ts`, `parts/{dial,entries,entry-form,gauge,line,shell}.component.ts`, `parts/jobs.ts`, `src/styles.scss`, `src/index.html`, `src/environments/environment{,.prod}.ts`, `public/manifest.webmanifest`, `public/icons/icon-{72,96,128,144,152,192,384,512}.png`, `public/favicon.ico`.

## Routes

`frontend/src/app/app.routes.ts`

| Path | Title | Component | Guards / notes | Line |
|---|---|---|---|---|
| `login` | Sign in | `LoginComponent` (lazy) | — | 11 |
| `` (shell) | — | `ShellComponent` | `canActivate: [signedIn]` | 13 |
| `` (child, full) | Home | `HomeComponent` (eager) | — | 15 |
| `add` | Add | `AddComponent` (lazy) | `canActivate: [canWrite]` | 16 |
| `review` | Review | `ReviewComponent` (lazy) | query inputs `see`, `money` | 17 |
| `g/:key` | Holdings | `GroupComponent` (lazy) | `key` input | 18 |
| `h/:id` | Holding | `HoldingComponent` (lazy) | `id` input | 19 |
| `own` | Everything else | `OwnComponent` (lazy) | — | 20 |
| `history` | History | `HistoryComponent` (lazy) | — | 21 |
| `settings` | Settings | `SettingsComponent` (lazy) | query input `open` | 22 |
| `portfolio` | — | redirect fn `old` (line 8): `?holding=` → `/h/:id`, `?group=` → `/g/:key`, else `/` | | 25 |
| `holding/:id` → `h/:id`, `tax` → `review`, `analysis` → `review`, `activity` → `history`, `transactions` → `history`, `import` → `add`, `p2p` → `g/p2p`, `epf` → `g/epf` | | | legacy redirects | 25–26 |
| `**` → `` | | | | 27 |

Guards: `signedIn` (`data/auth.ts:232`, token present else `/login`), `canWrite` (`auth.ts:233`, role !== guest else `/`).

`app.config.ts:41-49`: `provideZoneChangeDetection({eventCoalescing:true})`, `provideRouter(routes, withComponentInputBinding(), withInMemoryScrolling({scrollPositionRestoration:'top', anchorScrolling:'enabled'}), withViewTransitions({skipInitialTransition:true}), withPreloading(PreloadAllModules))`, `provideHttpClient(withInterceptors([authInterceptor]))`, `provideServiceWorker('ngsw-worker.js', {enabled: !isDevMode(), registrationStrategy:'registerWhenStable:30000'})`.

`app.component.ts:32`: `<router-outlet />` only. `index.html:60-71`: title "Investments", theme-color `#1b1e22`, apple-mobile-web-app meta, `<link rel="preconnect" href="https://investment-tracker-nrm5.onrender.com">`, manifest, apple-touch-icon.

## Pages

All page `.page` wrappers are `max-width: calc(640px + 2*var(--pad)); margin: 0 auto` (Add: 600px; Home: full width two-column at ≥960px).

### HomeComponent — `pages/home.component.ts` (selector `page-home`, 83 lines)
- Reads: `data.overview()` (totals.value/gain/xirr, groups), `data.hasAny()`, `data.net()` (rows, total), `data.problem()`, `auth.canWrite()`, `jobs()` first item.
- Renders (lines 19-52): `<ring-dial [parts]="parts()" (picked)="open($event)">` with `h1.big` = `money(o.totals.value)`, gain line `.good/.bad` + `small` `pct(xirr) a year`; `.list` of groups (sorted by value desc, `value > 0.5`, line 79): colour bar `i`, name, `money(value)`, `pct(xirr)` (`.bad` when ≤ −0.05); `a.own` → `/own` showing `money(net.total)` "With bank, property and loans"; `.next` = first job with `a.btn.main` link; on ≥960px (`wide()` via `matchMedia('(min-width: 960px)')`, line 75-76) renders `<aside class="right"><page-review [beside]="true"/>`.
- Empty state (43-49): "Bring in what you already have" + `/add` button. Error state (50-51) with `data.load()` retry. Loading (52): "Getting your figures…".
- Actions: tap ring part / row → `/g/:key`; job button → job link.
- Computed: `rows` (79), `parts` (80), `gain` (81), `next` (78).

### GroupComponent — `pages/group.component.ts` (selector `page-group`, input `key`)
- Reads: `data.overview().groups` row (62), `data.positions()` filtered by `group === key` (63), `data.more().groups[key]` → `Explain` (57), `auth.canSwitch/member/members/nameOf`.
- Renders: ring-dial of open holdings shaded with `shade(color,i,n)` (66-67), `h1` group name, `.big` value, gain; `.vs` line "You X a year | Market Y" from `row.bench` (20); `.rows` of open positions (`holds(p)`, `who(owner)`, `money(value)`, `grew(p)`), positions with `id <= 0` rendered as non-link `div` (24); past holdings toggle (27-30); `w.issues` as `.sheet.fix` (32); `<details>` "How these figures are worked out": put in / taken out / worth now / gain / yearly return / same money in market (33-41).
- Actions: row/ring → `/h/:id`; show/hide past.
- `into` (60): `equity_global` → ", to your US account", `p2p` → ", to your P2P wallet". `market()` (69) strips "in the"/"at a".

### HoldingComponent — `pages/holding.component.ts` (selector `page-holding`, input `id`)
- Reads: `data.positions()` by id (103), `data.more().lines[id]` (93), `.sales[id]` (94), `.txns` filtered (95), `auth.canWrite/isAdmin/members`.
- Renders: ring-dial variant when `ring()` non-null (123-130: p2p repaid vs outstanding; FD time gone; EPF paid-in vs interest) else `header` with colour tick; `line-chart` of `points()` with `level` = avg cost (30); `dl` facts (133-148, per asset class: units/price/paid/day change/realized/income/ELSS lock/fx gain; FD deposited/rate/matures/maturity value/interest; P2P lent/owed/interest/EMIs/next; EPF paid in/credited/accrued/rate; cash avg rate); `.sell` sentence from `sale()` (33); buttons "Add an entry" / "Details" / "Demerger or move" (35); `mode` `'add'` → `<entry-form [draft]="next()">` (37); `'edit'` form (39-55: name, symbol, last_price, rate, maturity_date, tenure_months, status select active/closed/defaulted, tax_class select equity/debt/foreign_equity, fmv_2018; delete with confirm); `'move'` form (58-72: demerger/merger/transfer, name, date, ratio, cost_pct, to_owner, quantity; preview then save); `h2 Entries` + `<entry-list [rows]="txns()">` (74-75). Missing-holding state (77).
- API: `PUT /instruments/:id` (160), `DELETE /instruments/:id` (165), `POST /instruments/:id/move/preview` and `POST /instruments/:id/move` (171-175). After symbol change: `data.prices(true)` then `data.load()`.
- `next` draft default type (149): p2p→REPAYMENT, fixed_deposit→INTEREST, cash→FX_IN, else BUY. `said()` (113-120) sentence; `ringSays()` (131).

### AddComponent — `pages/add.component.ts` (selector `page-add`)
- Reads: `data.expected()` due/coming (152-153), `data.positions()`, `auth.canWrite/canSwitch/member/members/user/nameOf`.
- Three sections: (1) `.drop` statement upload (26-47): drag/drop or file input `accept=".pdf,.xlsx,.xls,.csv,.zip" multiple`; files read as base64 (121-131); `POST /smart/statement {files, password}` → `Read` (interface line 11: `locked, wrong, kind, label, new, lines[{text,value,fresh}], questions[{id,text,action}], notes[]`); password form when `locked`; `POST /smart/statement/save {files, password, accept}` (139) then `data.load().then(prices(true))`. (2) "Did these happen?" (49-65): checkboxes per `Expected`, amount override input or `choices` select, `POST /smart/expected/confirm {ids, amounts, types}` (173), `POST /smart/expected/skip {ids}` (179), `data.dropExpected`. (3) "Or type it" (67-80): `POST /smart/parse {text}` → `Draft` (187); `choices` pick → `settle` (188); `missing` → `<entry-form>`; otherwise read-back + "Save entry" → `keep()` (194-202): cash → `POST /forex`, new FD → `POST /fixed-deposits`, else `POST /smart/entry`. "Fill in a form instead" (77). Details "Expected in the next month" (82). Link to `/own` (83).
- `WHY` labels (12): sip/epf/emi/interest/maturity/dividend/split. `about(e)` (165-168).

### ReviewComponent — `pages/review.component.ts` (selector `page-review`; inputs `beside`, `see`, `money` alias `moneyIn`)
- Reads: `data.overview()` (market, totals, targets, groups), `data.series()`, `data.answers()` (dragging, goals), `data.more()` (taxes, goals allocation), `data.settings()['segments']`, `data.version()`, `jobs()`.
- Four `<details class="g">` with `<ring-gauge>` in summary + a todo block:
  - `#market` (26-32): rings market vs you (`marketRings` 146), gap sentence (`gap` 145), `line-chart` race of you vs market series (`race` 148-153), "What held you back" top 3 `Drag` (`lag` 154), "What counts as the market" per-group bench.
  - `#mix` (34-45): rings of top-2 off-plan groups with `mark` = target (`mixRings` 134), `.bars` list of all groups pct vs plan (`mix` 130 sorted by |pct−aim|), link `/settings?open=plan`, form `#money` "Where should new money go?" → `GET /overview/rebalance {new_money, targets:'mine'|'suggested'}` → `Fill.rows` filtered action==='buy' (137-142).
  - `#tax` (49-70): ring = exemption remaining/limit; estimate total; `free(t)` sentence (166-171); opportunities: harvest_plan, loss_harvest, upcoming_long_term waits (>500 saving, 2 max, 161); "How the tax adds up" with FY picker (`year()` 173, `fy` signal 159, `tax` 160 falls back to first year), tax_lines (`kind` 164: ST/LT/SP), income, surcharge, cess, foreign_tax, total, losses carried (`losses` 172), realized list.
  - `#goals` (72-89): rings top-2 goals (`goalRings` 181), `share()` 182, `status()` 183, goal form (name, target_amount, target_date, allocation by segment toggle `use()` 192) → `POST /goals` / `PUT /goals/:id` / `DELETE /goals/:id` (193-197).
  - `#todo` (90-93): jobs list with Start/Close.
- Effects (199-204): `moneyIn` places amount and scrolls to `#money` once `version>0`; `see` opens the named details once tax loaded. `again()` (215) for same-link taps.

### HistoryComponent — `pages/history.component.ts` (selector `page-history`)
- Reads: `data.more().txns/cash/checks` (185-187), `auth.canWrite`.
- Renders: `<details class="look">` of checks with severity !== 'info' (160-161, items link `/h/:id`); `.pick.tabs` Entries | Cash in and out; search input filters txns by `instrument_name did(t) date notes` (191); `<entry-list [rows]="shown()" [named]="true">`; "Show older" paging `limit` 40 → +100; cash rows (169-171) with delete `DELETE /cash/:id` (196) + `data.dropCash`.

### OwnComponent — `pages/own.component.ts` (selector `page-own`)
- Reads: `data.net().rows` (123), `auth.canWrite`.
- `KINDS` (82): bank/property/insurance/loan/other. Row text `about(a)` (128-132). Form (`Form` type line 83): kind pick, name, value (label by kind), as_of, loan rate+emi, insurance cover+due_date. `POST /assets`, `PUT /assets/:id`, `DELETE /assets/:id` (138-139), then `data.saved()`.

### SettingsComponent — `pages/settings.component.ts` (selector `page-settings`, input `open`)
- Reads: `data.settings()` (groupTargets, taxSlabRate, annualIncome, marketAlerts, retirementPlan), `data.overview().targets.suggested.mix`, `data.portfolio().prices.last_refresh`, `.totals.missing_prices`, `data.more().sips/reports`, `data.positions()`, `data.busy()`, `auth.*`, `push.*`.
- `<details name="set">` sections: Your plan for the mix (26-30, must total 100, `saveSetting('groupTargets')`, "Use the suggested mix"); Tax slab and income (32-36, slabs `[0,5,10,15,20,25,30]`, `PUT /settings/annualIncome` + `saveSetting('taxSlabRate')`); Regular investments (38-43, `POST /sips {instrument_id, amount, day_of_month, frequency:'monthly', start_date, active:1}`, `DELETE /sips/:id`, funds = mutual_fund/epf/nps positions); Retirement (45-50, keys current_age/retire_age/life_expectancy/monthly_expenses/monthly_sip → `saveSetting('retirementPlan')`); Alerts (52-56, `push.load/toggle`, `saveSetting('marketAlerts', {enabled, push, week:10, day, digest})`); Prices (59-61, `data.prices(true)`); Excel reports (63-65, `GET /reports/:key/export.xlsx?fy=` via `api.file`); admin: Family members (68-70, `GET /admin/users`, `GET /portfolios`, `POST /admin/users {email, role}`, `DELETE /admin/users/:email`), Backups (72-76, `GET /backups`, `GET /backups/now/file`, `POST /backups/restore {id|file}`); footer: link `/own`, Sign out, Sign out everywhere (78-80).
- Effect (154-165) refills form fields when settings/suggested mix change (JSON compare guard).

### LoginComponent — `pages/login.component.ts` (selector `page-login`, input `reason` alias `why`)
- Google Identity Services script injected (233-242), `CLIENT_ID` line 207, `renderButton` theme outline/pill/300px. `auth.signIn(credential)` → `/`. Decorative `ring-dial` with fixed shares `[32,21,14,12,11,8,4]` over `GROUPS` colours (229). Redirects to `/` if token present (232).

## Parts

### ShellComponent — `parts/shell.component.ts` (selector `app-shell`)
- Header (20-37): on sub-pages (`sub` regex `^/(g|h|own|history|settings)` line 73) a Back button (`back()` 83-87: history back if `went>1`, else `/g/:group` for a holding or `/`); otherwise `.who` button = `auth.showing()` opening `.menu` with Family + members (if `canSwitch` and >1) and links History, Settings and reports. `nav.top` (desktop only) and `small.when` status "Updating… | Couldn't update | Updated {clock(prices.last_refresh)}".
- Banners (38-39): SW `VERSION_READY` → "A newer version is ready. Use it" (reload); `data.problem()` with Try again.
- `nav.bottom` fixed 3-column: `links` (72) = canWrite ? Home/Add/Review : Home/History/Review; SVG icon paths in `icon` (66); Review badge `count()` = jobs length (76).
- Outside click / Escape close menu (90-93). Skip link (19).
- Styles 43-55: `--top: calc(60px + env(safe-area-inset-top))`, header/main `max-width:1200px`, menu `#30363d` radius 16, bottom nav `background: var(--bg)`, `box-shadow: 0 -1px 0 #ffffff12`, items 50px/76px, 13px; ≥960px hides `.bottom`, shows `.top` pill links (`.on` = `var(--raised)` bg, `var(--act)` text).

### jobs() — `parts/jobs.ts`
`Job {id, title, detail, go, link: string[], query?}` (99). Maps `data.answers().todo` ids (107-117): `due`→Confirm `/add`; `premium:*`→Open `/own`; `balance:*`→Update `/own`; `fd:maturing*`→See where `/review?money=amount`; `p2p:overdue`→Open `/h/:id` or `/g/p2p`; `tax:*`/`advance-tax:*`→See how `/review?see=tax`; `review:*`/`concentration:*`→Open `/h/:id` (title "Review "→"Look at "); `data:*` (first only)→Fix `/history`.

### DialComponent — `parts/dial.component.ts` (selector `ring-dial`)
- Inputs `parts: Part[]` (`{id, value, color}` line 3), `taps=true`; output `picked`. Content projected into centred `.c`.
- SVG `viewBox 0 0 286 286`, centre 143, radius 122, stroke 18, 60 tick marks (8), `LEAST=0.008` min share, gap `min(0.004, 0.1/n)` (40-46). Exported `arc(r,a,b,c)` (7). Draw animation only on first ever render (`static drawn`, 30-32), `view-transition-name: dial` (20); width `min(270px, 74vw)`; hover stroke 24.

### GaugeComponent — `parts/gauge.component.ts` (selector `ring-gauge`)
- Input `rings: {share, color, mark?}[]`; viewBox 104, centre 52, radii 45 then 31 (`45 - i*14`), stroke 9, track `var(--track)`, mark stroke 13 `var(--text)` (58-65).

### LineComponent — `parts/line.component.ts` (selector `line-chart`)
- Inputs `values: number[]`, `other: number[]`, `level: number|null`, `color='var(--act)'`, `label`. viewBox `0 0 400 120`, height 120px, non-scaling strokes; dashed `level` line `var(--dim)`; `other` 2px `var(--dim)`; main 2.5px (74-94).

### EntriesComponent — `parts/entries.component.ts` (selector `entry-list`)
- Inputs `rows: Txn[]`, `named=false`, `empty`. Groups by month (`named`) or year (154). Row: name/`did(t)`, date, qty, "confirmed by you" when `source==='expected'`, `rupees(amount)`. Opening fetches `GET /trace/txn/:id` (160); prefetches `GET /trace/txns?ids=` for first 60 unseen rows (163-172), cache cleared on `data.version()` change (162). Shows `Step[]` list; "Correct it" (no `link`) → `<entry-form [draft]="t">`; Delete → `DELETE /transactions/:id` (186) + `data.dropTxn(id, link)`.

### EntryFormComponent — `parts/entry-form.component.ts` (selector `entry-form`)
- Input `draft: Partial<Draft>`, output `closed: boolean`.
- `NEW` kinds (10-17): in/mf/us/usd/fd/p2p/etf/metal/sgb/sgx/epf/ppf/nps with `ac`, `market`, `category`. `CASH` (19): `p2p_escrow`, `capital`. `WHAT` types per asset class (20-25).
- Fields: target select (holdings | something new | only cash), wallet in/out pick, name + symbol search `GET /symbols/search?q&asset_class` (137-142, top 5 by market), type pick, date (`max=today`), quantity (`unitLabel` 113), amount (`amountLabel` 114), amount_fc (US), principal (REPAYMENT), rate/maturity_date/tenure_months (new FD/P2P), buyback/redemption ticks, notes; `each()` per-unit hint (115).
- Save (145-160): wallet → `POST /cash {account, direction, date, amount}`; edit → `PUT /transactions/:id`; cash → `POST /forex`; new FD → `POST /fixed-deposits`; new P2P → `POST /p2p/loans`; else `POST /smart/entry {…entry, instrument_id | instrument:{name, asset_class, market, category, symbol}}`; then `data.saved(fixTxn)`.

## Data layer and types

### Store — `data/data.ts` (`Data`, providedIn root)
```ts
export interface Settings { groupTargets?: Record<string, number>; taxSlabRate?: number; annualIncome?: number | null; autoCapitalFlows?: unknown; p2pDefaultRecovery?: number; retirementPlan?: Record<string, number>; marketAlerts?: Record<string, unknown>; [k: string]: unknown; }   // line 96
interface Seen { portfolio: Portfolio; overview: Overview; answers: Answers; expected: { due: Expected[]; coming: Expected[] }; net: NetWorth; series: Point[]; settings: Settings; members?: Member[]; }   // line 97
```
Signals (111-122): `portfolio: Portfolio|null`, `overview: Overview|null`, `answers: Answers|null`, `expected: {due, coming}`, `net: NetWorth|null`, `series: Point[]`, `settings: Settings`, `more: More|null`, `busy`, `problem: string|null`, `version: number`. All figure signals use `equal: same` (JSON deep-equal, 99-100). Computed: `positions` (124), `hasAny` (125).

Flow (128-138): effect on `auth.scope()` when signed in → `fill(recall<Seen>(scope))`, `more.set(recall(scope+'|more'))`, then `load()` → `prices(false)` → idle `others()`.
- `load()` (157-177): `GET /start` → `fill` + `keep(scope)` + `version++` + `busy=false`; then `GET /start/more` → `more.set` + `keep(scope+MORE)`. Run counter discards stale responses.
- `saved(now?)` (180): optional optimistic fn, `version++`, `load()`.
- Optimistic removals: `dropTxn(id, link)` (182), `fixTxn(id, patch)` (183), `dropCash(id)` (184), `dropPosition(id)` (185), `dropExpected(ids)` (186).
- `others()` (190-201): once per app open, for admin/guest with ≥2 members, prefetch `/start` and `/start/more` for each other member and `family` via header `X-Portfolio`, stored under `${me}|${member}`.
- `prices(force)` (204-213): `POST /prices/refresh {force}` (only if canWrite); reload if `refreshed`.
- `saveSetting(key, value)` (215-218): `PUT /settings/:key {value}` then `saved`.
- `family(members)` (220-225): sets `auth.members`, resets member selection if gone.

Backend: `backend/tracker/api/start_api.py:24-32` `/start` returns `portfolio` (minus `realized_lots`), `overview`, `answers`, `expected`, `net`, `series` (date,value,net_invested,groups), `settings`, `members`; `:35-49` `/start/more` returns `txns`, `cash`, `checks`, `taxes` (4 FYs), `goals`, `sips`, `reports`, `groups` (explain per group), `lines` (≤200 closes per open holding with symbol), `sales` (what-if sell tax per tradable priced holding).

### Api — `data/api.ts`
`Api.get<T>(path, q?, whose?)` (16; `whose` sets `X-Portfolio`), `post`, `put`, `patch`, `del` (20-23), `file(path, name, q)` blob download (26-34). Base `environment.apiUrl` (`/api` dev → proxy `localhost:5002`; prod `https://investment-tracker-nrm5.onrender.com/api`). `authInterceptor` (37-50): `Authorization: Bearer`, `X-Portfolio` when canSwitch+member, renews token from `X-Session-Token` response header, 401 → `auth.signOut`. `reason(e)` (53-56) error wording.

### Cache — `data/cache.ts`
localStorage keys `seen:` + scope, `MORE = '|more'` suffix (60). `recall(key)` (62), `remember(key, value)` (68-74: on quota error drop all `|more` entries and the key, retry unless the value itself is `|more`; on total failure `forget()`), `forget()` (76) removes `seen:*` and `snap:*`. Writes happen in `requestIdleCallback` and only if the same user is still signed in (`data.ts:152-155`).

### Auth — `data/auth.ts`
localStorage `auth_token`, `auth_user`, `portfolio` (174). Signals `token`, `user`, `member`, `members` (185-188). Computed `role`, `isAdmin`, `canWrite` (role !== guest), `canSwitch` (role !== user), `showing` (first name or Family), `scope` = `${email}|${member or ''}` (190-199). `nameOf(email)` (201), `show(email)` (202), `signIn(credential)` → `POST /auth/google-login {token}` (204-210), `renew` (213), `signOutEverywhere` → `POST /auth/sign-out-everywhere` (216-219), `signOut(why?)` clears storage + `forget()` + `/login?reason=` (221-229).

### Push — `data/push.ts`
`can` (SwPush enabled + PushManager), `ready`, `on`, `problem`. `load()` → `GET /push/config {available, public_key}` (251-253); `toggle()` → `POST /push/unsubscribe {endpoint, all:false}` / `requestSubscription` + `POST /push/subscribe {subscription}` (254-266).

### Types — `data/types.ts` (verbatim)
```ts
export type GroupKey = 'equity_india' | 'equity_global' | 'mutual_funds' | 'p2p' | 'commodities' | 'epf' | 'others';
export type AssetClass = 'equity' | 'mutual_fund' | 'commodity' | 'p2p' | 'fixed_deposit' | 'cash' | 'epf' | 'nps';
export interface User { email: string; name?: string | null; picture?: string | null; role: 'admin' | 'user' | 'guest'; }
export interface Member { email: string; name: string; }
export interface Lot { date: string; qty: number; cost: number; age_days: number; }
export interface Position {
  id: number; owner: string; name: string; asset_class: AssetClass; group: GroupKey; market: string | null; currency: string; status: string | null;
  symbol: string | null; category: string | null; platform: string | null; notes: string | null; rate: number | null; maturity_date: string | null;
  tenure_months: number | null; tax_class: string | null; fmv_2018: number | null; ref: string | null; ref2: string | null;
  quantity: number | null; avg_cost: number | null; avg_cost_fc: number | null; cost: number; price: number | null; has_price: boolean; price_at: string | null;
  value: number; day_change: number; unrealized: number; unrealized_pct: number | null; realized: number; income: number; total_return: number;
  xirr: number | null; is_open: boolean; first_date: string | null; open_lots: Lot[]; invested: number;
  outstanding?: number; interest?: number; overdue_days?: number; emis_total?: number; emis_paid?: number; emis_behind?: number; next_due?: string | null;
  data_as_of?: string; accrued_interest?: number; interest_credited?: number; maturity_value?: number | null; days_to_maturity?: number | null;
  elss?: { unlocked_qty: number; locked_qty: number; next_unlock: string | null };
  balance_usd?: number; avg_rate?: number | null; stock_gain?: number; fx_gain?: number;
}
export interface Portfolio { as_of: string; usd_inr: number | null; positions: Position[]; totals: { missing_prices: string[] }; prices?: { last_refresh: string | null }; }
export interface GroupRow {
  key: GroupKey; label: string; value: number; pct: number; put_in: number; gain: number; xirr: number | null; day_change: number; count: number;
  target: number | null; suggested: number | null; gap: number | null;
  bench: { where: string; xirr: number | null; end_value: number | null; diff: number | null; verdict: string | null } | null;
}
export interface Overview {
  as_of: string;
  totals: { value: number; put_in: number; gain: number; xirr: number | null; day_change: number | null; monthly_in: number | null; missing_prices: string[] };
  market: { xirr: number | null; end_value: number | null; diff: number | null; series?: { date: string; market: number }[] };
  targets: { mine: Record<string, number> | null; has_mine: boolean; suggested: { mix: Record<string, number>; profile: string } };
  groups: GroupRow[];
}
export interface Todo { id: string; title: string; detail?: string; tone: string; value?: number; link: string; }
export interface Drag { kind: 'group' | 'holding' | 'p2p'; id?: number; key?: string; group: string; name: string; amount: number; text: string; why: string; }
export interface Goal {
  id: number | string; kind: string; name: string; target: number; date: string; current: number; projected: number;
  status: 'on_track' | 'achieved' | 'at_risk' | 'off_track' | null; monthly_now: number; monthly_needed: number | null; extra: number; allocation?: Record<string, number>;
}
export interface Answers { todo: Todo[]; dragging: Drag[]; goals: Goal[]; }
export interface Expected { id: string; owner: string; kind: string; name: string; instrument_id: number; date: string; amount: number; due: boolean; wait: string | null; quantity: number | null;
  type: string; amount_fc?: number; before?: number; after?: number; choices?: { type: string; text: string }[]; }
export interface Asset {
  id: number; owner: string; kind: string; kind_label: string; name: string; value: number; saved_value: number; as_of: string; rate: number | null; emi: number | null;
  cover: number | null; due_date: string | null; notes: string | null; ends: string | null; stale_days: number;
}
export interface NetWorth { rows: Asset[]; owned: number; owed: number; investments: number; total: number; }
export interface Point { date: string; value: number; net_invested: number; groups?: Record<string, number>; }
export interface Txn {
  id: number; instrument_id: number; date: string; type: string; quantity: number | null; amount: number; amount_fc: number | null; principal: number | null;
  fees: number | null; notes: string | null; source: string; kind: string | null; acquired_on: string | null; link: string | null;
  instrument_name: string; asset_class: AssetClass; currency: string;
}
export interface Cash { id: number; account: string; date: string; direction: 'in' | 'out'; amount: number; category: string | null; kind: string | null; notes: string | null; transaction_id: number | null; }
export interface Step { key: string; title: string; text: string; tone: string; formula: string | null; items: string[]; }
export interface Check { id: string; severity: string; title: string; detail: string; fix: string; count: number; items: { instrument_id: number; name: string; detail: string }[]; }
export interface Draft {
  id?: number; asset_class: AssetClass | null; type: string; instrument_id: number | null; name: string | null; date: string; quantity: number | null; price?: number | null;
  amount: number | null; amount_fc: number | null; principal?: number | null; kind?: string | null; notes?: string | null; rate?: number | null; maturity_date?: string | null;
  category?: string | null; market?: string | null; symbol?: string | null; tenure_months?: number | null;
  choices?: { id: number; name: string }[]; suggestions?: { symbol: string; name: string; exchange: string }[]; missing?: string[]; wait?: string;
}
export interface Explain { value: number; put_in: number; taken_out: number; gain: number; xirr: number | null; times_in: number; times_out: number; first_date: string | null;
  market: { where: string | null; xirr: number | null; end_value: number | null; how: string }; issues: { title: string; fix: string | null }[]; }
export interface Sale { tax_now: number; net_cash: number; gain: number; wait: { date: string; saving: number } | null; }
export interface Sip { id: number; name: string; amount: number; frequency: string; day_of_month: number; active: number; }
export interface Report { key: string; title: string; description: string; filters: string[]; }
export interface More {
  txns: Txn[]; cash: Cash[]; checks: Check[]; taxes: Record<string, Tax>; goals: { id: number; allocation: Record<string, number> }[]; sips: Sip[];
  reports: { reports: Report[]; years: string[] }; groups: Record<string, Explain>; lines: Record<number, number[]>; sales: Record<number, Sale | null>;
}
export interface Tax {
  fy: string; years: string[]; slab_rate: number | null; people?: { owner: string; total: number; exempt_left: number }[]; total_realized: number;
  realized: { instrument_id: number; name: string; buy_date: string; sell_date: string; qty: number; cost: number; proceeds: number; gain: number; term: string }[];
  set_off: { brought_forward_st: number; brought_forward_lt: number; carry_forward_st: number; carry_forward_lt: number };
  equity_exemption: { limit: number; used: number; remaining: number };
  tax_lines: { group: string; rate: number; taxable: number; tax: number; slab: boolean }[];
  income: Record<string, number>; income_total: number;
  estimate: { income_tax: number; surcharge: number; cess: number; foreign_tax?: number; total: number };
  opportunities: {
    loss_harvest: { instrument_id: number; name: string; st_loss: number; lt_loss: number }[]; loss_harvest_offsettable: number;
    upcoming_long_term: { instrument_id: number; name: string; lt_on: string; days_to_lt: number; gain: number; tax_saving: number }[];
    harvest_plan: { rows: { instrument_id: number; name: string; qty: number; gain: number }[]; total_gain: number; future_tax_saved: number };
  } | null;
}
```
Page-local types: `Fill` (`review.component.ts:13`), `Move` (`holding.component.ts:14`), `Read` (`add.component.ts:11`), `Form` (`own.component.ts:83`), `Backup` (`settings.component.ts:11`), `Part` (`dial.component.ts:3`), `Job` (`jobs.ts:99`).

### Words / formatting — `data/words.ts`
- `GROUPS` (82-90): `epf` EPF `#8fb9d6`; `mutual_funds` Mutual funds `#7fc4bd`; `equity_india` India stocks `#e3b77f`; `others` FDs & NPS `#b3a8d4`; `equity_global` Global stocks `#a5c98f`; `commodities` Gold & silver `#e0d08d`; `p2p` P2P `#d99a9a`. `shade(color,i,n)` (92): `color-mix(in oklab, color, #1b1e22 N%)` with N up to 52. `group(k)` (93) falls back to `others`.
- `money(v)` (100-104): `₹` + `Cr` ≥ 9,999,500 / `L` ≥ 99,999.5 (2 dp, `.00` stripped) / en-IN integer; `−` for negatives; `–` for null. `rupees(v)` (106) full en-IN integer. `pct(v, d=1)` (107). `made(v)` (109) "made/lost X% a year". `num(v, d=2)` (110). `price(v, cur)` (111) `$`/`₹` 2 dp.
- Dates: `day(iso)` (115-119) "5 Jan" / "5 Jan 2025" when not this year; `month(iso)` (120) "January 2025"; `clock(iso)` (121-125) time today else day, 'never' for null; `today()` (126) local ISO date.
- `plain(s)` (128-129): ISO dates → `day`, ` · ` → `, `, `₹12.5K` → rupees. `some(n, one, many)` (130) pluraliser.
- `did(t)` (135-142): `TYPE` map BUY Bought / SELL Sold / DIVIDEND / INTEREST / REPAYMENT / MATURITY Matured / FX_IN "Sent to US account" / FX_OUT "Back from US account" / CREDIT "Interest added" / BONUS "Bonus shares" / SPLIT; `KIND` map buyback / redemption "Repaid at maturity" / demerger / merger / transfer "Moved in the family"; BUY on epf → Contribution, p2p → Lent, fixed_deposit → Deposited; SELL on epf → Withdrawn.
- `unit(p)` (144) share/gram/unit. `holds(p)` (146-158) subtitle per class. `grew(p)` (160-165) `{text, bad}` gain/loss line, "no price yet", "no gain yet".

## Styling — `src/styles.scss` (77 lines)

Tokens (`:root`, lines 3-9): `--bg #1b1e22`, `--raised #282d33`, `--line #32373d`, `--edge #6d7781`, `--track #31363c`, `--text #edf0f2`, `--soft #c5cbd1`, `--dim #a0a8b0`, `--act #9fd3dc` (teal accent), `--on-act #1b1e22`, `--paper #edf0f2`, `--bad #ef9d8f`, `--good #8fcfae`, `--pad 20px` (32px ≥960px, line 77), `--round 18px`, `color-scheme: dark`. Dark-only; no light theme.

Base (10-24): body `radial-gradient(130% 520px at 50% 170px, #2b3036, var(--bg))`, font `400 15px/1.4 'Geist Variable', system-ui` (`@fontsource-variable/geist` via angular.json styles), `tabular-nums`. Type scale: `h1` 22px/600/−.015em; `h2` 17px/600; `h3` 15px/600 `--soft`; `p` `--soft`; `small` 13.5px `--dim`; `.big` 34px/600/−.025em (26); fields 16px; `.field > span` 14px. Focus ring `3px solid var(--act)` offset 3px (23). `.sr` visually hidden (24).

Components (28-68): `.page` padding `0 var(--pad) 120px` (64px bottom ≥960px); `.stack` grid gap 14; `.btn` pill 44px `#3a4149`, `.btn.main` paper/on-act, `.btn.line` inset edge, `.btn.bad`, `.btn.wide`; `.txt` 44px accent text button; `.row2` flex wrap gap 10; `.rows > *` flex 54px rows with `--line` dividers, `.l`/`.r`/`.t` (4px colour tick); `.field`, `.in` 46px radius 12 border edge bg `#202429`, `select.in` custom chevron; `.pair` 2-col grid gap 12; `.tick` + custom 24px checkbox radius 7; `.pick` pill toggles (`.on` = paper); `.sheet` raised radius `--round` padding 18; `.err`; `details > summary` 46px accent no marker.

Motion (71-76): view transitions `.09s` root, `.16s` for `dial` group; `prefers-reduced-motion: reduce` disables all. Breakpoints used: `min-width: 960px` (styles.scss, shell, home), `max-width: 370px` (review summary), `hover: hover`. Hard-coded extras: shell menu `#30363d`/`#3d444c`/`#454c54`, add drop `#2f363d`/`#414850`, review grey `#8b949d`, goal purple `#b3a8d4`, ticks `#ffffff30`.

Design intent — `design/redesign/PROGRESS.md`: phone-first family use (<5 people), "Simple, few taps … no flashy colours, no plain white, no heavy effects, everything aligned" (5-6); "Three places: Home, Add, Review. History, reports, family and Settings are behind the name at the top" (16); text ≥14px, taps ≥44px, no capitals-only labels (14); colours/type/spacing in `styles.scss`, group colours in `data/words.ts` (13-14); checked at 320px, 390px and desktop, axe WCAG 2.2 AA clean (26). Mockups in `design/redesign/mockups/` (1-home … 10-desktop-home .png) and `mockups-flow/`; next-gen spec in `design/next-gen/{SPEC,WAVES,AMENDMENTS,CRITIQUE}.md`. Reference capture of InvestApps in `design/reference/investapps-tracker/`.

## Build / test commands

`frontend/package.json` scripts: `npm start` (`ng serve`, dev proxy `/api` → `http://localhost:5002` via `proxy.conf.json`), `npm run build` (`ng build`, default configuration production, output `dist/frontend`, budgets initial 800kB warn / 2MB error, component style 60/80kB, service worker `ngsw-config.json`), `npm run watch` (`ng build --watch --configuration development`), `npm run check` (`ngc -p tsconfig.check.json`, type-checks every component incl. unrouted, `tsconfig.check.json:1`). No unit-test runner configured (`skipTests: true` in angular.json schematics; README's `ng test`/`ng e2e` are template text). Deps: Angular ^22.3.4 (common, compiler, core, forms, platform-browser, router, service-worker), `@fontsource-variable/geist`, rxjs ~7.8, zone.js ~0.16, TypeScript ~6.0, `@angular/build`/`cli` ^22. CI `.github/workflows/tests.yml`: Node 22, `npm ci`, `npx ng build`; backend `pip install -r requirements-dev.txt` + `python -m pytest -q`. Deploy `netlify.toml`: base `frontend`, `npm run build -- --configuration production`, publish `dist/frontend/browser`, CSP allowing self, Google GSI and `https://investment-tracker-nrm5.onrender.com`; SPA redirect `/* → /index.html`. PWA: `manifest.webmanifest` standalone, theme `#1b1e22`, 8 maskable icons; `ngsw-config.json` prefetches app shell, lazy assets.
