import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { GoalDrift, GroupKey, Rebalance, RebalanceRow } from '../data/types';
import { GROUPS, group, money, num, pct, plain, some } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type Targets = 'mine' | 'suggested';
/** New money only: allow_sell=0. Allow sells: allow_sell=1 and no new money. Both: allow_sell=1 with the new money. */
type How = 'new' | 'sell' | 'both';
/** One holding the server would sell inside a group, as tax.plan_sales lists it. */
interface Sell { instrument_id: number; name: string; qty: number; proceeds: number; gain: number; tax: number | null; order?: string; }

const KEYS = Object.keys(GROUPS) as GroupKey[];
const ACTION: Record<GoalDrift['action'], string> = { hold: 'Hold', 'add debt': 'Add debt', 'add equity': 'Add equity' };

/** What you hold against what you want: the gap per group, what to buy or sell to close it, where the monthly SIP
 *  should point, what a market move does to the mix, and how far each goal has drifted from its own path. */
@Component({
  selector: 'page-rebalance',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <!-- head and controls -->
    <section class="panel">
      <div class="panel-head"><div><span class="eyebrow">Rebalance</span><h2>What you hold against what you want</h2></div>
        @if (loading() && view()) { <span class="working" role="status">Working it out…</span> }</div>
      <div class="controls">
        <div class="ctl"><span class="lbl">Targets</span>
          <div class="seg" role="group" aria-label="Targets">
            <button [class.on]="targets() === 'mine'" [attr.aria-pressed]="targets() === 'mine'" [disabled]="!hasMine()" (click)="pick.set('mine')">Mine</button>
            <button [class.on]="targets() === 'suggested'" [attr.aria-pressed]="targets() === 'suggested'" [disabled]="!hasSuggested()" (click)="pick.set('suggested')">Suggested</button>
          </div>
          @if (!hasMine()) { <small class="hint">No targets of your own yet{{ hasSuggested() ? '; the suggested mix is used' : '' }}.</small> }
          @else if (!hasSuggested()) { <small class="hint">No suggested mix: the app has no profile for this portfolio yet.</small> }
          @else if (profile()) { <small class="hint">Suggested for a {{ profile() }} profile.</small> }
        </div>
        @if (auth.canWrite()) { <div class="ctl"><span class="lbl">&nbsp;</span><button class="btn line" (click)="openSheet()" [attr.aria-expanded]="sheet()">Set targets</button></div> }
        <label class="ctl field"><span class="lbl">New money, rupees</span><input class="in" type="number" inputmode="numeric" min="0" step="any" placeholder="0" [ngModel]="cash()" (ngModelChange)="cash.set($event)" [disabled]="how() === 'sell'" aria-label="New money to invest, in rupees" /></label>
        <div class="ctl"><span class="lbl">How</span>
          <div class="seg" role="group" aria-label="How to close the gaps">
            <button [class.on]="how() === 'new'" [attr.aria-pressed]="how() === 'new'" (click)="how.set('new')">New money only</button>
            <button [class.on]="how() === 'sell'" [attr.aria-pressed]="how() === 'sell'" (click)="how.set('sell')">Allow sells</button>
            <button [class.on]="how() === 'both'" [attr.aria-pressed]="how() === 'both'" (click)="how.set('both')">Both</button>
          </div>
        </div>
      </div>

      @if (sheet()) {
        <form class="sheet stack editor" (ngSubmit)="savePlan()">
          <h3>Your targets</h3>
          <p class="lead">What share of everything each group should be. {{ who() }}</p>
          <div class="grid3">@for (k of keys; track k) {
            <label class="field"><span><i class="dot" [style.background]="group(k).color"></i> {{ group(k).name }}, %</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" [name]="k" [ngModel]="plan()[k]" (ngModelChange)="part(k, $event)" /></label>
          }</div>
          <p class="sum" [class.err]="total() !== 100" role="status">{{ total() === 100 ? 'Adds up to 100%.' : 'Adds up to ' + num(total(), 1) + '%; it needs to be 100%.' }}</p>
          @if (planError()) { <p class="err" role="alert">{{ planError() }}</p> }
          <div class="row2">
            <button class="btn main" [disabled]="total() !== 100 || saving()">{{ saving() ? 'Saving…' : 'Save targets' }}</button>
            @if (hasSuggested()) { <button type="button" class="btn line" (click)="useSuggested()">Use the suggested mix</button> }
            <button type="button" class="btn line" (click)="sheet.set(false)">Cancel</button>
          </div>
        </form>
      }
    </section>

    @if (view() && problem()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>{{ problem() }} The figures below are from the last read. <button class="txt sm" (click)="load()">Try again</button></div></div> }
    @if (view(); as v) {
      <!-- the figures -->
      <section class="panel">
        <div class="tiles four">
          <div class="tile"><span class="label">Drift</span><span class="value">{{ num(drift(), 1) }} pts</span><span class="sub">points away from target</span></div>
          <div class="tile"><span class="label">To move</span><span class="value">{{ money(toMove()) }}</span><span class="sub">with the way you chose</span></div>
          <div class="tile"><span class="label">Sells</span><span class="value">{{ v.sells_total > 0 ? money(v.sells_total) : 'None' }}</span><span class="sub">{{ v.sells_total > 0 ? (v.tax_total !== null ? 'tax about ' + money(v.tax_total) : 'tax not worked out') : 'no sales' }}</span></div>
          <div class="tile"><span class="label">Shortfall</span><span class="value" [class.warn]="v.shortfall > 0">{{ v.shortfall > 0 ? money(v.shortfall) : 'Covered' }}</span><span class="sub">{{ v.shortfall > 0 ? 'more than the new money' : 'the gaps are closed this way' }}</span></div>
        </div>
      </section>

      <!-- the drift table -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">By group</span><h2>{{ heading() }}</h2></div></div>
        <div class="table-wrap"><table class="grid">
          <thead><tr>
            <th>Group</th><th class="r hide-sm">Now</th><th class="r hide-sm">Target</th><th class="r">Gap</th><th class="hide-sm">Action</th><th class="r">Amount</th><th class="r hide-sm">After</th><th class="r hide-sm">SIP now</th>
          </tr></thead>
          <tbody>@for (r of v.rows; track r.key) {
            <tr>
              <td><a class="name" [routerLink]="['/g', r.key]"><i class="dot" [style.background]="group(r.key).color"></i><span><b>{{ group(r.key).name }}</b><small class="only-sm">{{ word(r) }} · {{ money(r.current) }} · {{ pct(r.current_pct) }} of {{ pct(r.target_pct, 0) }}</small></span></a></td>
              <td class="r hide-sm"><b>{{ money(r.current) }}</b><small>{{ pct(r.current_pct) }}<span class="only-sm"> of {{ pct(r.target_pct, 0) }}</span></small></td>
              <td class="r hide-sm">{{ pct(r.target_pct) }}</td>
              <td class="r" [class.warn]="over(r)" [class.bad]="under(r)">{{ pp(gap(r)) }}<small>{{ over(r) ? 'over' : under(r) ? 'under' : 'on target' }}</small></td>
              <td class="hide-sm"><span class="chip" [class.accent]="r.action === 'buy'" [class.warn]="r.action === 'sell'">{{ word(r) }}</span></td>
              <td class="r"><b>{{ r.action === 'hold' ? (r.let_mature ? money(r.let_mature) : '–') : money(r.amount) }}</b>@if (r.action === 'hold' && r.let_mature) { <small>stays until it matures</small> }</td>
              <td class="r hide-sm">{{ pct(r.after_pct) }}</td>
              <td class="r hide-sm">{{ r.sip_now ? money(r.sip_now) : '–' }}@if (r.months_to_close !== null) { <small>closes in {{ some(r.months_to_close, 'mo', 'mo') }}</small> }</td>
            </tr>
          } @empty { <tr><td colspan="8"><p class="empty">Nothing held yet, so there is nothing to compare with a target.</p></td></tr> }</tbody>
          @if (v.rows.length > 1) {
            <tfoot><tr><td>{{ some(v.rows.length, 'group') }}</td><td class="r hide-sm">{{ money(v.total) }}</td><td class="hide-sm"></td><td class="r">{{ num(drift(), 1) }} pts</td><td class="hide-sm"></td><td class="r">{{ money(toMove()) }}</td><td class="hide-sm"></td><td class="r hide-sm">{{ sipNow() ? money(sipNow()) : '–' }}</td></tr></tfoot>
          }
        </table></div>
        @if (v.not_sold > 0) { <p class="note">{{ money(v.not_sold) }} over target sits in groups the app will not sell: EPF stays locked, and deposits and loans are left to mature.</p> }
        @for (r of selling(); track r.key) {
          <details><summary>What to sell in {{ group(r.key).name }}: {{ some(sells(r).length, 'holding') }}{{ r.tax !== null && r.tax !== undefined ? ', tax about ' + money(r.tax) : '' }}</summary>
            <div class="table-wrap"><table class="grid small"><thead><tr><th>Holding</th><th class="r hide-sm">Units</th><th class="r">Gain</th><th class="r">Tax</th></tr></thead>
              <tbody>@for (s of sells(r); track s.instrument_id) { <tr><td><a class="name" [routerLink]="['/h', s.instrument_id]"><span><b>{{ s.name }}</b><small>{{ money(s.proceeds) }} back{{ s.order ? ', ' + s.order : '' }}</small></span></a></td><td class="r hide-sm">{{ num(s.qty, 3) }}</td><td class="r" [class.bad]="s.gain < 0">{{ money(s.gain) }}</td><td class="r">{{ s.tax === null ? '–' : money(s.tax) }}</td></tr> }</tbody>
            </table></div></details>
        }
        @if (selling().length && v.tax_note) { <p class="note">{{ plain(v.tax_note) }}</p> }
      </section>

      <div class="cols-2">
        <!-- the SIP plan -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Point your SIP</span><h2>{{ v.sip.monthly ? money(v.sip.monthly) + ' a month' : 'No SIP plan is set' }}</h2></div></div>
          @if (!v.sip.monthly) { <p class="lead">No SIP plan is set; add one on <a routerLink="/sips">SIPs</a> and this shows where each month's money should go to close the gaps without selling.</p> }
          @else {
            @if (v.sip.text) { <p class="lead">{{ plain(v.sip.text) }}</p> }
            @if (v.sip.redirect.length) {
              <div class="rows">@for (m of v.sip.redirect; track m.from_key + m.to_key) {
                <div><span class="l"><b><i class="dot" [style.background]="group(m.from_key).color"></i> {{ group(m.from_key).name }} <app-icon name="chevronRight" [size]="14" /> <i class="dot" [style.background]="group(m.to_key).color"></i> {{ group(m.to_key).name }}</b><small>move each month</small></span><span class="r"><b>{{ money(m.amount) }}</b><small>a month</small></span></div>
              }</div>
            } @else if (v.sip.text) { <p class="note">Nothing to move: the SIP already points where the gaps are.</p> }
            @else { <p class="note">The SIP plan appears once the server works out where each month's money should go.</p> }
            @if (v.sip.months_to_close !== null) { <p class="lead">Every gap closes in about {{ some(v.sip.months_to_close, 'month') }} if all of the SIP goes to the groups under target first.</p> }
            @if (afterMix().length) {
              <p class="cap">The mix once the gaps are closed</p>
              <div class="bar" aria-hidden="true">@for (s of afterMix(); track s.key) { <i [style.flex]="s.pct" [style.background]="s.color" [title]="s.name + ' ' + pct(s.pct, 0)"></i> }</div>
              <div class="legend">@for (s of afterMix(); track s.key) { <span><i class="swatch" [style.background]="s.color"></i>{{ s.name }} <b>{{ pct(s.pct, 0) }}</b></span> }</div>
            }
          }
        </section>

        <!-- market shocks -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">If the market moves</span><h2>Your mix after a swing</h2></div></div>
          @if (v.shocks.length) {
            <div class="table-wrap"><table class="grid small"><thead><tr><th>Shock</th><th class="r">Now value</th><th class="r hide-sm">Now equity</th><th class="r hide-sm">After value</th><th class="r">After equity</th></tr></thead>
              <tbody>@for (s of v.shocks; track s.shock_pct) {
                <tr><td><b [class.bad]="s.shock_pct < 0" [class.good]="s.shock_pct > 0">{{ s.shock_pct > 0 ? '+' : '−' }}{{ num(abs(s.shock_pct), 0) }}%</b></td><td class="r">{{ money(s.now_value) }}</td><td class="r hide-sm">{{ pct(s.now_equity_pct, 0) }}</td><td class="r hide-sm"><b>{{ money(s.after_value) }}</b></td><td class="r">{{ pct(s.after_equity_pct, 0) }}</td></tr>
              }</tbody></table></div>
          } @else { <p class="lead">Shows what each swing in equity does to your worth now, and after the moves above.</p> }
          <p class="note">Symmetric moves on your effective equity share; not a forecast.</p>
        </section>
      </div>

      <!-- goals -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Inside each goal</span><h2>{{ v.goals.length ? goalSays() : 'No goals yet' }}</h2></div><a class="txt" routerLink="/goals">{{ v.goals.length ? 'Goals' : 'Add a goal' }}</a></div>
        <p class="lead">Each goal has its own path: it holds your mix until ten years out, then steps equity down to nothing on the date. Drift is how far the goal's equity sits from that path today.</p>
        @if (v.goals.length) {
          <div class="table-wrap"><table class="grid">
            <thead><tr><th>Goal</th><th class="r hide-sm">Years left</th><th class="r hide-sm">Equity now</th><th class="r hide-sm">On the path</th><th class="r">Drift</th><th class="hide-sm">Action</th><th class="r">Amount</th></tr></thead>
            <tbody>@for (g of v.goals; track g.id) {
              <tr>
                <td><span class="name"><span><b>{{ g.name }}</b><small>@if (g.unmapped) { <span class="muted">not mapped</span> } @else { {{ num(g.years_left, 1) }} years left<span class="only-sm"> · equity {{ pct(g.equity_now_pct, 0) }}, path {{ pct(g.equity_path_pct, 0) }} · {{ ACTION[g.action].toLowerCase() }}</span> }</small></span></span></td>
                <td class="r hide-sm">{{ g.unmapped ? '–' : num(g.years_left, 1) }}</td>
                <td class="r hide-sm">{{ g.unmapped ? '–' : pct(g.equity_now_pct, 0) }}</td>
                <td class="r hide-sm">{{ g.unmapped ? '–' : pct(g.equity_path_pct, 0) }}@if (!g.unmapped && g.alternate_pct > 0) { <small>{{ pct(g.alternate_pct, 0) }} alternate</small> }</td>
                <td class="r" [class.bad]="outside(g)">{{ g.unmapped ? '–' : pp(g.drift_pct) }}<small>{{ g.unmapped ? 'no holdings yet' : outside(g) ? 'past ±' + num(g.tolerance_pct, 0) : 'within ±' + num(g.tolerance_pct, 0) }}</small></td>
                <td class="hide-sm">@if (g.unmapped) { <span class="muted">not mapped</span> } @else { <span class="chip" [class.accent]="g.action === 'add equity'" [class.warn]="g.action === 'add debt'">{{ ACTION[g.action] }}</span> }</td>
                <td class="r"><b>{{ g.unmapped || g.action === 'hold' ? '–' : money(g.amount) }}</b></td>
              </tr>
            }</tbody></table></div>
        } @else { <p class="note">No goals yet. <a routerLink="/goals">Name one</a> and its drift from the path shows here.</p> }
      </section>

      <div class="notice"><app-icon name="info" [size]="18" /><div>Rows are asset classes, never schemes: the app never says what to buy. Taxes are estimates at today's rules, from the lots the ledger holds. Targets are yours or the suggested mix; the app does not know your plans beyond them.</div></div>
    }
    @else if (problem()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>{{ problem() }} <button class="txt sm" (click)="load()">Try again</button></div></div> }
    @else { <section class="panel"><p role="status">Working out the moves…</p></section> }
  </div>`,
  styles: [`
    .working { font-size: 14px; color: var(--muted); white-space: nowrap; }
    .controls { display: flex; flex-wrap: wrap; gap: 12px 18px; align-items: flex-start; }
    .ctl { display: grid; gap: 6px; } .ctl .lbl { font-size: 14px; color: var(--text-2); font-weight: 500; } .ctl .seg button { min-height: 38px; }
    .ctl .seg button:disabled { opacity: .45; cursor: default; } .ctl .in { width: 180px; } .hint { font-size: 14px; color: var(--muted); max-width: 320px; }
    .editor { margin-top: 14px; gap: 12px; } .editor h3 { font-size: 16px; font-weight: 600; } .editor .lead { margin-bottom: 0; }
    .grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; } .field > span .dot { vertical-align: 0; margin-right: 2px; }
    .sum { font-size: 14px; font-weight: 600; color: var(--text-2); }
    .tiles.four { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
    .name { display: flex; align-items: center; gap: 10px; min-height: 40px; min-width: 0; } .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    table.grid td small { font-size: 14px; color: var(--muted); } table.grid td.warn small, table.grid td.bad small { color: inherit; }
    table.small { max-width: 640px; } details { margin-top: 10px; } details > summary { font-size: 14px; }
    .rows .l b { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-weight: 600; } .rows .l b app-icon { color: var(--muted); }
    .cap { font-size: 14px; color: var(--text-2); margin: 14px 0 6px; } .legend { margin-top: 8px; } .legend b { color: var(--text); }
    .muted { color: var(--muted); } .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; }
    .notice { font-size: 14px; } .notice app-icon { flex: none; margin-top: 1px; color: var(--muted); } .notice.bad app-icon { color: var(--bad); }
    .txt.sm { min-height: 36px; font-size: 14px; margin-left: 6px; } .lead a, .note a { color: var(--accent); font-weight: 600; }
    .only-sm { display: none; }
    @media (max-width: 640px) {
      .hide-sm { display: none; } .only-sm { display: inline; } small.only-sm { display: block; } .panel-head { flex-wrap: wrap; }
      .tiles.four { grid-template-columns: repeat(2, minmax(0, 1fr)); } .grid3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .ctl .in { width: 100%; } .controls > .ctl { width: 100%; } .ctl .seg { flex-wrap: wrap; } .ctl .seg button { min-height: 44px; }
    }
  `],
})
export class RebalanceComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  money = money; pct = pct; num = num; some = some; group = group; plain = plain; keys = KEYS; ACTION = ACTION;
  abs = Math.abs;

  view = signal<Rebalance | null>(null);
  problem = signal<string | null>(null);
  loading = signal(false);
  /** Which targets the reader chose; null follows what the portfolio has. */
  pick = signal<Targets | null>(null);
  how = signal<How>('new');
  cash = signal<number | null>(null);
  sheet = signal(false);
  plan = signal<Record<string, number | null>>({});
  planError = signal('');
  saving = signal(false);

  hasMine = computed(() => !!this.data.overview()?.targets.has_mine);
  hasSuggested = computed(() => Object.values(this.data.overview()?.targets.suggested.mix ?? {}).some(v => (v ?? 0) > 0));
  profile = computed(() => this.data.overview()?.targets.suggested.profile ?? '');
  targets = computed<Targets>(() => this.pick() ?? (this.hasMine() || !this.hasSuggested() ? 'mine' : 'suggested'));
  who = computed(() => this.auth.canSwitch() ? (this.auth.member() ? `These are ${this.auth.showing()}'s targets.` : "These are the family's targets; to set one person's, choose their name first.") : '');

  private run = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private last = '';
  constructor() {
    // read again when the inputs change or the app has new figures; typing a sum waits 300 ms for the next key
    effect(() => {
      const key = JSON.stringify([this.data.version(), this.auth.scope(), this.targets(), this.how()]);
      this.cash();
      untracked(() => {
        clearTimeout(this.timer);
        const now = key !== this.last;
        this.last = key;
        this.timer = setTimeout(() => void this.load(), now ? 0 : 300);
      });
    });
  }

  async load() {
    const run = ++this.run, how = this.how();
    this.loading.set(true);
    try {
      const v = await this.api.get<Rebalance>('/overview/rebalance', { new_money: how === 'sell' ? 0 : Math.max(0, +(this.cash() ?? 0) || 0), allow_sell: how === 'new' ? 0 : 1, targets: this.targets() });
      if (run !== this.run) return;
      this.view.set(v); this.problem.set(null);
    } catch (e) { if (run === this.run) this.problem.set(reason(e)); }
    finally { if (run === this.run) this.loading.set(false); }
  }

  // ── the figures ──
  rows = computed<RebalanceRow[]>(() => this.view()?.rows ?? []);
  drift = computed(() => this.rows().reduce((s, r) => s + Math.abs(r.current_pct - r.target_pct), 0) / 2);
  toMove = computed(() => this.rows().filter(r => r.action === 'buy').reduce((s, r) => s + r.amount, 0));
  sipNow = computed(() => this.rows().reduce((s, r) => s + (r.sip_now ?? 0), 0));
  selling = computed(() => this.rows().filter(r => r.action === 'sell' && this.sells(r).length));
  sells = (r: RebalanceRow): Sell[] => (r.sells ?? []) as Sell[];
  heading = computed(() => {
    const n = this.rows().filter(r => r.action !== 'hold').length, d = this.drift();
    return d < 1 ? 'On target' : n ? `${some(n, 'group')} to move, ${num(d, 1)} points off` : `${num(d, 1)} points off target`;
  });
  afterMix = computed(() => {
    const a = this.view()?.sip.after ?? {};
    return KEYS.filter(k => (a[k] ?? 0) > 0).map(k => ({ key: k, name: group(k).name, color: group(k).color, pct: a[k] }));
  });
  goalSays = computed(() => {
    const g = this.view()?.goals ?? [], off = g.filter(x => !x.unmapped && this.outside(x)).length;
    return off ? `${off} of ${some(g.length, 'goal')} past tolerance` : `${some(g.length, 'goal')} on their paths`;
  });

  // ── words ──
  gap = (r: RebalanceRow) => r.current_pct - r.target_pct;
  over = (r: RebalanceRow) => this.gap(r) >= 0.5;
  under = (r: RebalanceRow) => this.gap(r) <= -0.5;
  /** +3.2 pp, −1.0 pp: a gap in percentage points. */
  pp = (v: number) => (v >= 0.05 ? '+' : v <= -0.05 ? '−' : '') + Math.abs(v).toFixed(1) + ' pp';
  word = (r: RebalanceRow) => r.action === 'buy' ? 'Buy' : r.action === 'sell' ? 'Sell' : r.locked ? 'Locked' : r.let_mature ? 'Let it mature' : 'Hold';
  outside = (g: GoalDrift) => Math.abs(g.drift_pct) > g.tolerance_pct;

  // ── targets of your own ──
  total = computed(() => Math.round(Object.values(this.plan()).reduce<number>((s, v) => s + (+(v ?? 0) || 0), 0) * 10) / 10);
  part(k: string, v: number | null) { this.plan.update(p => ({ ...p, [k]: v })); }
  openSheet() {
    if (this.sheet()) { this.sheet.set(false); return; }
    const o = this.data.overview(), mine = this.data.settings().groupTargets ?? o?.targets.mine ?? null;
    const from = mine && Object.keys(mine).length ? mine : o?.targets.suggested.mix ?? {};
    this.plan.set(Object.fromEntries(KEYS.map(k => [k, from[k] ?? 0])));
    this.planError.set(''); this.sheet.set(true);
  }
  useSuggested() { const m = this.data.overview()?.targets.suggested.mix ?? {}; this.plan.set(Object.fromEntries(KEYS.map(k => [k, m[k] ?? 0]))); }
  async savePlan() {
    if (this.total() !== 100 || this.saving()) return;
    this.saving.set(true); this.planError.set('');
    try {
      await this.data.saveSetting('groupTargets', Object.fromEntries(KEYS.map(k => [k, +(this.plan()[k] ?? 0) || 0])));
      this.pick.set('mine'); this.sheet.set(false);
    } catch (e) { this.planError.set(reason(e)); }
    finally { this.saving.set(false); }
  }
}
