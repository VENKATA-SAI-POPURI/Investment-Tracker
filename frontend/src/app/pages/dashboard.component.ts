import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { Goal, Health, NetPoint } from '../data/types';
import { day, group, hidden, money, month, num, pct, plain, some } from '../data/words';
import { ChartComponent, Series } from '../parts/chart.component';
import { DonutComponent } from '../parts/donut.component';
import { GaugeComponent } from '../parts/gauge.component';
import { jobs } from '../parts/jobs';

const PRICED = ['equity', 'mutual_fund', 'commodity', 'nps'];
const INFLATION = 6; // the house view, as the server uses in its projections
type Over = 'all' | '5y' | '3y' | '1y';

/** Net worth, investments and other assets month by month, as lines on one axis. Null until there are two month-ends. */
function netLines(pts: NetPoint[]): { dates: string[]; series: Series[] } | null {
  if (pts.length < 2) return null;
  return { dates: pts.map(p => p.date), series: [
    { name: 'Net worth', color: 'var(--s1)', values: pts.map(p => p.total) },
    { name: 'Investments', color: 'var(--muted)', dash: '6 5', values: pts.map(p => p.investments) },
    { name: 'Other assets', color: 'var(--text-2)', dash: '2 4', thin: true, values: pts.map(p => p.owned) },
  ] };
}
/** Good above 70, fair above 55, else needs care: the same cuts the server's grade uses. */
const tone = (score: number) => score >= 70 ? 'var(--good)' : score >= 55 ? 'var(--warn)' : 'var(--bad)';

/** The first screen: what it is all worth, how it has done against the market, where it sits, and what needs you. */
@Component({
  selector: 'page-dashboard',
  standalone: true,
  imports: [RouterLink, ChartComponent, DonutComponent, GaugeComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    @if (data.overview(); as o) {
      <!-- the figures that matter -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">{{ auth.showing() }}</span><h2>{{ o.as_of ? 'As of ' + day(o.as_of) : 'Right now' }} · {{ some(counts().all, 'holding') }}</h2></div>
          <div class="seg" role="group" aria-label="Returns"><button [class.on]="!theme.real()" (click)="theme.setReal(false)">Nominal</button><button [class.on]="theme.real()" (click)="theme.setReal(true)">Real</button></div></div>
        <div class="tiles six">
          <div class="tile first"><span class="label">Worth now</span><span class="value">{{ money(o.totals.value) }}</span><span class="sub">{{ money(o.totals.put_in) }} put in</span></div>
          <div class="tile"><span class="label">Today</span><span class="value" [class.good]="(o.totals.day_change ?? 0) > 0" [class.bad]="(o.totals.day_change ?? 0) < 0">{{ o.totals.day_change === null ? '–' : money(o.totals.day_change) }}</span><span class="sub">{{ priced().n }} of {{ priced().m }} holdings priced today</span></div>
          <div class="tile"><span class="label">Gain</span><span class="value" [class.bad]="o.totals.gain < 0">{{ money(o.totals.gain) }}</span><span class="sub" [class.bad]="o.totals.gain < 0">{{ pct(o.totals.put_in ? o.totals.gain / o.totals.put_in * 100 : null) }} on what was put in</span></div>
          <div class="tile"><span class="label">A year{{ theme.real() ? ', after inflation' : '' }}</span><span class="value" [class.bad]="(o.totals.xirr ?? 0) < 0">{{ pct(rate(o.totals.xirr)) }}</span><span class="sub">XIRR over {{ withFlows().n }} of {{ withFlows().m }} holdings</span></div>
          @if (data.net(); as n) { <a class="tile link" routerLink="/assets"><span class="label">Net worth</span><span class="value">{{ money(n.total) }}</span><span class="sub">{{ n.owed ? 'after ' + money(n.owed) + ' still owed' : 'with ' + money(n.owned) + ' of other assets' }}</span></a> }
        </div>
      </section>

      <!-- what needs you -->
      @if (todo().length) {
        <section class="panel todo">
          <div class="panel-head"><div><span class="eyebrow">Needs you</span><h2>{{ some(todo().length, 'thing') }} to look at</h2></div></div>
          <div class="rows">@for (j of (allJobs() ? todo() : todo().slice(0, 3)); track j.id) { <div><span class="l"><b>{{ j.title }}</b><small>{{ j.detail }}</small></span><a class="btn sm" [routerLink]="j.link" [queryParams]="j.query">{{ j.go }}</a></div> }</div>
          @if (todo().length > 3) { <button class="txt" (click)="allJobs.set(!allJobs())" [attr.aria-expanded]="allJobs()">{{ allJobs() ? 'Show fewer' : 'And ' + (todo().length - 3) + ' more' }}</button> }
        </section>
      }

      <!-- you against the market -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">You against the market</span><h2>{{ race() ? (ahead() >= 0 ? 'Ahead by ' + money(ahead()) : 'Behind by ' + money(-ahead())) : 'Your worth over time' }}</h2></div>
          <div class="seg tabs" role="group" aria-label="Over"><button [class.on]="over() === 'all'" (click)="over.set('all')">All</button><button [class.on]="over() === '5y'" (click)="over.set('5y')">5y</button><button [class.on]="over() === '3y'" (click)="over.set('3y')">3y</button><button [class.on]="over() === '1y'" (click)="over.set('1y')">1y</button></div></div>
        @if (race()) { <p class="lead">The same money in the market, on the same days, would be {{ money(o.market.end_value) }}: {{ pct(rate(o.market.xirr)) }} a year against your {{ pct(rate(o.totals.xirr)) }}.</p> }
        @if (chart(); as c) { <time-chart [dates]="c.dates" [series]="c.series" label="Your worth, the same money in the market, and what you had put in, over time" /> }
        @else { <p class="note">The line appears once there is more than one day of history.</p> }
        @if (lag().length) { <p class="note">What held you back: @for (d of lag(); track $index; let last = $last) { <a [routerLink]="d.id ? ['/h', d.id] : ['/g', d.key ?? d.group]">{{ d.name }}</a>{{ last ? '.' : ', ' }} }</p> }
      </section>

      <div class="cols-2">
        <!-- net worth -->
        <section class="panel" [class.span2]="!health()">
          <div class="panel-head"><div><span class="eyebrow">Net worth</span><h2>{{ money(data.net()?.total ?? o.totals.value) }}</h2></div></div>
          @if (data.net(); as n) {
            @if (change(); as c) {
              <p class="lead">@if (c.year; as y) { <b [class.good]="y.amount > 0" [class.bad]="y.amount < 0">{{ signed(y.amount) }}</b> in 12 months{{ y.pct === null ? '' : ' (' + pct(y.pct) + ')' }}, } <b [class.good]="c.start.amount > 0" [class.bad]="c.start.amount < 0">{{ signed(c.start.amount) }}</b> since {{ month(c.since) }}.</p>
            }
            @if (netChart(); as c) { <time-chart [dates]="c.dates" [series]="c.series" label="Net worth, investments and other assets at each month-end" /> }
            @else { <p class="lead">The line appears once there is more than one month-end of history.</p> }
            <div class="bar nw" aria-hidden="true"><i [style.flex]="n.investments" style="background: var(--s1)"></i><i [style.flex]="n.owned" style="background: var(--s7)"></i>@if (n.owed) { <i [style.flex]="n.owed" style="background: var(--s8)"></i> }</div>
            <div class="legend" [title]="plain(n.net_note)"><span><i class="swatch" style="background: var(--s1)"></i>Investments {{ money(n.investments) }}</span><span><i class="swatch" style="background: var(--s7)"></i>Other assets {{ money(n.owned) }}</span>@if (n.owed) { <span><i class="swatch" style="background: var(--s8)"></i>Loans −{{ money(n.owed) }}</span> }</div>
            <a class="txt" routerLink="/assets">{{ n.rows.length ? 'Update bank, property and loans' : 'Add bank, property and loans' }}</a>
          }
        </section>

        <!-- health: five parts, each scored out of 100 and weighted -->
        @if (health(); as h) {
          <section class="panel">
            <div class="panel-head"><div><span class="eyebrow">Health</span><h2>{{ h.grade }} · {{ h.score }} of 100</h2></div></div>
            <div class="hd">
              <div class="ring" role="img" [attr.aria-label]="'Health score ' + h.score + ' of 100, ' + h.grade"><ring-gauge [rings]="ring()" /><div class="c"><b class="dn">{{ h.score }}</b><small>{{ h.grade }}</small></div></div>
              <div class="parts">
                @for (c of h.components; track c.key) {
                  <div class="part"><div class="ph"><b>{{ c.label }}</b><span [style.color]="tone(c.score)">{{ c.score }} of 100</span></div>
                    <div class="meter" aria-hidden="true"><i [style.width.%]="c.score" [style.background]="tone(c.score)"></i></div></div>
                }
              </div>
            </div>
            @if (h.focus.label) { <p class="note">Start with {{ h.focus.label.toLowerCase() }}: {{ plain(h.focus.note) }}</p> }
            <details class="why"><summary>Why each part scored this</summary>
              <div class="rows">@for (c of missing(); track c.key) { <div><span class="l"><b>{{ c.label }}</b>@if (c.note) { <small>{{ plain(c.note) }}</small> }</span><span class="r"><b>−{{ num(c.missing, 1) }}</b><small>of {{ c.weight }} points</small></span></div> }</div>
              <p class="note">Each part is scored 0 to 100, then counted by its weight; the weights add up to 100.</p>
            </details>
          </section>
        }
      </div>

      <div class="cols-3">
        <!-- where it sits -->
        <section class="panel span2">
          <div class="panel-head"><div><span class="eyebrow">Where your money sits</span><h2>{{ some(rows().length, 'group') }}, largest first</h2></div><a class="txt" routerLink="/holdings">All holdings</a></div>
          <div class="sits">
            <ring-donut [parts]="parts()" [lit]="lit()" (picked)="go($event)" label="How the money is split between groups; the table has the figures"><b class="dn">{{ money(o.totals.value) }}</b><small>in all</small></ring-donut>
            <div class="table-wrap"><table class="grid"><thead><tr><th>Group</th><th class="r">Share</th><th class="r hide-sm">Put in</th><th class="r">Worth</th><th class="r hide-sm">Gain</th><th class="r">A year</th></tr></thead>
              <tbody>@for (g of rows(); track g.key) {
                <tr (pointerenter)="lit.set(g.key)" (pointerleave)="lit.set(null)"><td><a class="name" [routerLink]="['/g', g.key]"><i class="dot" [style.background]="color(g.key)"></i><span><b>{{ name(g.key) }}</b><small>{{ some(g.count, 'holding') }}@if (aim(g) !== null) { <span class="aim"> · aim {{ num(aim(g), 0) }}%</span> }</small></span></a></td>
                  <td class="r">{{ num(g.pct, 0) }}%</td><td class="r hide-sm">{{ money(g.put_in) }}</td><td class="r"><b>{{ money(g.value) }}</b><small class="only-sm" [class.bad]="g.gain < 0">{{ signed(g.gain) }}</small></td><td class="r hide-sm" [class.bad]="g.gain < 0">{{ money(g.gain) }}</td><td class="r" [class.bad]="(g.xirr ?? 0) < 0">{{ pct(rate(g.xirr)) }}</td></tr>
              }</tbody></table></div>
          </div>
        </section>

        <div class="side">
        <!-- goals -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Goals</span><h2>{{ goals().length ? goalSays() : 'Nothing named yet' }}</h2></div><a class="txt" routerLink="/goals">{{ goals().length ? 'All goals' : 'Add one' }}</a></div>
          @for (g of goals().slice(0, 4); track g.id) {
            <a class="goal" routerLink="/goals"><span class="gh"><b>{{ g.name }}</b><span class="chip" [class.good]="g.status === 'on_track' || g.status === 'achieved'" [class.warn]="g.status === 'at_risk'" [class.bad]="g.status === 'off_track'">{{ word(g) }}</span></span>
              <span class="meter"><i [style.width.%]="share(g)" [style.background]="g.status === 'off_track' ? 'var(--bad)' : g.status === 'at_risk' ? 'var(--warn)' : 'var(--accent)'"></i></span>
              <small>{{ money(g.current) }} of {{ money(g.target) }} by {{ g.date.slice(0, 4) }}{{ g.extra > 0 ? ' · ' + money(g.extra) + ' a month more closes it' : '' }}</small></a>
          } @empty { <p class="lead">Name what the money is for, and each goal shows here with how far along it is.</p> }
        </section>
        <!-- SIPs -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Monthly plans</span><h2>{{ sips().length ? money(monthly()) + ' a month' : 'No SIPs recorded' }}</h2></div><a class="txt" routerLink="/sips">SIPs</a></div>
          @if (sips().length) { <p class="lead">{{ money(monthly() * 12) }} a year across {{ some(sips().length, 'plan') }}.</p>
            <div class="rows">@for (s of sips().slice(0, 5); track s.id) { <div><span class="l"><b>{{ s.name }}</b><small>{{ s.frequency === 'monthly' ? 'On the ' + s.day_of_month + nth(s.day_of_month) : s.frequency }}</small></span><span class="r"><b>{{ money(s.amount) }}</b></span></div> }</div> }
          @else { <p class="lead">Plans you add in SIPs show here with what goes out each month.</p> }
        </section>
        </div>
      </div>

      <div class="cols-2">
        <!-- tax -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Tax this year</span><h2>{{ tax() ? 'About ' + money(tax()!.estimate.total) : 'Nothing yet' }}</h2></div><a class="txt" routerLink="/tax">Capital gains</a></div>
          @if (tax(); as t) {
            <div class="rows">
              <div><span class="l"><b>Sold so far</b><small>{{ some(t.realized.length, 'sale') }} in {{ t.fy }}</small></span><span class="r"><b [class.bad]="t.total_realized < 0">{{ money(t.total_realized) }}</b></span></div>
              <div><span class="l"><b>Tax-free equity gains left</b><small>of {{ money(t.equity_exemption.limit) }} this year</small></span><span class="r"><b>{{ money(t.equity_exemption.remaining) }}</b></span></div>
            </div>
            <div class="meter" aria-hidden="true"><i [style.width.%]="t.equity_exemption.limit ? t.equity_exemption.used / t.equity_exemption.limit * 100 : 0"></i></div>
            <small class="note">{{ money(t.equity_exemption.used) }} of the exemption used; it resets on 1 April.</small>
          } @else { <p class="lead">An estimate of capital-gains tax appears once something is sold.</p> }
        </section>

        <!-- income -->
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Income this year</span><h2>{{ tax()?.income_total ? money(tax()!.income_total) : 'None yet' }}</h2></div></div>
          @if (tax()?.income_total) {
            <div class="rows">@for (r of income(); track r.key) { <div><span class="l"><b>{{ r.name }}</b></span><span class="r"><b>{{ money(r.value) }}</b></span></div> }</div>
            <small class="note">{{ pct(tax()!.income_total / (o.totals.value || 1) * 100, 2) }} of what it is worth; counted when paid, taxed at your slab.</small>
          } @else { <p class="lead">Dividends and interest show here as they are paid.</p> }
        </section>
      </div>

      <!-- top holdings -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Largest holdings</span><h2>Top {{ top().length }} of {{ open().length }}</h2></div><a class="txt" routerLink="/holdings">All holdings</a></div>
        <div class="table-wrap"><table class="grid"><thead><tr><th>Holding</th><th class="r hide-sm">Put in</th><th class="r">Worth</th><th class="r hide-sm">Gain</th><th class="r">A year</th></tr></thead>
          <tbody>@for (p of top(); track p.id) {
            <tr><td><a class="name" [routerLink]="['/h', p.id]"><i class="dot" [style.background]="color(p.group)"></i><span><b>{{ p.name }}</b><small>{{ name(p.group) }} · {{ num(p.value / (o.totals.value || 1) * 100, 0) }}% of all</small></span></a></td>
              <td class="r hide-sm">{{ money(p.invested) }}</td><td class="r"><b>{{ money(p.value) }}</b><small class="only-sm" [class.bad]="p.total_return < 0">{{ signed(p.total_return) }}</small></td><td class="r hide-sm" [class.bad]="p.total_return < 0">{{ money(p.total_return) }}</td><td class="r" [class.bad]="(p.xirr ?? 0) < 0">{{ pct(rate(p.xirr)) }}</td></tr>
          }</tbody></table></div>
      </section>
    }
    @else if (!data.hasAny() && !data.busy() && data.version() > 0) {
      <section class="panel empty"><span class="eyebrow">Welcome</span><h1>Bring in what you already have</h1><p>Drop a CAS, an EPF passbook or a broker statement, or type one line. Everything else builds from there.</p>
        @if (auth.canWrite()) { <a class="btn main" routerLink="/import">Import</a> }</section>
    }
    @else if (data.problem()) { <section class="panel"><p>{{ data.problem() }}</p><button class="btn" (click)="data.load()">Try again</button></section> }
    @else { <section class="panel"><p role="status">Getting your figures…</p></section> }
  </div>`,
  styles: [`
    .tiles.six { grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); } .tiles.six .value { min-height: 34px; display: flex; align-items: flex-end; } .tile.first .value { font-size: 34px; line-height: 1; }
    .tile.link { border-radius: 10px; } .tile.link:hover .value { color: var(--accent); } .value.sm { font-size: 21px; }
    .span2 { grid-column: span 1; } @media (min-width: 900px) { .span2 { grid-column: span 2; } }
    .todo .rows > div { gap: 14px; } .todo .btn { flex: none; }
    .sits { display: grid; gap: 16px; align-items: center; } @media (min-width: 640px) { .sits { grid-template-columns: 170px minmax(0, 1fr); } }
    .dn { font-size: 18px; font-weight: 700; letter-spacing: -.02em; }
    .name { display: flex; align-items: center; gap: 10px; min-height: 40px; } .name span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; } .name span.aim { display: inline; }
    .goal { display: grid; gap: 6px; padding: 10px 0; } .goal + .goal { border-top: 1px solid var(--line); } .gh { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
    .nw { margin: 14px 0 8px; } .note a { color: var(--accent); font-weight: 600; }
    .side { display: grid; gap: 14px; grid-template-rows: 1fr auto; }
    .hd { display: grid; gap: 16px; align-items: start; } @media (min-width: 640px) { .hd { grid-template-columns: 132px minmax(0, 1fr); } }
    .ring { position: relative; width: 132px; margin: 0 auto; } .ring .c { position: absolute; inset: 0; display: grid; align-content: center; justify-items: center; text-align: center; pointer-events: none; }
    .ring .dn { font-size: 26px; } .ring small { font-size: 14px; color: var(--text-2); font-weight: 600; }
    .parts { display: grid; gap: 12px; } .part { display: grid; gap: 5px; } .ph { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; font-size: 14px; } .ph b { font-weight: 600; } .ph span { font-variant-numeric: tabular-nums; font-weight: 600; white-space: nowrap; }
    .why .rows .r b { color: var(--bad); }
    .empty { display: grid; gap: 14px; justify-items: start; max-width: 520px; } .empty p { font-size: 16px; }
    .only-sm, table.grid td small.only-sm { display: none; }
    @media (max-width: 640px) { .hide-sm { display: none; } table.grid td small.only-sm { display: block; } table.grid th, table.grid td { padding-left: 6px; padding-right: 6px; } .aim { display: none !important; } .panel-head { flex-wrap: wrap; } .tiles.six { grid-template-columns: repeat(2, minmax(0, 1fr)); } .tile.first { grid-column: 1 / -1; } }
  `],
})
export class DashboardComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private router = inject(Router);
  money = money; pct = pct; num = num; some = some; day = day; month = month; plain = plain; tone = tone; abs = Math.abs;
  /** +₹1.2 L or −₹381: the sign both ways, unless amounts are hidden. */
  signed = (v: number) => (v > 0 && !hidden() ? '+' : '') + money(v);
  name = (k: string) => group(k).name;
  color = (k: string) => group(k).color;
  over = signal<Over>('all');
  lit = signal<string | number | null>(null);
  allJobs = signal(false);
  private all = jobs();
  todo = computed(() => this.auth.canWrite() ? this.all() : []);

  /** A rate after inflation, when asked: (1 + r) / (1 + i) − 1. */
  rate(r: number | null): number | null { return r === null || !this.theme.real() ? r : ((1 + r / 100) / (1 + INFLATION / 100) - 1) * 100; }

  open = computed(() => this.data.positions().filter(p => p.is_open && p.asset_class !== 'cash' && p.status !== 'wallet'));
  priced = computed(() => { const ps = this.open().filter(p => PRICED.includes(p.asset_class)); return { n: ps.filter(p => p.has_price).length, m: ps.length }; });
  withFlows = computed(() => ({ n: this.open().filter(p => p.xirr !== null).length, m: this.open().length }));
  counts = computed(() => {
    const o = this.open(), f = o.filter(p => p.asset_class === 'mutual_fund').length, s = o.filter(p => p.asset_class === 'equity').length, r = o.length - f - s;
    return { all: o.length, text: [f && some(f, 'fund'), s && some(s, 'stock'), r && some(r, 'other')].filter(Boolean).join(' · ') || 'none yet' };
  });
  rows = computed(() => (this.data.overview()?.groups ?? []).filter(g => g.value > 0.5).sort((a, b) => b.value - a.value));
  parts = computed(() => this.rows().map(g => ({ id: g.key, value: g.value, color: group(g.key).color })));
  aim(g: { key: string; target: number | null; suggested: number | null }) { const o = this.data.overview(); return o?.targets.has_mine ? g.target : g.suggested; }
  top = computed(() => [...this.open()].sort((a, b) => b.value - a.value).slice(0, 5));

  /** You, the same money in the market, and what you had put in, over the chosen stretch. */
  private cut = computed(() => { const o = this.over(); if (o === 'all') return ''; const d = new Date(); d.setFullYear(d.getFullYear() - +o[0]); return d.toISOString().slice(0, 10); });
  race = computed(() => { const o = this.data.overview(); return !!(o && o.market.end_value !== null && o.market.xirr !== null); });
  ahead = computed(() => { const o = this.data.overview()!; return o.totals.value - (o.market.end_value ?? 0); });
  /** The market's side comes as month-ends while the chart is daily. Between two month-ends the market's worth per rupee
   *  put in moves in a straight line, so money added on a day steps this line on that day, as it does yours. */
  private marketOn(dates: string[]): (number | null)[] | null {
    const all = this.data.series(), ends = this.data.overview()?.market.series ?? [];
    if (!all.length || !ends.length) return null;
    const paid = new Map(all.map(p => [p.date, p.net_invested]));
    const paidBy = (d: string) => { let v = 0; for (const p of all) { if (p.date > d) break; v = p.net_invested; } return v; };
    const at = (d: string) => Date.parse(d);
    const knots = [{ t: at(all[0].date), k: 1 }, ...ends.filter(e => e.date > all[0].date && paidBy(e.date) > 0).map(e => ({ t: at(e.date), k: e.market / paidBy(e.date) }))];
    let j = 0;
    return dates.map(d => {
      const t = at(d), put = paid.get(d) ?? 0;
      while (j < knots.length - 2 && knots[j + 1].t < t) j++;
      const a = knots[j], b = knots[j + 1] ?? a, w = b.t > a.t ? Math.max(0, Math.min(1, (t - a.t) / (b.t - a.t))) : 1;
      return put > 0 ? put * (a.k + (b.k - a.k) * w) : null;
    });
  }
  chart = computed<{ dates: string[]; series: Series[] } | null>(() => {
    const pts = this.data.series().filter(p => p.date >= this.cut()), o = this.data.overview();
    if (pts.length < 2) return null;
    const mk = this.marketOn(pts.map(p => p.date));
    const series: Series[] = [{ name: 'Yours', color: 'var(--s1)', values: pts.map(p => p.value) }];
    if (mk) series.push({ name: 'Same money in the market', color: 'var(--s4)', values: mk });
    series.push({ name: 'Put in', color: 'var(--text-2)', dash: '2 5', thin: true, values: pts.map(p => p.net_invested) });
    return { dates: pts.map(p => p.date), series };
  });
  lag = computed(() => (this.data.answers()?.dragging ?? []).slice(0, 3));

  /** Net worth at each month-end, and how it moved over a year and since the first record. */
  private history = computed<NetPoint[]>(() => this.data.net()?.history ?? []);
  netChart = computed(() => netLines(this.history()));
  change = computed(() => {
    const pts = this.history(), n = this.data.net();
    if (!pts.length || !n) return null;
    const now = n.total, last = pts[pts.length - 1], ago = String(+last.date.slice(0, 4) - 1) + last.date.slice(4);
    const base = [...pts].reverse().find(p => p.date <= ago) ?? null;
    const diff = (b: NetPoint) => ({ amount: now - b.total, pct: b.total && Math.abs(b.total) >= Math.abs(now) / 5 ? (now - b.total) / Math.abs(b.total) * 100 : null });
    return { now, year: base ? diff(base) : null, start: diff(pts[0]), since: pts[0].date };
  });

  /** The health card: absent until the server has scored the five parts. */
  health = computed<Health | null>(() => { const h = this.data.overview()?.health; return h && h.components?.length ? h : null; });
  ring = computed(() => { const h = this.health(); return h ? [{ share: h.score / 100, color: tone(h.score) }] : []; });
  missing = computed(() => (this.health()?.components ?? []).filter(c => c.missing > 0).sort((a, b) => b.missing - a.missing));

  goals = computed<Goal[]>(() => this.data.answers()?.goals ?? []);
  share = (g: Goal) => Math.max(0, Math.min(100, g.target ? g.current / g.target * 100 : 0));
  word = (g: Goal) => ({ on_track: 'On track', achieved: 'Reached', at_risk: 'Short', off_track: 'Off track' } as Record<string, string>)[g.status ?? ''] ?? 'Not sure yet';
  goalSays = computed(() => { const g = this.goals(), short = g.filter(x => x.status === 'at_risk' || x.status === 'off_track').length; return short ? `${some(short, 'goal')} short` : `${g.length === 1 ? 'It is' : 'All ' + g.length + ' are'} on track`; });

  sips = computed(() => (this.data.more()?.sips ?? []).filter(s => s.active));
  monthly = computed(() => this.sips().reduce((t, s) => t + s.amount / ({ monthly: 1, quarterly: 3, yearly: 12, annual: 12 } as Record<string, number>)[s.frequency] || 1, 0));
  nth = (d: number) => d % 10 === 1 && d !== 11 ? 'st' : d % 10 === 2 && d !== 12 ? 'nd' : d % 10 === 3 && d !== 13 ? 'rd' : 'th';

  tax = computed(() => { const t = this.data.more()?.taxes; if (!t) return null; const fy = Object.keys(t).sort().reverse()[0]; return fy ? t[fy] : null; });
  income = computed(() => Object.entries(this.tax()?.income ?? {}).filter(([, v]) => v).map(([key, value]) => ({ key, value, name: ({ dividend: 'Dividends', interest: 'Interest', dividends: 'Dividends', p2p_interest: 'P2P interest', fd_interest: 'FD interest', epf_interest: 'EPF interest', p2p: 'P2P interest', us_dividend: 'US dividends', epf: 'EPF interest', fd: 'FD interest' } as Record<string, string>)[key] ?? key.replace(/_/g, ' ').replace(/^\w/, c => c.toUpperCase()) })));

  go(key: string | number) { void this.router.navigate(['/g', key]); }
}
