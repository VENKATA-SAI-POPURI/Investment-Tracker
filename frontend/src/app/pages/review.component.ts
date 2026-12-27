import { ChangeDetectionStrategy, ChangeDetectorRef, Component, ElementRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Drag, Goal, GroupRow, Tax } from '../data/types';
import { day, group, made, money, num, pct, rupees, some } from '../data/words';
import { jobs } from '../parts/jobs';

interface Fill { rows: { key: string; action: string; amount: number }[]; shortfall: number; }

/** Review: is the money in the right places, is it beating the market, what is lagging, tax, and goals. */
@Component({
  selector: 'page-review',
  standalone: true,
  imports: [FormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="body" [class.page]="!beside()">
    @if (!beside()) { <h1>Review</h1> }
    @if (list().length) {
      <section><h2>{{ beside() ? 'Also worth a look' : 'Needs you' }}</h2>
        <div class="rows">@for (j of list(); track j.id) { <a [routerLink]="j.link" [queryParams]="j.query" (click)="again(j.query)"><span class="l"><b>{{ j.title }}</b><small>{{ j.detail }}</small></span><span class="go">{{ j.go }}</span></a> }</div></section>
    }
    @if (data.overview(); as o) {
      <section id="mix"><h2>{{ mixSays() }}</h2>
        <ul class="bars">
          @for (g of shown(); track g.key) {
            <li><a [routerLink]="['/g', g.key]"><span>{{ name(g.key) }}</span><span class="of">{{ num(g.pct, 0) }}%{{ aim(g) !== null ? ', plan ' + num(aim(g), 0) + '%' : '' }}</span>
              <span class="bar"><i [style.width.%]="g.pct / top() * 100" [style.background]="tone(g.key)"></i>@if (aim(g) !== null) { <u [style.left.%]="aim(g)! / top() * 100"></u> }</span></a></li>
          }
        </ul>
        <div class="row2">@if (mix().length > 3) { <button class="txt" (click)="every.set(!every())">{{ every() ? 'Show fewer' : 'Show all ' + mix().length }}</button> }<a class="txt" routerLink="/settings" [queryParams]="{ open: 'plan' }">{{ o.targets.has_mine ? 'Change the plan' : 'Set your own plan' }}</a></div>
        <form class="fill" id="money" (ngSubmit)="where()"><label class="field"><span>Where should new money go?</span><input class="in" type="number" inputmode="numeric" min="1" step="any" name="amt" [(ngModel)]="amount" placeholder="Rupees" /></label><button class="btn">Show me</button></form>
        @if (fill(); as f) { <div class="rows tight" aria-live="polite">@for (r of f; track r.key) { <a [routerLink]="['/g', r.key]"><span class="l"><b>{{ name(r.key) }}</b></span><span class="r"><b>{{ rupees(r.amount) }}</b></span></a> } @empty { <p>Nothing is short of your plan.</p> }</div> }
      </section>

      @if (o.market.xirr !== null && o.totals.xirr !== null) {
        <section id="market"><h2>{{ marketSays() }}</h2>
          <p>You {{ made(o.totals.xirr) }}. The same money, put in the market on the same days, would have {{ made(o.market.xirr) }}@if (o.market.end_value !== null) {, or {{ money(gap()) }} {{ o.market.end_value > o.totals.value ? 'more' : 'less' }} today}.</p>
          @if (lag().length) { <h3>Costing you the most</h3><div class="rows">@for (d of lag(); track $index) { <a [routerLink]="d.id ? ['/h', d.id] : ['/g', d.key ?? d.group]"><span class="l"><b>{{ label(d) }}</b><small>{{ d.why }}</small></span><span class="r"><b>{{ money(d.amount) }}</b></span></a> }</div> }
        </section>
      }
    }

    @if (tax(); as t) {
      <section id="tax"><h2>{{ t.estimate.total > 0.5 ? 'About ' + money(t.estimate.total) + ' of tax so far this year' : 'No tax to pay so far this year' }}</h2>
        <p>{{ t.equity_exemption.remaining > 0.5 ? 'You can still book ' + money(t.equity_exemption.remaining) + ' of long-term share and fund gains tax-free by 31 March.' : "This year's tax-free limit on share and fund gains is used up." }}</p>
        @if (t.opportunities; as op) {
          @if (op.harvest_plan.rows.length) { <details [open]="see() === 'tax'"><summary>Book {{ money(op.harvest_plan.total_gain) }} of gains tax-free</summary><p>Sell these and buy them back. The gain falls inside this year's limit, so it isn't taxed now or later.</p><div class="rows">@for (r of op.harvest_plan.rows; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>Sell {{ num(r.qty, 3) }}</small></span><span class="r"><b>{{ money(r.gain) }}</b><small>gain</small></span></a> }</div></details> }
          @if (op.loss_harvest_offsettable > 0.5) { <details><summary>Use {{ money(op.loss_harvest_offsettable) }} of losses against your gains</summary><p>Selling these books a loss that cancels gains you already have this year.</p><div class="rows">@for (r of op.loss_harvest; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b></span><span class="r"><b>{{ money(r.st_loss + r.lt_loss) }}</b></span></a> }</div></details> }
          @for (w of waits(); track w.instrument_id + w.lt_on) { <p>Selling {{ w.name }}? Waiting until {{ day(w.lt_on) }} saves {{ money(w.tax_saving) }} of tax.</p> }
        }
        <details><summary>How the tax adds up</summary>
          @if (t.years.length > 1) { <div class="pick" role="group" aria-label="Tax year">@for (y of t.years.slice(0, 4); track y) { <button [class.on]="y === t.fy" [attr.aria-pressed]="y === t.fy" (click)="year(y)">{{ y.slice(2) }}</button> }</div> }
          <div class="rows">
            @for (l of t.tax_lines; track $index) { <div><span class="l"><b>{{ l.group }}</b><small>{{ num(l.rate) }}% on {{ rupees(l.taxable) }}</small></span><span class="r"><b>{{ rupees(l.tax) }}</b></span></div> }
            @if (t.income_total) { <div><span class="l"><b>Dividends and interest</b><small>{{ num(t.slab_rate) }}% on {{ rupees(t.income_total) }}</small></span><span class="r"><b>{{ rupees(t.estimate.income_tax) }}</b></span></div> }
            @if (t.estimate.surcharge) { <div><span class="l"><b>Surcharge</b></span><span class="r"><b>{{ rupees(t.estimate.surcharge) }}</b></span></div> }
            <div><span class="l"><b>Cess, 4%</b></span><span class="r"><b>{{ rupees(t.estimate.cess) }}</b></span></div>
            <div><span class="l"><b>Total</b><small>An estimate; brokerage and STT are not deducted</small></span><span class="r"><b>{{ rupees(t.estimate.total) }}</b></span></div>
            @if (losses(); as c) { <div><span class="l"><b>Losses to carry forward</b><small>File your return on time to keep them, for up to 8 years</small></span><span class="r"><b>{{ rupees(c) }}</b></span></div> }
          </div>
          @if (t.realized.length) { <h3>Sold this year</h3><div class="rows">@for (r of t.realized; track $index) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>{{ num(r.qty, 3) }}, {{ day(r.buy_date) }} to {{ day(r.sell_date) }}</small></span><span class="r"><b [class.bad]="r.gain < 0">{{ rupees(r.gain) }}</b><small>{{ r.term === 'LTCG' ? 'long term' : r.term === 'STCG' ? 'short term' : 'same day' }}</small></span></a> }</div> }
        </details>
      </section>
    }

    <section id="goals"><h2>{{ goalSays() }}</h2>
      @for (g of data.answers()?.goals ?? []; track g.id) {
        <div class="goal"><button (click)="open(g)" [disabled]="g.kind === 'retirement' || !auth.canWrite()"><span class="l"><b>{{ g.name }}</b><small>{{ status(g) }}</small></span><b>{{ money(g.target) }}</b></button>
          <span class="bar"><i [style.width.%]="share(g)"></i></span></div>
      }
      @if (goal(); as f) {
        <form class="sheet stack" (ngSubmit)="saveGoal()">
          <label class="field"><span>What is it for?</span><input class="in" name="gn" [(ngModel)]="f.name" required placeholder="House, school, car" /></label>
          <div class="pair"><label class="field"><span>Rupees needed</span><input class="in" type="number" inputmode="numeric" min="1" name="gt" [(ngModel)]="f.target_amount" required /></label><label class="field"><span>By when</span><input class="in" type="date" name="gd" [(ngModel)]="f.target_date" required /></label></div>
          <div class="field"><span>Paid for by</span><div class="pick">@for (s of parts(); track s) { <button type="button" [class.on]="f.allocation[s]" [attr.aria-pressed]="!!f.allocation[s]" (click)="use(s)">{{ s }}</button> }</div></div>
          @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
          <div class="row2"><button class="btn main">Save goal</button><button type="button" class="btn line" (click)="goal.set(null)">Cancel</button>@if (f.id) { <button type="button" class="btn bad" (click)="dropGoal()">Delete</button> }</div>
        </form>
      } @else if (auth.canWrite()) { <button class="txt" (click)="open(null)">Add a goal</button> }
    </section>
  </div>`,
  styles: [`
    .page { max-width: calc(680px + 2 * var(--pad)); } h1 { margin: 8px 0 20px; } section { margin-bottom: 38px; scroll-margin-top: 16px; } h2 { margin-bottom: 8px; } h3 { margin: 18px 0 2px; }
    .go { color: var(--act); font-weight: 650; flex: none; }
    .bars { list-style: none; padding: 0; display: grid; gap: 4px; } .bars a { display: grid; grid-template-columns: 1fr auto; gap: 7px 12px; padding: 8px 0; font-weight: 600; } .of { color: var(--soft); font-weight: 500; }
    .bar { position: relative; grid-column: 1 / -1; display: block; height: 14px; border-radius: 7px; background: var(--raised); } .bar i { display: block; height: 100%; border-radius: 7px; background: var(--act); max-width: 100%; } .bar u { position: absolute; top: -4px; bottom: -4px; width: 4px; margin-left: -2px; border-radius: 2px; background: var(--text); box-shadow: 0 0 0 2px var(--bg); }
    .row2 { gap: 0 22px; } form .row2 { gap: 10px; }
    .fill { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: end; margin-top: 8px; scroll-margin-top: 80px; } .fill .btn { min-height: 50px; } .tight > * { min-height: 48px; } details p { margin-bottom: 8px; }
    .goal { padding: 8px 0 14px; } .goal button { display: flex; justify-content: space-between; gap: 14px; width: 100%; min-height: 52px; align-items: center; opacity: 1; } .goal .l b, .goal .l small { display: block; } .goal button > b { flex: none; }
    .pick button { min-height: 44px; }
  `],
})
export class ReviewComponent {
  /** Shown next to Home on a wide screen, where Home already has the first job. */
  beside = input(false);
  /** From a link: the amount to place, or the part to open. */
  see = input<string>();
  moneyIn = input<string | undefined>(undefined, { alias: 'money' });
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  private refresh = inject(ChangeDetectorRef);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  made = made; money = money; pct = pct; num = num; rupees = rupees; day = day;
  name = (k: string) => group(k).name;
  tone = (k: string) => group(k).color;

  private all = jobs();
  list = computed(() => this.auth.canWrite() ? (this.beside() ? this.all().slice(1, 4) : this.all()) : []);

  // ── the mix ──
  every = signal(false);
  mix = computed(() => [...(this.data.overview()?.groups ?? [])].filter(g => g.value > 0.5 || (this.aim(g) ?? 0) > 0).sort((a, b) => Math.abs(this.off(b)) - Math.abs(this.off(a))));
  shown = computed(() => this.every() ? this.mix() : this.mix().slice(0, 3));
  top = computed(() => Math.max(...this.mix().map(g => Math.max(g.pct, this.aim(g) ?? 0)), 1));
  aim(g: GroupRow) { return g.target ?? (this.data.overview()?.targets.has_mine ? 0 : g.suggested); }
  private off(g: GroupRow) { const t = this.aim(g); return t === null ? 0 : g.pct - t; }
  mixSays = computed(() => {
    const w = this.mix()[0], mine = this.data.overview()?.targets.has_mine, plan = mine ? 'your plan' : 'the suggested mix';
    if (!w || Math.abs(this.off(w)) < 3) return `Your money is spread close to ${plan}`;
    return `${this.name(w.key)} ${w.key.startsWith('equity') || ['mutual_funds', 'others'].includes(w.key) ? 'are' : 'is'} ${num(Math.abs(this.off(w)), 0)} points ${this.off(w) > 0 ? 'over' : 'under'} ${plan}`;
  });
  amount: number | null = null;
  fill = signal<Fill['rows'] | null>(null);
  async where() {
    if (!this.amount) return;
    const mine = this.data.overview()?.targets.has_mine;
    const r = await this.api.get<Fill>('/overview/rebalance', { new_money: this.amount, targets: mine ? 'mine' : 'suggested' }).catch(() => null);
    this.fill.set(r?.rows.filter(x => x.action === 'buy' && x.amount >= 1).sort((a, b) => b.amount - a.amount) ?? []);
  }

  // ── the market ──
  gap = computed(() => { const o = this.data.overview(); return Math.abs((o?.market.end_value ?? 0) - (o?.totals.value ?? 0)); });
  marketSays = computed(() => { const o = this.data.overview()!, d = o.totals.xirr! - o.market.xirr!; return Math.abs(d) < 1 ? 'You kept pace with the market' : d > 0 ? 'You are ahead of the market' : 'The market did better'; });
  lag = computed<Drag[]>(() => (this.data.answers()?.dragging ?? []).slice(0, 3));
  label = (d: Drag) => d.kind === 'group' ? group(d.key).name : d.name;

  // ── tax ──
  tax = signal<Tax | null>(null);
  waits = computed(() => (this.tax()?.opportunities?.upcoming_long_term ?? []).filter(w => w.tax_saving > 500).slice(0, 2));
  losses = computed(() => { const s = this.tax()?.set_off; return s ? s.carry_forward_st + s.carry_forward_lt : 0; });
  async year(fy?: string) { try { this.tax.set(await this.api.get<Tax>('/tax', { fy })); } catch { /* the rest of the page still stands */ } }

  // ── goals ──
  goal = signal<{ id?: number; name: string; target_amount: number | null; target_date: string; allocation: Record<string, number> } | null>(null);
  error = signal('');
  parts = computed(() => (this.data.settings()['segments'] as string[] | undefined) ?? []);
  goalSays = computed(() => { const g = this.data.answers()?.goals ?? [], late = g.filter(x => x.status === 'off_track' || x.status === 'at_risk').length; return !g.length ? 'No goals yet' : late ? `${some(late, 'goal')} behind` : g.length === 1 ? 'Your goal is on track' : 'Your goals are on track'; });
  share = (g: Goal) => Math.max(1, Math.min(100, (g.projected / (g.target || 1)) * 100));
  status = (g: Goal) => g.status === 'achieved' ? 'You already have it' : g.status === 'on_track' ? `On track for ${day(g.date)}` : g.extra > 0 ? `${money(g.extra)} more a month gets there by ${day(g.date)}` : `Heading for ${money(g.projected)} by ${day(g.date)}`;
  async open(g: Goal | null) {
    this.error.set('');
    this.goal.set(g ? { id: +g.id, name: g.name, target_amount: g.target, target_date: g.date, allocation: { ...(g.allocation ?? {}) } } : { name: '', target_amount: null, target_date: '', allocation: {} });
    if (!g) return;
    const full = (await this.api.get<{ id: number; allocation: Record<string, number> }[]>('/goals').catch(() => [])).find(x => x.id === +g.id);
    if (full) { const f = this.goal(); if (f) { f.allocation = full.allocation; this.refresh.markForCheck(); } }
  }
  /** Changed in place: replacing the form's object would drop what is being typed. */
  use(s: string) { const a = this.goal()!.allocation; if (a[s]) delete a[s]; else a[s] = 100; }
  async saveGoal() {
    const { id, ...body } = this.goal()!;
    try { if (id) await this.api.put(`/goals/${id}`, body); else await this.api.post('/goals', body); this.goal.set(null); await this.data.load(); } catch (e) { this.error.set(reason(e)); }
  }
  async dropGoal() { try { await this.api.del(`/goals/${this.goal()!.id}`); this.goal.set(null); await this.data.load(); } catch (e) { this.error.set(reason(e)); } }

  constructor() {
    effect(() => { this.data.version(); untracked(() => void this.year()); });
    // go to what the link asked for once; fresh figures later must not move the page
    let placed = '', seen = '';
    effect(() => { const m = this.moneyIn(), ready = this.data.version() > 0; if (m && ready && m !== placed) { placed = m; untracked(() => this.place(m)); } });
    effect(() => { const s = this.see(), ready = !!this.tax(); if (s && ready && s !== seen) { seen = s; untracked(() => this.to(s)); } });
  }
  private place(m: string) { this.amount = +m; void this.where().then(() => this.to('money')); }
  private to(id: string) { setTimeout(() => this.host.nativeElement.querySelector('#' + id)?.scrollIntoView({ behavior: 'smooth' })); }
  /** The same link tapped twice changes nothing in the address, so move there directly. */
  again(q?: Record<string, string>) { if (q?.['money']) this.place(q['money']); else if (q?.['see']) this.to(q['see']); }
}
