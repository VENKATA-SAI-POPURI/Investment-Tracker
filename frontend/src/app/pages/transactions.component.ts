import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Cash, Position, Step, Txn } from '../data/types';
import { day, did, from, fyBounds, fyOf, group, money, num, plain, rupees, some } from '../data/words';
import { EntryFormComponent } from '../parts/entry-form.component';
import { IconComponent } from '../parts/icon.component';

/** Money put in and money that came back, as the server counts them (ledger.py TXN_OUT_TYPES / TXN_IN_TYPES). */
const OUT = ['BUY', 'FX_IN'];
const IN = ['SELL', 'DIVIDEND', 'INTEREST', 'REPAYMENT', 'MATURITY', 'FX_OUT'];
/** A demerger, merger or family transfer carries cost but moves no money. */
const MOVES = ['demerger', 'merger', 'transfer'];
const BUCKET: Record<string, string[]> = { mf: ['mutual_fund'], demat: ['equity', 'commodity'], other: ['p2p', 'fixed_deposit', 'epf', 'nps', 'cash'] };

type Bucket = 'all' | 'mf' | 'demat' | 'other';
type Dir = 'all' | 'in' | 'out' | 'other';
type SortKey = 'date' | 'name' | 'what' | 'units' | 'price' | 'amount';
const FIRST = 60, MORE = 100;

/** Every entry in the ledger: filter by date, kind and direction, sort any column, open a row for what it did and to correct it. */
@Component({
  selector: 'page-transactions',
  standalone: true,
  imports: [RouterLink, IconComponent, EntryFormComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <section class="panel">
      <div class="tiles">
        <div class="tile"><span class="label">Entries</span><span class="value">{{ num(found().length) }}</span><span class="sub">of {{ num(txns().length) }} in all</span></div>
        <div class="tile"><span class="label">Put in</span><span class="value">{{ money(sums().out) }}</span><span class="sub">buys, SIPs, deposits</span></div>
        <div class="tile"><span class="label">Taken out</span><span class="value">{{ money(sums().in) }}</span><span class="sub">sales, interest, repayments, maturities</span></div>
        <div class="tile"><span class="label">Net put in</span><span class="value" [class.good]="sums().net > 0" [class.bad]="sums().net < 0">{{ money(sums().net) }}</span><span class="sub">what went in less what came back; not a gain</span></div>
      </div>
    </section>

    <section class="panel">
      <div class="seg tabs top" role="group" aria-label="Show"><button [class.on]="tab() === 'entries'" [attr.aria-pressed]="tab() === 'entries'" (click)="tab.set('entries')">Entries</button><button [class.on]="tab() === 'cash'" [attr.aria-pressed]="tab() === 'cash'" (click)="tab.set('cash')">Cash in and out</button></div>

      @if (tab() === 'entries') {
        <div class="panel-head"><div><span class="eyebrow">Transactions</span><h2>{{ some(found().length, 'entry', 'entries') }}{{ order() }}</h2></div></div>
        <p class="lead">Every row comes from an import or something you typed. Correcting or deleting one recomputes the holding's units, cost and return from what remains.</p>

        @if (checks().length) {
          <div class="notice warn"><app-icon name="alert" [size]="18" /><details [open]="checks().length < 3"><summary>{{ num(checks().length) }} {{ checks().length === 1 ? 'thing looks' : 'things look' }} off</summary>
            @for (c of checks(); track c.id) { <div class="c"><b>{{ c.title }}</b><p>{{ plain(c.detail) }}</p>@for (i of c.items.slice(0, 4); track $index) { <a class="txt" [routerLink]="['/h', i.instrument_id]">{{ i.name }}: {{ plain(i.detail) }}</a> }<p>{{ plain(c.fix) }}</p></div> }</details></div>
        }

        <div class="filters">
          <div class="pair">
            <label class="field"><span>From</span><input class="in" type="date" [value]="fromDate()" [max]="toDate() || null" (input)="fromDate.set($any($event.target).value); reset()" /></label>
            <label class="field"><span>To</span><input class="in" type="date" [value]="toDate()" [min]="fromDate() || null" (input)="toDate.set($any($event.target).value); reset()" /></label>
          </div>
          <label class="field"><span>Holdings</span><select class="in" [value]="bucket()" (change)="bucket.set($any($event.target).value); reset()">
            <option value="all">All</option><option value="mf">Mutual funds</option><option value="demat">Demat</option><option value="other">Other</option></select></label>
          <label class="field"><span>Find</span><span class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" placeholder="Name, type, date, source or note" [value]="q()" (input)="q.set($any($event.target).value); reset()" /></span></label>
        </div>
        <div class="choices">
          <div class="seg" role="group" aria-label="Direction">
            <button [class.on]="dir() === 'all'" (click)="pickDir('all')">All</button><button [class.on]="dir() === 'in'" (click)="pickDir('in')">Money in</button>
            <button [class.on]="dir() === 'out'" (click)="pickDir('out')">Money out</button><button [class.on]="dir() === 'other'" (click)="pickDir('other')">Other</button>
          </div>
          @if (years().length) {
            <div class="pick fy" role="group" aria-label="Financial year">
              <button [class.on]="!fyOn()" [attr.aria-pressed]="!fyOn()" (click)="pickFy(null)">All time</button>
              @for (y of years(); track y) { <button [class.on]="fyOn() === y" [attr.aria-pressed]="fyOn() === y" (click)="pickFy(y)">{{ y.replace('FY', 'FY ') }}</button> }
            </div>
          }
        </div>

        <div class="table-wrap">
          <table class="grid">
            <thead><tr>
              <th class="hide-sm"><button (click)="sortBy('date')">Date @if (sort() === 'date') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              <th><button (click)="sortBy('name')">Holding @if (sort() === 'name') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              <th class="hide-sm"><button (click)="sortBy('what')">What @if (sort() === 'what') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              <th class="r hide-sm"><button (click)="sortBy('units')">Units @if (sort() === 'units') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              <th class="r hide-sm"><button (click)="sortBy('price')">Price @if (sort() === 'price') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              <th class="r"><button (click)="sortBy('amount')">Amount @if (sort() === 'amount') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
              @if (who()) { <th class="hide-sm">Who</th> }
            </tr></thead>
            <tbody>
              @for (t of shown(); track t.id) {
                <tr class="row" [class.on]="open() === t.id" (pointerdown)="ask(t.id)" (click)="toggle(t)">
                  <td class="d hide-sm">{{ day(t.date) }}</td>
                  <td><button class="name" (click)="$event.stopPropagation(); toggle(t)" [attr.aria-expanded]="open() === t.id"><i class="dot" [style.background]="group(pos(t)?.group).color"></i><span><b>{{ t.instrument_name }}</b><small><span class="sm-only kind" [class.accent]="sip(t)">{{ sip(t) ? 'SIP' : did(t) }}</span><span class="sm-only"> · {{ day(t.date) }} · </span>{{ group(pos(t)?.group).name }} · {{ from(t.source) }}@if (who()) { <span class="sm-only"> · {{ owner(t) }}</span> }</small></span></button></td>
                  <td class="hide-sm"><span class="chip" [class.accent]="sip(t)" [class.warn]="move(t)">{{ sip(t) ? 'SIP' : did(t) }}</span></td>
                  <td class="r hide-sm">{{ units(t) }}</td>
                  <td class="r hide-sm">{{ unitPrice(t) }}</td>
                  <td class="r"><b>{{ t.amount ? rupees(t.amount) : '–' }}</b></td>
                  @if (who()) { <td class="hide-sm">{{ owner(t) }}</td> }
                </tr>
                @if (open() === t.id) {
                  <tr class="x"><td [attr.colspan]="cols()">
                    <div class="in-e">
                      @if (editing()) { <entry-form [draft]="$any(t)" (closed)="editing.set(false); $event && open.set(null)" /> }
                      @else {
                        <h3>What this entry did</h3>
                        @if (t.tds) { <p class="tds">TDS {{ rupees(t.tds) }} was withheld; the amount is what you received, so the gross is {{ rupees(t.amount + t.tds) }}.</p> }
                        <ol>@for (s of steps(); track s.key) { <li><b>{{ s.title }}</b><p>{{ plain(s.text) }}</p>@if (s.formula) { <p class="f">{{ plain(s.formula) }}</p> }@for (x of s.items; track $index) { <p>{{ plain(x) }}</p> }</li> } @empty { <li>Working it out…</li> }</ol>
                        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
                        @if (auth.canWrite()) {
                          <div class="row2">
                            @if (!t.link) { <button class="btn line" (click)="editing.set(true)">Correct it</button> }
                            <button class="btn bad" (click)="remove(t)">{{ sure() ? (t.link ? 'Yes, undo the whole move' : 'Yes, delete it') : 'Delete' }}</button>
                            <a class="txt" [routerLink]="['/h', t.instrument_id]">Open the holding</a>
                          </div>
                        }
                      }
                    </div>
                  </td></tr>
                }
              } @empty { <tr><td [attr.colspan]="cols()"><p class="empty">{{ loaded() ? (txns().length ? 'Nothing matches that.' : 'No entries yet.') : 'Loading…' }}</p></td></tr> }
            </tbody>
            @if (found().length) {
              <tfoot><tr><td class="hide-sm"></td><td>{{ shown().length < found().length ? num(shown().length) + ' of ' + num(found().length) : num(found().length) }} shown</td><td class="lbl hide-sm">Net put in</td><td class="hide-sm"></td><td class="hide-sm"></td><td class="r" [class.bad]="sums().net < 0">{{ money(sums().net) }}</td>@if (who()) { <td class="hide-sm"></td> }</tr></tfoot>
            }
          </table>
        </div>
        @if (found().length > limit()) { <button class="btn line more" (click)="older()">Show older</button> }
        <p class="note">Price is amount ÷ units for each trade. Net put in is what went in less what came back over the rows shown; it is not a gain. Trades inside a US account are not counted again, because the money was counted when you sent it there. Your return is on Holdings and the tax on Capital gains.</p>
      } @else {
        <div class="panel-head"><div><span class="eyebrow">Cash</span><h2>{{ some(cash().length, 'movement') }}, newest first</h2></div></div>
        <p class="lead">Money you moved between your bank and your investments. The app writes most of these from your entries; add others under Import, "Fill in a form".</p>
        <div class="rows">@for (c of cash().slice(0, limit()); track c.id) {
          <div><span class="l"><b>{{ c.direction === 'in' ? 'Money in' : 'Money out' }}{{ c.account === 'p2p_escrow' ? ', P2P wallet' : '' }}</b><small>{{ day(c.date) }}{{ c.notes ? ', ' + plain(c.notes) : c.transaction_id ? ', from an entry' : '' }}</small></span><span class="r"><b>{{ money(c.amount) }}</b>@if (!c.transaction_id && auth.canWrite()) { <button class="txt" (click)="drop(c)">{{ sureCash() === c.id ? 'Yes, delete' : 'Delete' }}</button> }</span></div> } @empty { <p class="empty">{{ loaded() ? 'None yet.' : 'Loading…' }}</p> }</div>
        @if (cash().length > limit()) { <button class="btn line more" (click)="older()">Show older</button> }
        @if (cashError()) { <p class="err" role="alert">{{ cashError() }}</p> }
      }
    </section>
  </div>`,
  styles: [`
    .top { margin-bottom: 14px; }
    .notice { margin-bottom: 14px; } .notice details { flex: 1; min-width: 0; } .notice summary { min-height: 24px; color: var(--text); }
    .c { padding: 10px 0 12px; border-bottom: 1px solid var(--line); font-size: 14px; } .c:last-child { border-bottom: 0; padding-bottom: 4px; } .c .txt { display: flex; min-height: 40px; } .c p { font-size: 14px; }
    .filters { display: grid; gap: 12px; grid-template-columns: minmax(0, 1.5fr) minmax(0, .9fr) minmax(0, 1.2fr); align-items: end; margin-bottom: 12px; }
    .find { position: relative; display: flex; align-items: center; color: var(--muted); } .find app-icon { position: absolute; left: 12px; } .find .in { padding-left: 36px; }
    .choices { display: flex; flex-wrap: wrap; gap: 10px 14px; align-items: center; margin-bottom: 12px; }
    .fy button { font-size: 14px; }
    .row { cursor: pointer; } .row.on td { background: var(--accent-soft); } .d { white-space: nowrap; color: var(--text-2); }
    .name { display: flex; align-items: center; gap: 10px; min-height: 44px; width: 100%; } .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .name .sm-only, .sm-only { display: none; }
    tr.x td { background: var(--glass-2); padding: 4px 14px 18px; } .in-e { display: grid; gap: 14px; max-width: 720px; }
    .in-e h3 { margin-top: 10px; } .tds { font-size: 14px; color: var(--text-2); } ol { list-style: none; padding: 0; display: grid; gap: 12px; } li { padding-left: 16px; border-left: 2px solid var(--accent); } li b { display: block; } .f { color: var(--text); font-weight: 600; }
    tfoot .lbl { color: var(--muted); font-weight: 500; }
    .more { margin-top: 14px; } .empty { padding: 20px 0; text-align: center; }
    @media (max-width: 900px) { .filters { grid-template-columns: minmax(0, 1fr); } }
    @media (max-width: 640px) {
      .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .hide-sm { display: none; } .name .sm-only, .sm-only { display: inline; }
      .name { min-width: 0; } .name small { max-width: 58vw; } .kind { color: var(--text); font-weight: 600; } .kind.accent { color: var(--accent); } table.grid td { padding: 10px 6px; } .d { font-size: 14px; }
    }
  `],
})
export class TransactionsComponent {
  private api = inject(Api);
  private data = inject(Data);
  auth = inject(AuthService);
  money = money; rupees = rupees; num = num; day = day; did = did; from = from; group = group; plain = plain; some = some;

  tab = signal<'entries' | 'cash'>('entries');
  q = signal('');
  fromDate = signal('');
  toDate = signal('');
  bucket = signal<Bucket>('all');
  dir = signal<Dir>('all');
  sort = signal<SortKey>('date');
  desc = signal(true);
  limit = signal(FIRST);

  txns = computed<Txn[]>(() => this.data.more()?.txns ?? []);
  cash = computed<Cash[]>(() => this.data.more()?.cash ?? []);
  checks = computed(() => (this.data.more()?.checks ?? []).filter(x => x.severity !== 'info'));
  loaded = computed(() => !!this.data.more());
  /** The holding behind each entry, for its group and owner (closed holdings are still in positions). */
  private byId = computed(() => new Map(this.data.positions().map(p => [p.id, p] as const)));
  /** Holdings with an active plan, so their buys read as SIP. */
  private planned = computed(() => new Set((this.data.more()?.sips ?? []).filter(s => s.active && s.instrument_id !== null).map(s => s.instrument_id as number)));
  /** Financial years present in the ledger, newest first, at most five. */
  years = computed(() => [...new Set(this.txns().map(t => fyOf(t.date)))].sort().reverse().slice(0, 5));
  /** The chip that matches the From/To range exactly, if any. */
  fyOn = computed(() => this.years().find(y => { const [a, b] = fyBounds(y); return this.fromDate() === a && this.toDate() === b; }) ?? null);
  who = computed(() => this.auth.canSwitch() && !this.auth.member());
  cols = computed(() => 6 + (this.who() ? 1 : 0));

  pos = (t: Txn): Position | undefined => this.byId().get(t.instrument_id);
  owner = (t: Txn) => { const p = this.pos(t); return p ? this.auth.nameOf(p.owner) : '–'; };
  move = (t: Txn) => MOVES.includes(t.kind ?? '');
  sip = (t: Txn) => t.type === 'BUY' && !t.kind && (this.planned().has(t.instrument_id) || (t.source === 'expected' && t.asset_class === 'mutual_fund'));
  /** Which way the money went: in (came back to you), out (put in), or neither. */
  way = (t: Txn): Dir => this.move(t) ? 'other' : OUT.includes(t.type) ? 'out' : IN.includes(t.type) ? 'in' : 'other';
  private perUnit = (t: Txn): number | null => (t.type === 'BUY' || t.type === 'SELL') && t.quantity && t.amount ? t.amount / t.quantity : null;
  units = (t: Txn) => t.quantity && t.type !== 'SPLIT' ? num(t.quantity, 3) : '–';
  unitPrice = (t: Txn) => { const v = this.perUnit(t); return v === null ? '–' : rupees(v); };

  found = computed(() => {
    const w = this.q().toLowerCase().split(/\s+/).filter(Boolean), a = this.fromDate(), b = this.toDate(), k = this.bucket(), d = this.dir();
    const classes = k === 'all' ? null : BUCKET[k];
    return this.txns().filter(t => {
      if (a && t.date < a) return false;
      if (b && t.date > b) return false;
      if (classes && !classes.includes(t.asset_class)) return false;
      if (d !== 'all' && this.way(t) !== d) return false;
      if (!w.length) return true;
      const s = `${t.instrument_name} ${this.sip(t) ? 'SIP ' : ''}${did(t)} ${t.date} ${day(t.date)} ${t.notes ?? ''} ${from(t.source)}`.toLowerCase();
      return w.every(x => s.includes(x));
    });
  });
  sorted = computed(() => {
    const s = this.sort(), d = this.desc() ? -1 : 1;
    const key = (t: Txn): number | string => s === 'name' ? t.instrument_name.toLowerCase() : s === 'what' ? (this.sip(t) ? 'sip' : did(t).toLowerCase())
      : s === 'units' ? (t.quantity ?? -Infinity) : s === 'price' ? (this.perUnit(t) ?? -Infinity) : s === 'amount' ? t.amount : t.date;
    return [...this.found()].sort((p, q) => { const x = key(p), y = key(q); return (x < y ? -1 : x > y ? 1 : 0) * d || (q.date < p.date ? -1 : q.date > p.date ? 1 : q.id - p.id); });
  });
  shown = computed(() => this.sorted().slice(0, this.limit()));
  /** Owners with a USD wallet: their US trades use money already counted when it was sent to that account. */
  private wallets = computed(() => new Set(this.data.positions().filter(p => p.asset_class === 'cash').map(p => p.owner)));
  private inside = (t: Txn) => t.asset_class === 'equity' && t.currency === 'USD' && this.wallets().has(this.pos(t)?.owner ?? '');
  /** Over every row that passes the filters: what went in, what came back, and the difference (not a gain). Trades inside
   *  a US account are left out, as on the Dashboard, unless a search or a kind of holding asks for those rows alone. */
  whole = computed(() => this.bucket() === 'all' && !this.q().trim());
  sums = computed(() => {
    let out = 0, into = 0;
    for (const t of this.found()) { if (this.whole() && this.inside(t)) continue; const w = this.way(t); if (w === 'out') out += t.amount; else if (w === 'in') into += t.amount; }
    return { out, in: into, net: out - into };
  });
  order = computed(() => this.sort() !== 'date' ? '' : this.desc() ? ', newest first' : ', oldest first');

  sortBy(k: SortKey) { if (this.sort() === k) this.desc.set(!this.desc()); else { this.sort.set(k); this.desc.set(k !== 'name' && k !== 'what'); } }
  reset() { this.limit.set(FIRST); }
  older() { this.limit.update(n => n + MORE); }
  pickDir(d: Dir) { this.dir.set(d); this.reset(); }
  pickFy(y: string | null) { const [a, b] = y ? fyBounds(y) : ['', '']; this.fromDate.set(a); this.toDate.set(b); this.reset(); }

  // ── one row opened: what it did, correct it, delete it (the same as parts/entries.component.ts) ──
  open = signal<number | null>(null);
  steps = signal<Step[]>([]);
  editing = signal(false);
  sure = signal(false);
  error = signal('');
  /** What each entry did, read for the rows on screen so opening one shows it at once. */
  private known = new Map<number, Promise<Step[]>>();
  private keep(id: number, p: Promise<Step[]>) { this.known.set(id, p); p.catch(() => { if (this.known.get(id) === p) this.known.delete(id); }); return p; }
  ask(id: number) { return this.known.get(id) ?? this.keep(id, this.api.get<{ steps: Step[] }>(`/trace/txn/${id}`).then(r => r.steps)); }
  constructor() {
    effect(() => { this.data.version(); this.known.clear(); });
    effect(() => {
      this.data.version();
      const rows = this.tab() === 'entries' ? this.shown() : [];
      untracked(() => {
        const ids = rows.map(t => t.id).filter(id => !this.known.has(id)).slice(0, 60);
        if (!ids.length) return;
        const all = this.api.get<Record<number, Step[]>>('/trace/txns', { ids: ids.join(',') });
        for (const id of ids) void this.keep(id, all.then(r => r[id] ?? Promise.reject(new Error('This entry is no longer there.'))));
      });
    });
  }
  async toggle(t: Txn) {
    this.editing.set(false); this.sure.set(false); this.error.set(''); this.steps.set([]);
    if (this.open() === t.id) { this.open.set(null); return; }
    this.open.set(t.id);
    try { const s = await this.ask(t.id); if (this.open() === t.id) this.steps.set(s); } catch (e) { this.error.set(reason(e)); }
  }
  async remove(t: Txn) {
    if (!this.sure()) { this.sure.set(true); return; }
    try { await this.api.del(`/transactions/${t.id}`); this.open.set(null); this.data.saved(() => this.data.dropTxn(t.id, t.link ?? null)); } catch (e) { this.error.set(reason(e)); this.sure.set(false); }
  }

  // ── cash in and out ──
  sureCash = signal(0);
  cashError = signal('');
  async drop(c: Cash) {
    if (this.sureCash() !== c.id) { this.sureCash.set(c.id); return; }
    try { await this.api.del(`/cash/${c.id}`); this.data.saved(() => this.data.dropCash(c.id)); } catch (e) { this.cashError.set(reason(e)); }
  }
}
