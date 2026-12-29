import { ChangeDetectionStrategy, Component, HostListener, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Expected, GroupKey, Position } from '../data/types';
import { GROUPS, day, folio, grew, group, hidden, holds, money, monthsSince, num, pct, plain, some } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type SortKey = 'value' | 'name' | 'invested' | 'gain' | 'xirr' | 'day';
/** One group's part of the table: its heading's figures and the rows under it. */
interface Section { key: GroupKey; name: string; color: string; rows: Position[]; share: number | null; put: number | null; /** put in is after money that came back, so it is less than the rows add up to */ net: boolean; value: number; gain: number; day: number; xirr: number | null; open: boolean; }
/** A group with more rows than this starts folded, so forty small loans don't bury the rest. */
const LONG = 10;

/** RELIANCE.NS → RELIANCE; EMBASSY-RR → EMBASSY. */
const ticker = (sym: string) => sym.split('.')[0].replace(/-(RR|IV|BE|BZ|SM|ST)$/, '');
/** "HDFC Bank FD" → "HDFC Bank"; a name with no such suffix tells us nothing about the bank. */
const bankOf = (name: string) => { const b = name.replace(/\s*(fixed deposit|fd)\s*$/i, '').trim(); return b && b !== name ? b : null; };
const tier = (c: string) => /^tier/i.test(c) ? c : `Tier ${c}`;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Everything held, split by group with a total for each: pick one group, search, sort by any column, open a row for its story. */
@Component({
  selector: 'page-holdings',
  standalone: true,
  imports: [RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <section class="panel">
      <div class="tiles">
        <div class="tile"><span class="label">Worth now</span><span class="value">{{ money(total().value) }}</span><span class="sub">{{ tally(open()) }}</span></div>
        <div class="tile"><span class="label">Put in</span><span class="value">{{ money(total().invested) }}</span><span class="sub">less what you took back out</span></div>
        <div class="tile"><span class="label">Gain</span><span class="value" [class.bad]="total().gain < 0">{{ money(total().gain) }}</span><span class="sub" [class.bad]="total().gain < 0">{{ pct(total().invested ? total().gain / total().invested * 100 : null) }} on what was put in</span></div>
        <div class="tile"><span class="label">Today</span><span class="value" [class.bad]="total().day < 0" [class.good]="total().day > 0">{{ money(total().day) }}</span><span class="sub">since the last close</span></div>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head">
        <div><span class="eyebrow">Holdings</span><h2>{{ heading() }}</h2></div>
        <div class="tools">
          <label class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" placeholder="Find by name, folio or goal" [value]="q()" (input)="q.set($any($event.target).value)" aria-label="Find a holding by name, folio, ticker, platform, category or goal" /></label>
          @if (auth.canWrite()) {
            @if (corp().length) { <button class="btn sm" (click)="modal.set('corp')">Corporate actions · {{ corp().length }}</button> }
            @if (dups()?.count) { <button class="btn sm" (click)="modal.set('dups')">Duplicates · {{ dups()!.count }}</button> }
            <a class="btn sm" routerLink="/import"><app-icon name="plus" [size]="14" />Add a holding</a>
          }
        </div>
      </div>
      <div class="filters">
        <div class="seg tabs" role="group" aria-label="Group to show">
          <button [class.on]="!only()" [attr.aria-pressed]="!only()" (click)="pick(null)">All</button>
          @for (g of groupsHeld(); track g.key) { <button [class.on]="only() === g.key" [attr.aria-pressed]="only() === g.key" (click)="pick(g.key)"><i class="dot" [style.background]="g.color"></i>{{ g.name }} <small>{{ g.count }}</small></button> }
        </div>
        <div class="more">
          @if (!only()) { <button class="txt" (click)="flat.set(!flat())">{{ flat() ? 'Split by group' : 'Show as one list' }}</button> }
          @if (goalNames().length) {
            <select class="in by" aria-label="Show the holdings for one goal" (change)="goal.set($any($event.target).value || null)">
              <option value="" [selected]="!goal()">Every goal</option>
              @for (n of goalNames(); track n) { <option [value]="n" [selected]="goal() === n">{{ n }}</option> }
            </select>
          }
        </div>
      </div>
      <div class="table-wrap">
        <table class="grid" [class.split]="split()">
          <thead><tr>
            <th class="nm"><button (click)="sortBy('name')">Holding @if (sort() === 'name') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r hide-sm">Units</th>
            <th class="r hide-sm"><button (click)="sortBy('invested')">Put in @if (sort() === 'invested') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r"><button (click)="sortBy('value')">Worth @if (sort() === 'value') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r hide-sm"><button (click)="sortBy('gain')">Gain @if (sort() === 'gain') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r hide-sm"><button (click)="sortBy('day')">Today @if (sort() === 'day') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r"><button (click)="sortBy('xirr')">A year @if (sort() === 'xirr') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
          </tr></thead>
          @for (s of sections(); track s.key) {
          <tbody>
            @if (split()) {
              <tr class="grp">
                <th scope="rowgroup" class="nm"><button (click)="toggle(s)" [attr.aria-expanded]="s.open"><app-icon [name]="s.open ? 'chevronDown' : 'chevronRight'" [size]="16" /><i class="dot" [style.background]="s.color"></i><span><b>{{ s.name }}</b><small>{{ tally(s.rows) }}@if (s.share !== null) { <span class="hide-sm"> · {{ num(s.share, s.share < 1 ? 1 : 0) }}% of all</span> }</small></span></button></th>
                <td class="r hide-sm"></td>
                <td class="r hide-sm">{{ s.put === null ? '–' : money(s.put) }}@if (s.net) { <small title="What you put in, less what has already come back to you. The rows below show the full amount put in.">less money back</small> }</td>
                <td class="r"><b>{{ money(s.value) }}</b><small class="only-sm" [class.bad]="s.gain < -0.5">{{ signed(s.gain) }}</small></td>
                <td class="r hide-sm" [class.bad]="s.gain < -0.5">{{ money(s.gain) }}@if (s.put) { <small>{{ pct(s.gain / s.put * 100) }}</small> }</td>
                <td class="r hide-sm" [class.bad]="s.day < 0" [class.good]="s.day > 0">{{ s.day ? money(s.day) : '–' }}</td>
                <td class="r" [class.bad]="(s.xirr ?? 0) < 0">{{ pct(s.xirr) }}</td>
              </tr>
            }
            @if (s.open) { @for (p of s.rows; track p.id) {
              <tr>
                <td class="nm"><a class="name" [routerLink]="p.id > 0 ? ['/h', p.id] : null"><i class="dot" [style.background]="group(p.group).color"></i>
                  <span><b>{{ p.name }}</b><small>{{ line(p) }}@if (goals(p).length) { <span class="for" [title]="goalTitle(p)"> · for {{ goalText(p) }}</span> }</small>
                    @if (locked(p); as l) { <small class="lock"><app-icon name="lock" [size]="11" /> {{ l }}</small> }
                  </span></a></td>
                <td class="r hide-sm">{{ p.quantity !== null && !isCash(p) ? num(p.quantity, 3) : '–' }}@if (p.price !== null && p.quantity && !isCash(p)) { <small>at {{ num(p.price, 2) }}</small> }</td>
                <td class="r hide-sm">{{ isCash(p) ? '–' : money(p.invested) }}</td>
                <td class="r"><b>{{ money(p.value) }}</b>
                  <small class="only-sm" [class.bad]="p.total_return < -0.5">{{ signed(p.total_return) }}</small></td>
                <td class="r hide-sm" [class.bad]="p.total_return < -0.5">{{ money(p.total_return) }}
                  @if (p.invested && !isCash(p)) { <small>{{ pct(p.total_return / p.invested * 100) }}@if (short(p); as m) { <span class="abs" [title]="'Absolute return over ' + some(m, 'month') + ', not a yearly rate. The A year column has the yearly rate.'"> abs · {{ m }} mo</span> }</small> }</td>
                <td class="r hide-sm" [class.bad]="p.day_change < 0" [class.good]="p.day_change > 0">{{ p.day_change ? money(p.day_change) : '–' }}@if (p.has_price && p.day_change) { <small>{{ plus(p.day_change) }}{{ pct(dayPct(p), 2) }}</small> }</td>
                <td class="r" [class.bad]="(p.xirr ?? 0) < 0">{{ pct(p.xirr) }}</td>
              </tr>
            } }
          </tbody>
          } @empty { <tbody><tr><td colspan="7"><p class="empty">{{ filtered() ? 'Nothing matches that.' : 'Nothing held here yet.' }}</p></td></tr></tbody> }
          @if (shown().length > 1) {
            <tfoot><tr><td>{{ tally(shown()) }}</td><td class="hide-sm"></td><td class="r hide-sm">{{ filtered() && !shown().some(isCash) ? money(sum().invested) : '' }}</td><td class="r">{{ money(sum().value) }}</td><td class="r hide-sm" [class.bad]="sum().gain < 0">{{ money(sum().gain) }}</td><td class="r hide-sm">{{ money(sum().day) }}</td><td></td></tr></tfoot>
          }
        </table>
      </div>
      @if (past().length) {
        <button class="txt" (click)="old.set(!old())" [attr.aria-expanded]="old()">{{ old() ? 'Hide' : 'Show' }} {{ some(past().length, 'past holding') }}</button>
        @if (old()) { <div class="rows">@for (p of past(); track p.id) { <a [routerLink]="['/h', p.id]"><i class="t" [style.background]="group(p.group).color"></i><span class="l"><b>{{ p.name }}</b><small>{{ group(p.group).name }} · {{ holds(p) }}</small></span><span class="r"><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></a> }</div> }
      }
    </section>
  </div>

  <!-- splits, bonuses and dividends the exchange recorded that the book does not yet have -->
  @if (modal() === 'corp') {
    <div class="scrim" (click)="away($event)">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="corp-h">
        <div class="modal-head"><div><span class="eyebrow">Corporate actions</span><h2 id="corp-h">{{ corp().length ? some(corp().length, 'thing') + ' to decide' : 'Nothing to decide' }}</h2></div>
          <button class="btn icon line" aria-label="Close" (click)="modal.set(null)"><app-icon name="close" [size]="18" /></button></div>
        @if (corp().length) {
          <p class="lead">The exchange recorded these for shares you hold. Confirm what happened and it goes into your book; say it didn't and the app stops asking.</p>
          <div class="rows decide">
            @for (e of corp(); track e.id) {
              <div><span class="l"><b>{{ e.name }}</b><small>{{ about(e) }}</small></span>
                @if ((e.choices?.length ?? 0) > 1) { <select class="in kind" [attr.aria-label]="'What ' + e.name + ' did'" (change)="choose(e.id, $any($event.target).value)">@for (c of e.choices; track c.type) { <option [value]="c.type" [selected]="(types()[e.id] ?? e.type) === c.type">{{ c.text }}</option> }</select> }
                <span class="acts"><button class="btn sm main" [disabled]="acting() !== null" (click)="decide(e, true)">{{ acting() === e.id ? 'Saving…' : 'Confirm' }}</button><button class="btn sm line" [disabled]="acting() !== null" (click)="decide(e, false)">Didn't happen</button></span></div>
            }
          </div>
        } @else { <p class="lead">Nothing to decide. Every split, bonus and dividend the exchange recorded is already in your book.</p> }
        @if (problem(); as x) { <div class="notice bad"><app-icon name="alert" [size]="16" /><span>{{ x }}</span></div> }
        <div class="modal-foot"><button class="btn" (click)="modal.set(null)">Close</button></div>
      </div>
    </div>
  }

  <!-- entries that look typed or imported twice -->
  @if (modal() === 'dups') {
    <div class="scrim" (click)="away($event)">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="dups-h">
        <div class="modal-head"><div><span class="eyebrow">Duplicates</span><h2 id="dups-h">{{ dups()?.items?.length ? some(dups()!.items.length, 'likely duplicate') : 'Nothing to review' }}</h2></div>
          <button class="btn icon line" aria-label="Close" (click)="modal.set(null)"><app-icon name="close" [size]="18" /></button></div>
        <p class="lead">A likely duplicate is the same holding, date, type, amount and units entered twice, as when a statement is imported again or a typed entry is also brought in by an import. Counted twice, it inflates what you put in. Open the holding to delete the extra one.</p>
        @if (dups()?.items?.length) {
          <div class="rows">@for (i of dups()!.items; track $index) { <a [routerLink]="['/h', i.instrument_id]" (click)="modal.set(null)"><span class="l"><b>{{ i.name }}</b><small>{{ plain(i.detail) }}</small></span><span class="r"><app-icon name="chevronRight" [size]="16" /></span></a> }</div>
          @if ((dups()!.count ?? 0) > dups()!.items.length) { <p class="note">Showing {{ dups()!.items.length }} of {{ dups()!.count }}.</p> }
        } @else { <p class="ok"><app-icon name="check" [size]="16" /> No likely duplicates found.</p> }
        <div class="modal-foot"><button class="btn" (click)="modal.set(null)">Close</button></div>
      </div>
    </div>
  }`,
  styles: [`
    .tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
    .find { position: relative; display: flex; align-items: center; flex: none; width: min(260px, 100%); color: var(--muted); }
    .find app-icon { position: absolute; left: 12px; } .find .in { padding-left: 36px; min-height: 42px; font-size: 15px; }
    .tools .btn.sm { min-height: 42px; white-space: nowrap; }
    .filters { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
    .by { width: auto; min-width: 150px; min-height: 42px; font-size: 15px; } .more { display: flex; align-items: center; gap: 14px; margin-left: auto; }
    .seg.tabs { max-width: 100%; overflow-x: auto; scrollbar-width: none; } .seg.tabs button { display: inline-flex; align-items: center; gap: 7px; flex: none; } .seg.tabs .on { background: color-mix(in oklab, var(--accent) 22%, var(--glass)); } .seg.tabs small { color: var(--muted); font-size: inherit; font-weight: 500; }
    table.grid tr.grp > * { background: color-mix(in oklab, var(--accent) 8%, transparent); border-bottom: 1px solid var(--line); font-weight: 600; } table.grid tr.grp th { padding: 4px 10px; letter-spacing: 0; text-transform: none; white-space: normal; font-size: 15px; color: var(--text); }
    table.split tbody tr:not(.grp) .name { padding-left: 26px; }
    tr.grp button { width: 100%; min-height: 48px; gap: 10px; text-align: left; } tr.grp button > span { display: grid; min-width: 0; } tr.grp button b { font-weight: 700; } tr.grp button small { font-size: 14px; font-weight: 500; color: var(--muted); } tr.grp td small { font-weight: 500; }
    table.grid td.nm, table.grid th.nm { width: 100%; max-width: 0; }
    .name { display: flex; align-items: center; gap: 10px; min-height: 44px; } .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .for { color: var(--accent); } .name .lock { display: inline-flex; align-items: center; gap: 4px; color: var(--muted); } .only-sm { display: none; }
    .abs { color: var(--muted); font-weight: 500; cursor: help; }
    .empty { padding: 20px 0; text-align: center; }
    .decide > div { flex-wrap: wrap; } .decide .l { flex: 1 1 200px; } .decide .kind { width: auto; min-width: 150px; } .acts { display: inline-flex; gap: 8px; flex: none; }
    .ok { display: flex; align-items: center; gap: 8px; color: var(--good); font-weight: 600; margin: 8px 0; }
    .notice.bad { margin-top: 12px; }
    @media (max-width: 640px) { .hide-sm { display: none; } table.split tbody tr:not(.grp) .name { padding-left: 0; } table.grid tr.grp th { padding: 4px 6px; } tr.grp button { gap: 8px; } table.grid td small.only-sm { display: block; } td:first-child { min-width: 150px; } table.grid th, table.grid td { padding-left: 6px; padding-right: 6px; } td small.good, td small.bad { font-size: 14px; } .panel-head { flex-direction: column; align-items: stretch; } .tools { justify-content: flex-start; gap: 6px; } .tools .btn.sm { flex: 1 1 auto; padding: 0 10px; } .find { width: 100%; }
      .tools .btn.sm, .find .in, .by { min-height: 44px; } .more { width: 100%; justify-content: space-between; } .more .txt { min-height: 44px; } .more .by { flex: 1; min-width: 0; max-width: 200px; } .seg.tabs { width: 100%; } .seg.tabs button { min-height: 44px; padding: 0 12px; } .acts .btn.sm { min-height: 44px; } }
  `],
})
export class HoldingsComponent {
  private data = inject(Data);
  private api = inject(Api);
  auth = inject(AuthService);
  money = money; pct = pct; num = num; some = some; holds = holds; grew = grew; group = group; plain = plain;
  q = signal('');
  only = signal<GroupKey | null>(null);
  goal = signal<string | null>(null);
  flat = signal(false);
  private flips = signal<Partial<Record<GroupKey, boolean>>>({});
  sort = signal<SortKey>('value');
  desc = signal(true);
  old = signal(false);
  modal = signal<'corp' | 'dups' | null>(null);
  types = signal<Record<string, string>>({});
  acting = signal<string | null>(null);
  problem = signal<string | null>(null);

  /** Everything open, money waiting in a US account or a P2P wallet included, so this page adds up to the Dashboard. */
  open = computed(() => this.data.positions().filter(p => p.is_open && (!this.isCash(p) || p.value > 0.5)));
  isCash = (p: Position) => p.asset_class === 'cash' || p.status === 'wallet';
  /** "13 holdings and 1 wallet": money waiting is counted apart from what is held. */
  tally = (ps: Position[]) => { const c = ps.filter(this.isCash).length, h = ps.length - c; return [(h || !c) && some(h, 'holding'), c && some(c, 'wallet')].filter(Boolean).join(' and '); };
  past = computed(() => this.data.positions().filter(p => !p.is_open && p.id > 0).sort((a, b) => b.value - a.value));
  /** The rows of the group picked, or of every group. */
  inGroup = computed(() => { const k = this.only(); return k ? this.open().filter(p => p.group === k) : this.open(); });
  /** The groups with anything in them, largest first; each counts its holdings, not its wallet. */
  groupsHeld = computed(() => (Object.keys(GROUPS) as GroupKey[]).map(k => { const ps = this.open().filter(p => p.group === k); return { key: k, ...GROUPS[k], count: ps.filter(p => !this.isCash(p)).length || ps.length, value: this.add(ps).value }; }).filter(g => g.count).sort((a, b) => b.value - a.value));
  private narrowed = computed(() => !!(this.q().trim() || this.goal()));
  filtered = computed(() => this.narrowed() || !!this.only());
  heading = computed(() => [this.only() ? GROUPS[this.only()!].name : this.goal() ? '' : 'All holdings', this.goal() && 'for ' + this.goal()].filter(Boolean).join(' ').replace(/^f/, 'F'));
  shown = computed(() => {
    const q = this.q().trim().toLowerCase(), s = this.sort(), d = this.desc() ? -1 : 1, n = this.goal();
    const key = (p: Position): number | string => s === 'name' ? p.name.toLowerCase() : s === 'invested' ? p.invested : s === 'gain' ? p.total_return : s === 'xirr' ? (p.xirr ?? -Infinity) : s === 'day' ? p.day_change : p.value;
    const hit = (p: Position) => { const names = this.goals(p).map(g => g.name); return [p.name, p.symbol, folio(p.notes), p.platform, p.category, ...names].some(x => (x ?? '').toLowerCase().includes(q)); };
    return this.inGroup().filter(p => (!n || this.goals(p).some(g => g.name === n)) && (!q || hit(p)))
      .sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * d; });
  });
  private add = (ps: Position[]) => ps.reduce((t, p) => ({ value: t.value + p.value, invested: t.invested + p.invested, gain: t.gain + p.total_return, day: t.day + p.day_change }), { value: 0, invested: 0, gain: 0, day: 0 });
  /** The book's own totals, the same ones the Dashboard shows; the rows are added up only until those arrive. */
  total = computed(() => { const t = this.data.overview()?.totals; return t ? { value: t.value, invested: t.put_in, gain: t.gain, day: t.day_change ?? 0 } : this.add(this.open()); });
  sum = computed(() => this.add(this.shown()));

  /** Headings are drawn when several groups are on the page and the owner hasn't asked for one plain list. */
  split = computed(() => !this.only() && !this.flat());
  /** The rows under their groups. A whole group shows the Dashboard's figures for it; a searched one adds up what is left. */
  sections = computed((): Section[] => {
    const rows = this.shown();
    if (!rows.length) return [];
    if (!this.split()) return [{ key: 'others', name: '', color: '', rows, share: null, put: null, net: false, value: 0, gain: 0, day: 0, xirr: null, open: true }];
    const whole = !this.narrowed(), book = this.data.overview()?.groups ?? [], flips = this.flips();
    return this.groupsHeld().map(g => {
      const mine = rows.filter(p => p.group === g.key), t = this.add(mine), b = whole ? book.find(x => x.key === g.key) : undefined;
      return { key: g.key, name: g.name, color: g.color, rows: mine, share: b?.pct ?? null, put: b ? b.put_in : mine.some(this.isCash) ? null : t.invested, net: !!b && !mine.some(this.isCash) && t.invested - b.put_in > 1, value: b?.value ?? t.value, gain: b?.gain ?? t.gain, day: b?.day_change ?? t.day,
        xirr: b?.xirr ?? null, open: !whole || (flips[g.key] ?? mine.length <= LONG) };
    }).filter(s => s.rows.length);
  });
  toggle(s: Section) { this.flips.update(f => ({ ...f, [s.key]: !s.open })); }

  /** Splits, bonuses and dividends still waiting for a yes or no. */
  corp = computed(() => { const e = this.data.expected(); return [...e.due, ...e.coming].filter(x => x.kind === 'split' || x.kind === 'dividend'); });
  dups = computed(() => this.data.more()?.checks.find(c => c.id === 'duplicates') ?? null);

  sortBy(k: SortKey) { if (this.sort() === k) this.desc.set(!this.desc()); else { this.sort.set(k); this.desc.set(k !== 'name'); } }
  pick(k: GroupKey | null) { this.only.set(k); if (this.goal() && !this.goalNames().includes(this.goal()!)) this.goal.set(null); }
  goalNames = computed(() => [...new Set(this.inGroup().flatMap(p => this.goals(p).map(g => g.name)))].sort());
  /** The owner, named only when it is somebody else. */
  who(owner: string) { return owner.toLowerCase() !== this.auth.user()?.email.toLowerCase() && this.auth.canSwitch() && !this.auth.member() && this.auth.members().length > 1 ? `, ${this.auth.nameOf(owner)}` : ''; }

  /** +₹1.2 L or −₹381: the sign both ways, unless amounts are hidden. */
  plus = (v: number) => v > 0 && !hidden() ? '+' : '';
  signed = (v: number) => this.plus(v) + money(v);
  dayPct = (p: Position) => p.value - p.day_change ? p.day_change / (p.value - p.day_change) * 100 : null;
  /** Months held when under a year, so the gain % can be flagged as absolute rather than yearly. */
  short(p: Position): number | null { const m = monthsSince(p.first_date); return m !== null && m < 12 ? m : null; }

  /** Which goals each holding is promised to, and how much of it: from the goal rows' holding maps. */
  private goalMap = computed(() => {
    const m = new Map<number, { name: string; pct: number }[]>();
    for (const g of this.data.more()?.goals ?? []) for (const h of g.holdings ?? []) m.set(h.instrument_id, [...(m.get(h.instrument_id) ?? []), { name: g.name, pct: h.pct }]);
    return m;
  });
  goals = (p: Position) => this.goalMap().get(p.id) ?? [];
  goalText = (p: Position) => this.goals(p).map(g => g.pct >= 99.995 ? g.name : `${g.name} ${num(g.pct, 1)}%`).join(', ');
  goalTitle = (p: Position) => 'Promised to ' + this.goals(p).map(g => `${g.name} ${num(g.pct, 1)}%`).join(', ');
  locked(p: Position): string | null { const e = p.elss; return e && e.locked_qty > 0 ? `${num(e.locked_qty, 2)} locked${e.next_unlock ? ' until ' + day(e.next_unlock) : ''}` : null; }

  /** The line under the name: where it is held and the reference that finds it there, from what the import stored. */
  line(p: Position): string {
    const parts: (string | null | undefined | false)[] = [];
    switch (p.asset_class) {
      case 'mutual_fund': { const f = folio(p.notes); parts.push(f && `Folio ${f}`, p.platform); parts.push(p.category ? `${p.category} fund` : !f && !p.platform && 'Mutual fund'); break; }
      case 'cash': parts.push(holds(p), p.platform); break;
      case 'equity': { const s = p.symbol && ticker(p.symbol); parts.push(p.platform, s || p.market || (!p.platform && group(p.group).name)); break; }
      case 'commodity': { const s = p.symbol && ticker(p.symbol); if (s) parts.push(p.platform, s); else parts.push(p.category ? cap(p.category) : group(p.group).name, p.platform, holds(p)); break; }
      case 'epf': parts.push(p.category?.toLowerCase() === 'ppf' ? 'PPF' : 'EPF', p.platform); break;
      case 'nps': parts.push('NPS', p.platform, p.category && tier(p.category)); break;
      case 'fixed_deposit': parts.push('FD', p.platform || bankOf(p.name), holds(p)); break;
      case 'p2p': parts.push(p.platform, p.ref2, holds(p)); break;
      default: parts.push(group(p.group).name, holds(p));
    }
    return parts.filter(Boolean).join(' · ') + this.who(p.owner);
  }

  about(e: Expected): string {
    if (e.kind === 'split') { const what = e.choices?.length === 1 ? e.choices[0].text : e.choices?.map(c => c.text).join(' or ') || (e.type === 'BONUS' ? 'Bonus shares' : 'Split'); return `${what} · ${day(e.date)}${e.before && e.after ? ` · ${num(e.before, 3)} became ${num(e.after, 3)}` : ''}`; }
    return `Dividend of about ${money(e.amount)}${e.amount_fc ? ', in $ after US tax' : ''} · ${day(e.date)}`;
  }
  choose(id: string, type: string) { this.types.update(t => ({ ...t, [id]: type })); }
  /** Yes writes the entry; no tells the server not to ask again. Either way the row leaves the list at once. */
  async decide(e: Expected, yes: boolean) {
    this.acting.set(e.id); this.problem.set(null);
    try {
      if (yes) await this.api.post('/smart/expected/confirm', { ids: [e.id], types: e.kind === 'split' ? { [e.id]: this.types()[e.id] ?? e.type } : {} });
      else await this.api.post('/smart/expected/skip', { ids: [e.id] });
      this.data.dropExpected([e.id]);
      this.data.saved();
    } catch (x) { this.problem.set(plain(reason(x))); }
    finally { this.acting.set(null); }
  }
  away(ev: Event) { if (ev.target === ev.currentTarget) this.modal.set(null); }
  @HostListener('document:keydown.escape') esc() { if (this.modal()) this.modal.set(null); }
}
