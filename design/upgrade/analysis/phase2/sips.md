# SIP map — Investment Tracker (d:/IT/Investment-Tracker)

## 1. `sip_plans` table and API

### Table (backend/tracker/migrations.py:480-486, `m004_planning`; goal link in `m006_sip_goal` :564-569)
```sql
CREATE TABLE IF NOT EXISTS sip_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
    instrument_id INTEGER REFERENCES instruments(id) ON DELETE SET NULL,
    name TEXT NOT NULL, segment TEXT, amount REAL NOT NULL, frequency TEXT NOT NULL DEFAULT 'monthly',
    day_of_month INTEGER NOT NULL DEFAULT 1, step_up_pct REAL, start_date TEXT, end_date TEXT,
    active INTEGER NOT NULL DEFAULT 1, notes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)
-- m006: ALTER TABLE sip_plans ADD COLUMN goal_id INTEGER
CREATE INDEX idx_sip_owner ON sip_plans(owner, active)
```
Backed up in `backups.py:20` TABLES list as `"sip_plans"`.

### Constants (backend/tracker/ledger.py)
- `:34` `SIP_FIELDS = ("instrument_id", "name", "segment", "amount", "frequency", "day_of_month", "step_up_pct", "start_date", "end_date", "active", "notes", "goal_id")` — the only writable keys.
- `:44` `SIP_FREQUENCIES = ("monthly", "quarterly", "weekly", "yearly")`.
- `:46-47` `NUMERIC` includes `amount`, `step_up_pct` (coerced via `_num`).
- Plan segments are `domain.SEGMENTS` (`domain.py:67`): `"Equity (India)", "Equity (USA)", "Mutual Funds", "Commodity", "P2P", "Fixed Deposits", "EPF", "NPS"`.

### Read model (ledger.py:121-127, `tables()`)
```sql
SELECT s.*, i.name AS instrument_name, i.asset_class FROM sip_plans s LEFT JOIN instruments i
ON i.id = s.instrument_id ORDER BY s.active DESC, s.day_of_month, s.name
```
So a plan row = every column above + `instrument_name`, `asset_class` (both null if unlinked). `Ledger.sips(scope)` (:782) filters by `owner == scope` when scope given.

### Write (ledger.py:785-852 `save_sip(owner, scope, data, sid=None)`, `delete_sip(sid, scope)`)
Validation order and rules:
- `goal_id` → `_sip_goal_id` (:760): `None`/`""` clears; int / integral float / digit string accepted; must be a goal whose `owner` equals the plan's owner (stored row's owner on update, `g.owner` on create), else 400 `"That goal isn't one of this portfolio's goals"`.
- `instrument_id` given and non-empty → instrument must be in scope (`self.instrument(id, scope)`, 404 otherwise); `name` defaults to the instrument's name; `segment` is **overwritten** with `d.segment_of(inst)`. Empty `instrument_id` → stored as NULL.
- Create: `name` required, `amount` required. `amount <= 0` → `"amount must be positive"`.
- `frequency` lower-cased, default `"monthly"`, must be in `SIP_FREQUENCIES`.
- `day_of_month` → int, default 1, **must be 1..28** (`"day_of_month must be between 1 and 28"`).
- `segment` if given must be in `d.SEGMENTS` (`"Unknown segment"`).
- `start_date`/`end_date` parsed as `YYYY-MM-DD` (first 10 chars).
- `active` → 1 if in `(1, True, "1", "true", "True")` else 0.
- Create defaults: `frequency="monthly"`, `day_of_month=1`, `active=1`, `start_date=today`. Returns the full joined row (from `sips(None)`).
- `delete_goal` (:751-758) sets `sip_plans.goal_id = NULL` for linked plans in the same batch.

### Routes (backend/tracker/api/forecast_api.py:32-57; blueprint mounted at `/api` in `tracker/__init__.py:128`)
| Method | Path | Guard | Body | Response |
|---|---|---|---|---|
| GET | `/api/sips` | none | — | `{"plans": [row, ...]}` from `Services.sips_view` (services.py:521-523) |
| POST | `/api/sips` | `@write_required` | any subset of `SIP_FIELDS` | 201, the joined plan row |
| PUT | `/api/sips/<int:sid>` | `@write_required` | partial `SIP_FIELDS` | 200, the joined plan row |
| DELETE | `/api/sips/<int:sid>` | `@write_required` | — | `{"message": "SIP plan deleted"}` |

Note: the GET docstring (forecast_api.py:35-37) promises adherence and `arriving_total`, but `sips_view` returns only `{"plans"}`. `Services.context` (services.py:178-192) hard-codes `"adherence": None`. `plans.py`'s module docstring (:8-11) lists `sip_adherence` and `next_due`, but the file (162 lines) defines only `due_dates`, `planned_amount`, `step_up_factor`, `_monthly_equiv` and helpers — **no adherence engine exists**.

Plans also ride along in `GET /api/start/more` as `"sips": L().sips(g.scope)` (start_api.py:46); `test_start.py:48` asserts it equals `GET /sips["plans"]`.

### Where plans feed analytics
- `forecast.monthly_sip_total(sips, today)` (analytics/forecast.py:61-73): sums `amount * SIP_PER_MONTH[frequency]` for plans that are active, `start_date <= today`, and `end_date` empty or `>= today`. `SIP_PER_MONTH = {"monthly": 1, "quarterly": 1/3, "weekly": 52/12, "yearly": 1/12}` (forecast + plans.py:31; `test_plans.py:82` keeps them equal).
- `forecast.retirement_plan` (:486-492): with `funding`, drops plans whose `goal_id` is set; uses plans only when `params.monthly_sip` is empty (`flows_basis` = `"plans"` | `"input"`).
- `simulate.flows_from_sips(sips, *, state, today, horizon_months, stop_month=None)` (analytics/simulate.py:297): one flow per plan on `plans.due_dates` at `plans.planned_amount`; EPF plans skipped when EPF is averaged from the ledger.
- Goals: `services._project_goals` (services.py:398-409) passes `linked = [s for s in sips if s.goal_id == goal.id]`; `goals.linked_contribution` (analytics/goals.py:137-147) returns `[{id, name, amount, frequency, monthly_equiv}]` and the goal gets `linked_sips`, `linked_monthly`, `contribution_source: "linked" | "goal"` (:254).
- Retirement settings key `retirementPlan` accepts `monthly_sip`, `step_up_pct` (analytics_api.py:278-279) — a typed figure, separate from plans.
- `migrations.py:510` reserves the insight-id prefix `"sip:gap:"` but nothing in `backend/tracker` emits it (grep shows only that line).

### Schedule rules (analytics/plans.py)
- Anchor = `start_date` else `created_at[:10]` (`_anchor` :76).
- `due_dates(plan, start, end)` (:116-149): inactive → `[]`; window clipped to `[anchor, end_date]`; monthly = `day_of_month` clamped to month end (`_dom` caps at 31); quarterly = months where `(m - anchor_month) % 3 == 0`; yearly = anchor month; weekly = every 7 days from anchor.
- `step_up_factor` (:100) = `(1 + step_up_pct/100) ** whole_years(anchor, due)`; `planned_amount = amount * factor` (:109).
- `_is_active` (:55) treats `None` as active and strings `"0","false","no",""` as inactive.

## 2. Expected entry of kind `sip`

Built in `smart.expected(instruments, txns, sips, positions, today, skipped)` (backend/tracker/smart.py:92-170); called from `due.entries` (due.py:50-61) with `skipped = set(settings["expectedSkipped"])`. Window: `BACK_DAYS=100` before today to `AHEAD_DAYS=31` after (smart.py:21).

Row shape (smart.py:103-110):
```python
{"id": f"{kind}:{instrument_id}:{YYYY-MM-DD}", "kind": kind, "owner": i["owner"], "instrument_id": i["id"],
 "name": i["name"], "asset_class": i["asset_class"], "date": iso, "amount": round(amount, 2),
 "due": day <= today, "entry": {"date": iso, "amount": ..., "type": "BUY"}}
```
`kind` values produced here: `"sip"`, `"epf"`, `"interest"`, `"maturity"`, `"emi"` (corporate.py adds `"dividend"`, `"split"`).

Two sources of `sip` rows:
1. **From plans** (:114-122): plan must have an `instrument_id` whose instrument exists, be active, and the instrument's `asset_class` in `("mutual_fund", "epf", "nps")`. For each `plans.due_dates(s, lo, hi)`, if no BUY on that instrument lies within `[-min(gap,5), +gap]` days (`gap = 3` for weekly else `12`), add `("sip", i, day, plans.planned_amount(s, day), {"type": "BUY"})`. Plans on equities/others are ignored here.
2. **From habit, no plan** (:124-136): for active `mutual_fund`/`epf` instruments not in `planned`, `_monthly_habit(ts, today)` (:67-80) returns `(amount, day_of_month)` when, for some shift in 0..2, the three consecutive months each contain exactly one BUY with `kind` NULL, `max/min amount < 1.25`, and the days' spread `<= 10`; then `day = middle day`. Rows are added for the months `today-1, today, today+1` later than the last BUY month, kind `"sip"` for MF or `"epf"` for EPF, at `_in_month(ym, dom)` (clamped to month end).

`due.entries` (due.py:50-61) then runs `with_units` (:33-47) on every row with `due=True`: for MF/NPS BUY/SELL without `quantity`, finds the first NAV on/after the date (up to +6 days) via `px.history_fast`, sets `quantity = amount * (1 - STAMP_DUTY) / nav` (STAMP_DUTY = 0.00005, smart.py:22), moves `date` to the NAV day, adds `nav`; else sets `wait = "Waiting for the NAV of this day"` (symbol present) or `"Enter the units"`.

API (backend/tracker/api/smart_api.py):
- `GET /api/smart/expected` (:182-190) → `{"due": [...], "coming": [...]}`; each row is the dict above minus `entry`/`options`, plus `wait`, `quantity`, `type` lifted from `entry`. Same payload is embedded in `GET /api/start` as `"expected"` (start_api.py:30).
- `POST /api/smart/expected/confirm` (:193-230) body `{ids: [...], amounts?: {id: number}, types?: {id: "BONUS"|"SPLIT"}}` → writes via `bulk_add` with `source = "expected"` (`smart.SOURCE`, smart.py:20); response `{"saved": n, "waiting": [names]}`.
- `POST /api/smart/expected/skip` (:233-241) body `{ids}` → appends to setting `expectedSkipped` (kept 200 days except `split:*`); response `{"skipped": n}`. Setting key allowed in analytics_api.py:17.
- Later imports: `_replace_expected` (:160-174) deletes `source == "expected"` rows that a newly imported row matches (`smart.replaces`, :173-178: same type, within 8 days for MF / 45 for EPF, amount within 15%).

Todo/reminder: `due.todo` (due.py:103-120) emits one item `{"id": "due", "keys": ["due:sip:<iid>:<date>", ...], "link": "/add", "title": "N entries to confirm"}`.

## 3. Settings "Regular investments" form

frontend/src/app/pages/settings.component.ts:38-43 (template), :129-133 (logic):
- `sips = computed(() => (this.data.more()?.sips ?? []).filter(s => s.active))` — reads the `/start/more` payload, active only.
- List row shows `s.name`, `'Day ' + s.day_of_month + ' of each month'` when monthly else raw `s.frequency`, `money(s.amount)`, and a two-tap **Stop** button → `stopSip(s)` → `DELETE /sips/{id}` (hard delete, not `active=0`), then `data.saved()`.
- Form model `sip = { instrument_id: null, amount: null, day_of_month: 5 }`; `funds = positions where id > 0 and asset_class in ['mutual_fund','epf','nps']`; inputs: select "Fund or account" (required), number "Rupees" (`min=1`), number "Day of the month" (`min=1 max=31` — backend rejects 29-31 with 400).
- `addSip()` → `POST /sips` with `{ instrument_id, amount, day_of_month, frequency: 'monthly', start_date: today(), active: 1 }`, toast "Added. The app will ask you to confirm it each month." No step_up, end_date, goal_id, notes or non-monthly frequency in the UI; no edit (PUT) path.
- Retirement form field `retire['monthly_sip']` (:49) is the separate typed figure.

Frontend types (frontend/src/app/data/types.ts):
- `:69` `export interface Sip { id: number; name: string; amount: number; frequency: string; day_of_month: number; active: number; }` — narrower than the API row (missing `instrument_id`, `instrument_name`, `asset_class`, `segment`, `step_up_pct`, `start_date`, `end_date`, `goal_id`, `notes`, `created_at`, `updated_at`, `owner`).
- `:42-43` `export interface Expected { id: string; owner: string; kind: string; name: string; instrument_id: number; date: string; amount: number; due: boolean; wait: string | null; quantity: number | null; type: string; amount_fc?: number; before?: number; after?: number; choices?: { type: string; text: string }[]; }`
- `:73` `More.sips: Sip[]`.

Add page (frontend/src/app/pages/add.component.ts): `WHY` map at :12 labels `sip: 'Investment'`, `epf: 'EPF contribution'`; section `<h2>Did these happen?</h2>` :50-64 renders `ready()` (= `data.expected().due` without `wait`, only when `auth.canWrite()`, :152) as checkboxes with an editable amount input; `confirm()` :171-176 posts `/smart/expected/confirm {ids, amounts, types}` then `data.dropExpected(ids)`; `skip()` :178-180 posts `/smart/expected/skip {ids}`. "Expected in the next month" details :82 lists waiting + `coming`. Store: data.ts:25 `expected = fig<{due, coming}>`, set from `/start` (:55), `dropExpected` :97.

Dashboard (pages/dashboard.component.ts:106-111, :217-218) shows active plans and `monthly()` = sum of `amount / {monthly:1, quarterly:3, yearly:12, annual:12}[frequency] || 1` — `weekly` is not handled (falls to divisor 1) and `annual` is never a stored value. Route `/sips` is currently a `soon(...)` placeholder (app.routes.ts:25); nav entry at parts/nav.ts:11.

## 4. SIP detection inputs from transactions

Transactions columns (migrations.py:62-77 plus `m0xx` adds at :605): `id, owner, instrument_id, date, type, quantity, amount, amount_fc, principal, fees, notes, source, created_at, updated_at, kind, acquired_on, link`. `TXN_FIELDS` (ledger.py:28) = `("date","type","quantity","amount","amount_fc","principal","fees","notes","kind","acquired_on","link")`. Frontend `Txn` (types.ts:51-55) carries all of these plus `instrument_name, asset_class, currency` (start_api.py:17-18 `TXN`). `GET /api/transactions` (ledger_api.py:63-73) filters: `asset_class, instrument_id, type, from, to`, optional `page,size,q,sort`.

What marks a SIP purchase — **nothing structural**:
- `type` is just `"BUY"` (domain.py:21).
- `kind` values (domain.py:35-41) are only `"buyback", "redemption", "demerger", "merger", "transfer"` — there is no SIP kind. `_monthly_habit` requires `kind` NULL.
- `source` values found in code: `"manual"`, `"expected"`, `"auto"` (cash side), `"migration"`, `"import:cas"`, `"import:csv"`, `"import:epf"`, `"import:kite"`, `"import:lenden"`. Source says where a row came from, not that it is a SIP.
- **CAS import** (importers/cas_import.py:15, :96-99): casparser's `PURCHASE_SIP` is in `BUY_TYPES` and collapsed to `type: "BUY"`; the enum is **not** stored. The only trace is `notes = (t.get("description") or "").strip()[:120]` — the raw statement line text. casparser classifies a purchase as `PURCHASE_SIP` when the lower-cased description contains `"sip"`, `"systematic"`, matches `instal+ment`, or `sys.+?invest` (`casparser/parsers/_classify.py:102-108`), so those same substrings will be in `notes` (e.g. "SIP Purchase", "Systematic Investment (1)", "Instalment 5/18"). `ledger_api.cas_commit` (:445-449) copies `date,type,quantity,amount,notes` through `_clean(..., TXN_FIELDS)` and writes `source: "import:cas"` (:507); summary CAS rows get `notes = "Opening balance from CAS summary"`.
- EPF passbook rows carry `notes = "<wage_month> contribution: employee ₹x + employer ₹y · who"` (epf_passbook.py:155) and a `kind` from the passbook (:151) — monthly by nature.
- Kite/CSV rows keep whatever `notes` the file had (tradebook.py:232, csv_import.py:59).
- Confirmed expected rows: `source = "expected"`, `notes` None, `quantity` from NAV.

Therefore the available detection signals are: `instrument_id`, `date` (day-of-month regularity), `amount` (similarity), `type == "BUY"`, `kind IS NULL`, `notes` substring match (`sip|systematic|instal+ment|sys.+?invest`, CAS only), `source`. The existing heuristic to reuse is `smart._monthly_habit` (smart.py:67-80): exactly one plain BUY per month for 3 consecutive months (allowing up to a 2-month lag), amounts within 25%, days within 10; it does not look at `notes`, quarterly/weekly cadence, or more than 3 months, and it returns only `(amount, day)` — no plan is created from it.

## 5. Tests that touch SIPs (backend/tests)

- `test_plans.py` — schedule only: `test_weekly_due_dates_respect_start_and_end` :39, `..._anchors_on_created_at` :47, `test_quarterly_due_dates_count_from_start_month` :52, `test_yearly_due_dates_in_start_month_with_end_bound` :62, `test_monthly_31st_clamps_to_month_end` :68, `test_sip_per_month_matches_forecast` :82, `test_plans_imports_no_forecast` :87. Only `P.due_dates` is exercised (helpers `row`/`inst` at :28-34 reference a `["plans"][..]["months"]` adherence shape that no code produces).
- `test_ledger_p2.py` — migration 006 (:34-43), `test_sip_goal_link_is_validated_against_the_plans_owner` :46-67 (int/str/""/None goal_id, cross-owner refusal, admin scope None), goal deletion unlinks plans :74-80.
- `test_migration.py:22` — `goal_id` present after migrate.
- `test_p1_api.py:42-45` — `POST /api/sips` round trip inside the `full_p1` fixture (`instrument_id, amount, frequency, day_of_month, start_date`), 201. Section header `# ── /sips (H9) ...` at :167 has no tests under it.
- `test_start.py:48` — `/start/more["sips"] == /sips["plans"]`.
- `test_smart.py` — expected `sip` rows: `test_a_monthly_fund_purchase_is_expected_and_confirmed_with_the_right_units` :41 (habit → kind `"sip"`, units from NAV, `source == "expected"`), `test_no_nav_yet_means_wait_not_guess` :57, `test_epf_and_skipping` :67, `test_irregular_buying_is_never_expected` :75, `test_a_statement_replaces_what_was_only_confirmed_as_expected` :131.
- `test_corporate.py:190` — skip with a `sip:1:2020-01-01` id is harmless.
- `test_alerts.py:115-118` — digest keys `due:sip:<iid>:<date>`.
- `test_forecast.py` — plans vs typed `monthly_sip` basis :95-118, goal-linked plans left out under funding :305-321, `required_sip` tests :136-232.
- `test_simulate.py` — `flows_from_sips` :85-96, :161-164 (EPF plan skipped), :368-377 (quarterly/weekly land on due dates, `stop_month`).
- `test_goals.py:245-282` — linked SIPs replace the goal's `monthly_contribution`.
- `test_mc.py`, `test_analytics.py:85`, `test_answers.py:59-62`, `test_settings_p2.py:11` — `required_sip`/retirement maths only, not plans.

No test covers `PUT /api/sips/<id>`, `DELETE /api/sips/<id>`, plan-driven (non-habit) expected rows for quarterly/weekly cadence, or any SIP detection from `notes`.