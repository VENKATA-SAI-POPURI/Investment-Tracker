/** The places in the app: Dashboard on top, three groups that open and close, and three single places below them; four
 *  of them are on the phone's bottom bar too. One list, so labels, paths and icons never drift between the sidebar, the
 *  drawer and the bottom bar. */
export interface NavItem { path: string; label: string; icon: string; /** path prefixes that count as this place */ match?: string[]; /** needs an account that can write */ write?: boolean; }
export interface NavGroup { label: string; icon: string; items: NavItem[]; }
/** One row of the menu: a place, or a group of places. `rule` draws a line above it. */
export interface NavRow { place?: NavItem; group?: NavGroup; rule?: boolean; }

export const NAV: NavRow[] = [
  { place: { path: '/', label: 'Dashboard', icon: 'dashboard', match: ['/'] } },
  { group: { label: 'Portfolio', icon: 'wallet', items: [
    { path: '/holdings', label: 'Holdings', icon: 'holdings', match: ['/holdings', '/g/', '/h/'] },
    { path: '/transactions', label: 'Transactions', icon: 'transactions', match: ['/transactions', '/history'] },
    { path: '/sips', label: 'SIPs', icon: 'sips' },
    { path: '/assets', label: 'Assets & loans', icon: 'assets', match: ['/assets', '/own'] },
    { path: '/insurance', label: 'Insurance', icon: 'shield' },
    { path: '/import', label: 'Import', icon: 'import', match: ['/import', '/add'], write: true },
  ] } },
  { group: { label: 'Planning', icon: 'goals', items: [
    { path: '/goals', label: 'Goals', icon: 'goals' },
    { path: '/buckets', label: 'Buckets', icon: 'buckets' },
    { path: '/rebalance', label: 'Rebalance', icon: 'rebalance' },
  ] } },
  { group: { label: 'Tax & risk', icon: 'risk', items: [
    { path: '/tax', label: 'Capital gains', icon: 'tax', match: ['/tax', '/review'] },
    { path: '/risk', label: 'Risk', icon: 'risk' },
  ] } },
  { place: { path: '/family', label: 'Family', icon: 'family' }, rule: true },
  { place: { path: '/settings', label: 'Settings', icon: 'settings' } },
  { place: { path: '/help', label: 'Help', icon: 'help' } },
];

/** The phone's bottom bar: the four most used places; the rest are behind the menu. */
export const BOTTOM = ['/', '/holdings', '/transactions', '/goals'];

export const ALL_ITEMS: NavItem[] = NAV.flatMap(r => r.group?.items ?? (r.place ? [r.place] : []));

/** Is `path` (no query or fragment) inside this place? */
export function active(item: NavItem, path: string): boolean {
  const ms = item.match ?? [item.path];
  return ms.some(m => m === '/' ? path === '/' : path === m || path.startsWith(m.endsWith('/') ? m : m + '/') || path === m.replace(/\/$/, ''));
}

export function titleOf(path: string): string {
  return ALL_ITEMS.find(i => active(i, path))?.label ?? 'Investments';
}
