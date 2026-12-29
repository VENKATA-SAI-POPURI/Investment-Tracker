import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { Bench, Perf, PerfMetrics, PerfPoint, Rolling } from '../data/types';
import { day, money, num, pct, realOf, rupees, some } from '../data/words';
import { ChartComponent, Series } from '../parts/chart.component';
import { IconComponent } from '../parts/icon.component';

type Range = '1Y' | '3Y' | '5Y' | 'ALL';
const RANGES: { key: Range; name: string }[] = [{ key: '1Y', name: '1 year' }, { key: '3Y', name: '3 years' }, { key: '5Y', name: '5 years' }, { key: 'ALL', name: 'All time' }];
/** Capture bars run 0 to 200, so the index itself (100) sits at the middle tick. */
const CAPTURE_MAX = 200;

/** Risk: what the return cost in swings, measured on the actual daily portfolio value so that holdings falling on
 *  different days partly cancel; against a market index when one is chosen. Time-weighted throughout. */
@Component({
  selector: 'page-risk',
  standalone: true,
  imports: [RouterLink, ChartComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <!-- head and controls -->
    <section class="panel">
      <div class="panel-head"><div><span class="eyebrow">Risk</span><h2>What your return cost you in risk</h2></div>
        @if (loading() && perf()) { <span class="working" role="status">Working it out…</span> }</div>
      <div class="controls">
        <div class="ctl"><span class="lbl">Over</span>
          <div class="seg" role="group" aria-label="How far back to measure">
            @for (r of ranges; track r.key) { <button [class.on]="range() === r.key" [attr.aria-pressed]="range() === r.key" (click)="range.set(r.key)">{{ r.name }}</button> }
          </div>
        </div>
        <label class="ctl"><span class="lbl">Against</span>
          <select class="in" [value]="against() ?? ''" (change)="against.set($any($event.target).value || null)" aria-label="Which index to compare with">
            <option value="">No benchmark</option>
            @for (b of options(); track b.key) { <option [value]="b.key" [selected]="b.key === against()">{{ b.label }}</option> }
          </select>
        </label>
        <div class="ctl through">
          <span class="lbl">&nbsp;</span>
          <span class="cap">
            @if (metrics(); as m) { Prices through {{ day(m.end) }}. }
            @if (auth.canWrite()) { <button class="txt sm" (click)="refresh()" [disabled]="data.busy()"><app-icon name="refresh" [size]="14" /> {{ data.busy() ? 'Fetching…' : 'Refresh prices' }}</button> }
          </span>
        </div>
      </div>
    </section>

    @if (perf() && problem()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>{{ problem() }} The figures below are from the last read. <button class="txt sm" (click)="load()">Try again</button></div></div> }
    @if (metrics(); as m) {
      <!-- the figures -->
      <section class="panel">
        <div class="tiles risk" [class.seven]="bench()">
          <div class="tile"><span class="label">Volatility</span><span class="value">{{ pct(m.volatility) }}</span><span class="sub">a year, annualised</span></div>
          <div class="tile"><span class="label">Return</span><span class="value" [class.bad]="(ret() ?? 0) < 0">{{ pct(ret()) }}</span><span class="sub">{{ retSub() }}</span></div>
          <div class="tile"><span class="label">Sharpe</span><span class="value" [class.bad]="m.sharpe !== null && m.sharpe < 0.5" [class.good]="m.sharpe !== null && m.sharpe >= 1">{{ m.sharpe === null ? '–' : num(m.sharpe, 2) }}</span><span class="sub">{{ sharpeSub() }}</span></div>
          <div class="tile"><span class="label">Sortino</span><span class="value" [class.bad]="m.sortino !== null && m.sortino < 0.5" [class.good]="m.sortino !== null && m.sortino >= 1">{{ m.sortino === null ? '–' : num(m.sortino, 2) }}</span><span class="sub">counting only the falls{{ sortinoWord() }}</span></div>
          <div class="tile"><span class="label">Worst fall</span><span class="value" [class.bad]="(depth() ?? 0) < -0.05">{{ depth() === null ? '–' : pct(depth()) }}</span><span class="sub">{{ fallSub() }}</span></div>
          @if (bench(); as b) {
            <div class="tile"><span class="label">Beta</span><span class="value">{{ m.beta === null ? '–' : num(m.beta, 2) }}</span><span class="sub">vs {{ b.label }}</span></div>
            <div class="tile"><span class="label">Alpha</span><span class="value" [class.bad]="(m.alpha_pct ?? 0) < 0" [class.good]="(m.alpha_pct ?? 0) > 0">{{ m.alpha_pct === null ? '–' : signed(m.alpha_pct) }}</span><span class="sub">a year, vs {{ m.beta === null ? '' : num(m.beta, 2) + '× ' }}{{ b.label }}</span></div>
          }
        </div>
        @if (m.coverage; as c) {
          @if (c.total > 0) {
            <p class="cover">Measured across <b>{{ c.priced }} of {{ c.total }}</b> holdings, <b>{{ pct(c.value_pct, 0) }}</b> of the value.</p>
            @if (c.left_out.length) {
              <details class="why"><summary>What's left out ({{ c.left_out.length }})</summary>
                <ul class="left">@for (h of c.left_out; track h.id) { <li><a [routerLink]="['/h', h.id]">{{ h.name }}</a></li> }</ul>
                <p class="note">These have no daily price, so they are left out rather than counted as flat, which would make the portfolio look calmer than it is. EPF, deposits, P2P loans and NPS without a daily price sit here, along with anything whose price history has not been fetched yet.</p>
              </details>
            }
          }
        }
      </section>

      <!-- against the benchmark -->
      @if (bench(); as b) {
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">Compared</span><h2>How you compared with {{ b.label }}</h2></div></div>
          @if (sentences().length) {
            <ul class="says">@for (s of sentences(); track $index) { <li>{{ s }}</li> }</ul>
          } @else { <p class="lead">The comparison needs daily prices for both sides over the window; there are not enough yet.</p> }
          @if (m.capture; as cp) {
            <div class="captures">
              <div class="capture">
                <div class="cap-head"><span>When {{ b.label }} rose <small>· {{ some(cp.up.months, 'month') }}</small></span><b [class.bad]="(cp.up.pct ?? 100) < 100" [class.good]="(cp.up.pct ?? 0) >= 100">{{ cp.up.pct === null ? '–' : pct(cp.up.pct, 0) + ' of the rise' }}</b></div>
                <div class="meter" [class.bad]="(cp.up.pct ?? 100) < 100" [class.good]="(cp.up.pct ?? 0) >= 100" role="img" [attr.aria-label]="'Up capture ' + (cp.up.pct === null ? 'not measured' : pct(cp.up.pct, 0))"><i [style.width.%]="bar(cp.up.pct)"></i><span class="tick" aria-hidden="true"></span></div>
                <small class="cap-foot">{{ captureWord(cp.up.pct, 'rise') }}</small>
              </div>
              <div class="capture">
                <div class="cap-head"><span>When {{ b.label }} fell <small>· {{ some(cp.down.months, 'month') }}</small></span><b [class.good]="(cp.down.pct ?? 100) < 100" [class.bad]="(cp.down.pct ?? 0) >= 100">{{ cp.down.pct === null ? '–' : pct(cp.down.pct, 0) + ' of the fall' }}</b></div>
                <div class="meter" [class.good]="(cp.down.pct ?? 100) < 100" [class.bad]="(cp.down.pct ?? 0) >= 100" role="img" [attr.aria-label]="'Down capture ' + (cp.down.pct === null ? 'not measured' : pct(cp.down.pct, 0))"><i [style.width.%]="bar(cp.down.pct)"></i><span class="tick" aria-hidden="true"></span></div>
                <small class="cap-foot">{{ captureWord(cp.down.pct, 'fall') }}</small>
              </div>
            </div>
          }
          <details class="why"><summary>How to read this</summary><p class="note">The line marks 100, the index itself. Past it on the top row means you gained more than the index in the months it rose; past it on the bottom row means you lost more in the months it fell. Capture is measured on monthly returns: daily ups and downs are mostly noise.</p><p class="note">The yardstick is the index itself, not a fund you could buy: it is before dividends, expenses and tracking error, so a fund tracking it would have landed a little differently. Worth knowing before reading much into a gap of a few tenths of a point. And a book holding debt, gold or property is not failing by trailing an equity index: it is not trying to track one.</p></details>
        </section>
      }

      <!-- rolling returns -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Any other day</span><h2>If you had started on any other day</h2></div></div>
        @if (rolling().length) {
          <div class="table-wrap"><table class="grid roll">
            <thead><tr><th>Holding period</th><th class="r">Worst</th><th class="r">Average</th><th class="r">Best</th><th class="r hide-sm">Made money</th><th class="r hide-sm">Beat risk-free</th><th class="r hide-sm">Start dates tested</th></tr></thead>
            <tbody>@for (r of rolling(); track r.period) {
              <tr>
                <td><b>{{ r.period }}</b><small class="only-sm">made money {{ pct(r.portfolio.made_money_pct, 0) }} · beat risk-free {{ pct(r.portfolio.beat_risk_free_pct, 0) }} · {{ num(r.portfolio.starts, 0) }} starts</small></td>
                <td class="r bad">{{ pct(rate(r.portfolio.worst)) }}</td>
                <td class="r"><b>{{ pct(rate(r.portfolio.average)) }}</b></td>
                <td class="r good">{{ pct(rate(r.portfolio.best)) }}</td>
                <td class="r hide-sm">{{ pct(r.portfolio.made_money_pct, 0) }}</td>
                <td class="r hide-sm">{{ pct(r.portfolio.beat_risk_free_pct, 0) }}</td>
                <td class="r hide-sm">{{ num(r.portfolio.starts, 0) }}</td>
              </tr>
              @if (bench(); as b) { @if (r.benchmark; as k) {
                <tr class="sub">
                  <td><span class="indent">↳ {{ b.label }}</span><small class="only-sm">made money {{ pct(k.made_money_pct, 0) }} · beat risk-free {{ pct(k.beat_risk_free_pct, 0) }} · {{ num(k.starts, 0) }} starts</small></td>
                  <td class="r bad">{{ pct(rate(k.worst)) }}</td>
                  <td class="r">{{ pct(rate(k.average)) }}</td>
                  <td class="r good">{{ pct(rate(k.best)) }}</td>
                  <td class="r hide-sm">{{ pct(k.made_money_pct, 0) }}</td>
                  <td class="r hide-sm">{{ pct(k.beat_risk_free_pct, 0) }}</td>
                  <td class="r hide-sm">{{ num(k.starts, 0) }}</td>
                </tr>
              } }
            }</tbody>
          </table></div>
          <details class="why"><summary>How to read this</summary><p class="note">The Return above is a single run: your {{ spanWord() }}, start to finish, and the day it started was an accident. Each row below slides that holding period across every trading day in the window and reports all the answers at once.@if (bench(); as b) { Under each row sits {{ b.label }}'s own runs over the same dates. }</p>
          <p class="note">Worst and Best are whole holding periods: the one that began on the unluckiest start date and the one that began on the luckiest. Read Worst first; Best is mostly reassurance.</p>
          <p class="note">Start dates tested counts trading days with a full holding period ahead of them. The windows overlap heavily, so they are not that many independent pieces of evidence.</p>
          <p class="note">Beat risk-free uses the same {{ pct(rf()) }}{{ theme.real() ? ' against inflation' : '' }} as Sharpe and Sortino. Periods over a year are shown per year{{ theme.real() ? ', after inflation' : '' }}.</p>
          </details>
        } @else {
          <p class="lead">This needs at least a year of daily history plus a month of slack. Rolling runs appear once the window is long enough, or try a longer range above.</p>
        }
      </section>

      <!-- ₹100 rebased -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Rebased</span><h2>{{ grow() ? '₹100 became ' + rupees(grow()!.you) + (bench() ? ', against ' + rupees(grow()!.them) + ' in ' + bench()!.label : '') : 'What ₹100 in this portfolio would have done' }}</h2></div></div>
        @if (grow(); as g) {
          <time-chart [dates]="g.dates" [series]="g.series" [fmt]="asRupees" label="What 100 rupees in the portfolio grew to over the window, against the benchmark" />
          <details class="why"><summary>How this line is drawn</summary><p class="note">Rebased to ₹100 on {{ day(m.start) }} with your contributions divided out, so it is the performance of the holdings, not the size of the pot. A time-weighted line: the day's return is measured on everything at work that day, and money paid in or taken out is divided out of it. It will not match the XIRR, which weights every rupee by how long it was invested.</p></details>
        } @else { <p class="lead">The line appears once there are two or more days of history in the window.</p> }
      </section>

      <!-- drawdown -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Below the peak</span><h2>How far below its peak you were</h2></div></div>
        @if (fall(); as f) {
          <time-chart [dates]="f.dates" [series]="f.series" [fmt]="asFall" label="How far below its previous peak the portfolio sat on each day" />
          <details class="why"><summary>How to read this</summary><p class="note">This line never rises above zero, by design. Zero means at a new all-time high, so the flat stretches along the top are the good days. Everything below shows how far under its own best-ever value the portfolio was sitting before it recovered, and the deepest trough is the worst fall above.</p></details>
        } @else { <p class="lead">The line appears once there are two or more days of history in the window.</p> }
      </section>

      <!-- how it is worked out -->
        <details class="panel fold">
          <summary><span><h2>How these figures are worked out</h2><small>Sharpe, Sortino, beta, volatility, and why they differ from your XIRR</small></span></summary>
          <div class="how">
            <p>These are time-weighted figures: money you paid in is divided out, so each number describes how your holdings behaved, not when you happened to buy. That is what makes them comparable with a fund factsheet, and why they will not match the XIRR on Goals, which is money-weighted on purpose: it weights every rupee by how long it was at work.</p>
            <p>Start with one number a day: what the holdings with a daily price were worth. Divide each day's close by what was at work that day (yesterday's close plus anything bought that morning) and you have a day's return. Over a window of {{ m.days }} days that gives a list of about {{ num(tradingDays(), 0) }} trading-day returns; everything below is arithmetic on that list.</p>
            <p><b>Volatility</b> is how spread out those daily returns are: their standard deviation, then × √252 to turn a daily figure into a yearly one. {{ m.volatility === null ? 'There are not yet enough trading days to measure it.' : 'Here that is ' + pct(m.volatility) + ' a year: in a typical year the value wandered about that far from its trend.' }}</p>
            <p><b>Sharpe</b> asks what the swings bought. Take the yearly return, subtract the risk-free rate ({{ pct(m.risk_free) }}, what a government bond paid), divide by volatility. {{ sharpeWorked() }} Under 0.5 the swings bought little; 1 or more is good.</p>
            <p><b>Sortino</b> is Sharpe with one change: only the days that fell count as risk. Rising days are not what anyone sat through. The denominator is the standard deviation of the falls alone, so Sortino runs above Sharpe for any portfolio whose bad days are rarer than its good ones.</p>
            <p><b>Beta</b> lines your daily returns up against the index's. Beta is the slope of the best straight line through those pairs: {{ betaWorked() }} <b>R²</b> is how tightly the points hug that line, read as the share of your movement the index explains. <b>Alpha</b> is the return the line does not account for: your yearly return minus what beta × the index's yearly return (plus the risk-free rate on the rest) would have delivered.</p>
            <p><b>Worst fall</b> runs along the ₹100 line keeping its highest value so far; each day's gap below that high is the drawdown, and the deepest gap is the worst fall. Recovery is the first day the line climbs back to the old high.</p>
            <div class="table-wrap"><table class="grid small">
              <thead><tr><th>Figure</th><th>Formula</th></tr></thead>
              <tbody>
                <tr><td>Day's return r</td><td>close ÷ (yesterday's close + money put in that day) − 1</td></tr>
                <tr><td>Volatility σ</td><td>stdev(r) × √252</td></tr>
                <tr><td>Sharpe</td><td>(yearly return − risk-free) ÷ σ</td></tr>
                <tr><td>Sortino</td><td>(yearly return − risk-free) ÷ stdev of the r below 0, × √252</td></tr>
                <tr><td>Beta β</td><td>cov(r, index r) ÷ var(index r)</td></tr>
                <tr><td>Alpha</td><td>yearly return − (risk-free + β × (index yearly return − risk-free))</td></tr>
                <tr><td>R²</td><td>corr(r, index r)², as a share</td></tr>
                <tr><td>Drawdown</td><td>value ÷ highest value so far − 1</td></tr>
                <tr><td>Capture</td><td>Σ your month returns ÷ Σ index month returns, over the months the index rose (up) or fell (down)</td></tr>
              </tbody>
            </table></div>
          </div>
        </details>
    }
    @else if (perf() && !data.hasAny()) {
      <section class="panel empty"><span class="eyebrow">Nothing to measure yet</span><h2>Risk needs a history</h2><p class="lead">There are no transactions yet, so there is no daily value to measure. <a routerLink="/import">Import a statement</a> or <a routerLink="/add">add a holding</a>, and this page fills in from the first day's prices.</p></section>
    }
    @else if (perf()) {
      <section class="panel empty"><span class="eyebrow">Not enough history</span><h2>No priced days in this window</h2><p class="lead">Nothing held here had a daily price over the last {{ rangeName() }}. Try All time, or refresh prices if the holdings are new.</p></section>
    }
    @else if (problem()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>{{ problem() }} <button class="txt sm" (click)="load()">Try again</button></div></div> }
    @else { <section class="panel"><p role="status">Measuring the daily swings…</p></section> }
  </div>`,
  styles: [`
    .working { font-size: 14px; color: var(--muted); white-space: nowrap; }
    .lead { font-size: 14px; } .note { font-size: 14px; } .lead b { color: var(--text); font-weight: 600; }
    .controls { display: flex; flex-wrap: wrap; gap: 12px 18px; align-items: flex-start; }
    .ctl { display: grid; gap: 6px; } .ctl .lbl { font-size: 14px; color: var(--text-2); font-weight: 500; } .ctl .seg button { min-height: 38px; } .ctl .in { width: 220px; }
    .through .cap { display: inline-flex; align-items: center; gap: 4px; flex-wrap: wrap; font-size: 14px; color: var(--muted); min-height: 46px; }
    .txt.sm { min-height: 36px; font-size: 14px; gap: 6px; } .txt.sm:disabled { opacity: .5; }
    .tiles.risk { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); } .tiles.risk.seven { grid-template-columns: repeat(4, minmax(0, 1fr)); }
    .cover { font-size: 14px; color: var(--text-2); margin-top: 16px; } .cover b { color: var(--text); }
    details { margin-top: 8px; } details > summary { font-size: 14px; }
    .left { list-style: none; display: flex; flex-wrap: wrap; gap: 6px 10px; padding: 4px 0; } .left a { display: inline-flex; align-items: center; min-height: 44px; padding: 0 12px; border-radius: 999px; border: 1px solid var(--line-2); font-size: 14px; color: var(--text); }
    .says { list-style: disc; padding-left: 20px; display: grid; gap: 8px; font-size: 14px; color: var(--text-2); line-height: 1.5; } .says li::marker { color: var(--muted); }
    .captures { display: grid; gap: 14px; margin-top: 16px; } .capture { display: grid; gap: 6px; }
    .cap-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; font-size: 14px; } .cap-head small { color: var(--muted); } .cap-head b { font-weight: 600; white-space: nowrap; }
    .capture .meter { position: relative; height: 10px; overflow: visible; } .capture .meter > i { max-width: 100%; }
    .capture .meter.bad > i { background: var(--bad); } .capture .meter.good > i { background: var(--good); }
    .capture .tick { min-height: 0; position: absolute; left: 50%; top: -4px; width: 2px; height: 18px; background: var(--text); border-radius: 1px; }
    .cap-foot { font-size: 14px; color: var(--muted); }
    table.grid td small.only-sm { display: none; font-size: 14px; color: var(--muted); font-weight: 400; } table.grid tr.sub td { color: var(--text-2); } .indent { padding-left: 12px; }
    table.grid td.bad, table.grid td.good { font-weight: 500; } table.small { max-width: 720px; font-size: 14px; }
    .how { display: grid; gap: 10px; font-size: 14px; color: var(--text-2); line-height: 1.5; margin-top: 6px; } .how b { color: var(--text); }
    .notice { font-size: 14px; } .notice app-icon { flex: none; margin-top: 1px; color: var(--muted); } .notice.bad app-icon { color: var(--bad); }
    .empty { display: grid; gap: 8px; max-width: 560px; } .empty .lead { margin: 0; } .lead a { color: var(--accent); font-weight: 600; }
    .only-sm { display: none; }
    @media (max-width: 640px) {
      .only-sm, table.grid td small.only-sm { display: block; } .panel-head { flex-wrap: wrap; }
      .tiles.risk, .tiles.risk.seven { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .controls > .ctl { width: 100%; } .ctl .in { width: 100%; } .ctl .seg button { min-height: 44px; flex: 1 1 auto; padding: 0 8px; } table.grid.roll th, table.grid.roll td { padding-left: 5px; padding-right: 5px; } table.roll th { white-space: normal; }
      .through .lbl { display: none; }
    }
  `],
})
export class RiskComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private api = inject(Api);
  money = money; rupees = rupees; pct = pct; num = num; some = some; day = day; ranges = RANGES;

  perf = signal<Perf | null>(null);
  problem = signal<string | null>(null);
  loading = signal(false);
  range = signal<Range>('3Y');
  /** The benchmark key chosen; null is "No benchmark". */
  against = signal<string | null>('NIFTY50');

  private run = 0;
  private last = '';
  constructor() {
    // read again when the controls change or the app has new figures
    effect(() => {
      const key = JSON.stringify([this.data.version(), this.auth.scope(), this.range(), this.against()]);
      untracked(() => { if (key !== this.last) { this.last = key; void this.load(); } });
    });
  }

  async load() {
    const run = ++this.run, b = this.against();
    this.loading.set(true);
    try {
      const v = await this.api.get<Perf>('/performance', b ? { range: this.range(), benchmark: b } : { range: this.range() });
      if (run !== this.run) return;
      this.perf.set(v); this.problem.set(null);
      if (v.benchmarks?.length) this.seen.set(v.benchmarks);
    } catch (e) { if (run === this.run) this.problem.set(reason(e)); }
    finally { if (run === this.run) this.loading.set(false); }
  }
  refresh() { void this.data.prices(true); }

  // ── the figures ──
  metrics = computed<PerfMetrics | null>(() => { const m = this.perf()?.metrics; return m && 'end' in m ? (m as PerfMetrics) : null; });
  /** The benchmarks the server listed, so the select only offers what it can measure. */
  private seen = signal<Bench[]>([]);
  options = computed(() => { const b = this.perf()?.benchmarks ?? []; return b.length ? b.map(x => ({ key: x.key, label: x.label })) : this.seen().map(x => ({ key: x.key, label: x.label })); });
  bench = computed<Bench | null>(() => { const k = this.against(); return k ? this.perf()?.benchmarks.find(b => b.key === k) ?? null : null; });
  rangeName = computed(() => RANGES.find(r => r.key === this.range())?.name.toLowerCase() ?? '');
  series = computed<PerfPoint[]>(() => this.perf()?.series ?? []);
  rolling = computed<Rolling[]>(() => this.perf()?.rolling ?? []);

  /** A yearly rate, after inflation when the Real toggle is on. */
  rate = (r: number | null): number | null => this.theme.real() ? realOf(r) : r;
  rf = computed(() => this.rate(this.metrics()?.risk_free ?? 6.5));
  /** Return: a year when the window spans one, else the plain window return. */
  yearly = computed(() => this.metrics()?.twr_annualised !== null && this.metrics()?.twr_annualised !== undefined);
  ret = computed(() => { const m = this.metrics(); return !m ? null : this.yearly() ? this.rate(m.twr_annualised) : m.twr; });
  spanWord = computed(() => { const m = this.metrics(); if (!m) return ''; const y = m.days / 365; return y >= 1.5 ? `${num(Math.round(y * 10) / 10, 1)} years` : y >= 0.95 ? 'year' : `${some(Math.round(m.days / 30), 'month')}`; });
  retSub = computed(() => this.yearly() ? `a year over the whole ${this.spanWord()}${this.theme.real() ? ', after inflation' : ''}` : `over ${this.spanWord()}, not yet a year so not annualised`);
  sharpeSub = computed(() => this.theme.real() ? `per unit of risk, over ${pct(this.rf())} against inflation` : `per unit of risk, over ${pct(this.rf())}`);
  sortinoWord = computed(() => { const s = this.metrics()?.sortino ?? null; return s === null ? '' : s < 0.5 ? ': low' : s >= 1 ? ': good' : ''; });
  tradingDays = computed(() => { const m = this.metrics(); return m ? Math.round(m.days * 5 / 7) : 0; });

  // ── worst fall ──
  depth = computed<number | null>(() => { const m = this.metrics(); if (!m) return null; const d = m.worst_fall?.depth_pct ?? m.max_drawdown; return d === null || d === undefined ? null : -Math.abs(d); });
  fallSub = computed(() => {
    const f = this.metrics()?.worst_fall;
    if (!f) return this.depth() === null ? 'no fall measured yet' : 'from its highest point in the window';
    return `${day(f.peak)} → ${day(f.trough)}, ${f.recovered ? 'back by ' + day(f.recovered) : 'not yet back'}`;
  });

  // ── against the benchmark ──
  /** The benchmark's own deepest fall over the days charted (the series is thinned, so a touch shallower than daily). */
  benchFall = computed<number | null>(() => {
    let peak = 0, mdd = 0, seen = false;
    for (const p of this.series()) { const v = p.bench_index; if (v === null || v === undefined) continue; seen = true; peak = Math.max(peak, v); if (peak > 0) mdd = Math.min(mdd, v / peak - 1); }
    return seen ? mdd * 100 : null;
  });
  sentences = computed<string[]>(() => {
    const m = this.metrics(), b = this.bench(), out: string[] = [];
    if (!m || !b) return out;
    const you = this.ret(), them = this.yearly() ? this.rate(b.annualised) : b.index_return, per = this.yearly() ? ' a year' : '';
    if (you !== null && them !== null) {
      const gap = you - them;
      out.push(`Your portfolio returned ${signed(you)}${per} over this period, ${num(Math.abs(gap), 1)} points ${gap >= 0 ? 'ahead of' : 'behind'} ${b.label}'s ${signed(them)}.`);
    }
    if (m.beta !== null) out.push(`It moved ${num(m.beta, 2)}% for each 1% ${b.label} moved${m.r2_pct !== null ? `, and ${b.label} explains ${pct(m.r2_pct, 0)} of its day-to-day movement; the rest is your own selection` : ''}.`);
    if (m.alpha_pct !== null) out.push(`${signed(m.alpha_pct)} a year of its return is ${m.alpha_pct >= 0 ? 'not accounted for by' : 'short of what'} that exposure to ${b.label}${m.alpha_pct >= 0 ? '' : ' alone would have delivered'}.`);
    const d = this.depth(), bf = this.benchFall();
    if (d !== null && bf !== null) out.push(`Its worst fall over the period was ${pct(d)}; ${b.label}'s was ${pct(bf)} on the days charted.`);
    const c = m.capture;
    if (c && c.up.pct !== null && c.down.pct !== null) out.push(`Over the ${some(c.up.months, 'month')} ${b.label} rose, this captured ${pct(c.up.pct, 0)} of the rise; over the ${some(c.down.months, 'month')} it fell, it took ${pct(c.down.pct, 0)} of the fall. ${c.up.pct >= c.down.pct ? 'It kept a larger share of the rises than of the falls' : 'It took a larger share of the falls than of the rises'} over this period.`);
    return out;
  });
  /** Bar width for a capture figure on a 0 to 200 scale. */
  bar = (v: number | null) => v === null ? 0 : Math.max(0, Math.min(100, v / CAPTURE_MAX * 100));
  captureWord = (v: number | null, what: 'rise' | 'fall') => v === null ? 'not measured' : v === 100 ? `exactly the index's ${what}` : `${pct(Math.abs(100 - v), 0)} ${v < 100 ? 'less' : 'more'} of the ${what} than the index`;

  // ── charts ──
  asRupees = (v: number) => rupees(v);
  asFall = (v: number) => v > -0.05 ? 'At peak' : pct(v, 1);
  grow = computed<{ dates: string[]; series: Series[]; you: number; them: number } | null>(() => {
    const s = this.series(), b = this.bench();
    if (s.length < 2) return null;
    const dates = s.map(p => p.date), you = s.map(p => p.index * 100);
    const series: Series[] = [{ name: 'You', color: 'var(--s1)', values: you }];
    const them = b ? s.map(p => p.bench_index === null || p.bench_index === undefined ? null : p.bench_index * 100) : [];
    if (b && them.some(v => v !== null)) series.push({ name: b.label, color: 'var(--muted)', dash: '6 5', values: them });
    const lastThem = [...them].reverse().find(v => v !== null) ?? 100;
    return { dates, series, you: you[you.length - 1], them: lastThem };
  });
  fall = computed<{ dates: string[]; series: Series[] } | null>(() => {
    const s = this.series();
    if (s.length < 2) return null;
    return { dates: s.map(p => p.date), series: [{ name: 'Below peak', color: 'var(--bad)', values: s.map(p => Math.min(0, p.drawdown ?? 0)) }] };
  });

  // ── worked example ──
  sharpeWorked = computed(() => {
    const m = this.metrics();
    if (!m || m.sharpe === null || m.volatility === null) return 'Here there are not yet enough days to work it through.';
    const r = m.twr_annualised ?? m.twr;
    return r === null ? '' : `Here: (${pct(r)} − ${pct(m.risk_free)}) ÷ ${pct(m.volatility)} = ${num(m.sharpe, 2)}.`;
  });
  betaWorked = computed(() => {
    const m = this.metrics(), b = this.bench();
    if (!m || !b || m.beta === null) return 'with no benchmark chosen there is nothing to line up against.';
    return `${num(m.beta, 2)} here, so when ${b.label} moves 1% this portfolio has tended to move ${num(m.beta, 2)}%.`;
  });
  signed = signed;
}

/** +4.4% or −1.2%: a rate with its sign always shown. */
function signed(v: number): string { return (v > 0 ? '+' : '') + pct(v); }
