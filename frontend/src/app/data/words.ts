import { GroupKey, Position } from './types';

/** The seven groups; the colour is the group's everywhere. */
export const GROUPS: Record<GroupKey, { name: string; color: string }> = {
  epf: { name: 'EPF', color: '#8fb9d6' },
  mutual_funds: { name: 'Mutual funds', color: '#7fc4bd' },
  equity_india: { name: 'India stocks', color: '#e3b77f' },
  others: { name: 'FDs & NPS', color: '#b3a8d4' },
  equity_global: { name: 'Global stocks', color: '#a5c98f' },
  commodities: { name: 'Gold & silver', color: '#e0d08d' },
  p2p: { name: 'P2P', color: '#d99a9a' },
};
/** One group's colour stepped darker, for the holdings inside it, largest first. */
export const shade = (color: string, i: number, n: number) => n < 2 ? color : `color-mix(in oklab, ${color}, #1b1e22 ${Math.round((i / (n - 1)) * 52)}%)`;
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

export const unit = (p: Position) => p.asset_class === 'equity' ? 'share' : p.category?.toLowerCase() === 'physical' ? 'gram' : 'unit';
/** The line under a holding's name: how much of it there is. */
export function holds(p: Position): string {
  if (p.status === 'wallet') return 'Waiting to be lent';
  if (p.asset_class === 'cash') return `$${num(p.balance_usd ?? 0)} to invest`;
  if (p.asset_class === 'p2p') {
    if (!p.is_open) return 'Repaid';
    if (p.status === 'defaulted') return 'Defaulted';
    if (p.overdue_days) return `Late since ${day(p.next_due ?? p.maturity_date)}`;
    return p.emis_total ? `${p.emis_paid} of ${p.emis_total} EMIs${p.next_due ? `, ${p.next_due < today() ? 'due' : 'next'} ${day(p.next_due)}` : ''}` : 'Being repaid';
  }
  if (p.asset_class === 'fixed_deposit') return !p.is_open ? 'Closed' : p.maturity_date ? `${num(p.rate)}% until ${day(p.maturity_date)}` : `${num(p.rate)}%`;
  if (p.asset_class === 'epf') return `${rupees(p.invested)} paid in`;
  return p.is_open ? some(p.quantity ?? 0, unit(p)) : 'Sold';
}
/** The gain or loss under a holding's value, in rupees, so a group's rows add up to the figure at its top. */
export function grew(p: Position): { text: string; bad: boolean } {
  if (p.is_open && ['equity', 'mutual_fund', 'commodity', 'nps'].includes(p.asset_class) && !p.has_price) return { text: 'no price yet', bad: true };
  const v = Math.round(p.total_return);
  if (!v) return { text: p.status === 'wallet' || p.asset_class === 'cash' ? '' : 'no gain yet', bad: false };
  return { text: `${money(Math.abs(v))} ${v < 0 ? 'loss' : 'gain'}`, bad: v < 0 };
}
