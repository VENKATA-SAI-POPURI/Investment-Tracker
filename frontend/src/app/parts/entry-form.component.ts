import { ChangeDetectionStrategy, Component, OnInit, computed, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { AssetClass, Draft, Txn } from '../data/types';
import { hidden, money, num, today } from '../data/words';

/** What a new holding can be, and how the server files it. */
const NEW: { key: string; label: string; ac: AssetClass; market?: string; category?: string }[] = [
  { key: 'in', label: 'India share', ac: 'equity', market: 'India' }, { key: 'mf', label: 'Mutual fund', ac: 'mutual_fund' },
  { key: 'us', label: 'US share', ac: 'equity', market: 'USA' }, { key: 'usd', label: 'Money to US account', ac: 'cash' },
  { key: 'fd', label: 'Fixed deposit', ac: 'fixed_deposit' }, { key: 'p2p', label: 'P2P loan', ac: 'p2p' },
  { key: 'etf', label: 'Gold or silver ETF', ac: 'commodity' }, { key: 'metal', label: 'Gold or silver itself', ac: 'commodity', category: 'Physical' },
  { key: 'sgb', label: 'Gold bond, bought at issue', ac: 'commodity', category: 'Gold bond' }, { key: 'sgx', label: 'Gold bond, from the exchange', ac: 'commodity', category: 'Gold bond (exchange)' },
  { key: 'epf', label: 'EPF', ac: 'epf' }, { key: 'ppf', label: 'PPF', ac: 'epf', category: 'PPF' }, { key: 'nps', label: 'NPS', ac: 'nps' },
];
/** Entry types that can carry tax deducted at source (ledger.py accepts tds on these). */
const TDS_TYPES = ['DIVIDEND', 'INTEREST', 'REPAYMENT', 'MATURITY'];
/** Draft plus tds (tax withheld at source on a dividend or interest entry); add tds?: number | null to Draft in data/types.ts when that file is open. */
type Entry = Draft & { tds?: number | null };
/** Money that moves without buying anything. */
const CASH = [{ key: 'p2p_escrow', label: 'P2P wallet: money in or out' }, { key: 'capital', label: 'Investment account: money in or out' }];
const WHAT: Record<AssetClass, [string, string][]> = {
  equity: [['BUY', 'Bought'], ['SELL', 'Sold'], ['DIVIDEND', 'Dividend'], ['BONUS', 'Bonus shares'], ['SPLIT', 'Split']],
  mutual_fund: [['BUY', 'Bought'], ['SELL', 'Sold'], ['DIVIDEND', 'Dividend']], commodity: [['BUY', 'Bought'], ['SELL', 'Sold'], ['INTEREST', 'Interest'], ['SPLIT', 'Split']],
  p2p: [['REPAYMENT', 'Repayment'], ['BUY', 'Lent']], fixed_deposit: [['INTEREST', 'Interest paid out'], ['MATURITY', 'Matured'], ['BUY', 'Deposited']],
  cash: [['FX_IN', 'Sent to US'], ['FX_OUT', 'Brought back']], epf: [['BUY', 'Paid in'], ['CREDIT', 'Interest added'], ['SELL', 'Withdrawn']], nps: [['BUY', 'Paid in'], ['SELL', 'Withdrawn']],
};

/** One entry, new or being corrected. It asks only for what that kind of entry needs. */
@Component({
  selector: 'entry-form',
  standalone: true,
  imports: [FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <form class="stack" (ngSubmit)="save()">
    @if (!d().id) {
      <label class="field"><span>What was it for?</span>
        <select class="in" name="for" [ngModel]="target()" (ngModelChange)="pick($event)">
          <option value="" disabled>Choose</option>
          @if (holdings().length) { <optgroup label="What you have">@for (p of holdings(); track p.id) { <option [value]="p.id">{{ p.name }}</option> }</optgroup> }
          <optgroup label="Something new">@for (n of kinds; track n.key) { <option [value]="n.key">{{ n.label }}</option> }</optgroup>
          <optgroup label="Only cash">@for (c of cash; track c.key) { <option [value]="c.key">{{ c.label }}</option> }</optgroup>
        </select></label>
    }
    @if (wallet()) {
      <div class="pick" role="group" aria-label="Which way"><button type="button" [class.on]="way() === 'in'" [attr.aria-pressed]="way() === 'in'" (click)="way.set('in')">Money in</button><button type="button" [class.on]="way() === 'out'" [attr.aria-pressed]="way() === 'out'" (click)="way.set('out')">Money out</button></div>
      <div class="pair">
        <label class="field"><span>Date</span><input class="in" type="date" name="cdate" [(ngModel)]="d().date" [max]="max" required /></label>
        <label class="field"><span>Rupees</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="camt" [(ngModel)]="d().amount" required /></label>
      </div>
    }
    @if (ac(); as a) {
      @if (!d().instrument_id && !d().id && a !== 'cash' && a !== 'epf') {
        <label class="field"><span>{{ a === 'fixed_deposit' ? 'Bank' : 'Name' }}</span><input class="in" name="name" [(ngModel)]="d().name" (blur)="search()" autocomplete="off" required /></label>
        @if (hits().length) {
          <div class="field"><span>Which one? This is how its price is kept up to date</span>
            <div class="pick">@for (h of hits(); track h.symbol) { <button type="button" [class.on]="d().symbol === h.symbol" (click)="choose(h)">{{ h.name }} <small>{{ h.exchange }}</small></button> }</div></div>
        }
      }
      @if (types().length > 1 && (d().instrument_id || d().id)) {
        <div class="pick" role="group" aria-label="What happened">@for (t of types(); track t[0]) { <button type="button" [class.on]="d().type === t[0]" [attr.aria-pressed]="d().type === t[0]" (click)="set({ type: t[0], kind: null })">{{ t[1] }}</button> }</div>
      }
      <div class="pair">
        <label class="field"><span>Date</span><input class="in" type="date" name="date" [(ngModel)]="d().date" [max]="max" required /></label>
        @if (units()) { <label class="field"><span>{{ unitLabel() }}</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="qty" [ngModel]="d().quantity" (ngModelChange)="set({ quantity: $event })" [required]="a !== 'mutual_fund'" /></label> }
        @if (d().type !== 'BONUS' && d().type !== 'SPLIT') {
          <label class="field"><span>{{ amountLabel() }}</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="amt" [ngModel]="d().amount" (ngModelChange)="set({ amount: $event })" required /></label>
        }
        @if (tdsOn()) { <label class="field"><span>TDS withheld, rupees</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="tds" [(ngModel)]="d().tds" /></label> }
        @if (us()) { <label class="field"><span>In dollars</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="usd" [(ngModel)]="d().amount_fc" [required]="a === 'cash'" /></label> }
        @if (d().type === 'REPAYMENT') { <label class="field"><span>Of which principal</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="pr" [(ngModel)]="d().principal" /></label> }
        @if (fresh() && (a === 'fixed_deposit' || a === 'p2p')) {
          <label class="field"><span>Interest, % a year</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="rate" [(ngModel)]="d().rate" required /></label>
          <label class="field"><span>{{ a === 'p2p' ? 'Last EMI on' : 'Matures on' }}</span><input class="in" type="date" name="mat" [(ngModel)]="d().maturity_date" required /></label>
        }
        @if (fresh() && a === 'p2p') { <label class="field"><span>Number of EMIs</span><input class="in" type="number" inputmode="numeric" min="1" name="ten" [(ngModel)]="d().tenure_months" required /></label> }
      </div>
      @if (each(); as e) { <p>{{ e }}</p> }
      @if (tdsOn()) { <p>What you received is the amount; TDS is the tax already taken, a credit when you file.</p> }
      @if (d().type === 'SELL' && a === 'equity') { <label class="tick"><input type="checkbox" name="bb" [ngModel]="d().kind === 'buyback'" (ngModelChange)="set({ kind: $event ? 'buyback' : null })" /> The company bought them back</label> }
      @if (d().type === 'SELL' && bond()) { <label class="tick"><input type="checkbox" name="rd" [ngModel]="d().kind === 'redemption'" (ngModelChange)="set({ kind: $event ? 'redemption' : null })" /> Repaid at maturity</label> }
      <label class="field"><span>Note, if any</span><input class="in" name="note" [(ngModel)]="d().notes" /></label>
    }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
    <div class="row2"><button class="btn main" [disabled]="busy() || !(ac() || wallet())">{{ busy() ? 'Saving…' : d().id ? 'Save changes' : 'Save entry' }}</button><button type="button" class="btn line" (click)="closed.emit(false)">Cancel</button></div>
  </form>`,
})
export class EntryFormComponent implements OnInit {
  draft = input<Partial<Entry>>({});
  /** True once something was saved. */
  closed = output<boolean>();
  private api = inject(Api);
  private data = inject(Data);
  private auth = inject(AuthService);

  kinds = NEW;
  cash = CASH;
  way = signal<'in' | 'out'>('in');
  wallet = computed(() => CASH.some(c => c.key === this.target()));
  max = today();
  d = signal<Entry>({ asset_class: null, type: 'BUY', instrument_id: null, name: null, date: today(), quantity: null, amount: null, amount_fc: null });
  target = signal('');
  hits = signal<{ symbol: string; name: string; exchange: string }[]>([]);
  busy = signal(false);
  error = signal('');

  holdings = computed(() => this.data.positions().filter(p => p.id > 0 && (p.is_open || p.asset_class === 'equity') && (!this.auth.canSwitch() || this.auth.member() || p.owner.toLowerCase() === this.auth.user()?.email.toLowerCase()))
    .sort((a, b) => a.name.localeCompare(b.name)));
  held = computed(() => this.data.positions().find(p => p.id === this.d().instrument_id));
  ac = computed(() => this.held()?.asset_class ?? this.d().asset_class);
  fresh = computed(() => !this.d().instrument_id && !this.d().id);
  types = computed(() => WHAT[this.ac()!] ?? []);
  us = computed(() => this.ac() === 'cash' || (this.ac() === 'equity' && ['USA', 'US'].includes((this.held()?.market ?? this.d().market ?? '').toUpperCase())));
  bond = computed(() => (this.held()?.category ?? this.d().category ?? '').toLowerCase().startsWith('gold bond'));
  units = computed(() => ['equity', 'mutual_fund', 'commodity', 'nps'].includes(this.ac() ?? '') && ['BUY', 'SELL', 'BONUS', 'SPLIT'].includes(this.d().type));
  unitLabel = computed(() => this.d().type === 'SPLIT' ? 'New shares for each old one' : this.ac() === 'equity' ? 'Shares' : (this.held()?.category ?? this.d().category) === 'Physical' || this.bond() ? 'Grams' : this.ac() === 'mutual_fund' ? 'Units (blank: from the NAV)' : 'Units');
  /** A dividend or interest entry: ask what tax was withheld at source. */
  tdsOn = computed(() => this.d().type === 'DIVIDEND' || this.d().type === 'INTEREST');
  amountLabel = computed(() => this.d().type === 'BUY' || this.d().type === 'FX_IN' ? 'Rupees paid' : 'Rupees received');
  each = computed(() => { const x = this.d(); return this.units() && x.quantity && x.amount && x.type !== 'SPLIT' ? `${money(x.amount)} for ${num(x.quantity, 3)} is ${hidden() ? money(x.amount / x.quantity) : '₹' + num(x.amount / x.quantity)} each` : ''; });

  ngOnInit() {
    const g = this.draft();
    this.d.update(d => ({ ...d, ...g, date: g.date ?? d.date, type: g.type ?? d.type }));
    if (g.instrument_id) this.target.set(String(g.instrument_id));
    else if (g.asset_class) this.target.set(NEW.find(n => n.ac === g.asset_class && (n.category ?? null) === (g.category ?? null) && (!g.market || !n.market || n.market === g.market))?.key ?? '');
    if (g.suggestions?.length) this.hits.set(g.suggestions);
  }

  set(p: Partial<Entry>) { this.d.update(d => ({ ...d, ...p })); }

  pick(v: string) {
    this.target.set(v);
    const n = NEW.find(k => k.key === v);
    if (this.wallet()) { this.set({ instrument_id: null, asset_class: null }); return; }
    if (n) this.set({ instrument_id: null, asset_class: n.ac, market: n.market ?? null, category: n.category ?? null, type: n.ac === 'cash' ? 'FX_IN' : 'BUY', symbol: null,
      name: n.ac === 'epf' ? n.label : this.d().instrument_id ? null : this.d().name });
    else { const p = this.data.positions().find(x => x.id === +v); if (p) this.set({ instrument_id: p.id, name: p.name, asset_class: p.asset_class, type: this.d().type !== 'BUY' && WHAT[p.asset_class].some(t => t[0] === this.d().type) ? this.d().type : WHAT[p.asset_class][0][0] }); }
    if (n) void this.search();
  }

  async search() {
    const { name, asset_class: a, symbol, category } = this.d();
    if (symbol || !name || name.length < 3 || !['equity', 'mutual_fund', 'commodity'].includes(a ?? '') || category === 'Physical') { this.hits.set([]); return; }
    try { const all = await this.api.get<{ symbol: string; name: string; exchange: string; market?: string }[]>('/symbols/search', { q: name, asset_class: a }), at = a === 'mutual_fund' ? undefined : this.us() ? 'USA' : 'India';
      this.hits.set(all.filter(h => h.market === at).slice(0, 5)); } catch { this.hits.set([]); }
  }
  choose(h: { symbol: string; name: string }) { this.set({ symbol: this.d().symbol === h.symbol ? null : h.symbol, name: h.name }); }

  async save() {
    const x = this.d(), a = this.ac()!;
    this.busy.set(true);
    this.error.set('');
    const entry = { type: x.type, date: x.date, quantity: x.quantity, amount: x.amount ?? 0, amount_fc: x.amount_fc, principal: x.principal ?? null, kind: x.kind ?? null, notes: x.notes ?? null,
      tds: TDS_TYPES.includes(x.type) && x.tds ? x.tds : null };
    try {
      if (this.wallet()) await this.api.post('/cash', { account: this.target(), direction: this.way(), date: x.date, amount: x.amount });
      else if (x.id) await this.api.put(`/transactions/${x.id}`, entry);
      else if (a === 'cash') await this.api.post('/forex', entry);
      else if (this.fresh() && a === 'fixed_deposit') await this.api.post('/fixed-deposits', { ...entry, name: x.name, rate: x.rate, maturity_date: x.maturity_date });
      else if (this.fresh() && a === 'p2p') await this.api.post('/p2p/loans', { ...entry, name: x.name, rate: x.rate, maturity_date: x.maturity_date, tenure_months: x.tenure_months });
      else await this.api.post('/smart/entry', { ...entry, ...(x.instrument_id ? { instrument_id: x.instrument_id } : { instrument: { name: x.name || a.toUpperCase(), asset_class: a, market: x.market, category: x.category, symbol: x.symbol } }) });
      this.data.saved(() => { if (x.id) this.data.fixTxn(x.id, entry as Partial<Txn>); });
      this.closed.emit(true);
    } catch (e) { this.error.set(reason(e)); } finally { this.busy.set(false); }
  }
}
