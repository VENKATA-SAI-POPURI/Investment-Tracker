import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { Funding, Goal, GoalRow, Position, Projection } from '../data/types';
import { day, group, hidden, money, num, pct, plain, realOf, some, today } from '../data/words';
import { ChartComponent, Series } from '../parts/chart.component';
import { IconComponent } from '../parts/icon.component';

/** The nine kinds a goal can be, in the words the page uses. */
const KINDS: { key: string; word: string }[] = [
  { key: 'retirement', word: 'Retirement' }, { key: 'home', word: 'Home' }, { key: 'education', word: 'Education' }, { key: 'car', word: 'Car' }, { key: 'travel', word: 'Travel' },
  { key: 'wedding', word: 'Wedding' }, { key: 'emergency', word: 'Emergency fund' }, { key: 'wealth', word: 'Wealth' }, { key: 'other', word: 'Something else' },
];
const INFLATION = 6; // the Book's inflation, as the server uses when a goal sets none
const WORD: Record<string, { word: string; tone: string }> = { on_track: { word: 'On track', tone: 'good' }, achieved: { word: 'Reached', tone: 'good' }, at_risk: { word: 'Short', tone: 'warn' }, off_track: { word: 'Off track', tone: 'bad' } };

type Kind = 'analysis' | 'map' | 'edit';
type Sheet = { id: number; kind: Kind } | 'add' | null;
interface Form { name: string; kind: string; target_amount: number | null; today_money: boolean; inflation_pct: number | null; target_date: string; monthly_contribution: number | null; step_up_pct: number | null; expected_return: number | null; status: 'active' | 'paused' | 'achieved'; notes: string; }
interface WhatIf { sip: number | null; step: number | null; ret: number | null; vol: number | null; }
/** One goal as the page draws it: the row, its projection with every Phase 3 key present, and the words for its state. */
interface Item { g: GoalRow; p: Projection; word: string; tone: string; kind: string; muted: boolean; extra: number; }
interface MapRow { p: Position; elsewhere: number; free: number; pct: number; value: number; }

const iso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const at = (s: string) => new Date(s.length === 10 ? s + 'T00:00:00' : s);
/** Whole months from today to a date, never below zero. */
const monthsUntil = (date: string) => { const d = at(date), n = new Date(); return Math.max(0, (d.getFullYear() - n.getFullYear()) * 12 + d.getMonth() - n.getMonth() - (d.getDate() < n.getDate() ? 1 : 0)); };
const phaseOf = (months: number) => months <= 0 ? 'Due' : months > 120 ? 'Growth' : months >= 36 ? 'Balancing' : 'Preserving';

/** The server's projection with every Phase 3 key filled, so the page draws the same whether the goals engine has
 *  been upgraded yet or still serves the older shape. */
function fill(g: GoalRow): Projection {
  const p = (g.projection ?? {}) as Partial<Projection>, holdings = g.holdings ?? [], allocation = g.allocation ?? {};
  const target = p.target ?? g.target_amount, months = p.months_left ?? monthsUntil(g.target_date), current = p.current ?? 0, projected = p.projected ?? 0, count = p.holdings_count ?? holdings.length;
  const path = (p.path ?? []).map(x => ({ date: x.date, projected: x.projected, low: x.low ?? x.projected, high: x.high ?? x.projected, contributed: x.contributed ?? 0 }));
  return {
    current, invested: p.invested ?? 0, gain: p.gain ?? 0, gain_pct: p.gain_pct ?? null, day_change: p.day_change ?? 0, holdings_count: count,
    xirr: p.xirr ?? null, xirr_covers: p.xirr_covers ?? { with_flows: 0, total: count },
    target, target_today: p.target_today ?? g.target_amount, inflation_pct: p.inflation_pct ?? g.inflation_pct ?? INFLATION,
    progress_pct: p.progress_pct ?? (target > 0 ? Math.min(100, current / target * 100) : 0), months_left: months, phase: p.phase ?? phaseOf(months),
    expected_return: p.expected_return ?? g.expected_return ?? 0, volatility: p.volatility ?? 0, mix: p.mix ?? { equity: 0, debt: 0, alternate: 0 },
    monthly_now: p.monthly_now ?? (p.linked_monthly || g.monthly_contribution || 0), monthly_planned: p.monthly_planned ?? g.monthly_contribution ?? 0, monthly_linked: p.monthly_linked ?? p.linked_monthly ?? 0,
    monthly_detected: p.monthly_detected ?? 0, sip_mismatch: p.sip_mismatch ?? false, step_up_pct: p.step_up_pct ?? g.step_up_pct ?? 0,
    projected, shortfall: p.shortfall ?? Math.max(target - projected, 0), status: p.status ?? null, probability: p.probability ?? null, p10: p.p10 ?? null, p50: p.p50 ?? null, p90: p.p90 ?? null,
    required_sip: p.required_sip ?? null, required_sip_typical: p.required_sip_typical ?? null, required_return: p.required_return ?? null, required_return_no_sip: p.required_return_no_sip ?? null,
    scenarios: p.scenarios ?? [], more_years: p.more_years ?? null, path,
    basis: p.basis ?? '', note: p.note ?? '', unmapped: p.unmapped ?? !(holdings.length || Object.keys(allocation).length), contribution_source: p.contribution_source ?? '',
    linked_monthly: p.linked_monthly ?? 0, assumptions: p.assumptions, honesty: p.honesty,
  };
}

/** What the money is for: every goal with how far along it is, what it needs, the holdings that fund it, and a what-if
 *  on each. Figures come from the server's projection; nothing here recommends a fund. */
@Component({
  selector: 'page-goals',
  standalone: true,
  imports: [NgTemplateOutlet, FormsModule, RouterLink, ChartComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <!-- the figures -->
    <section class="panel">
      <div class="panel-head"><div><span class="eyebrow">Goals</span><h2>{{ title() }}</h2></div>
        <div class="tools">
          <div class="seg" role="group" aria-label="Returns"><button [class.on]="!theme.real()" (click)="theme.setReal(false)">Nominal</button><button [class.on]="theme.real()" (click)="theme.setReal(true)">Real</button></div>
          @if (auth.canWrite()) { <button class="btn main" (click)="startAdd()" [attr.aria-expanded]="sheet() === 'add'"><app-icon name="plus" [size]="16" /> Add a goal</button> }
        </div></div>
      <div class="tiles top">
        <div class="tile"><span class="label">Earmarked</span><span class="value">{{ funding() ? money(earmarked()) : '–' }}</span><span class="sub">of {{ money(funding()?.total) }}</span></div>
        <div class="tile"><span class="label">Monthly SIPs into goals</span><span class="value">{{ money(sipsInto()) }}</span><span class="sub">across the mapped SIPs</span></div>
      </div>
      @if (unassigned() > 0 && items().length) {
        <div class="notice warn"><app-icon name="alert" [size]="18" /><div><b>{{ money(unassigned()) }} isn't mapped to any goal.</b> It is growing, but nothing is counting on it.</div>
          @if (auth.canWrite()) { <button class="btn sm" (click)="mapFirst()">Map holdings</button> }</div>
      }
      @if (said()) { <p class="said" role="status">{{ said() }}</p> }
      @if (sheet() === 'add') { <ng-container *ngTemplateOutlet="editor" /> }
    </section>

    <!-- one panel a goal -->
    @for (i of items(); track i.g.id) {
      <section class="panel goal" [class.muted]="i.muted">
        <div class="panel-head"><div><span class="eyebrow">{{ i.kind }}</span><h2>{{ i.g.name }}</h2></div>
          <div class="tags"><span class="chip" [class.good]="i.tone === 'good'" [class.warn]="i.tone === 'warn'" [class.bad]="i.tone === 'bad'">{{ i.word }}</span><span class="chip">{{ i.p.phase }}</span></div></div>

        <div class="meter tall" aria-hidden="true"><i [style.width.%]="i.p.progress_pct" [style.background]="barColor(i)"></i></div>
        <div class="cap"><span>{{ money(i.p.current) }} of {{ money(i.p.target) }}</span><b>{{ num(i.p.progress_pct, 0) }}%</b></div>
        @if (i.g.today_money) { <p class="lead dim">{{ money(i.p.target_today) }} in today's money, {{ money(i.p.target) }} by {{ day(i.g.target_date) }} at {{ num(i.p.inflation_pct, 1) }}% inflation.</p> }
        <div class="meter time" aria-hidden="true"><i [style.width.%]="elapsed(i.g)"></i></div>
        <div class="cap dim"><span>{{ i.g.created_at ? day(i.g.created_at) + ' to ' : 'By ' }}{{ day(i.g.target_date) }}</span><span>{{ left(i.p.months_left) }}</span></div>

        <div class="tiles three">
          <div class="tile"><span class="label">SIP</span><span class="value">{{ money(i.p.monthly_now) }}</span><span class="sub">planned {{ money(i.p.monthly_planned) }} · running {{ money(i.p.monthly_detected) }}</span>
            @if (i.p.sip_mismatch) { <span class="sub warn">Planned and running differ by more than 10%</span> }</div>
          <div class="tile"><span class="label">Return needed</span>
            @if (i.p.required_return !== null) { <span class="value" [class.bad]="i.p.required_return > i.p.expected_return + 3">{{ pct(rate(i.p.required_return)) }}</span><span class="sub">a year to reach it with this SIP{{ i.p.required_return > i.p.expected_return + 3 ? ', above the ' + pct(rate(i.p.expected_return)) + ' expected' : '' }}</span> }
            @else { <span class="value">{{ i.p.current >= i.p.target ? 'Reached' : '–' }}</span><span class="sub">{{ i.p.current >= i.p.target ? 'already there' : 'shows once the goal is mapped' }}</span> }</div>
          <div class="tile"><span class="label">Chance</span><span class="value" [class.bad]="(i.p.probability ?? 100) < 40">{{ i.p.probability !== null ? num(i.p.probability, 0) + '%' : '–' }}</span><span class="sub">{{ i.p.p10 !== null && i.p.p90 !== null ? money(i.p.p10) + ' to ' + money(i.p.p90) + ' in 8 of 10 futures' : 'of reaching the target' }}</span></div>
        </div>

        @if (!i.p.unmapped) { <details class="why"><summary>What is behind it so far</summary><div class="tiles three">
          <div class="tile"><span class="label">So far</span><span class="value">{{ money(i.p.current) }}</span><span class="sub">{{ i.p.unmapped ? 'nothing mapped yet' : some(i.p.holdings_count, 'holding') }}</span></div>
          <div class="tile"><span class="label">Put in</span><span class="value">{{ money(i.p.invested) }}</span><span class="sub" [class.bad]="i.p.gain < 0">{{ signed(i.p.gain) }}{{ i.p.gain_pct !== null ? ' (' + pct(i.p.gain_pct) + ')' : '' }} gain</span></div>
          <div class="tile"><span class="label">Return so far</span>
            @if (i.p.xirr !== null) { <span class="value" [class.bad]="i.p.xirr < 0">{{ pct(rate(i.p.xirr)) }}</span><span class="sub">a year, covers {{ i.p.xirr_covers.with_flows }} of {{ i.p.xirr_covers.total }} holdings</span> }
            @else { <span class="value" [class.bad]="(i.p.gain_pct ?? 0) < 0">{{ i.p.gain_pct !== null ? pct(i.p.gain_pct) : '–' }}</span><span class="sub">{{ i.p.gain_pct !== null ? 'est., absolute not yearly' : 'no priced flows yet' }}</span> }</div>
        </div></details> }
        <p class="verdict" [class.t-good]="i.tone === 'good'" [class.t-warn]="i.tone === 'warn'" [class.t-bad]="i.tone === 'bad'">{{ sentence(i) }}</p>
        <div class="row2 acts">
          <button class="btn sm" (click)="toggle(i, 'analysis')" [attr.aria-expanded]="isOpen(i.g.id, 'analysis')"><app-icon name="chart" [size]="14" /> Analysis</button>
          @if (auth.canWrite()) {
            <button class="btn sm" (click)="toggle(i, 'map')" [attr.aria-expanded]="isOpen(i.g.id, 'map')"><app-icon name="layers" [size]="14" /> Map holdings</button>
            <button class="btn sm" (click)="toggle(i, 'edit')" [attr.aria-expanded]="isOpen(i.g.id, 'edit')"><app-icon name="edit" [size]="14" /> Edit</button>
          }
        </div>

        <!-- analysis: the range of where the plan takes it, and a what-if -->
        @if (isOpen(i.g.id, 'analysis')) { @if (proj(); as p) {
          <div class="sheet stack inner">
            <div class="panel-head"><div><span class="eyebrow">Analysis</span><h3>Where {{ i.g.name }} stands and where its plan takes it</h3></div>@if (trying()) { <small role="status">Working it out…</small> }</div>
            @if (chart(); as c) { <time-chart [dates]="c.dates" [series]="c.series" label="The likely path to the target date with its low and high range, what will have been paid in, and the target" /> }
            @else { <p class="lead">The path draws once the goal has holdings or an allocation and a target date ahead.</p> }
            <div class="tiles four">
              <div class="tile"><span class="label">Median</span><span class="value" [class.bad]="(p.p50 ?? p.target) < p.target">{{ money(p.p50) }}</span><span class="sub">half the futures end above this</span></div>
              <div class="tile"><span class="label">Weak, 1 in 10</span><span class="value">{{ money(p.p10) }}</span><span class="sub">weak markets</span></div>
              <div class="tile"><span class="label">Strong, 1 in 10</span><span class="value">{{ money(p.p90) }}</span><span class="sub">strong markets</span></div>
              <div class="tile"><span class="label">Chance</span><span class="value" [class.bad]="(p.probability ?? 100) < 40">{{ p.probability !== null ? num(p.probability, 0) + '%' : '–' }}</span><span class="sub">of reaching {{ money(p.target) }}</span></div>
            </div>
            <div class="what">
              <label class="field"><span>Try a SIP, a month</span><input class="in" type="number" inputmode="numeric" min="0" step="any" name="wsip" [(ngModel)]="what.sip" (ngModelChange)="touch()" /></label>
              <label class="field"><span>Step-up, % a year</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" name="wstep" [(ngModel)]="what.step" (ngModelChange)="touch()" /></label>
              <label class="field"><span>Return, % a year before inflation</span><input class="in" type="number" inputmode="decimal" step="any" name="wret" [(ngModel)]="what.ret" (ngModelChange)="touch()" [placeholder]="num(i.p.expected_return, 1) + ' house view'" /></label>
              <label class="field"><span>Volatility, %</span><input class="in" type="number" inputmode="decimal" min="0" step="any" name="wvol" [(ngModel)]="what.vol" (ngModelChange)="touch()" [placeholder]="num(i.p.volatility, 1) + ' house view'" /></label>
            </div>
            <div class="pick chips" role="group" aria-label="Fill the SIP with">
              <button type="button" [class.on]="what.sip === i.p.monthly_detected" (click)="useSip(i.p.monthly_detected)">Running {{ money(i.p.monthly_detected) }}</button>
              <button type="button" [class.on]="what.sip === i.p.monthly_planned" (click)="useSip(i.p.monthly_planned)">Planned {{ money(i.p.monthly_planned) }}</button>
              @if (p.required_sip_typical !== null) { <button type="button" [class.on]="what.sip === p.required_sip_typical" (click)="useSip(p.required_sip_typical)">50% odds {{ money(p.required_sip_typical) }}</button> }
              @if (p.required_sip !== null) { <button type="button" [class.on]="what.sip === p.required_sip" (click)="useSip(p.required_sip)">75% odds {{ money(p.required_sip) }}</button> }
            </div>
            @if (whatErr()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>{{ whatErr() }}</div></div> }
            @if (p.scenarios.length) {
              <div class="legend scen">@for (s of p.scenarios; track s.label) { <span class="chip" [class.bad]="s.final < p.target" [class.good]="s.final >= p.target">{{ s.label }} {{ pct(rate(s.return_pct)) }} → {{ money(s.final) }}</span> }</div>
            }
            <p class="verdict" [class.t-good]="p.status === 'on_track' || p.status === 'achieved'" [class.t-warn]="p.status === 'at_risk'" [class.t-bad]="p.status === 'off_track'">{{ outcome(p) }}</p>
            @if (p.note) { <p class="note">{{ plain(p.note) }}</p> }
            @if (p.basis || p.required_return_no_sip !== null) {
              <details><summary>How this is worked out</summary>
                <div class="stack small">
                  @if (p.basis) { <p>{{ plain(p.basis) }}</p> }
                  <p>Expected {{ pct(rate(p.expected_return)) }} a year{{ theme.real() ? ' after inflation' : '' }} at {{ num(p.volatility, 1) }}% volatility, from the goal's mix: equity {{ num(p.mix.equity, 0) }}%, debt {{ num(p.mix.debt, 0) }}%, alternate {{ num(p.mix.alternate, 0) }}%.</p>
                  @if (p.required_return_no_sip !== null) { <p>Without any further SIP, today's {{ money(p.current) }} would need {{ pct(rate(p.required_return_no_sip)) }} a year on its own.</p> }
                  <p>Nothing typed here is saved. House assumptions, not a forecast.</p>
                </div>
              </details>
            }
          </div>
        } }

        <!-- map holdings: which holdings fund this goal, and how much of each -->
        @if (isOpen(i.g.id, 'map')) {
          <div class="sheet stack inner">
            <div class="panel-head"><div><span class="eyebrow">Map holdings</span><h3>What funds {{ i.g.name }}</h3></div>
              <div class="seg tabs" role="group" aria-label="Show"><button [class.on]="!all()" (click)="all.set(false)">Available</button><button [class.on]="all()" (click)="all.set(true)">All</button></div></div>
            <p class="lead">A holding can fund several goals; the cap on each row is what the other goals have not already claimed.</p>
            <label class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" [ngModel]="q()" (ngModelChange)="q.set($event)" name="mq" placeholder="Find a holding" aria-label="Find a holding" /></label>
            @if (!all() && hiddenCount() > 0) { <p class="note">{{ some(hiddenCount(), 'holding') }} fully promised to other goals {{ hiddenCount() === 1 ? 'is' : 'are' }} hidden. <button class="txt sm" (click)="all.set(true)">Show all</button></p> }
            <div class="table-wrap wide"><table class="grid">
              <thead><tr><th>Holding</th><th class="r">Worth</th><th class="r">Share</th><th class="r">Mapped</th></tr></thead>
              <tbody>@for (r of mapRows(); track r.p.id) {
                <tr [class.over]="r.pct > r.free + 0.001">
                  <td><span class="name"><i class="dot" [style.background]="group(r.p.group).color"></i><span><b>{{ r.p.name }}</b><small>{{ group(r.p.group).name }}{{ r.elsewhere > 0 ? ' · ' + num(r.elsewhere, 0) + '% elsewhere' : '' }}</small></span></span></td>
                  <td class="r">{{ money(r.p.value) }}</td>
                  <td class="r"><span class="share"><input class="in pct" type="number" inputmode="decimal" min="0" [max]="r.free" step="any" [ngModel]="r.pct || null" (ngModelChange)="setPct(r.p.id, $event)" [name]="'m' + r.p.id" [placeholder]="'up to ' + num(r.free, 0)" [attr.aria-label]="'Share of ' + r.p.name + ' for this goal'" /><button type="button" class="btn sm" (click)="setPct(r.p.id, r.free)" [disabled]="r.free <= 0">Rest</button></span></td>
                  <td class="r"><b>{{ r.pct > 0 ? money(r.value) : '–' }}</b></td>
                </tr>
              } @empty { <tr><td colspan="4"><p class="empty">{{ q() ? 'Nothing matches.' : 'No open holding is free for this goal.' }}</p></td></tr> }</tbody>
            </table></div>
            <div class="rows narrow">@for (r of mapRows(); track r.p.id) {
              <div class="card" [class.over]="r.pct > r.free + 0.001">
                <div class="top"><span class="name"><i class="dot" [style.background]="group(r.p.group).color"></i><span><b>{{ r.p.name }}</b><small>{{ group(r.p.group).name }}{{ r.elsewhere > 0 ? ' · ' + num(r.elsewhere, 0) + '% elsewhere' : '' }}</small></span></span><span class="r"><b>{{ money(r.p.value) }}</b><small>{{ r.pct > 0 ? money(r.value) + ' mapped' : 'not mapped' }}</small></span></div>
                <span class="share"><input class="in pct" type="number" inputmode="decimal" min="0" [max]="r.free" step="any" [ngModel]="r.pct || null" (ngModelChange)="setPct(r.p.id, $event)" [name]="'n' + r.p.id" [placeholder]="'up to ' + num(r.free, 0) + '%'" [attr.aria-label]="'Share of ' + r.p.name + ' for this goal'" /><button type="button" class="btn sm" (click)="setPct(r.p.id, r.free)" [disabled]="r.free <= 0">Rest</button></span>
              </div>
            } @empty { <p class="empty">{{ q() ? 'Nothing matches.' : 'No open holding is free for this goal.' }}</p> }</div>
            @if (over()) { <div class="notice bad"><app-icon name="alert" [size]="18" /><div>A share is above what is still free. Each row's cap is 100% less what other goals claim.</div></div> }
            @if (mapErr()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><div>{{ mapErr() }}</div></div> }
            <div class="row2 foot"><span class="grow"><b>Mapped {{ money(mappedValue()) }}</b> of this goal</span>
              <button class="btn main" (click)="saveMap(i)" [disabled]="busy() || over()">Save</button><button class="btn line" (click)="close()">Cancel</button></div>
          </div>
        }

        @if (isOpen(i.g.id, 'edit')) { <ng-container *ngTemplateOutlet="editor" /> }
      </section>
    } @empty {
      @if (data.more()) {
        <section class="panel empty-state"><span class="eyebrow">Goals</span><h2>Name what the money is for</h2>
          <p>A goal is a target and a date. Map holdings to it and the app shows how far along it is, the return it needs, the SIP that would close the gap, and the odds across a thousand simulated markets.</p>
          @if (auth.canWrite()) { <button class="btn main" (click)="startAdd()">Add a goal</button> }</section>
      } @else if (data.problem()) { <section class="panel"><p class="err" role="alert">{{ data.problem() }}</p><button class="btn" (click)="data.load()">Try again</button></section> }
      @else { <section class="panel"><p role="status">Getting your goals…</p></section> }
    }

    <!-- the retirement plan, set in Settings -->
    @if (retire(); as r) {
      <section class="panel goal muted">
        <div class="panel-head"><div><span class="eyebrow">Retirement</span><h2>{{ r.name }}</h2></div>
          <div class="tags"><span class="chip" [class.good]="r.status === 'on_track' || r.status === 'achieved'" [class.warn]="r.status === 'at_risk'" [class.bad]="r.status === 'off_track'">{{ wordOf(r.status) }}</span></div></div>
        <div class="meter tall" aria-hidden="true"><i [style.width.%]="r.target ? clamp(r.current / r.target * 100) : 0" [style.background]="r.status === 'off_track' ? 'var(--bad)' : r.status === 'at_risk' ? 'var(--warn)' : 'var(--accent)'"></i></div>
        <div class="cap"><span>{{ money(r.current) }} of {{ money(r.target) }} by {{ r.date.slice(0, 4) }}</span><b>{{ num(r.target ? clamp(r.current / r.target * 100) : 0, 0) }}%</b></div>
        <p class="lead">{{ money(r.monthly_now) }} a month goes in{{ r.extra > 0 ? '; about ' + money(r.extra) + ' more a month closes it' : '' }}. The retirement plan lives in Settings; it counts the whole portfolio, not mapped holdings.</p>
        <a class="txt" routerLink="/settings">Change the retirement plan</a>
      </section>
    }

    <!-- the add and edit form, one sheet for both -->
    <ng-template #editor>
      <form class="sheet stack editor" (ngSubmit)="saveGoal()">
        <h3>{{ editing() ? 'Change ' + editing()!.g.name : 'Add a goal' }}</h3>
        <div class="pair">
          <label class="field"><span>Name</span><input class="in" name="gn" [(ngModel)]="f.name" required maxlength="60" placeholder="Child's college fund" /></label>
          <label class="field"><span>Kind</span><select class="in" name="gk" [(ngModel)]="f.kind">@for (k of KINDS; track k.key) { <option [value]="k.key">{{ k.word }}</option> }</select></label>
        </div>
        <div class="pair">
          <label class="field"><span>Target, rupees</span><input class="in" type="number" inputmode="numeric" min="1" step="any" name="gt" [(ngModel)]="f.target_amount" required /></label>
          <label class="field"><span>Target date</span><input class="in" type="date" name="gd" [(ngModel)]="f.target_date" [min]="today" required /></label>
        </div>
        <label class="tick"><input type="checkbox" name="gm" [(ngModel)]="f.today_money" /><span>This is in today's money</span></label>
        @if (f.today_money) {
          <div class="pair">
            <label class="field"><span>Inflation, % a year</span><input class="in" type="number" inputmode="decimal" min="0" max="30" step="any" name="gi" [(ngModel)]="f.inflation_pct" placeholder="6" /></label>
            <p class="helper">{{ needOn() !== null ? "You'll actually need " + money(needOn()) + ' on ' + day(f.target_date) : 'Set the target and the date' }}</p>
          </div>
        }
        <div class="pair">
          <label class="field"><span>Planned SIP, a month</span><input class="in" type="number" inputmode="numeric" min="0" step="any" name="gs" [(ngModel)]="f.monthly_contribution" placeholder="0" /></label>
          <label class="field"><span>Step-up, % a year</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" name="gu" [(ngModel)]="f.step_up_pct" placeholder="0" /></label>
        </div>
        <div class="pair">
          <label class="field"><span>Expected return, % a year</span><input class="in" type="number" inputmode="decimal" step="any" name="ge" [(ngModel)]="f.expected_return" placeholder="Blank for the house view" /></label>
          <label class="field"><span>Status</span><select class="in" name="gst" [(ngModel)]="f.status"><option value="active">Active</option><option value="paused">Paused</option><option value="achieved">Achieved</option></select></label>
        </div>
        <label class="field"><span>Notes</span><input class="in" name="gno" [(ngModel)]="f.notes" placeholder="Anything worth remembering" /></label>
        @if (!validForm()) { <p class="note">A name, a target above zero and a date after today are needed.</p> }
        @if (error()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><div>{{ error() }}</div></div> }
        <div class="row2">
          <button class="btn main" [disabled]="!validForm() || busy()">{{ editing() ? 'Save changes' : 'Add it' }}</button>
          <button type="button" class="btn line" (click)="close()">Cancel</button>
          @if (editing(); as e) { <span class="grow"></span><button type="button" class="btn bad" (click)="remove(e)" [disabled]="busy()">{{ sure() === e.g.id ? 'Yes, delete it' : 'Delete' }}</button> }
        </div>
      </form>
    </ng-template>
  </div>`,
  styles: [`
    .tools { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
    .tiles.four { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); } .tiles.top { grid-template-columns: repeat(2, minmax(0, 1fr)); } .tiles.three { grid-template-columns: repeat(3, minmax(0, 1fr)); } .tiles.three { margin-top: 14px; } .why .tiles.three { margin-top: 2px; }
    .tile .sub.warn { color: var(--warn); font-weight: 600; }
    .panel > .notice { margin-top: 14px; } .notice { align-items: center; } .notice app-icon { color: var(--warn); flex: none; } .notice.bad app-icon { color: var(--bad); } .notice > div { flex: 1; } .notice .btn { flex: none; }
    .said { font-weight: 600; margin-top: 12px; color: var(--text-2); font-size: 14px; }
    .goal.muted > .panel-head, .goal.muted > .meter, .goal.muted > .cap, .goal.muted > .tiles, .goal.muted > .verdict { opacity: .72; }
    .tags { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
    .meter.tall { height: 12px; margin-top: 4px; } .meter.time { height: 5px; margin-top: 10px; } .meter.time > i { background: var(--text-2); opacity: .55; }
    .cap { display: flex; justify-content: space-between; gap: 12px; margin-top: 6px; font-size: 14px; } .cap b { font-weight: 600; } .cap.dim, .lead.dim { color: var(--muted); font-size: 14px; margin-top: 4px; }
    .lead.dim { margin-bottom: 0; }
    .verdict { margin-top: 14px; font-size: 15px; color: var(--text); padding: 12px 14px; border-radius: var(--radius-sm); background: var(--glass-2); border: 1px solid var(--line); border-left-width: 4px; }
    .verdict.t-good { border-left-color: var(--good); } .verdict.t-warn { border-left-color: var(--warn); } .verdict.t-bad { border-left-color: var(--bad); }
    .acts { margin-top: 12px; } .acts .btn.sm { min-height: 40px; }
    .inner { margin-top: 14px; gap: 12px; } .inner h3 { color: var(--text); font-size: 16px; } .inner .panel-head { margin-bottom: 0; } .inner .lead { margin-bottom: 0; }
    .what { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
    .chips button { min-height: 40px; font-size: 14px; }
    .legend.scen { gap: 8px; } .legend .chip { min-height: 32px; font-size: 14px; }
    .stack.small { gap: 8px; font-size: 14px; } .stack.small p { font-size: 14px; }
    details { margin-top: -4px; }
    .find { display: flex; align-items: center; gap: 10px; } .find app-icon { color: var(--muted); } .find .in { flex: 1; min-height: 44px; }
    .name { display: flex; align-items: center; gap: 10px; min-height: 44px; min-width: 0; } .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .share { display: inline-flex; gap: 6px; align-items: center; justify-content: flex-end; } .in.pct { width: 110px; min-height: 40px; padding: 0 10px; font-size: 15px; text-align: right; } .share .btn.sm { min-height: 40px; }
    tr.over td, .card.over { background: var(--bad-soft); } .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; }
    .foot { padding-top: 4px; } .foot .grow { flex: 1; font-size: 14px; } .foot b { font-weight: 600; }
    .txt.sm { min-height: 32px; font-size: 14px; margin-left: 4px; }
    .narrow { display: none; } .card { display: grid; gap: 8px; padding: 12px 0; } .card .top { display: flex; justify-content: space-between; align-items: center; gap: 12px; } .card .top .r { text-align: right; flex: none; } .card .r b, .card .r small { display: block; }
    .card .share { justify-content: flex-start; } .card .in.pct { flex: 1; width: auto; min-height: 44px; } .card .share .btn.sm { min-height: 44px; }
    .editor { margin-top: 14px; gap: 12px; } .editor h3 { font-size: 16px; font-weight: 600; color: var(--text); } .grow { flex: 1; }
    .helper { align-self: end; min-height: 46px; display: flex; align-items: center; font-size: 14px; color: var(--text-2); }
    .empty-state { display: grid; gap: 14px; justify-items: start; max-width: 560px; } .empty-state p { font-size: 15px; }
    .err { margin-bottom: 12px; }
    @media (max-width: 640px) {
      .panel-head { flex-wrap: wrap; } .tools { width: 100%; justify-content: space-between; } .tags { justify-content: flex-start; }
      .tiles.four, .tiles.top, .tiles.three, .what { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .wide { display: none; } .narrow { display: block; } .pair { grid-template-columns: 1fr; } .helper { min-height: 0; }
      .acts { gap: 6px; } .acts .btn.sm { min-height: 44px; flex: 1 1 auto; padding: 0 8px; } .acts .btn.sm app-icon { display: none; } .notice.warn { flex-wrap: wrap; } .notice.warn > div { flex: 1 1 200px; } .notice.warn .btn { width: 100%; }
    }
  `],
})
export class GoalsComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private api = inject(Api);
  money = money; pct = pct; num = num; some = some; day = day; plain = plain; group = group; KINDS = KINDS;
  readonly today = today();

  funding = signal<Funding | null>(null);
  sheet = signal<Sheet>(null);
  said = signal('');
  error = signal('');
  busy = signal(false);
  sure = signal<number | null>(null);
  // the analysis sheet
  what: WhatIf = { sip: null, step: null, ret: null, vol: null };
  proj = signal<Projection | null>(null);
  trying = signal(false);
  whatErr = signal('');
  private timer: ReturnType<typeof setTimeout> | null = null;
  private asked = 0;
  // the map sheet
  mp = signal<Record<number, number>>({});
  q = signal('');
  all = signal(false);
  mapErr = signal('');
  // the add and edit form
  f: Form = this.blank();

  constructor() {
    // where the money is spoken for: read again after every save and every refresh the app makes behind the scenes
    effect(() => { this.data.version(); this.auth.scope(); untracked(() => void this.loadFunding()); });
  }
  async loadFunding() {
    try { this.funding.set(await this.api.get<Funding>('/goals/funding')); }
    catch { /* the tiles show dashes until the next read */ }
  }

  /** A rate after inflation, when the toggle asks for it. */
  rate = (r: number | null): number | null => this.theme.real() ? realOf(r) : r;

  // ── the goals ──
  rows = computed<GoalRow[]>(() => (this.data.more()?.goals ?? []).filter(g => g && typeof g.name === 'string' && typeof g.target_amount === 'number'));
  items = computed<Item[]>(() => this.rows().map(g => this.item(g)).sort((a, b) => (a.muted ? 1 : 0) - (b.muted ? 1 : 0)));
  private item(g: GoalRow): Item {
    const p = fill(g), muted = g.status === 'paused' || g.status === 'achieved';
    const w = g.status === 'paused' ? { word: 'Paused', tone: '' } : g.status === 'achieved' ? WORD['achieved'] : WORD[p.status ?? ''] ?? { word: p.unmapped ? 'Not mapped' : 'Not sure yet', tone: '' };
    const extra = p.required_sip !== null ? Math.max(0, p.required_sip - p.monthly_now) : 0;
    return { g, p, word: w.word, tone: w.tone, kind: KINDS.find(k => k.key === (g.kind ?? 'other'))?.word ?? 'Something else', muted, extra };
  }
  onTrack = computed(() => this.items().filter(i => i.tone === 'good').length);
  title = computed(() => { const n = this.items().length; return n ? `${some(n, 'goal')}, ${this.onTrack()} on track` : 'Name what the money is for'; });
  earmarked = computed(() => (this.funding()?.earmarked ?? []).reduce((t, e) => t + e.amount, 0));
  unassigned = computed(() => this.funding()?.unassigned_value ?? 0);
  sipsInto = computed(() => this.items().filter(i => !i.muted).reduce((t, i) => t + i.p.monthly_now, 0));
  retire = computed<Goal | null>(() => (this.data.answers()?.goals ?? []).find(g => g.kind === 'retirement') ?? null);

  // ── words and bars ──
  wordOf = (s: string | null) => WORD[s ?? '']?.word ?? 'Not sure yet';
  clamp = (v: number) => Math.max(0, Math.min(100, v));
  barColor = (i: Item) => i.tone === 'bad' ? 'var(--bad)' : i.tone === 'warn' ? 'var(--warn)' : 'var(--accent)';
  plus = (v: number) => v > 0 && !hidden() ? '+' : '';
  signed = (v: number) => this.plus(v) + money(v);
  left = (months: number) => months <= 0 ? 'Due now' : months < 24 ? some(months, 'month') + ' left' : `${num(Math.floor(months / 12), 0)} years ${months % 12 ? (months % 12) + ' months ' : ''}left`;
  /** How far along the calendar is, from the day the goal was named to its date. */
  elapsed(g: GoalRow): number {
    if (!g.created_at) return 0;
    const a = at(g.created_at).getTime(), b = at(g.target_date).getTime(), n = Date.now();
    return b <= a ? 100 : this.clamp((n - a) / (b - a) * 100);
  }
  /** One plain sentence on where the goal stands, from the server's projection. */
  sentence(i: Item): string {
    const p = i.p, mu = pct(this.rate(p.expected_return)), step = p.step_up_pct ? `, stepping up ${num(p.step_up_pct, 1)}% a year,` : '';
    if (i.g.status === 'paused') return `Paused. ${money(p.current)} sits here; nothing more is counted on until it is active again.`;
    if (i.g.status === 'achieved' || p.status === 'achieved' || (p.target > 0 && p.current >= p.target)) return `Reached. ${money(p.current)} already covers the ${money(p.target)} needed.`;
    if (p.unmapped) return `Nothing funds this goal yet. Map holdings to it and the projection appears.`;
    if (p.status === 'on_track') return `On track. Today's ${money(p.current)} plus ${money(p.monthly_now)} a month${step} projects to ${money(p.projected)} at ${mu} a year, ${money(p.projected - p.target)} over the target.`;
    if (p.status === null) return `Not sure yet. The projection needs a priced value and a date ahead.`;
    let s = `Short by ${money(p.shortfall)}. At ${mu} a year, today's ${money(p.current)} plus ${money(p.monthly_now)} a month${step} reaches ${money(p.projected)} against the ${money(p.target)} needed.`;
    if (i.extra > 0) s += ` About ${money(i.extra)} more a month closes it${p.more_years ? `, or ${some(p.more_years, 'more year')} would` : ''}.`;
    else if (p.more_years) s += ` ${some(p.more_years, 'more year')} would close it.`;
    return s;
  }
  /** The analysis verdict, from the simulated range. */
  outcome(p: Projection): string {
    if (p.p50 === null || p.probability === null) return 'The range appears once the goal has a priced value and a date ahead.';
    const odds = `${num(p.probability, 0)} of 100 simulated markets`;
    if (p.p50 >= p.target) return `Likely to get there. The median outcome is ${money(p.p50)} against ${money(p.target)}, reached in ${odds}.`;
    let s = `Likely short by ${money(p.target - p.p50)}. The median outcome is ${money(p.p50)} against ${money(p.target)}, reached in ${odds}.`;
    if (p.required_sip_typical !== null) s += ` Even odds need about ${money(p.required_sip_typical)} a month`;
    if (p.required_sip !== null) s += `${p.required_sip_typical !== null ? ', and' : ' A'} three-in-four chance about ${money(p.required_sip)} a month`;
    return s + (p.required_sip !== null || p.required_sip_typical !== null ? ' at this step-up; tap a chip above to try it.' : '');
  }

  // ── sheets ──
  isOpen = (id: number, kind: Kind) => { const s = this.sheet(); return !!s && s !== 'add' && s.id === id && s.kind === kind; };
  editing = computed<Item | null>(() => { const s = this.sheet(); return s && s !== 'add' && s.kind === 'edit' ? this.items().find(i => i.g.id === s.id) ?? null : null; });
  toggle(i: Item, kind: Kind) {
    if (this.isOpen(i.g.id, kind)) { this.close(); return; }
    this.error.set(''); this.sure.set(null);
    if (kind === 'analysis') { this.what = { sip: i.p.monthly_now, step: i.p.step_up_pct, ret: null, vol: null }; this.proj.set(i.p); this.whatErr.set(''); }
    if (kind === 'map') { this.mp.set(Object.fromEntries((i.g.holdings ?? []).map(h => [h.instrument_id, h.pct]))); this.q.set(''); this.all.set(false); this.mapErr.set(''); }
    if (kind === 'edit') this.f = this.formOf(i.g);
    this.sheet.set({ id: i.g.id, kind });
  }
  close() { this.sheet.set(null); this.sure.set(null); if (this.timer) { clearTimeout(this.timer); this.timer = null; } }
  mapFirst() { const i = this.items().find(x => !x.muted) ?? this.items()[0]; if (i && !this.isOpen(i.g.id, 'map')) this.toggle(i, 'map'); }

  // ── analysis: the what-if ──
  useSip(v: number) { this.what.sip = v; this.touch(); }
  touch() { if (this.timer) clearTimeout(this.timer); this.timer = setTimeout(() => void this.project(), 300); }
  private async project() {
    const s = this.sheet();
    if (!s || s === 'add' || s.kind !== 'analysis') return;
    const g = this.items().find(i => i.g.id === s.id)?.g, run = ++this.asked;
    if (!g) return;
    this.trying.set(true); this.whatErr.set('');
    try {
      const w = this.what, r = await this.api.get<Projection>(`/goals/${s.id}/project`, { sip: w.sip, step_up: w.step, return_pct: w.ret, vol_pct: w.vol });
      if (run === this.asked && this.isOpen(s.id, 'analysis')) this.proj.set(fill({ ...g, projection: r }));
    } catch (e) { if (run === this.asked) this.whatErr.set(reason(e)); }
    finally { if (run === this.asked) this.trying.set(false); }
  }
  chart = computed<{ dates: string[]; series: Series[] } | null>(() => {
    const p = this.proj();
    if (!p || p.path.length < 2) return null;
    const path = p.path, dates = path.map(x => x.date);
    return { dates, series: [
      { name: 'Likely', color: 'var(--s1)', values: path.map(x => x.projected) },
      { name: 'Low', color: 'var(--muted)', dash: '6 5', thin: true, values: path.map(x => x.low) },
      { name: 'High', color: 'var(--muted)', dash: '6 5', thin: true, values: path.map(x => x.high) },
      { name: 'Paid in', color: 'var(--text-2)', dash: '2 4', thin: true, values: path.map(x => x.contributed) },
      { name: 'Target', color: 'var(--s7)', dash: '8 4', thin: true, values: dates.map(() => p.target) },
    ] };
  });

  // ── map holdings ──
  openPos = computed(() => this.data.positions().filter(p => p.is_open && p.id > 0 && p.asset_class !== 'cash' && p.status !== 'wallet' && p.value > 0).sort((a, b) => b.value - a.value));
  private goalId = computed(() => { const s = this.sheet(); return s && s !== 'add' && s.kind === 'map' ? s.id : null; });
  /** What other goals already claim of a holding, in %. */
  private elsewhere(id: number, gid: number): number { return (this.funding()?.claims?.[String(id)] ?? []).filter(c => c.goal_id !== gid).reduce((t, c) => t + c.pct, 0); }
  private allRows = computed<MapRow[]>(() => {
    const gid = this.goalId();
    if (gid === null) return [];
    const m = this.mp();
    return this.openPos().map(p => { const elsewhere = this.elsewhere(p.id, gid), free = Math.max(0, Math.round((100 - elsewhere) * 100) / 100), pct = m[p.id] ?? 0; return { p, elsewhere, free, pct, value: p.value * pct / 100 }; });
  });
  mapRows = computed(() => { const q = this.q().trim().toLowerCase(); return this.allRows().filter(r => (this.all() || r.free > 0 || r.pct > 0) && (!q || r.p.name.toLowerCase().includes(q) || (r.p.symbol ?? '').toLowerCase().includes(q))); });
  hiddenCount = computed(() => this.allRows().filter(r => r.free <= 0 && !r.pct).length);
  mappedValue = computed(() => this.allRows().reduce((t, r) => t + r.value, 0));
  over = computed(() => this.allRows().some(r => r.pct > r.free + 0.001));
  setPct(id: number, v: unknown) { const n = v === null || v === '' || v === undefined ? 0 : Math.max(0, +v || 0); this.mp.update(m => ({ ...m, [id]: n })); }
  saveMap(i: Item) {
    const holdings = Object.entries(this.mp()).filter(([, v]) => v > 0).map(([id, v]) => ({ instrument_id: +id, pct: Math.min(100, Math.round(v * 100) / 100) }));
    this.mapErr.set('');
    return this.act(() => this.api.put(`/goals/${i.g.id}`, { holdings }), `${i.g.name} now has ${some(holdings.length, 'holding')} mapped.`, e => this.mapErr.set(e));
  }

  // ── the form ──
  private blank(): Form {
    const d = new Date(); d.setFullYear(d.getFullYear() + 10);
    return { name: '', kind: 'other', target_amount: null, today_money: true, inflation_pct: INFLATION, target_date: iso(d), monthly_contribution: null, step_up_pct: null, expected_return: null, status: 'active', notes: '' };
  }
  private formOf(g: GoalRow): Form {
    return { name: g.name, kind: g.kind ?? 'other', target_amount: g.target_amount, today_money: !!g.today_money, inflation_pct: g.inflation_pct ?? INFLATION, target_date: (g.target_date ?? '').slice(0, 10),
      monthly_contribution: g.monthly_contribution ?? null, step_up_pct: g.step_up_pct ?? null, expected_return: g.expected_return ?? null, status: g.status ?? 'active', notes: g.notes ?? '' };
  }
  validForm = () => !!this.f.name.trim() && (this.f.target_amount ?? 0) > 0 && /^\d{4}-\d\d-\d\d$/.test(this.f.target_date) && this.f.target_date > this.today;
  /** The target inflated to the date, worked out here so it answers as the figures are typed. */
  needOn(): number | null {
    const t = this.f.target_amount ?? 0;
    if (!this.validForm() || !this.f.today_money) return t > 0 ? t : null;
    const i = this.f.inflation_pct ?? INFLATION, months = monthsUntil(this.f.target_date);
    return t * Math.pow(1 + i / 100, months / 12);
  }
  startAdd() { this.sure.set(null); this.error.set(''); if (this.sheet() === 'add') { this.close(); return; } this.f = this.blank(); this.sheet.set('add'); }
  saveGoal() {
    if (!this.validForm()) return;
    const f = this.f, numOr = (v: number | null, d: number | null) => v === null || v === undefined || (v as unknown) === '' ? d : +v;
    const body = { name: f.name.trim(), kind: f.kind, target_amount: +f.target_amount!, target_date: f.target_date, monthly_contribution: numOr(f.monthly_contribution, 0), step_up_pct: numOr(f.step_up_pct, 0),
      expected_return: numOr(f.expected_return, null), inflation_pct: f.today_money ? numOr(f.inflation_pct, INFLATION) : null, today_money: f.today_money ? 1 : 0, status: f.status, notes: f.notes.trim() || null };
    const e = this.editing();
    if (e) return this.act(() => this.api.put(`/goals/${e.g.id}`, body), `${body.name} changed.`);
    return this.act(() => this.api.post('/goals', body), `${body.name} added. Map holdings to it next.`);
  }
  remove(e: Item) {
    if (this.sure() !== e.g.id) { this.sure.set(e.g.id); return; }
    void this.act(() => this.api.del(`/goals/${e.g.id}`), `${e.g.name} deleted. Its SIP plans stay, unlinked.`);
  }
  private async act(f: () => Promise<unknown>, said: string, fail: (msg: string) => void = m => this.error.set(m)) {
    this.error.set(''); this.said.set(''); this.busy.set(true);
    try { await f(); this.said.set(said); this.close(); this.data.saved(); }
    catch (e) { fail(plain(reason(e))); }
    finally { this.busy.set(false); }
  }
}
