import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Draft, Position, Txn } from '../data/types';
import { day, group, money, num, pct, price, rupees, today, unit } from '../data/words';
import { DialComponent } from '../parts/dial.component';
import { EntriesComponent } from '../parts/entries.component';
import { EntryFormComponent } from '../parts/entry-form.component';
import { LineComponent } from '../parts/line.component';

interface Sale { tax_now: number; net_cash: number; gain: number; wait: { date: string; saving: number } | null; }
interface Move { units_received: number; cost_moved: number; cost_left: number; to: string; }

/** One holding: what it did, what selling it would cost, every entry behind it, and the ways to correct it. */
@Component({
  selector: 'page-holding',
  standalone: true,
  imports: [FormsModule, DialComponent, LineComponent, EntriesComponent, EntryFormComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  @if (p(); as x) {
    <div class="page">
      @if (ring(); as r) {
        <ring-dial [parts]="r" [taps]="false"><h1>{{ x.name }}</h1><div class="big">{{ money(x.value) }}</div><span class="mid" [class.bad]="x.total_return < 0">{{ said() }}</span></ring-dial>
      } @else {
        <header><h1><i [style.background]="g().color"></i>{{ x.name }}</h1><div class="big">{{ money(x.value) }}</div><p>{{ said() }}</p></header>
      }
      @if (points().length > 2) { <line-chart class="chart" [values]="points()" [level]="level()" [color]="g().color" [label]="'Price of ' + x.name + ' over time, now ' + price(x.price, x.currency)" /><small class="key">The dashed line is your average cost, {{ price(us() ? x.avg_cost_fc : x.avg_cost, x.currency) }}</small> }
      @if (ring()) { <small class="key mid-key">{{ ringSays() }}</small> }
      <dl>@for (f of facts(); track f[0]) { <div><dt>{{ f[0] }}</dt><dd>{{ f[1] }}</dd></div> }</dl>
      @if (sale(); as s) { <p class="sell">{{ s.tax_now > 0.5 ? 'Selling ' + (x.elss?.locked_qty ? 'the unlocked units' : 'it all') + ' today would cost about ' + money(s.tax_now) + ' in tax.' : s.tax_now < -0.5 ? 'Selling ' + (x.elss?.locked_qty ? 'the unlocked units' : 'it all') + ' today would save about ' + money(-s.tax_now) + ' in tax.' : 'Selling ' + (x.elss?.locked_qty ? 'the unlocked units' : 'it all') + ' today would cost no tax.' }}@if (s.wait) { Waiting until {{ day(s.wait.date) }} saves {{ money(s.wait.saving) }}. }</p> }
      @if (auth.canWrite() && !mode()) {
        <div class="row2 do"><button class="btn main" (click)="mode.set('add')">Add an entry</button><button class="btn line" (click)="startEdit()">Details</button>@if (movable()) { <button class="btn line" (click)="mode.set('move')">Demerger or move</button> }</div>
      }
      @if (mode() === 'add') { <div class="sheet"><entry-form [draft]="next()" (closed)="mode.set('')" /></div> }
      @if (mode() === 'edit') {
        <form class="sheet stack" (ngSubmit)="saveEdit()">
          <label class="field"><span>Name</span><input class="in" name="n" [(ngModel)]="e.name" required /></label>
          @if (units()) {
            <label class="field"><span>Ticker{{ x.symbol ? '' : ' (none: enter the price yourself)' }}</span><input class="in" name="s" [(ngModel)]="e.symbol" [placeholder]="x.asset_class === 'mutual_fund' ? 'AMFI:122639' : 'INFY.NS'" /></label>
            @if (!e.symbol) { <label class="field"><span>Price now</span><input class="in" type="number" inputmode="decimal" step="any" name="lp" [(ngModel)]="e.last_price" /></label> }
          }
          <div class="pair">
            @if (hasRate()) { <label class="field"><span>Interest, % a year</span><input class="in" type="number" inputmode="decimal" step="any" name="r" [(ngModel)]="e.rate" /></label>
              @if (x.asset_class !== 'epf') { <label class="field"><span>{{ x.asset_class === 'p2p' ? 'Last EMI on' : 'Matures on' }}</span><input class="in" type="date" name="m" [(ngModel)]="e.maturity_date" /></label> } }
            @if (x.asset_class === 'p2p') { <label class="field"><span>Number of EMIs</span><input class="in" type="number" name="t" [(ngModel)]="e.tenure_months" /></label>
              <label class="field"><span>Loan is</span><select class="in" name="st" [(ngModel)]="e.status"><option value="active">Being repaid</option><option value="closed">Closed</option><option value="defaulted">Defaulted</option></select></label> }
            @if (x.asset_class === 'mutual_fund') { <label class="field"><span>Taxed as</span><select class="in" name="tc" [(ngModel)]="e.tax_class"><option value="equity">Equity fund</option><option value="debt">Debt fund</option><option value="foreign_equity">Overseas or gold fund of funds</option></select></label> }
            @if (old2018()) { <label class="field"><span>Price on 31 Jan 2018</span><input class="in" type="number" inputmode="decimal" step="any" name="fmv" [(ngModel)]="e.fmv_2018" /></label> }
          </div>
          @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
          <div class="row2"><button class="btn main">Save changes</button><button type="button" class="btn line" (click)="mode.set('')">Cancel</button><button type="button" class="btn bad" (click)="remove()">{{ sure() ? 'Yes, delete it and all its entries' : 'Delete' }}</button></div>
        </form>
      }
      @if (mode() === 'move') {
        <form class="sheet stack" (ngSubmit)="move()">
          <div class="pick" role="group" aria-label="What happened"><button type="button" [class.on]="m.action === 'demerger'" (click)="act('demerger')">Demerger</button><button type="button" [class.on]="m.action === 'merger'" (click)="act('merger')">Merger</button>@if (auth.isAdmin() && auth.members().length > 1) { <button type="button" [class.on]="m.action === 'transfer'" (click)="act('transfer')">Give to family</button> }</div>
          <p>{{ m.action === 'demerger' ? 'You keep these units and also get units of the new company.' : m.action === 'merger' ? 'All your units become units of another one.' : 'The units move with their cost and purchase dates; nobody pays tax.' }}</p>
          @if (m.action === 'transfer') { <label class="field"><span>To</span><select class="in" name="to" [(ngModel)]="m.to_owner" required>@for (f of others(); track f.email) { <option [value]="f.email">{{ f.name }}</option> }</select></label> }
          @else { <label class="field"><span>New name</span><input class="in" name="nn" [(ngModel)]="m.name" required /></label> }
          <div class="pair">
            <label class="field"><span>Date</span><input class="in" type="date" name="d" [(ngModel)]="m.date" required /></label>
            @if (m.action === 'transfer') { <label class="field"><span>Units</span><input class="in" type="number" inputmode="decimal" step="any" name="q" [(ngModel)]="m.quantity" [placeholder]="num(x.quantity, 3)" /></label> }
            @else { <label class="field"><span>New units for each old one</span><input class="in" type="number" inputmode="decimal" step="any" name="ra" [(ngModel)]="m.ratio" required /></label> }
            @if (m.action === 'demerger') { <label class="field"><span>Cost that moves, %</span><input class="in" type="number" inputmode="decimal" step="any" name="cp" [(ngModel)]="m.cost_pct" required /></label> }
          </div>
          @if (plan(); as v) { <p><b>{{ num(v.units_received, 3) }} units of {{ v.to }}</b> will appear at a cost of {{ rupees(v.cost_moved) }}; {{ rupees(v.cost_left) }} stays here.</p> }
          @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
          <div class="row2"><button class="btn main">{{ plan() ? 'Save the move' : 'Check it' }}</button><button type="button" class="btn line" (click)="mode.set('')">Cancel</button></div>
        </form>
      }
      <h2 class="hist">Entries</h2>
      <entry-list [rows]="txns()" (changed)="reload()" />
    </div>
  } @else if (data.portfolio()) { <div class="page"><h1>This holding isn't here any more</h1></div> }`,
  styles: [`
    header { padding: 4px 0 18px; } h1 { font-size: 15px; font-weight: 400; letter-spacing: 0; } header i { display: inline-block; width: 4px; height: 14px; border-radius: 2px; margin-right: 9px; vertical-align: -2px; } header p { margin-top: 3px; } .mid { color: var(--good); }
    .page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } .key { display: block; margin-top: 8px; } .mid-key { text-align: center; }
    dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 14px 20px; margin: 20px 0; } dt { color: var(--dim); font-size: 13.5px; } dd { margin: 0; font-weight: 600; }
    .sell { margin-bottom: 16px; } .do { margin-bottom: 8px; } .hist { margin-top: 26px; } .sheet { margin: 6px 0; }
  `],
})
export class HoldingComponent {
  id = input.required<string>();
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  private router = inject(Router);
  money = money; price = price; day = day; num = num; rupees = rupees;

  points = signal<number[]>([]);
  sale = signal<Sale | null>(null);
  txns = signal<Txn[]>([]);
  mode = signal<'' | 'add' | 'edit' | 'move'>('');
  plan = signal<Move | null>(null);
  error = signal('');
  sure = signal(false);
  e: Partial<Position> & { last_price?: number | null } = {};
  m = { action: 'demerger', name: '', date: '', ratio: null as number | null, cost_pct: null as number | null, to_owner: '', quantity: null as number | null };

  p = computed(() => this.data.positions().find(x => x.id === +this.id()));
  g = computed(() => group(this.p()?.group));
  units = computed(() => ['equity', 'mutual_fund', 'commodity', 'nps'].includes(this.p()?.asset_class ?? ''));
  us = computed(() => this.p()?.currency === 'USD');
  hasRate = computed(() => ['fixed_deposit', 'p2p', 'epf'].includes(this.p()?.asset_class ?? ''));
  movable = computed(() => this.p()?.is_open && ['equity', 'mutual_fund', 'commodity'].includes(this.p()!.asset_class));
  old2018 = computed(() => this.p()?.tax_class === 'equity' && this.p()!.open_lots?.some(l => l.date <= '2018-01-31'));
  others = computed(() => this.auth.members().filter(f => f.email.toLowerCase() !== this.p()?.owner.toLowerCase()));
  level = computed(() => (this.us() ? this.p()?.avg_cost_fc : this.p()?.avg_cost) ?? null);

  said = computed(() => {
    const x = this.p()!, gain = x.total_return, a = money(Math.abs(gain));
    if (x.asset_class === 'cash') return `$${num(x.balance_usd ?? 0)} waiting to be invested.`;
    if (!x.is_open) return `You ${gain < 0 ? 'lost' : 'made'} ${a} on this${x.xirr !== null ? `, ${pct(x.xirr)} a year` : ''}.`;
    if (this.units() && !x.has_price) return 'Shown at what you paid, because it has no price yet. Add its ticker or price under Details.';
    const yearly = x.xirr !== null && !['fixed_deposit', 'epf'].includes(x.asset_class) && Date.now() - new Date(x.first_date ?? 0).getTime() > 90 * 864e5 ? `, ${pct(x.xirr)} a year` : '';
    return `${a} ${gain < 0 ? 'loss' : 'gain'}${yearly}`;
  });

  /** For money with an end or a split: a loan's repaid part, a deposit's time gone, what of a balance is interest. */
  ring = computed(() => {
    const x = this.p()!, c = this.g().color, two = (a: number, b: number) => [{ id: 1, value: Math.max(a, 0), color: c }, { id: 2, value: Math.max(b, 0), color: 'var(--track)' }];
    if (!x.is_open) return null;
    if (x.asset_class === 'p2p' && x.outstanding !== undefined && x.invested > 0) return two(x.invested - x.outstanding, x.outstanding);
    if (x.asset_class === 'fixed_deposit' && x.maturity_date && x.first_date) { const t = (d: string) => new Date(d).getTime(); return two(Date.now() - t(x.first_date), t(x.maturity_date) - Date.now()); }
    if (x.asset_class === 'epf' && x.value > x.invested) return [{ id: 1, value: x.invested, color: c }, { id: 2, value: x.value - x.invested, color: 'var(--good)' }];
    return null;
  });
  ringSays = computed(() => ({ p2p: 'The coloured part has been repaid.', fixed_deposit: 'The coloured part is the time gone.', epf: 'Green is interest; the rest you paid in.' } as Record<string, string>)[this.p()!.asset_class] ?? '');

  facts = computed<[string, string][]>(() => {
    const x = this.p()!, f: [string, string][] = [], add = (k: string, v: string | null | undefined) => { if (v && v !== '–') f.push([k, v]); };
    if (this.units() && !x.is_open) { add('Gain from selling', rupees(x.realized)); if (x.income) add('Dividends and interest', rupees(x.income)); }
    else if (this.units()) {
      add({ share: 'Shares', gram: 'Grams', unit: 'Units' }[unit(x)], num(x.quantity, 3));
      add('Price', price(x.price, x.currency)); add('You paid', rupees(x.cost)); add('Change on the last day', x.has_price ? rupees(x.day_change) : null);
      if (x.realized) add('Gain from selling some', rupees(x.realized));
      if (x.income) add('Dividends and interest', rupees(x.income));
      if (x.elss?.locked_qty) { add('Still locked', `${num(x.elss.locked_qty, 3)} units`); add('Next to unlock', day(x.elss.next_unlock)); }
      if (this.us()) add("From the dollar's move", rupees(x.fx_gain));
    } else if (x.asset_class === 'fixed_deposit') { add('Deposited', rupees(x.invested)); add('Interest rate', pct(x.rate, 2)); add('Matures', day(x.maturity_date)); add('At maturity you get', rupees(x.maturity_value)); add('Interest so far', rupees((x.accrued_interest ?? 0) + x.income)); }
    else if (x.asset_class === 'p2p') { add('Lent', rupees(x.invested)); add('Still owed', rupees(x.outstanding)); add('Interest received', rupees(x.interest)); add('EMIs', x.emis_total ? `${x.emis_paid} of ${x.emis_total}` : null); if (x.overdue_days) add('Late since', day(x.next_due ?? x.maturity_date)); else add(x.next_due && x.next_due < today() ? 'EMI due' : 'Next EMI', day(x.next_due)); }
    else if (x.asset_class === 'epf') { add('Paid in', rupees(x.invested)); add('Interest added', rupees(x.interest_credited)); add('Interest not credited yet', rupees(x.accrued_interest)); add('Rate', pct(x.rate, 2)); }
    else if (x.asset_class === 'cash') { add('Average rate you paid', x.avg_rate ? price(x.avg_rate) + ' for $1' : null); }
    return f;
  });
  next = computed<Partial<Draft>>(() => ({ instrument_id: this.p()!.id, asset_class: this.p()!.asset_class, name: this.p()!.name, type: ({ p2p: 'REPAYMENT', fixed_deposit: 'INTEREST', cash: 'FX_IN' } as Record<string, string>)[this.p()!.asset_class] ?? 'BUY' }));

  constructor() { effect(() => { this.id(); this.data.version(); untracked(() => void this.reload()); }); }

  private shown = 0;
  async reload() {
    const id = +this.id(), x = this.p();
    void this.api.get<Txn[]>('/transactions', { instrument_id: id }).then(t => this.txns.set(t)).catch(() => undefined);
    if (id !== this.shown) { this.points.set([]); this.sale.set(null); this.mode.set(''); this.shown = id; }
    if (!x || !this.units() || !x.is_open) return;
    if (x.symbol) void this.api.get<{ points: [string, number][] }>(`/instruments/${id}/history`).then(h => this.points.set(h.points.map(q => q[1]))).catch(() => undefined);
    const qty = x.elss ? x.elss.unlocked_qty : x.quantity;      // a tax saver fund can only be sold after three years
    if (qty && x.has_price && x.asset_class !== 'nps') void this.api.get<Sale>('/tax/what-if', { instrument_id: id, qty }).then(s => this.sale.set(s)).catch(() => undefined);
  }

  startEdit() {
    const x = this.p()!;
    this.e = { name: x.name, symbol: x.symbol, last_price: x.price, rate: x.rate, maturity_date: x.maturity_date, tenure_months: x.tenure_months, status: x.status, tax_class: x.tax_class, fmv_2018: x.fmv_2018 };
    this.sure.set(false); this.error.set(''); this.mode.set('edit');
  }
  async saveEdit() {
    const x = this.p()!, was: Record<string, unknown> = { ...x, last_price: x.price }, body = Object.fromEntries(Object.entries(this.e).filter(([k, v]) => (v ?? null) !== (was[k] ?? null)));
    try { if (Object.keys(body).length) { await this.api.put(`/instruments/${x.id}`, body); await this.data.prices(!!body['symbol']); await this.data.load(); } this.mode.set(''); } catch (err) { this.error.set(reason(err)); }
  }
  async remove() {
    if (!this.sure()) { this.sure.set(true); return; }
    const k = this.p()!.group;
    try { await this.api.del(`/instruments/${this.id()}`); await this.data.load(); void this.router.navigate(['/g', k]); } catch (err) { this.error.set(reason(err)); }
  }

  act(a: string) { this.m = { ...this.m, action: a }; this.plan.set(null); this.error.set(''); }
  private last = '';
  async move() {
    const body = { ...this.m, new: { name: this.m.name } }, now = JSON.stringify(body), path = `/instruments/${this.id()}/move`;
    this.error.set('');
    try {
      if (this.plan() && this.last === now) { await this.api.post(path, body); this.plan.set(null); this.mode.set(''); await this.data.load(); }
      else { this.plan.set(await this.api.post<Move>(path + '/preview', body)); this.last = now; }
    } catch (err) { this.error.set(reason(err)); this.plan.set(null); }
  }
}
