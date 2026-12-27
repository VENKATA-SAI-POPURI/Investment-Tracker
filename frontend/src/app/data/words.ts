import { GroupKey, Position } from './types';

/** Groups, bottom layer first when equal; the colour is the group's everywhere. `ink` reads on it. */
export const GROUPS: Record<GroupKey, { name: string; color: string; ink: string }> = {
  epf: { name: 'EPF', color: '#a84c30', ink: '#fbf6ec' },
  mutual_funds: { name: 'Mutual funds', color: '#e08a4a', ink: '#1b2b3a' },
  equity_india: { name: 'India stocks', color: '#f0b647', ink: '#1b2b3a' },
  others: { name: 'FDs & NPS', color: '#d9c08c', ink: '#1b2b3a' },
  equity_global: { name: 'Global stocks', color: '#7fa89a', ink: '#1b2b3a' },
  commodities: { name: 'Gold & silver', color: '#3f7482', ink: '#fbf6ec' },
  p2p: { name: 'P2P', color: '#c9d5d0', ink: '#1b2b3a' },
};
export const group = (k: string | null | undefined) => GROUPS[k as GroupKey] ?? GROUPS.others;

const n0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }), n2 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });
const minus = (v: number) => v < 0 ? '−' : '';

/** ₹16.21 L or ₹86,790: short enough to read at a glance. */
const two = (v: number) => v.toFixed(2).replace(/\.00$/, '');
export function money(v: number | null | undefined): string {
  if (v === null || v === undefined || isNaN(v)) return '–';
  const a = Math.abs(v);       // the limits sit where rounding would otherwise show 100 L or 1,00,000
  return minus(Math.round(v)) + '₹' + (a >= 9999500 ? two(a / 1e7) + ' Cr' : a >= 99999.5 ? two(a / 1e5) + ' L' : n0.format(a));
}
/** Every rupee, in Indian grouping. */
export const rupees = (v: number | null | undefined) => v === null || v === undefined || isNaN(v) ? '–' : minus(Math.round(v)) + '₹' + n0.format(Math.abs(v));
export const pct = (v: number | null | undefined, d = 1) => v === null || v === undefined || isNaN(v) ? '–' : minus(+v.toFixed(d)) + Math.abs(v).toFixed(d) + '%';
/** made 7.7% a year, or lost 0.5% a year. */
export const made = (v: number) => `${v < 0 ? 'lost' : 'made'} ${pct(Math.abs(v))} a year`;
export const num = (v: number | null | undefined, d = 2) => v === null || v === undefined ? '–' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: d }).format(v);
export const price = (v: number | null | undefined, cur = 'INR') => v === null || v === undefined ? '–' : (cur === 'USD' ? '$' : '₹') + n2.format(v);

const at = (iso: string) => new Date(iso.length === 10 ? iso + 'T00:00:00' : iso);
/** 5 Jan, or 5 Jan 2025 when it isn't this year. */
export function day(iso: string | null | undefined): string {
  if (!iso) return '–';
  const d = at(iso), here = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString('en-IN', here ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', year: 'numeric' });
}
export const month = (iso: string) => at(iso).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });
export const clock = (iso: string | null | undefined) => {
  if (!iso) return 'never';
  const d = at(iso), same = d.toDateString() === new Date().toDateString();
  return same ? d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' }) : day(iso);
};
export function today(): string { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }
/** Server sentences in the app's own style: dates as people say them, no dots between facts. */
export const plain = (s: string | null | undefined) => (s ?? '').replace(/\b\d{4}-\d\d-\d\d\b/g, d => day(d)).replaceAll(' · ', ', ')
  .replace(/₹([\d.]+)K\b/g, (_, n) => rupees(+n * 1000));
export const some = (n: number, one: string, many = one + 's') => `${num(n)} ${n === 1 ? one : many}`;

const TYPE: Record<string, string> = { BUY: 'Bought', SELL: 'Sold', DIVIDEND: 'Dividend', INTEREST: 'Interest', REPAYMENT: 'Repayment', MATURITY: 'Matured', FX_IN: 'Sent to US account',
  FX_OUT: 'Back from US account', CREDIT: 'Interest added', BONUS: 'Bonus shares', SPLIT: 'Split' };
const KIND: Record<string, string> = { buyback: 'Buyback', redemption: 'Repaid at maturity', demerger: 'Demerger', merger: 'Merger', transfer: 'Moved in the family' };
export function did(t: { type: string; kind?: string | null; asset_class?: string }): string {
  if (t.kind) return KIND[t.kind] ?? t.kind;
  if (t.type === 'BUY' && t.asset_class === 'epf') return 'Contribution';
  if (t.type === 'BUY' && t.asset_class === 'p2p') return 'Lent';
  if (t.type === 'BUY' && t.asset_class === 'fixed_deposit') return 'Deposited';
  if (t.type === 'SELL' && t.asset_class === 'epf') return 'Withdrawn';
  return TYPE[t.type] ?? t.type;
}

/** The line under a holding's name: how much of it there is. */
export function holds(p: Position): string {
  if (p.status === 'wallet') return 'Waiting to be lent';
  if (p.asset_class === 'cash') return `$${num(p.balance_usd ?? 0)} to invest`;
  if (p.asset_class === 'p2p') {
    if (!p.is_open) return 'Repaid';
    if (p.status === 'defaulted') return 'Defaulted';
    return p.overdue_days ? `${some(p.overdue_days, 'day')} late` : p.emis_total ? `${p.emis_paid} of ${p.emis_total} EMIs, next ${day(p.next_due)}` : 'Being repaid';
  }
  if (p.asset_class === 'fixed_deposit') return !p.is_open ? 'Closed' : p.maturity_date ? `${num(p.rate)}% until ${day(p.maturity_date)}` : `${num(p.rate)}%`;
  if (p.asset_class === 'epf') return `${rupees(p.invested)} paid in`;
  const unit = p.asset_class === 'equity' ? 'share' : p.category?.toLowerCase() === 'physical' ? 'gram' : 'unit';
  return p.is_open ? some(p.quantity ?? 0, unit) : 'Sold';
}
/** The figure beside the value: growth on cost for things with a price, yearly return for the rest. */
export function grew(p: Position): { text: string; bad: boolean } {
  if (p.status === 'wallet' || p.asset_class === 'cash') return { text: '', bad: false };
  if (!p.is_open) return { text: `${money(p.total_return)} gain`.replace(/^−(.*) gain$/, '$1 loss'), bad: p.total_return < 0 };
  const market = ['equity', 'mutual_fund', 'commodity', 'nps'].includes(p.asset_class);
  if (market && !p.has_price) return { text: 'no price', bad: true };
  const v = market ? p.unrealized_pct : p.xirr;
  return { text: v === null ? '' : pct(v) + (market ? '' : ' a year'), bad: (v ?? 0) < 0 };
}
