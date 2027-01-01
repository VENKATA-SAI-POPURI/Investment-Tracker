/** What the server sends, as far as the screens read it. */
export type GroupKey = 'equity_india' | 'equity_global' | 'mutual_funds' | 'p2p' | 'commodities' | 'epf' | 'others';
export type AssetClass = 'equity' | 'mutual_fund' | 'commodity' | 'p2p' | 'fixed_deposit' | 'cash' | 'epf' | 'nps';

export interface User { email: string; name?: string | null; picture?: string | null; role: 'admin' | 'user' | 'guest'; }
export interface Member { email: string; name: string; relation?: string | null; login?: boolean; role?: 'admin' | 'user' | 'guest'; }

export interface Lot { date: string; qty: number; cost: number; age_days: number; }
export interface Position {
  id: number; owner: string; name: string; asset_class: AssetClass; group: GroupKey; market: string | null; currency: string; status: string | null;
  symbol: string | null; category: string | null; platform: string | null; notes: string | null; rate: number | null; maturity_date: string | null;
  tenure_months: number | null; tax_class: string | null; fmv_2018: number | null; ref: string | null; ref2: string | null;
  quantity: number | null; avg_cost: number | null; avg_cost_fc: number | null; cost: number; price: number | null; has_price: boolean; price_at: string | null;
  value: number; day_change: number; unrealized: number; unrealized_pct: number | null; realized: number; income: number; total_return: number;
  xirr: number | null; is_open: boolean; first_date: string | null; open_lots: Lot[]; invested: number;
  outstanding?: number; interest?: number; overdue_days?: number; emis_total?: number; emis_paid?: number; emis_behind?: number; next_due?: string | null;
  data_as_of?: string; proceeds?: number; accrued_interest?: number; interest_credited?: number; maturity_value?: number | null; days_to_maturity?: number | null;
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
  health: Health;
}
export interface Todo { id: string; title: string; detail?: string; tone: string; value?: number; link: string; }
export interface Drag { kind: 'group' | 'holding' | 'p2p'; id?: number; key?: string; group: string; name: string; amount: number; text: string; why: string; }
export interface Goal {
  id: number | string; kind: string; name: string; target: number; date: string; current: number; projected: number;
  status: 'on_track' | 'achieved' | 'at_risk' | 'off_track' | null; monthly_now: number; monthly_needed: number | null; extra: number; allocation?: Record<string, number>;
}
export interface Answers { todo: Todo[]; dragging: Drag[]; goals: Goal[]; }
export interface Expected { id: string; owner: string; kind: string; name: string; instrument_id: number; asset_class?: AssetClass; date: string; amount: number; due: boolean; wait: string | null; quantity: number | null;
  type: string; amount_fc?: number; before?: number; after?: number; choices?: { type: string; text: string }[]; }
export type PolicyType = 'health' | 'term' | 'life' | 'vehicle' | 'other';
export type PolicyStatus = 'active' | 'lapsed' | 'matured';
export type Frequency = 'monthly' | 'quarterly' | 'half-yearly' | 'yearly';
export interface Asset {
  id: number; owner: string; kind: string; kind_label: string; name: string; value: number; saved_value: number; as_of: string; rate: number | null; emi: number | null;
  cover: number | null; due_date: string | null; notes: string | null; ends: string | null; stale_days: number;
  /** Phase 5 (contract B): set only when kind is insurance; null on every other kind. */
  type: PolicyType | null; type_label: string | null; insurer: string | null; policy_no: string | null; covers: string | null; nominee: string | null;
  premium: number | null; frequency: Frequency | null; status: PolicyStatus | null; premium_year: number; days_to_due: number | null;
}
export interface Insurance { policies: Asset[]; life_cover: number; health_cover: number; premiums_year: number; active: number; total: number; due: (Asset & { days_left: number })[]; note: string; }
export interface NetWorth { rows: Asset[]; owned: number; owed: number; investments: number; total: number; history: NetPoint[]; net_note: string; }
export interface Point { date: string; value: number; net_invested: number; groups?: Record<string, number>; }

export interface Txn {
  id: number; instrument_id: number; date: string; type: string; quantity: number | null; amount: number; amount_fc: number | null; principal: number | null;
  fees: number | null; notes: string | null; source: string; kind: string | null; acquired_on: string | null; link: string | null;
  tds?: number | null;
  instrument_name: string; asset_class: AssetClass; currency: string;
}
export interface Cash { id: number; account: string; date: string; direction: 'in' | 'out'; amount: number; category: string | null; kind: string | null; notes: string | null; transaction_id: number | null; }
export interface Step { key: string; title: string; text: string; tone: string; formula: string | null; items: string[]; }
export interface Check { id: string; severity: string; title: string; detail: string; fix: string; count: number; link?: string; items: { instrument_id: number; name: string; detail: string; txn_id?: number }[]; }

export interface Draft {
  id?: number; asset_class: AssetClass | null; type: string; instrument_id: number | null; name: string | null; date: string; quantity: number | null; price?: number | null;
  amount: number | null; amount_fc: number | null; principal?: number | null; kind?: string | null; notes?: string | null; rate?: number | null; maturity_date?: string | null;
  category?: string | null; market?: string | null; symbol?: string | null; tenure_months?: number | null;
  choices?: { id: number; name: string }[]; suggestions?: { symbol: string; name: string; exchange: string }[]; missing?: string[]; wait?: string;
}
export interface Explain { value: number; put_in: number; taken_out: number; gain: number; xirr: number | null; times_in: number; times_out: number; first_date: string | null;
  market: { where: string | null; xirr: number | null; end_value: number | null; how: string }; issues: { title: string; fix: string | null }[]; }
export interface Sale { tax_now: number; net_cash: number; gain: number; wait: { date: string; saving: number } | null; }
/** A plan the app expects every month (or quarter, week, year), as GET /sips and /start/more.sips serve it. */
export interface Sip {
  id: number; owner: string; instrument_id: number | null; instrument_name: string | null; asset_class: AssetClass | null; name: string; segment: string | null;
  amount: number; frequency: 'monthly' | 'quarterly' | 'weekly' | 'yearly' | string; day_of_month: number; step_up_pct: number | null; start_date: string | null; end_date: string | null;
  active: number; notes: string | null; goal_id: number | null;
  /** Worked out by the server from the plan and the ledger. */
  monthly: number; category: string | null; folio: string | null; group: GroupKey | null;
  last_instalment: string | null; instalments: number; next_due: string | null; equity_share: number; goal_name: string | null;
}
/** A repeating purchase the ledger shows that no plan covers yet. */
export interface SipDetected { instrument_id: number; name: string; asset_class: AssetClass; category: string | null; folio: string | null; group: GroupKey | null; amount: number; day_of_month: number; last_instalment: string | null; instalments: number; next_due: string | null; equity_share: number; }
/** GET /sips: plans, what the ledger shows, and the totals behind the tiles. */
export interface SipsView {
  plans: Sip[]; detected: SipDetected[];
  manual_buys: { count: number; amount: number; months: number };
  totals: { monthly: number; yearly: number; active: number; equity: number; debt: number; alternate: number; not_earmarked: number };
  by_goal: { goal_id: number | null; name: string; monthly: number; pct: number }[];
  by_category: { category: string; monthly: number; pct: number }[];
}
export interface Report { key: string; title: string; description: string; filters: string[]; }
/** What the screens behind the first ones show. */
export interface More {
  txns: Txn[]; cash: Cash[]; checks: Check[]; taxes: Record<string, Tax>; goals: GoalRow[]; buckets: BucketsView; sips: Sip[];
  reports: { reports: Report[]; years: string[] }; groups: Record<string, Explain>; lines: Record<number, number[]>; sales: Record<number, Sale | null>;
  after_tax: AfterTax; rates: RateCard;
  insurance: Insurance; family: FamilyView; assumptions: Assumptions;
}

/** Phase 5: insurance, the household, assumptions and feedback (design/upgrade/analysis/phase5/contract.md, section G). */
export interface FamilyPerson { owner: string; name: string; relation: string | null; self: boolean; login: boolean; role: 'admin' | 'user' | 'guest'; count: number; put_in: number; value: number; day_change: number | null; day_change_pct: number | null; gain: number; xirr: number | null; share: number; equity_value: number; mix: Mix; }
export interface FamilyView { people: FamilyPerson[]; household: { count: number; put_in: number; value: number; day_change: number | null; day_change_pct: number | null; gain: number; xirr: number | null; equity_value: number; mix: Mix }; note: string; }
export interface AssumptionRow { key: string; label: string; default_return_pct: number; default_vol_pct: number; return_pct: number; vol_pct: number; source: 'default' | 'override' | 'rate'; }
export interface Assumptions { segments: AssumptionRow[]; inflation: { default_pct: number; pct: number; source: 'default' | 'override' }; note: string; }
export interface Feedback { id: number; owner: string; name: string; kind: 'bug' | 'idea' | 'question' | 'other'; message: string; page: string | null; ua: string | null; created_at: string; read_at: string | null; }

/** Phase 3: goals mapped to holdings, buckets, the rebalance extras, net worth over time and the health score
 *  (design/upgrade/analysis/phase3/contract.md, section G). */
export interface GoalHolding { instrument_id: number; pct: number; }
export interface Scenario { label: string; return_pct: number; final: number; }
export interface GoalPath { date: string; projected: number; low: number; high: number; contributed: number; }
export interface Mix { equity: number; debt: number; alternate: number; }
export interface Projection { current: number; invested: number; gain: number; gain_pct: number | null; day_change: number; holdings_count: number; xirr: number | null; xirr_covers: { with_flows: number; total: number };
  target: number; target_today: number; inflation_pct: number; progress_pct: number; months_left: number; phase: string; expected_return: number; volatility: number; mix: Mix;
  monthly_now: number; monthly_planned: number; monthly_linked: number; monthly_detected: number; sip_mismatch: boolean; step_up_pct: number;
  projected: number; shortfall: number; status: 'on_track' | 'achieved' | 'at_risk' | 'off_track' | null; probability: number | null; p10: number | null; p50: number | null; p90: number | null;
  required_sip: number | null; required_sip_typical: number | null; required_return: number | null; required_return_no_sip: number | null; scenarios: Scenario[]; more_years: number | null; path: GoalPath[];
  basis: string; note: string; unmapped: boolean; contribution_source: string; linked_monthly: number; linked_sips?: { id: number; name: string; amount: number; frequency: string; monthly_equiv: number }[]; assumptions?: Record<string, unknown>; honesty?: Record<string, unknown>; }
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
export interface Tax {
  fy: string; years: string[]; slab_rate: number | null; people?: { owner: string; total: number; exempt_left: number }[]; total_realized: number;
  realized: { instrument_id: number; name: string; buy_date: string; sell_date: string; qty: number; cost: number; proceeds: number; gain: number; term: string }[];
  set_off: { brought_forward_st: number; brought_forward_lt: number; carry_forward_st: number; carry_forward_lt: number };
  equity_exemption: { limit: number; used: number; remaining: number };
  tax_lines: { group: string; rate: number; taxable: number; tax: number; slab: boolean }[];
  income: Record<string, number>; income_total: number;
  estimate: { income_tax: number; surcharge: number; cess: number; foreign_tax?: number; tds_credit?: number; total: number };
  opportunities: {
    loss_harvest: { instrument_id: number; name: string; st_loss: number; lt_loss: number }[]; loss_harvest_offsettable: number;
    upcoming_long_term: { instrument_id: number; name: string; lt_on: string; days_to_lt: number; gain: number; tax_saving: number; qty: number; st_rate: number | null; lt_rate: number | null; tax_class: string; date: string }[];
    harvest_plan: { rows: { instrument_id: number; name: string; qty: number; gain: number }[]; total_gain: number; future_tax_saved: number };
    open_lots?: unknown[];
  } | null;
  // Phase 4 (design/upgrade/analysis/phase4/contract.md, sections D and F)
  unrealised: Unrealised; positions: TaxPosition[]; income_entries: IncomeEntry[]; income_rows: IncomeRow[];
  income_totals: { dividends: number; interest: number; gross: number; tds: number; net: number; entries: number; payers: number };
}

/** Phase 4: the open book's gains by holding and term, income by payer with TDS, today's rate card, after-tax returns
 *  and the richer performance answer (design/upgrade/analysis/phase4/contract.md, section F). */
export interface TaxLot { date: string; qty: number; cost: number; value: number; gain: number; held_days: number; term: string; lt_on: string | null; days_to_lt: number; locked_until: string | null; }
export interface TaxPosition { instrument_id: number; name: string; asset_class: AssetClass; tax_class: string; class_label: string; term: 'Long-term' | 'Short-term' | 'Unclassified'; deemed_short: boolean; bought_from: string; bought_to: string; purchases: number; qty: number; cost: number; value: number; gain: number; gain_pct: number | null; rate: number | null; tax: number | null; lots: TaxLot[]; }
export interface IncomeEntry { txn_id: number; instrument_id: number; name: string; asset_class: AssetClass; date: string; kind: string; gross: number; tds: number; net: number; source: string; }
export interface IncomeRow { instrument_id: number; name: string; asset_class: AssetClass; entries: number; dividends: number; interest: number; gross: number; tds: number; net: number; source: string; }
export interface Unrealised { gain: number; lt_gain: number; lt_lots: number; st_gain: number; st_lots: number; unknown_gain: number; unknown_lots: number; tax_if_sold: number; slab_base: number; exemption_used: number; note: string; }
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
