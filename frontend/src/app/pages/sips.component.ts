import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Goal, Sip, SipDetected, SipsView } from '../data/types';
import { day, folio, group, money, num, pct, some, today } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type SortKey = 'monthly' | 'name' | 'last';
type Frequency = 'monthly' | 'quarterly' | 'weekly' | 'yearly';
interface Form { instrument_id: number | null; amount: number | null; day_of_month: number; frequency: Frequency; goal_id: number | null; notes: string; }

/** Instalments a month for each frequency, as the server counts them. */
const PER_MONTH: Record<string, number> = { monthly: 1, quarterly: 1 / 3, weekly: 52 / 12, yearly: 1 / 12 };
const EVERY: Record<string, string> = { quarterly: 'every quarter', weekly: 'every week', yearly: 'every year' };
/** What a plan can be set on. */
const FUNDS = ['mutual_fund', 'epf', 'nps', 'equity'];
/** What an instalment buys when the server has not said: stocks and funds equity, NPS half, EPF none. */
const SHARE: Record<string, number> = { equity: 1, mutual_fund: 1, nps: 0.5, epf: 0, commodity: 0, fixed_deposit: 0, p2p: 0, cash: 0 };

/** Every regular investment in one place: what goes out each month, what it really buys, which goal it feeds, and the ones the ledger shows that have no plan yet. */
@Component({
  selector: 'page-sips',
  standalone: true,
  imports: [NgTemplateOutlet, FormsModule, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    @if (view(); as v) {
      <!-- the figures -->
      <section class="panel">
        <div class="tiles five">
          <div class="tile"><span class="label">Monthly SIPs</span><span class="value">{{ money(totals().monthly) }}</span><span class="sub">{{ some(totals().active, 'active plan') }}</span></div>
          <div class="tile"><span class="label">A year</span><span class="value">{{ money(totals().yearly) }}</span><span class="sub">at today's instalment, no step-up</span></div>
          <div class="tile"><span class="label">Buying equity</span><span class="value">{{ totals().monthly ? pct(totals().equity / totals().monthly * 100, 0) : '–' }}</span><span class="sub">{{ money(totals().equity) }} a month effectively</span></div>
          <div class="tile"><span class="label">Manual buys</span><span class="value">{{ manual().amount ? money(manual().amount) : 'None' }}</span><span class="sub">{{ manual().count ? some(manual().count, 'buy') + ' in' : 'in' }} the last {{ manual().months }} months, not counted as SIPs</span></div>
          <div class="tile"><span class="label">Not earmarked</span><span class="value" [class.bad]="totals().not_earmarked > 0">{{ money(totals().not_earmarked) }}</span><span class="sub">a month funding no goal</span></div>
        </div>
      </section>

      <!-- effective, not nominal -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Effective split</span><h2>Where the monthly instalment really goes</h2></div>
          @if (totals().monthly) { <div class="seg tabs" role="group" aria-label="Show as"><button [class.on]="split() === 'chart'" [attr.aria-pressed]="split() === 'chart'" (click)="split.set('chart')">Chart</button><button [class.on]="split() === 'table'" [attr.aria-pressed]="split() === 'table'" (click)="split.set('table')">Table</button></div> }</div>
        @if (totals().monthly) {
          <p class="lead">Effective, not nominal: each plan's instalment is split into what the fund actually holds. A hybrid fund's SIP counts 55% equity, a debt fund none, EPF none, NPS half, and gold as alternate.</p>
          @if (split() === 'chart') {
            <div class="bar" aria-hidden="true">@for (s of slices(); track s.key) { @if (s.value > 0) { <i [style.flex]="s.value" [style.background]="s.color" [title]="s.name + ' ' + pct(s.pct, 1) + ', ' + money(s.value) + ' a month'"></i> } }</div>
            <div class="legend split">@for (s of slices(); track s.key) { <span><i class="swatch" [style.background]="s.color"></i>{{ s.name }} <b>{{ pct(s.pct, 1) }}</b> {{ money(s.value) }} a month</span> }</div>
          } @else {
            <div class="table-wrap"><table class="grid small"><thead><tr><th>Goes into</th><th class="r">Share</th><th class="r">A month</th></tr></thead>
              <tbody>@for (s of slices(); track s.key) { <tr><td><span class="name"><i class="dot" [style.background]="s.color"></i>{{ s.name }}</span></td><td class="r">{{ pct(s.pct, 1) }}</td><td class="r"><b>{{ money(s.value) }}</b></td></tr> }</tbody>
              <tfoot><tr><td>All plans</td><td class="r">100%</td><td class="r">{{ money(totals().monthly) }}</td></tr></tfoot></table></div>
          }
        } @else { <p class="lead">Nothing runs yet. Add a plan below, or confirm the ones the ledger has noticed, and this shows how much of each month's money buys equity, debt or gold.</p> }
      </section>

      @if (totals().not_earmarked > 0) {
        <div class="notice warn"><app-icon name="alert" [size]="18" /><div><b>Not earmarked.</b> {{ money(totals().not_earmarked) }} a month of SIPs funds no goal. It still compounds, but nothing is counting on it. <a routerLink="/goals">Point it at a goal</a></div></div>
      }

      <!-- the plans -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Active SIPs</span><h2>{{ active().length ? money(totals().monthly) + ' a month across ' + some(active().length, 'plan') : 'No plans yet' }}</h2></div>
          @if (auth.canWrite()) { <button class="btn sm" (click)="startAdd()" [attr.aria-expanded]="sheet() === 'add'"><app-icon name="plus" [size]="14" /> Add a SIP</button> }</div>
        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
        @if (said()) { <p class="said" role="status">{{ said() }}</p> }
        @if (sheet() === 'add') { <ng-container *ngTemplateOutlet="editor" /> }

        <div class="table-wrap wide"><table class="grid">
          <thead><tr>
            <th><button (click)="sortBy('name')">Fund @if (sort() === 'name') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th>Category</th>
            <th class="r"><button (click)="sortBy('monthly')">Monthly @if (sort() === 'monthly') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th><button (click)="sortBy('last')">Last instalment @if (sort() === 'last') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r">Equity</th><th class="r">Debt</th><th>Goal</th>@if (auth.canWrite()) { <th class="r"><span class="sr">Change</span></th> }
          </tr></thead>
          <tbody>@for (p of shown(); track p.id) {
            <tr>
              <td><a class="name" [routerLink]="p.instrument_id ? ['/h', p.instrument_id] : null"><i class="dot" [style.background]="group(p.group).color"></i><span><b>{{ p.name }}</b><small>{{ under(p) }}</small></span></a></td>
              <td><span class="chip">{{ p.category || group(p.group).name }}</span></td>
              <td class="r"><b>{{ money(p.monthly) }}</b><small>{{ when(p) }}</small></td>
              <td><b class="plain">{{ p.last_instalment ? day(p.last_instalment) : 'none yet' }}</b><small>{{ some(p.instalments, 'instalment') }} in 100 days</small>@if (p.next_due) { <small>next {{ day(p.next_due) }}</small> }</td>
              <td class="r">{{ part(p.monthly * p.equity_share) }}</td>
              <td class="r">@if (p.asset_class === 'commodity') { <span class="none">gold, alternate</span> } @else { {{ part(p.monthly * (1 - p.equity_share)) }} }</td>
              <td>@if (p.goal_name) { <span class="chip accent">{{ p.goal_name }}</span> } @else { <span class="none">Nothing yet</span> }</td>
              @if (auth.canWrite()) { <td class="r"><button class="txt sm" (click)="startEdit(p)" [attr.aria-expanded]="sheet() === p.id"><app-icon name="edit" [size]="14" /> Edit</button></td> }
            </tr>
            @if (sheet() === p.id) { <tr class="open"><td [attr.colspan]="auth.canWrite() ? 8 : 7"><ng-container *ngTemplateOutlet="editor" /></td></tr> }
          } @empty { <tr><td colspan="8"><p class="empty">No plan is set. The ledger's own repeating purchases, if any, are listed below.</p></td></tr> }</tbody>
          @if (shown().length > 1) {
            <tfoot><tr><td>{{ some(shown().length, 'plan') }}</td><td></td><td class="r">{{ money(totals().monthly) }}</td><td></td><td class="r">{{ money(totals().equity) }}</td><td class="r">{{ money(totals().debt) }}</td><td></td>@if (auth.canWrite()) { <td></td> }</tr></tfoot>
          }
        </table></div>

        <div class="rows narrow">@for (p of shown(); track p.id) {
          <div class="card">
            <div class="top"><a class="name" [routerLink]="p.instrument_id ? ['/h', p.instrument_id] : null"><i class="dot" [style.background]="group(p.group).color"></i><span><b>{{ p.name }}</b><small>{{ under(p) }}</small></span></a><span class="r"><b>{{ money(p.monthly) }}</b><small>{{ when(p) }}</small></span></div>
            <div class="facts">
              <span><small>Category</small><span class="chip">{{ p.category || group(p.group).name }}</span></span>
              <span><small>Last instalment</small><b>{{ p.last_instalment ? day(p.last_instalment) : 'none yet' }}</b><small>{{ some(p.instalments, 'instalment') }} in 100 days{{ p.next_due ? ', next ' + day(p.next_due) : '' }}</small></span>
              <span><small>Equity / debt</small><b>{{ part(p.monthly * p.equity_share) }} / {{ p.asset_class === 'commodity' ? 'gold, alternate' : part(p.monthly * (1 - p.equity_share)) }}</b></span>
              <span><small>Goal</small>@if (p.goal_name) { <span class="chip accent">{{ p.goal_name }}</span> } @else { <span class="none">Nothing yet</span> }</span>
            </div>
            @if (auth.canWrite()) { <button class="txt sm" (click)="startEdit(p)" [attr.aria-expanded]="sheet() === p.id"><app-icon name="edit" [size]="14" /> Edit</button> }
            @if (sheet() === p.id) { <ng-container *ngTemplateOutlet="editor" /> }
          </div>
        } @empty { <p class="empty">No plan is set. The ledger's own repeating purchases, if any, are listed below.</p> }
          @if (shown().length > 1) { <div class="sum"><span class="l"><b>{{ some(shown().length, 'plan') }}</b><small>equity {{ money(totals().equity) }} · debt {{ money(totals().debt) }}</small></span><span class="r"><b>{{ money(totals().monthly) }}</b><small>a month</small></span></div> }
        </div>

        @if (stopped().length) {
          <button class="txt" (click)="old.set(!old())" [attr.aria-expanded]="old()">{{ old() ? 'Hide' : 'Show' }} {{ some(stopped().length, 'stopped plan') }}</button>
          @if (old()) { <div class="rows">@for (p of stopped(); track p.id) { <div><span class="l"><b>{{ p.name }}</b><small>{{ money(p.amount) }} {{ p.frequency === 'monthly' ? 'a month' : EVERY[p.frequency] }}{{ p.end_date ? ', stopped ' + day(p.end_date) : '' }}</small></span>@if (auth.canWrite()) { <button class="txt" (click)="remove(p)">{{ sure() === 'del' + p.id ? 'Yes, delete it' : 'Delete' }}</button> }</div> }</div> }
        }
        <p class="note">These are the plans the ledger shows running and the ones you set. A record, not a recommendation: the app never suggests a fund.</p>
      </section>

      <!-- repeating purchases with no plan -->
      @if (detected().length) {
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Looks like a SIP</span><h2>{{ some(detected().length, 'repeating purchase') }} with no plan</h2></div></div>
          <p class="lead">These repeat in your statements but have no plan yet, so the app cannot remind you about them or count them towards a goal.</p>
          <div class="rows">@for (d of detected(); track d.instrument_id) {
            <div><a class="name" [routerLink]="['/h', d.instrument_id]"><i class="dot" [style.background]="group(d.group).color"></i><span><b>{{ d.name }}</b><small>{{ money(d.amount) }} on the {{ nth(d.day_of_month) }}{{ d.last_instalment ? ' · last ' + day(d.last_instalment) : '' }} · {{ some(d.instalments, 'instalment') }}{{ d.next_due ? ' · next ' + day(d.next_due) : '' }}</small></span></a>
              @if (auth.canWrite()) { <button class="btn sm" (click)="adopt(d)" [disabled]="busy()">Make it a plan</button> }</div>
          }</div>
        </section>
      }

      <div class="cols-2">
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">By category</span><h2>{{ byCategory().length ? some(byCategory().length, 'category', 'categories') : 'Nothing yet' }}</h2></div></div>
          <p class="lead">Nominal categories, before hybrids are split.</p>
          <div class="rows">@for (c of byCategory(); track c.category) { <div><span class="l"><b>{{ c.category }}</b><small>{{ pct(c.pct, 0) }} of the month</small></span><span class="r"><b>{{ money(c.monthly) }}</b><small>a month</small></span></div> } @empty { <p class="empty">Shows once a plan runs.</p> }</div>
        </section>
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">By goal</span><h2>{{ byGoal().length ? some(byGoal().length, 'goal') : 'Nothing yet' }}</h2></div></div>
          <p class="lead">Each plan feeds one goal; what feeds none is not earmarked.</p>
          <div class="rows">@for (g of byGoal(); track g.goal_id ?? 'none') { <div><span class="l"><b [class.bad]="g.goal_id === null">{{ g.name }}</b><small>{{ pct(g.pct, 0) }} of the month</small></span><span class="r"><b [class.bad]="g.goal_id === null">{{ money(g.monthly) }}</b><small>a month</small></span></div> } @empty { <p class="empty">Shows once a plan runs.</p> }</div>
        </section>
      </div>
    }
    @else if (problem()) { <section class="panel"><p class="err" role="alert">{{ problem() }}</p><button class="btn" (click)="load()">Try again</button></section> }
    @else { <section class="panel"><p role="status">Getting your plans…</p></section> }

    <!-- the add and edit form, one sheet for both -->
    <ng-template #editor>
      <form class="sheet stack editor" (ngSubmit)="save()">
        <h3>{{ editing() ? 'Change ' + editing()!.name : 'Add a SIP' }}</h3>
        @if (!editing()) { <label class="field"><span>Fund or account</span><select class="in" name="si" [(ngModel)]="f.instrument_id" required><option [ngValue]="null" disabled>Choose</option>@for (p of funds(); track p.id) { <option [ngValue]="p.id">{{ p.name }}{{ p.is_open ? '' : ' (closed)' }}</option> }</select></label> }
        <div class="pair">
          <label class="field"><span>Rupees each time</span><input class="in" type="number" inputmode="numeric" min="1" step="any" name="sa" [(ngModel)]="f.amount" required /></label>
          <label class="field"><span>Day of the month, 1 to 28</span><input class="in" type="number" inputmode="numeric" min="1" max="28" name="sd" [(ngModel)]="f.day_of_month" required /></label>
        </div>
        <div class="pair">
          <label class="field"><span>How often</span><select class="in" name="sf" [(ngModel)]="f.frequency"><option value="monthly">Every month</option><option value="quarterly">Every quarter</option><option value="weekly">Every week</option><option value="yearly">Every year</option></select></label>
          <label class="field"><span>Goal it funds</span><select class="in" name="sg" [(ngModel)]="f.goal_id"><option [ngValue]="null">None yet</option>@for (g of goals(); track g.id) { <option [ngValue]="g.id">{{ g.name }}</option> }</select></label>
        </div>
        <label class="field"><span>Notes</span><input class="in" name="sn" [(ngModel)]="f.notes" placeholder="Anything worth remembering" /></label>
        @if (!valid()) { <p class="note">Choose a fund, an amount above zero and a day from 1 to 28.</p> }
        <div class="row2">
          <button class="btn main" [disabled]="!valid() || busy()">{{ editing() ? 'Save changes' : 'Add it' }}</button>
          <button type="button" class="btn line" (click)="close()">Cancel</button>
          @if (editing(); as e) {
            <span class="grow"></span>
            <button type="button" class="btn line" (click)="stop(e)" [disabled]="busy()">{{ sure() === 'stop' + e.id ? 'Yes, stop it' : 'Stop' }}</button>
            <button type="button" class="btn bad" (click)="remove(e)" [disabled]="busy()">{{ sure() === 'del' + e.id ? 'Yes, delete it' : 'Delete' }}</button>
          }
        </div>
      </form>
    </ng-template>
  </div>`,
  styles: [`
    .tiles.five { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
    @media (max-width: 640px) { .tiles.five { grid-template-columns: repeat(2, minmax(0, 1fr)); } .panel-head { flex-wrap: wrap; } }
    .legend.split { margin-top: 10px; } .legend b { color: var(--text); margin-right: 4px; } .bar { margin-top: 4px; }
    table.small { max-width: 480px; }
    .notice { font-size: 14px; } .notice app-icon { color: var(--warn); flex: none; margin-top: 1px; } .notice a { color: var(--accent); font-weight: 600; margin-left: 4px; }
    .name { display: flex; align-items: center; gap: 10px; min-height: 44px; min-width: 0; } .name span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    table.grid td .plain { font-weight: 500; } .none { color: var(--muted); font-size: 14px; }
    .txt.sm { min-height: 36px; gap: 5px; font-size: 14px; } tr.open > td { background: none !important; padding: 0 0 12px; }
    .btn.sm app-icon { margin-left: -2px; }
    .err { margin-bottom: 12px; } .said { font-weight: 600; margin-bottom: 12px; color: var(--text-2); font-size: 14px; }
    .editor { margin-bottom: 14px; gap: 12px; } .editor h3 { font-size: 16px; font-weight: 600; } .grow { flex: 1; }
    .rows .name { min-height: 0; } .rows .btn { flex: none; }
    .narrow { display: none; } .card { display: grid; gap: 8px; padding: 12px 0; } .card .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; } .card .top .r { text-align: right; flex: none; } .card .r b, .card .r small { display: block; }
    .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 14px; font-size: 14px; } .facts > span { display: grid; gap: 3px; justify-items: start; } .facts small { color: var(--muted); } .facts b { font-weight: 600; }
    .sum { min-height: 54px; } .sum .l b { font-weight: 600; }
    @media (max-width: 640px) { .wide { display: none; } .narrow { display: block; } .pair { grid-template-columns: 1fr; } }
    .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; }
  `],
})
export class SipsComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  money = money; pct = pct; num = num; some = some; day = day; group = group; EVERY = EVERY;

  view = signal<SipsView | null>(null);
  problem = signal<string | null>(null);
  error = signal('');
  said = signal('');
  busy = signal(false);
  sure = signal('');
  sort = signal<SortKey>('monthly');
  desc = signal(true);
  split = signal<'chart' | 'table'>('chart');
  old = signal(false);
  /** 'add', a plan's id while it is being edited, or null. */
  sheet = signal<'add' | number | null>(null);
  editing = signal<Sip | null>(null);
  f: Form = this.blank();

  constructor() {
    // read again after every save and every refresh the app makes behind the scenes
    effect(() => { this.data.version(); this.auth.scope(); untracked(() => void this.load()); });
  }

  async load() {
    try { this.view.set(await this.api.get<SipsView>('/sips')); this.problem.set(null); }
    catch (e) { if (!this.view()) this.problem.set(reason(e)); }
  }

  // ── what the server sent, with the computed fields filled in where an older server left them out ──
  private goalName = (id: number | null) => id === null ? null : this.goals().find(g => g.id === id)?.name ?? null;
  plans = computed<Sip[]>(() => (this.view()?.plans ?? []).map(p => {
    const monthly = p.monthly ?? (p.active ? p.amount * (PER_MONTH[p.frequency] ?? 1) : 0);
    return { ...p, monthly, category: p.category ?? null, folio: p.folio ?? folio(p.notes), group: p.group ?? null, last_instalment: p.last_instalment ?? null,
      instalments: p.instalments ?? 0, next_due: p.next_due ?? null, equity_share: p.equity_share ?? SHARE[p.asset_class ?? ''] ?? 0, goal_name: p.goal_name ?? this.goalName(p.goal_id) };
  }));
  active = computed(() => this.plans().filter(p => p.active));
  stopped = computed(() => this.plans().filter(p => !p.active));
  detected = computed<SipDetected[]>(() => (this.view()?.detected ?? []).map(d => ({ ...d, instalments: d.instalments ?? 0, equity_share: d.equity_share ?? SHARE[d.asset_class] ?? 0 })));
  manual = computed(() => this.view()?.manual_buys ?? { count: 0, amount: 0, months: 3 });
  totals = computed(() => {
    const t = this.view()?.totals;
    if (t) return t;
    const a = this.active(), monthly = a.reduce((s, p) => s + p.monthly, 0), equity = a.reduce((s, p) => s + p.monthly * p.equity_share, 0);
    const alternate = a.filter(p => p.asset_class === 'commodity').reduce((s, p) => s + p.monthly, 0);
    return { monthly, yearly: monthly * 12, active: a.length, equity, debt: monthly - equity - alternate, alternate, not_earmarked: a.filter(p => p.goal_id === null).reduce((s, p) => s + p.monthly, 0) };
  });
  slices = computed(() => {
    const t = this.totals(), m = t.monthly || 1;
    return [{ key: 'equity', name: 'Equity', color: 'var(--s1)', value: t.equity }, { key: 'debt', name: 'Debt', color: 'var(--s7)', value: t.debt }, { key: 'alternate', name: 'Alternate', color: 'var(--s4)', value: t.alternate }]
      .map(s => ({ ...s, pct: s.value / m * 100 }));
  });
  byCategory = computed(() => {
    const v = this.view();
    if (v?.by_category) return v.by_category;
    const m = this.totals().monthly || 1, sum = new Map<string, number>();
    for (const p of this.active()) { const k = p.category || group(p.group).name; sum.set(k, (sum.get(k) ?? 0) + p.monthly); }
    return [...sum].map(([category, monthly]) => ({ category, monthly, pct: monthly / m * 100 })).sort((a, b) => b.monthly - a.monthly);
  });
  byGoal = computed(() => {
    const v = this.view();
    if (v?.by_goal) return v.by_goal;
    const m = this.totals().monthly || 1, sum = new Map<number | null, number>();
    for (const p of this.active()) sum.set(p.goal_id, (sum.get(p.goal_id) ?? 0) + p.monthly);
    return [...sum].map(([goal_id, monthly]) => ({ goal_id, name: goal_id === null ? 'Not earmarked' : this.goalName(goal_id) ?? 'A goal', monthly, pct: monthly / m * 100 }))
      .sort((a, b) => (a.goal_id === null ? 1 : 0) - (b.goal_id === null ? 1 : 0) || b.monthly - a.monthly);
  });

  shown = computed(() => {
    const s = this.sort(), d = this.desc() ? -1 : 1;
    const key = (p: Sip): number | string => s === 'name' ? p.name.toLowerCase() : s === 'last' ? (p.last_instalment ?? '') : p.monthly;
    return [...this.active()].sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * d; });
  });
  sortBy(k: SortKey) { if (this.sort() === k) this.desc.set(!this.desc()); else { this.sort.set(k); this.desc.set(k !== 'name'); } }

  /** Goals this portfolio has named, the ones a plan can be pointed at. */
  goals = computed<Goal[]>(() => (this.data.answers()?.goals ?? []).filter(g => typeof g.id === 'number'));
  funds = computed(() => this.data.positions().filter(p => p.id > 0 && FUNDS.includes(p.asset_class))
    .sort((a, b) => (b.is_open ? 1 : 0) - (a.is_open ? 1 : 0) || a.name.localeCompare(b.name)));

  // ── words ──
  nth = (d: number) => d + (d % 10 === 1 && d !== 11 ? 'st' : d % 10 === 2 && d !== 12 ? 'nd' : d % 10 === 3 && d !== 13 ? 'rd' : 'th');
  under = (p: Sip) => p.folio ? 'Folio ' + p.folio : p.category || group(p.group).name;
  when = (p: Sip) => p.frequency === 'monthly' ? 'on the ' + this.nth(p.day_of_month) : money(p.amount) + ' ' + (EVERY[p.frequency] ?? p.frequency);
  part = (v: number) => Math.round(v) ? money(v) : '–';

  // ── the form ──
  private blank(): Form { return { instrument_id: null, amount: null, day_of_month: 5, frequency: 'monthly', goal_id: null, notes: '' }; }
  valid = () => !!(this.editing() || this.f.instrument_id) && (this.f.amount ?? 0) > 0 && this.f.day_of_month >= 1 && this.f.day_of_month <= 28;
  startAdd() { this.editing.set(null); this.f = this.blank(); this.sure.set(''); this.error.set(''); this.sheet.set(this.sheet() === 'add' ? null : 'add'); }
  startEdit(p: Sip) {
    if (this.sheet() === p.id) { this.close(); return; }
    this.editing.set(p); this.sure.set(''); this.error.set('');
    this.f = { instrument_id: p.instrument_id, amount: p.amount, day_of_month: p.day_of_month, frequency: (p.frequency as Frequency) || 'monthly', goal_id: p.goal_id, notes: p.notes ?? '' };
    this.sheet.set(p.id);
  }
  close() { this.sheet.set(null); this.editing.set(null); this.sure.set(''); }

  private async act(f: () => Promise<unknown>, said: string) {
    this.error.set(''); this.said.set(''); this.busy.set(true);
    try { await f(); this.said.set(said); this.close(); this.data.saved(); }
    catch (e) { this.error.set(reason(e)); }
    finally { this.busy.set(false); }
  }

  save() {
    if (!this.valid()) return;
    const e = this.editing(), f = this.f, notes = f.notes.trim() || null;
    if (e) {
      const to: Record<string, unknown> = {};
      if (+f.amount! !== e.amount) to['amount'] = +f.amount!;
      if (+f.day_of_month !== e.day_of_month) to['day_of_month'] = +f.day_of_month;
      if (f.frequency !== e.frequency) to['frequency'] = f.frequency;
      if (f.goal_id !== e.goal_id) to['goal_id'] = f.goal_id;
      if (notes !== (e.notes ?? null)) to['notes'] = notes;
      if (!Object.keys(to).length) { this.close(); return; }
      return this.act(() => this.api.put(`/sips/${e.id}`, to), `${e.name} changed.`);
    }
    return this.act(() => this.api.post('/sips', { instrument_id: f.instrument_id, amount: +f.amount!, day_of_month: +f.day_of_month, frequency: f.frequency, goal_id: f.goal_id, notes, start_date: today(), active: 1 }),
      'Added. The app will ask you to confirm each instalment.');
  }
  /** Stop keeps the record; the plan moves under "stopped plans" with today as its last day. */
  stop(p: Sip) { if (this.sure() !== 'stop' + p.id) { this.sure.set('stop' + p.id); return; } void this.act(() => this.api.put(`/sips/${p.id}`, { active: 0, end_date: today() }), `${p.name} stopped.`); }
  remove(p: Sip) { if (this.sure() !== 'del' + p.id) { this.sure.set('del' + p.id); return; } void this.act(() => this.api.del(`/sips/${p.id}`), `${p.name} deleted.`); }
  /** A repeating purchase becomes a plan, with the amount and day the ledger shows. */
  adopt(d: SipDetected) { void this.act(() => this.api.post('/sips', { instrument_id: d.instrument_id, amount: d.amount, day_of_month: Math.min(28, Math.max(1, d.day_of_month)), frequency: 'monthly', start_date: today(), active: 1 }), `${d.name} is now a plan.`); }
}
