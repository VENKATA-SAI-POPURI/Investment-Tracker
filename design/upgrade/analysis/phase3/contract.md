# Phase 3 contract

Every Phase 3 builder codes against this. Written verbatim by the foundation agent; the foundation's report lists any
deviation.

A. Schema: migration 12 "planning_v2" (m012_planning_v2 in backend/tracker/migrations.py, same style as m009; db.columns(table) guards for ALTERs):
- goals ADD COLUMN kind TEXT (retirement|home|education|car|travel|wedding|emergency|wealth|other; null = other), status TEXT NOT NULL DEFAULT 'active' (active|paused|achieved), inflation_pct REAL (null = the Book's inflation, 6), today_money INTEGER NOT NULL DEFAULT 0 (1 = target_amount is in today's money and is inflated to target_date at inflation_pct), step_up_pct REAL (yearly SIP step-up).
- CREATE TABLE goal_holdings (goal_id INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE, instrument_id INTEGER NOT NULL REFERENCES instruments(id) ON DELETE CASCADE, pct REAL NOT NULL, PRIMARY KEY (goal_id, instrument_id)).
- CREATE TABLE buckets (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, name TEXT NOT NULL, description TEXT, expected_return REAL, position INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL); CREATE TABLE bucket_members (bucket_id INTEGER NOT NULL REFERENCES buckets(id) ON DELETE CASCADE, instrument_id INTEGER NOT NULL REFERENCES instruments(id) ON DELETE CASCADE, PRIMARY KEY (bucket_id, instrument_id)).
- instruments ADD COLUMN equity_pct REAL (0..100 or null = category default).
PRAGMA foreign_keys is ON (db.py:83), so cascades work.

B. Ledger (backend/tracker/ledger.py):
- GOAL_FIELDS += kind, status, inflation_pct, today_money, step_up_pct. INSTRUMENT_FIELDS += equity_pct (validated 0..100 or null wherever instrument fields are validated).
- save_goal(owner, scope, data, gid) also accepts data["holdings"] = [{instrument_id, pct}]: each instrument must be in scope, 0 < pct <= 100, and per instrument pct + Σ pct over this owner's OTHER goals <= 100 + 1e-6, else ValidationError "<instrument name>: only N% is still free; M% is promised to <goal names>". The mapping is replaced inside the same batch as the goal write. A goal may have holdings and still keep its legacy segment allocation; holdings win in the engine.
- goals(scope) rows carry "holdings": [{instrument_id, pct}] (ordered by instrument_id). goal_holdings(scope) -> {instrument_id: [{goal_id, name, pct}]}.
- buckets(scope) -> rows ordered by position, id, each with "members": [instrument_id,...]. save_bucket(owner, scope, data, bid=None): name required (<= 60 chars), description (<= 200), expected_return (-5..25 or null), members = list of instrument ids that must be in scope (replaced in the same batch); a new bucket gets position = max + 1. delete_bucket(bid, scope). order_buckets(scope, ids) sets position = index for the owner's buckets. Every write calls self._bump() like save_goal does.

C. Analytics modules and signatures (foundation creates stubs returning the neutral shapes; builders fill them):
- analytics/goals.py project_goal(goal, segments, today=None, sims=1000, *, positions=None, linked_sips=None, book=None, txns=None, overrides=None) -> Projection. funding_summary(goals, segments, positions, emergency) -> Funding (holding-aware).
- analytics/buckets.py view(port, txns, buckets, today) -> BucketsView.
- analytics/drift.py sip_plan(rows, monthly_total, sip_by_group) -> SipPlan; shocks(rows, positions) -> Shock[]; goal_drift(goals, positions, today) -> GoalDrift[]  (goals = projected goal dicts from Services.goals).
- analytics/health.py score(port, view, funding, goals, today) -> Health  (view = the overview dict being built, without "health").
- analytics/networth.py history(series, assets, asset_values, today) -> NetHistory  (series = performance series points [{date, value, net_invested, ...}], assets = raw asset rows for the scope, asset_values = [{asset_id, date, value}] for those assets).

D. Services (backend/tracker/services.py):
- goals(scope, settings) unchanged signature; _project_goals passes txns=data["transactions"] (the portfolio's transactions) so XIRR per goal can pool flows.
- goal_project(scope, settings, gid, overrides) -> Projection for one goal with overrides {sip, step_up_pct, return_pct, vol_pct} (floats or None), never memoised; ValidationError when the goal is not in scope.
- funding(scope, settings) -> Funding (the old _funding, public).
- buckets_view(scope, settings) -> BucketsView, memoised on ('buckets', scope, settings, today) and invalidated by the ledger bump like everything else.
- group_rebalance(...) returns overview.rebalance(...) extended with "sip" = drift.sip_plan(rows, monthly_sip_total(active sips), {group: Σ monthly of active plans whose instrument is in that group}), "shocks" = drift.shocks(rows, positions), "goals" = drift.goal_drift(self.goals(scope, settings), positions, today).
- overview build adds "health" = health.score(port, view, self.funding(scope, settings), self.goals(scope, settings), today).
- networth_history(scope, settings) -> NetHistory memoised on ('networth', scope, settings, today).

E. Routes (all under /api; reads need a signed-in user as today, writes @write_required):
- GET /goals (projected rows with holdings), POST /goals, PUT /goals/<id>, DELETE /goals/<id>: existing, now accepting the new fields and "holdings".
- GET /goals/funding -> Funding.  GET /goals/<id>/project?sip=&step_up=&return_pct=&vol_pct= -> Projection (query strings parsed as floats; absent = no override; 400 on non-numbers).
- GET /buckets -> BucketsView; POST /buckets {name, description, expected_return, members} -> the bucket row (201); PUT /buckets/<id>; DELETE /buckets/<id>; PUT /buckets/order {ids: [...]} -> {ok: true}. New file backend/tracker/api/buckets_api.py registered in tracker/__init__.py next to the others.
- GET /overview/rebalance?new_money&allow_sell&targets -> Rebalance (extended).
- GET /networth/history -> NetHistory (in family_api.py next to networth_view).
- GET /start: "net" gains "history": NetHistory.points and "net_note": NetHistory.note; "overview" carries "health" automatically.
- GET /start/more: "goals" = the full projected goal rows (GoalRow[]) instead of {id, allocation}; "buckets" = BucketsView.

F. JSON shapes (Python dict keys = TypeScript fields; null where unknown):
Projection = {
  current, invested, gain, gain_pct, day_change, holdings_count, xirr (null without flows), xirr_covers: {with_flows, total},
  target (the rupees needed on target_date: target_amount inflated over months_left at inflation_pct when today_money, else target_amount), target_today (target_amount), inflation_pct (the one used),
  progress_pct (current/target, capped 100), months_left, phase ('Growth' > 10 years left | 'Balancing' 3-10 | 'Preserving' < 3 | 'Due' 0),
  expected_return, volatility, mix: {equity, debt, alternate} (shares of current in %, effective: a holding's equity share = instrument.equity_pct/100 when set, else analytics/sips.equity_share(asset_class, category); commodity counts as alternate; the rest is debt),
  monthly_now (the SIP the projection uses), monthly_planned (goal.monthly_contribution), monthly_linked (Σ linked SIP plans), monthly_detected (Σ over mapped holdings of smart._monthly_habit amount × pct/100, 0 when unmapped), sip_mismatch (true when monthly_detected > 0 and monthly_planned > 0 and they differ by more than 10%), step_up_pct,
  projected, shortfall, status, probability, p10, p50, p90, required_sip, required_sip_typical,
  required_return (flat yearly % that reaches target from current plus the stepped monthly SIP; null when current >= target or months_left = 0), required_return_no_sip,
  scenarios: [{label: 'Low'|'Expected'|'High', return_pct, final}] at μ−1.5, μ, μ+1.5 points,
  more_years (whole extra years past target_date until fv at μ reaches target; null when not needed or > 40),
  path: [{date, projected, low, high, contributed}] one point a year from today to target_date (low/high at μ∓1.5 points),
  basis, assumptions, honesty, note, unmapped (true when the goal has neither holdings nor allocation), contribution_source, linked_sips, linked_monthly
}
Rules: with goal["holdings"] non-empty, current = Σ position.value × pct/100 over open positions in that list, invested/gain/day_change likewise pro-rated, holdings_count = mapped open positions, xirr = xirr over the pooled flows of those positions (each flow × pct/100, plus current as the final inflow), weights for μ/σ = Σ value × pct per assumptions.book_key; without holdings the legacy segment allocation applies exactly as today. Overrides: sip replaces monthly_now, step_up_pct replaces the goal's, return_pct replaces μ (and basis says so), vol_pct replaces σ. Step-up: the SIP grows by step_up_pct every 12 months in fv, the Monte Carlo and required_* (mc.required_sip_for already takes step_up).
Funding = {total, cushion: {amount, cash_amount, instrument_ids}, earmarked: [{goal_id, name, amount, unscaled?}], free, unassigned_value (= free), over_allocated: [...], claims: {instrument_id: [{goal_id, name, pct}]}, by_holding: [{instrument_id, name, value, claimed_pct, free_pct}] over open positions with value > 0}. Mapped goals earmark Σ value × pct; legacy goals earmark as today.
GoalRow = goal row (id, owner, name, target_amount, target_date, monthly_contribution, expected_return, allocation (dict), priority, notes, kind, status, inflation_pct, today_money, step_up_pct, holdings: [{instrument_id, pct}], created_at, updated_at) + projection: Projection.
BucketsView = { buckets: Bucket[], unbucketed: Bucket (id null, name 'Not in a bucket', expected_return null, vs_expected null), totals: {value, grouped (Σ value of positions in at least one bucket), not_in_bucket, count} }.
Bucket = { id, name, description, expected_return, position, members: [instrument_id], value, day_change, day_change_pct, gain, gain_pct, xirr, xirr_est (true when no member has flows and xirr is the gain-based estimate, else false), count, share_pct (of the portfolio value), vs_expected (xirr − expected_return, null when either is null), mix: {equity, debt, alternate}, holdings: [{instrument_id, name, group, asset_class, value, invested, gain, gain_pct, xirr, weight_pct}] }. A holding may sit in several buckets; bucket values need not add up to the portfolio. Pooled XIRR = xirr over each member's flows (the same BUY=−amount / other=+amount rule portfolio.py uses at lines 278-281 and 388-390) plus (today, Σ value).
Rebalance = existing dict (rows, total, new_money, allow_sell, sells_total, tax_total, tax_note, not_sold, shortfall) + rows[].sip_now (monthly SIP buying this group now) + rows[].months_to_close (deficit ÷ monthly SIP if every rupee went there; null when no deficit or no SIP) + sip: SipPlan + shocks: Shock[] + goals: GoalDrift[] + targets_source ('mine'|'suggested').
SipPlan = { monthly, redirect: [{from_key, from_label, to_key, to_label, amount}] (move SIP money from groups over target to the ones under, largest first, never from EPF), months_to_close (whole months to close every deficit when all SIP goes gap-first; null when no SIP or no deficit), after: {group_key: pct} (the mix once the gaps are closed), text (one plain sentence, amounts as plain rupees with Indian grouping) }.
Shock = { shock_pct (−20, −10, −5, 5, 10, 20), now_value, now_equity_pct, after_value, after_equity_pct } where equity share = effective equity of the portfolio (sips.equity_share per position) and the "after" mix is the rows' after_pct.
GoalDrift = { id, name, years_left, equity_now_pct, equity_path_pct, alternate_pct, drift_pct (now − path), tolerance_pct: 5, action: 'hold'|'add debt'|'add equity', amount (rupees to move inside the goal's current value to land on the path), unmapped }. Glide: equity_path = the goal's equity_now held while years_left >= 10, then equity_now_at_10y × years_left/10 down to 0 at the date; with no history the start mix is today's mix.
Health = { score (0-100 int), grade ('Excellent' >= 85, 'Good' >= 70, 'Fair' >= 55, 'Needs care'), components: [{key, label, weight, score, note, missing (weight × (100 − score) / 100, 1 dp)}], focus: {key, label, note} } with five components: diversification 25 (effective holdings = 1/HHI over open position weights and the largest weight), discipline 20 (Σ|gap| over view.groups with gap not null; 50 and note 'No targets set yet' when none), risk 20 (unpriced holdings, P2P overdue/at-risk share, effective equity above 90% or below 20% costs points), goals 15 (share of goals on_track or achieved, unassigned_value share; 50 and 'No goals yet' when none), returns 20 (view.market.diff: 60 + diff × 4; else 50 + xirr × 3). Notes are one sentence each, amounts as plain rupees.
NetHistory = { points: [{date (month-end ISO), investments, owned, owed, total}], since (first date), note } monthly from the earlier of the first performance point and the first asset value; investments from the performance series value at or before that month end; owned = Σ forward-filled asset_values of non-loan assets (nothing before an asset's first value); owed = Σ loans' value_on at that date (assets.value_on handles EMI run-down); total = investments + owned − owed. note = 'Assets and loans count from the day they were first recorded; nothing is back-filled.'

G. TypeScript (frontend/src/app/data/types.ts, foundation adds exactly these; builders do not edit types.ts):
export interface GoalHolding { instrument_id: number; pct: number; }
export interface Scenario { label: string; return_pct: number; final: number; }
export interface GoalPath { date: string; projected: number; low: number; high: number; contributed: number; }
export interface Mix { equity: number; debt: number; alternate: number; }
export interface Projection { current: number; invested: number; gain: number; gain_pct: number | null; day_change: number; holdings_count: number; xirr: number | null; xirr_covers: { with_flows: number; total: number };
  target: number; target_today: number; inflation_pct: number; progress_pct: number; months_left: number; phase: string; expected_return: number; volatility: number; mix: Mix;
  monthly_now: number; monthly_planned: number; monthly_linked: number; monthly_detected: number; sip_mismatch: boolean; step_up_pct: number;
  projected: number; shortfall: number; status: 'on_track' | 'achieved' | 'at_risk' | 'off_track' | null; probability: number | null; p10: number | null; p50: number | null; p90: number | null;
  required_sip: number | null; required_sip_typical: number | null; required_return: number | null; required_return_no_sip: number | null; scenarios: Scenario[]; more_years: number | null; path: GoalPath[];
  basis: string; note: string; unmapped: boolean; contribution_source: string; linked_monthly: number; assumptions?: Record<string, unknown>; honesty?: Record<string, unknown>; }
export interface GoalRow { id: number; owner: string; name: string; target_amount: number; target_date: string; monthly_contribution: number; expected_return: number | null; allocation: Record<string, number>; priority: string | null; notes: string | null;
  kind: string | null; status: 'active' | 'paused' | 'achieved'; inflation_pct: number | null; today_money: number; step_up_pct: number | null; holdings: GoalHolding[]; created_at: string; updated_at: string; projection: Projection; }
export interface Funding { total: number; cushion: { amount: number; cash_amount: number; instrument_ids: number[] }; earmarked: { goal_id: number; name: string; amount: number; unscaled?: number }[]; free: number; unassigned_value: number;
  over_allocated: { segment: string; claimed_pct: number; goals: { goal_id: number; name: string; pct: number }[] }[]; claims: Record<string, { goal_id: number; name: string; pct: number }[]>; by_holding: { instrument_id: number; name: string; value: number; claimed_pct: number; free_pct: number }[]; }
export interface BucketHolding { instrument_id: number; name: string; group: GroupKey; asset_class: AssetClass; value: number; invested: number; gain: number; gain_pct: number | null; xirr: number | null; weight_pct: number; }
export interface Bucket { id: number | null; name: string; description: string | null; expected_return: number | null; position: number; members: number[]; value: number; day_change: number; day_change_pct: number | null; gain: number; gain_pct: number | null; xirr: number | null; xirr_est: boolean; count: number; share_pct: number; vs_expected: number | null; mix: Mix; holdings: BucketHolding[]; }
export interface BucketsView { buckets: Bucket[]; unbucketed: Bucket; totals: { value: number; grouped: number; not_in_bucket: number; count: number }; }
export interface RebalanceRow { key: GroupKey; label: string; current: number; current_pct: number; target_pct: number; after_pct: number; action: 'buy' | 'sell' | 'hold'; amount: number; sells?: unknown[]; tax?: number | null; let_mature?: number | null; locked?: boolean; sip_now: number; months_to_close: number | null; }
export interface SipPlan { monthly: number; redirect: { from_key: GroupKey; from_label: string; to_key: GroupKey; to_label: string; amount: number }[]; months_to_close: number | null; after: Record<string, number>; text: string; }
export interface Shock { shock_pct: number; now_value: number; now_equity_pct: number; after_value: number; after_equity_pct: number; }
export interface GoalDrift { id: number; name: string; years_left: number; equity_now_pct: number; equity_path_pct: number; alternate_pct: number; drift_pct: number; tolerance_pct: number; action: 'hold' | 'add debt' | 'add equity'; amount: number; unmapped: boolean; }
export interface Rebalance { rows: RebalanceRow[]; total: number; new_money: number; allow_sell: boolean; sells_total: number; tax_total: number | null; tax_note: string | null; not_sold: number; shortfall: number; sip: SipPlan; shocks: Shock[]; goals: GoalDrift[]; targets_source: 'mine' | 'suggested'; }
export interface NetPoint { date: string; investments: number; owned: number; owed: number; total: number; }
export interface HealthPart { key: string; label: string; weight: number; score: number; note: string; missing: number; }
export interface Health { score: number; grade: string; components: HealthPart[]; focus: { key: string; label: string; note: string }; }
NetWorth gains history: NetPoint[] and net_note: string. Overview gains health: Health. More.goals becomes GoalRow[] and More gains buckets: BucketsView. Goal (the answers summary row) is unchanged.
words.ts gains realOf(pct: number | null): number | null = ((1 + pct/100) / 1.06 − 1) × 100 (null stays null).
Data (data.ts): More and Seen types follow; nothing else changes. Pages read data.more()?.goals, data.more()?.buckets, data.net()?.history, data.overview()?.health, data.positions(), data.answers()?.goals, and call data.saved() after a write (it re-reads /start and /start/more).
