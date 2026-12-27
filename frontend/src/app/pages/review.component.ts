import { ChangeDetectionStrategy, ChangeDetectorRef, Component, ElementRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Drag, Goal, GroupRow, Tax } from '../data/types';
import { day, group, money, num, pct, rupees, some } from '../data/words';
import { GaugeComponent } from '../parts/gauge.component';
import { jobs } from '../parts/jobs';
import { LineComponent } from '../parts/line.component';

interface Fill { rows: { key: string; action: string; amount: number }[]; shortfall: number; }

/** Review: four rings that answer at a glance, each opening to its detail, then what needs you. */
@Component({
  selector: 'page-review',
  standalone: true,
  imports: [FormsModule, RouterLink, GaugeComponent, LineComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="body" [class.page]="!beside()">
    @if (!beside()) { <h1>Review</h1> }
    @if (data.overview(); as o) {
      @if (o.market.xirr !== null && o.totals.xirr !== null) {
        <details class="g" id="market"><summary><ring-gauge [rings]="marketRings()" /><span class="s"><h2>Against the market</h2>
          <span class="k"><i class="grey"></i>Market<b>{{ pct(o.market.xirr) }} a year</b></span><span class="k"><i class="you"></i>You<b>{{ pct(o.totals.xirr) }} a year</b></span></span></summary>
          <p>The same money, put in the market on the same days, would be worth {{ money(gap()) }} {{ (o.market.end_value ?? 0) > o.totals.value ? 'more' : 'less' }} today.</p>
          @if (race(); as r) { <line-chart class="race" [values]="r.you" [other]="r.market" [label]="'Your worth over the years beside the same money in the market, which is grey'" /> }
          @if (lag().length) { <h3>What held you back</h3><div class="rows">@for (d of lag(); track $index) { <a [routerLink]="d.id ? ['/h', d.id] : ['/g', d.key ?? d.group]"><span class="l"><b>{{ label(d) }}</b><small>{{ d.text }}</small></span><span class="r"><b>{{ money(d.amount) }}</b><small>{{ d.why }}</small></span></a> }</div> }
          <details><summary>What counts as the market</summary><div class="rows">@for (g of o.groups; track g.key) { @if (g.bench) { <div><span class="l"><b>{{ name(g.key) }}</b><small>Same money {{ g.bench.where }}</small></span><span class="r"><b>{{ pct(g.bench.xirr) }}</b><small>yours {{ pct(g.xirr) }}</small></span></div> } }</div></details></details>
      }
      @if (mix().length) {
        <details class="g" id="mix"><summary><ring-gauge [rings]="mixRings()" /><span class="s"><h2>Mix, furthest from {{ o.targets.has_mine ? 'plan' : 'suggested' }}</h2>
          @for (g of mix().slice(0, 2); track g.key) { <span class="k"><i [style.background]="tone(g.key)"></i>{{ name(g.key) }}<b>{{ num(g.pct, 0) }}%{{ aim(g) !== null ? ', ' + (o.targets.has_mine ? 'plan ' : 'aim ') + num(aim(g), 0) + '%' : '' }}</b></span> }</span></summary>
          <ul class="bars">
          @for (g of mix(); track g.key) {
            <li><a [routerLink]="['/g', g.key]"><span>{{ name(g.key) }}</span><span class="of">{{ num(g.pct, 0) }}%{{ aim(g) !== null ? ', plan ' + num(aim(g), 0) + '%' : '' }}</span>
              <span class="bar"><i [style.width.%]="g.pct / top() * 100" [style.background]="tone(g.key)"></i>@if (aim(g) !== null) { <u [style.left.%]="aim(g)! / top() * 100"></u> }</span></a></li>
          }
        </ul>
          <a class="txt" routerLink="/settings" [queryParams]="{ open: 'plan' }">{{ o.targets.has_mine ? 'Change the plan' : 'Set your own plan' }}</a>
        <form class="fill" id="money" (ngSubmit)="where()"><label class="field"><span>Where should new money go?</span><input class="in" type="number" inputmode="numeric" min="1" step="any" name="amt" [(ngModel)]="amount" placeholder="Rupees" /></label><button class="btn">Show me</button></form>
        @if (fill(); as f) { <div class="rows tight" aria-live="polite">@for (r of f; track r.key) { <a [routerLink]="['/g', r.key]"><span class="l"><b>{{ name(r.key) }}</b></span><span class="r"><b>{{ rupees(r.amount) }}</b></span></a> } @empty { <p>Nothing is short of your plan.</p> }</div> }
</details>
      }
    }
    @if (tax(); as t) {
      <details class="g" id="tax"><summary><ring-gauge [rings]="[{ share: t.equity_exemption.remaining / (t.equity_exemption.limit || 1), color: 'var(--good)' }]" /><span class="s"><h2>Tax {{ t.fy === t.years[0] ? 'this year' : t.fy.slice(2) }}</h2>
        <span class="k"><i class="none"></i>{{ t.fy === t.years[0] ? 'So far, about' : 'About' }}<b>{{ money(t.estimate.total) }}</b></span><span class="k"><i class="good-b"></i>Tax-free gains left<b>{{ money(t.equity_exemption.remaining) }}</b></span></span></summary>
        <p>{{ free(t) }}</p>
        @if (t.opportunities; as op) {
          @if (op.harvest_plan.rows.length) { <details><summary>Make {{ money(op.harvest_plan.total_gain) }} of gains tax-free</summary><p>Sell these before 31 March and buy them back on the next trading day, not the same day. The gain fits in this year's tax-free limit, so you never pay tax on it.</p><div class="rows">@for (r of op.harvest_plan.rows; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>Sell {{ num(r.qty, 3) }}{{ who(r.instrument_id) }}</small></span><span class="r"><b>{{ money(r.gain) }}</b><small>gain</small></span></a> }</div></details> }
          @if (op.loss_harvest_offsettable > 0.5) { <details><summary>Use {{ money(op.loss_harvest_offsettable) }} of losses to cut this year's tax</summary><p>These are worth less than you paid. Selling one before 31 March cancels gains you are being taxed on this year. If you still want it, buy it back on the next trading day.</p><div class="rows">@for (r of op.loss_harvest; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>{{ who(r.instrument_id).slice(2) }}</small></span><span class="r"><b>{{ money(r.st_loss + r.lt_loss) }}</b><small>loss</small></span></a> }</div></details> }
          @for (w of waits(); track w.instrument_id + w.lt_on) { <p>Selling {{ w.name }}? Waiting until {{ day(w.lt_on) }} saves {{ money(w.tax_saving) }} of tax.</p> }
        }
        <details><summary>How the tax adds up</summary>
          @if (t.years.length > 1) { <div class="pick" role="group" aria-label="Tax year">@for (y of t.years.slice(0, 4); track y) { <button [class.on]="y === t.fy" [attr.aria-pressed]="y === t.fy" (click)="year(y)">{{ y.slice(2) }}</button> }</div> }
          <div class="rows">
            @for (l of t.tax_lines; track $index) { <div><span class="l"><b>{{ kind(l.group) }}</b><small>{{ num(l.rate) }}% on {{ rupees(l.taxable) }}</small></span><span class="r"><b>{{ rupees(l.tax) }}</b></span></div> }
            @if (t.income_total) { <div><span class="l"><b>Dividends and interest</b><small>{{ slab(t) }} on {{ rupees(t.income_total) }}, counted when it is paid to you</small></span><span class="r"><b>{{ rupees(t.estimate.income_tax) }}</b></span></div> }
            @if (t.estimate.surcharge) { <div><span class="l"><b>Surcharge</b></span><span class="r"><b>{{ rupees(t.estimate.surcharge) }}</b></span></div> }
            <div><span class="l"><b>Health and education cess</b><small>4% of the tax</small></span><span class="r"><b>{{ rupees(t.estimate.cess) }}</b></span></div>
            @if (t.estimate.foreign_tax) { <div><span class="l"><b>Already cut in the US</b><small>From your US dividends</small></span><span class="r"><b>{{ rupees(-t.estimate.foreign_tax) }}</b></span></div> }
            <div><span class="l"><b>Total</b><small>An estimate for these investments only; brokerage isn't deducted</small></span><span class="r"><b>{{ rupees(t.estimate.total) }}</b></span></div>
            @if (losses(); as c) { <div><span class="l"><b>Losses to carry forward</b><small>File your return on time to keep them, for up to 8 years</small></span><span class="r"><b>{{ rupees(c) }}</b></span></div> }
          </div>
          @if (t.realized.length) { <h3>Sold in {{ t.fy.slice(2) }}</h3><div class="rows">@for (r of t.realized; track $index) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>{{ num(r.qty, 3) }} units, bought {{ day(r.buy_date) }}, sold {{ day(r.sell_date) }}</small></span><span class="r"><b [class.bad]="r.gain < 0">{{ rupees(r.gain) }}</b><small>{{ r.term === 'LTCG' ? 'long term' : r.term === 'STCG' ? 'short term' : 'same day' }}</small></span></a> }</div> }
        </details>
      </details>
    }
    <details class="g" id="goals"><summary><ring-gauge [rings]="goalRings()" /><span class="s"><h2>{{ goals().length === 1 ? goals()[0].name + ', ' + goals()[0].date.slice(0, 4) : 'Goals' }}</h2>
      @if (goals().length === 1) { <span class="k"><i class="goal-b"></i>So far<b>{{ money(goals()[0].current) }}</b></span><span class="k"><i class="grey"></i>Needed<b>{{ money(goals()[0].target) }}</b></span> }
      @else { @for (g of goals().slice(0, 2); track g.id; let i = $index) { <span class="k"><i [class]="i ? 'you' : 'goal-b'"></i>{{ g.name }}<b>{{ num(share(g), 0) }}% there</b></span> } @empty { <span class="k"><i class="none"></i>None yet<b></b></span> } }</span></summary>
      @if (goals().length) { <p>{{ goalSays() }}.</p> }
      @for (g of data.answers()?.goals ?? []; track g.id) {
        <div class="goal"><button (click)="open(g)" [disabled]="g.kind === 'retirement' || !auth.canWrite()"><span class="l"><b>{{ g.name }}</b><small>{{ money(g.current) }} so far. {{ status(g) }}</small></span><b>{{ money(g.target) }}</b></button>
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
    </details>
    @if (list().length) {
      <details class="todo" id="todo"><summary><span class="s"><b>{{ list().length }} {{ list().length === 1 ? 'thing needs' : 'things need' }} you</b><small>{{ first() }}</small></span><span class="btn main"><span class="shut">Start</span><span class="open">Close</span></span></summary>
        <div class="rows">@for (j of list(); track j.id) { <a [routerLink]="j.link" [queryParams]="j.query" (click)="again(j.query)"><span class="l"><b>{{ j.title }}</b><small>{{ j.detail }}</small></span><span class="go">{{ j.go }}</span></a> }</div></details>
    }
  </div>`,
  styles: [`
    .page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 2px 0 4px; } p { margin-bottom: 8px; }
    .g { border-bottom: 1px solid var(--line); scroll-margin-top: 10px; } .g[open] { padding-bottom: 18px; } .g > summary { position: relative; display: grid; grid-template-columns: 104px minmax(0, 1fr); gap: 18px; padding: 13px 0; color: var(--text); font-weight: 400; }
    .g h2::after { content: ''; position: absolute; right: 3px; top: 4px; width: 8px; height: 8px; border: solid var(--act); border-width: 0 2px 2px 0; transform: rotate(45deg); transition: transform .15s; } .g[open] h2::after { transform: rotate(-135deg); top: 8px; }
    .s { display: grid; gap: 4px; min-width: 0; } h2 { position: relative; font-size: 15px; margin-bottom: 3px; padding-right: 22px; } h3 { margin: 16px 0 2px; }
    .k { display: flex; align-items: center; gap: 8px; color: var(--dim); font-size: 14px; } .k b { margin-left: auto; color: var(--text); white-space: nowrap; } .k i { flex: none; width: 8px; height: 8px; border-radius: 4px; } .grey { background: #8b949d; } .you { background: var(--act); } .good-b { background: var(--good); } .goal-b { background: #b3a8d4; } .none { display: none; }
    .race { margin: 12px 0 8px; }
    .todo > summary { justify-content: space-between; gap: 14px; min-height: 76px; color: var(--text); } .todo .s { gap: 0; } .todo .s small { font-weight: 400; } .todo .open { display: none; } .todo[open] .open { display: inline; } .todo[open] .shut { display: none; }
    .go { color: var(--act); font-weight: 600; flex: none; }
    .bars { list-style: none; padding: 0; display: grid; } .bars a { display: grid; grid-template-columns: 1fr auto; gap: 6px 12px; padding: 8px 0; } .of { color: var(--dim); }
    .bar { position: relative; grid-column: 1 / -1; display: block; height: 8px; border-radius: 4px; background: var(--track); } .bar i { display: block; height: 100%; border-radius: 4px; background: #b3a8d4; max-width: 100%; } .bar u { position: absolute; top: -4px; bottom: -4px; width: 3px; margin-left: -1px; border-radius: 2px; background: var(--text); }
    .fill { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: end; margin-top: 4px; scroll-margin-top: 80px; } .fill .btn { min-height: 46px; } .tight > * { min-height: 46px; }
    .goal { padding: 6px 0 12px; } .goal button { display: flex; justify-content: space-between; gap: 14px; width: 100%; min-height: 48px; align-items: center; opacity: 1; } .goal .l b, .goal .l small { display: block; } .goal button > b { flex: none; }
    @media (max-width: 370px) { .g > summary { grid-template-columns: 78px minmax(0, 1fr); gap: 12px; } .k { font-size: 13px; gap: 6px; } }
  `],
})
export class ReviewComponent {
  /** Shown next to Home on a wide screen. */
  beside = input(false);
  /** From a link: the amount to place, or the part to open. */
  see = input<string>();
  moneyIn = input<string | undefined>(undefined, { alias: 'money' });
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  private refresh = inject(ChangeDetectorRef);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  money = money; pct = pct; num = num; rupees = rupees; day = day;
  name = (k: string) => group(k).name;
  tone = (k: string) => group(k).color;

  private all = jobs();
  list = computed(() => this.auth.canWrite() ? this.all() : []);
  first = computed(() => this.list().slice(0, 2).map(j => j.title).join(', ') + (this.list().length > 2 ? ' and more' : ''));

  // ── the mix ──
  mix = computed(() => [...(this.data.overview()?.groups ?? [])].filter(g => g.value > 0.5 || (this.aim(g) ?? 0) > 0).sort((a, b) => Math.abs(this.off(b)) - Math.abs(this.off(a))));
  top = computed(() => Math.max(...this.mix().map(g => Math.max(g.pct, this.aim(g) ?? 0)), 1));
  aim(g: GroupRow) { return g.target ?? (this.data.overview()?.targets.has_mine ? 0 : g.suggested); }
  private off(g: GroupRow) { const t = this.aim(g); return t === null ? 0 : g.pct - t; }
  mixRings = computed(() => this.mix().slice(0, 2).map(g => ({ share: g.pct / 100, color: this.tone(g.key), mark: this.aim(g) === null ? null : this.aim(g)! / 100 })));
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
  marketRings = computed(() => { const o = this.data.overview()!, m = o.market.xirr!, y = o.totals.xirr!, full = Math.max(m, y, 1) / 0.86; return [{ share: m / full, color: '#8b949d' }, { share: y / full, color: 'var(--act)' }]; });
  /** Your worth beside the same money in the market, month by month. */
  race = computed(() => {
    const m = this.data.overview()?.market.series ?? [], s = this.data.series();
    if (m.length < 3 || s.length < 3) return null;
    let i = 0;
    return { market: m.map(x => x.market), you: m.map(x => { while (i < s.length - 1 && s[i + 1].date <= x.date) i++; return s[i].value; }) };
  });
  lag = computed<Drag[]>(() => (this.data.answers()?.dragging ?? []).slice(0, 3));
  label = (d: Drag) => d.kind === 'group' ? group(d.key).name : d.name;

  // ── tax ──
  tax = signal<Tax | null>(null);
  waits = computed(() => (this.tax()?.opportunities?.upcoming_long_term ?? []).filter(w => w.tax_saving > 500).slice(0, 2));
  /** Whose it is, when the whole family is on screen. */
  who(id: number) { const p = this.data.positions().find(x => x.id === id); return p && this.auth.canSwitch() && !this.auth.member() && this.auth.members().length > 1 ? ', ' + this.auth.nameOf(p.owner) : ''; }
  kind = (k: string) => ({ ST: 'Short-term gains', LT: 'Long-term gains', SP: 'Same-day trades' } as Record<string, string>)[k] ?? k;
  slab = (t: Tax) => t.slab_rate === null ? "Each person's slab" : num(t.slab_rate) + '%';
  free = (t: Tax) => {
    const x = t.equity_exemption, many = t.people?.length ?? 1, now = t.fy === t.years[0];
    const rule = `Long-term gains on shares and equity funds are tax-free up to ${money(x.limit / many)} a year${many > 1 ? ' for each person' : ''}.`;
    if (many > 1) return `${rule} ${now ? 'Left until 31 March' : 'Left unused'}: ${t.people!.map(p => `${this.auth.nameOf(p.owner)} ${money(p.exempt_left)}`).join(', ')}.`;
    return `${rule} ${x.remaining < 1 ? (now ? "You've used all of this year's." : 'You used all of it.') : now ? `You have ${money(x.remaining)} left until 31 March.` : `You left ${money(x.remaining)} unused.`}`;
  };
  losses = computed(() => { const s = this.tax()?.set_off; return s ? s.carry_forward_st + s.carry_forward_lt : 0; });
  async year(fy?: string) { try { this.tax.set(await this.api.get<Tax>('/tax', { fy })); } catch { /* the rest of the page still stands */ } }

  // ── goals ──
  goal = signal<{ id?: number; name: string; target_amount: number | null; target_date: string; allocation: Record<string, number> } | null>(null);
  error = signal('');
  parts = computed(() => (this.data.settings()['segments'] as string[] | undefined) ?? []);
  goals = computed(() => this.data.answers()?.goals ?? []);
  goalSays = computed(() => { const g = this.goals(), late = g.filter(x => x.status === 'off_track' || x.status === 'at_risk').length; return late ? (g.length === 1 ? 'Behind for now' : `${some(late, 'goal')} behind`) : g.length === 1 ? 'On track' : 'All on track'; });
  goalRings = computed(() => { const g = this.goals().slice(0, 2); return g.length ? g.map((x, i) => ({ share: this.share(x) / 100, color: i ? 'var(--act)' : '#b3a8d4' })) : [{ share: 0, color: 'var(--track)' }]; });
  share = (g: Goal) => Math.max(1, Math.min(100, (g.current / (g.target || 1)) * 100));
  status = (g: Goal) => g.status === 'achieved' ? 'You already have it' : g.status === 'on_track' ? `On track for ${day(g.date)}` : g.extra > 0 ? `About ${money(g.extra)} more a month gets there by ${day(g.date)}` : `Heading for ${money(g.projected)} by ${day(g.date)}`;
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
  private to(id: string) {
    setTimeout(() => {
      const el = this.host.nativeElement.querySelector('#' + id), part = el?.closest<HTMLDetailsElement>('details');
      if (part) part.open = true;
      if (id === 'tax') part?.querySelector('details')?.setAttribute('open', '');
      el?.scrollIntoView({ behavior: 'smooth' });
    });
  }
  /** The same link tapped twice changes nothing in the address, so move there directly. */
  again(q?: Record<string, string>) { if (q?.['money']) this.place(q['money']); else if (q?.['see']) this.to(q['see']); }
}
