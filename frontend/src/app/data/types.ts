/** What the server sends, as far as the screens read it. */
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
/** What the screens behind the first ones show. */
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
