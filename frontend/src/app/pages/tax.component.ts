import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { AfterTaxRow, IncomeEntry, Tax, TaxLot, TaxPosition } from '../data/types';
import { day, from, money, num, pct, plain, realOf, rupees, some, today } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type Term = 'all' | 'Long-term' | 'Short-term' | 'Unclassified';
type Kind = 'all' | 'dividend' | 'interest';
type SortKey = 'name' | 'bought' | 'qty' | 'cost' | 'value' | 'gain' | 'term' | 'tax';
type RepKey = 'schedule_112a' | 'capital_gains';
/** The harvesting figures the server sends inside opportunities that the shared Tax type does not name yet. */
interface Harvest { unrealized_lt_equity_gain: number; remaining_exemption: number; suggested_booking: number; future_tax_saved: number; }
/** One payer's income rows, built from the entries so the kind filter and the search leave the sums consistent. */
interface Payer { id: number; name: string; entries: IncomeEntry[]; dividends: number; interest: number; gross: number; tds: number; net: number; source: string; }
/** One purchase on its own row, in lot mode. */
interface LotRow { key: string; p: TaxPosition; l: TaxLot; term: string; tax: number | null; }
interface Col { key: string; label: string; type: string; }
interface Rep { columns: Col[]; rows: Record<string, unknown>[]; totals: Record<string, unknown> | null; note?: string; }

const CESS = 1.04;
const SLABS = [0, 5, 10, 15, 20, 30];
/** The surcharge bands the server uses (rates.SURCHARGE): it goes by total income, so a band is saved as other income just above its floor. */
const BANDS = [
  { floor: 0, rate: 0, word: 'None: total income up to ₹50 lakh' }, { floor: 5e6, rate: 10, word: '10%: above ₹50 lakh' },
  { floor: 1e7, rate: 15, word: '15%: above ₹1 crore' }, { floor: 2e7, rate: 25, word: '25%: above ₹2 crore' },
];
const KIND_WORD: Record<string, string> = { dividend: 'Dividend', interest: 'Interest', fd_interest: 'FD interest', p2p_interest: 'P2P interest', maturity_interest: 'Interest at maturity', gold_bond_interest: 'Gold bond interest' };
const TERM_ORDER: Record<string, number> = { 'Long-term': 0, 'Short-term': 1, Unclassified: 2 };
const REP_TITLE: Record<RepKey, string> = { schedule_112a: 'Schedule 112A', capital_gains: 'Schedule CG' };
const termWord = (s: string | null | undefined) => /^(LTCG|Long)/i.test(s ?? '') ? 'Long-term' : /^(STCG|Short)/i.test(s ?? '') ? 'Short-term' : 'Unclassified';
const fyWord = (fy: string) => fy.replace(/^FY(?=\d)/, 'FY ');
const lower = (s: string | null | undefined) => (s ?? '').toLowerCase();

/** Capital gains for one financial year: what the open book would owe if sold today, the long-term equity exemption and
 *  how to use it, lots about to turn long-term, income with the TDS already withheld, every position by term, returns
 *  after tax, the ITR schedules once something is sold, and the rate card every figure here uses. An estimate, never a
 *  return, and nothing on the page says what to buy. */
@Component({
  selector: 'page-tax',
  standalone: true,
  imports: [RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    @if (tax(); as t) {
      <!-- 1. the year and the open book -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Capital gains, {{ fyWord(t.fy) }}</span><h2>If you sold everything today</h2></div>
          @if (years().length > 1) { <div class="seg wrap" role="group" aria-label="Financial year">@for (y of years(); track y) { <button [class.on]="y === t.fy" [attr.aria-pressed]="y === t.fy" (click)="pick(y)">{{ y.slice(2) }}</button> }</div> }
        </div>
        @if (un(); as u) {
          @if (u.unknown_lots > 0) {
            <div class="inset callout"><b>A capital gain needs your full transaction history, not just your holdings.</b>
              <p>A CAS carries every purchase date and price and every sale, so holdings imported from one are complete. An opening balance carries only the units and an average price: {{ some(u.unknown_lots, 'lot') }} here ({{ money(u.unknown_gain) }} of gain) show a gain but an unknown term and no tax, and anything sold before the opening balance is invisible to this page.</p></div>
          }
          <div class="tiles four">
            <div class="tile"><span class="label">Unrealised gain</span><span class="value" [class.good]="u.gain > 0" [class.bad]="u.gain < 0">{{ money(u.gain) }}</span><span class="sub">{{ some(u.lt_lots + u.st_lots + u.unknown_lots, 'lot') }}</span></div>
            <div class="tile"><span class="label">Long-term</span><span class="value" [class.bad]="u.lt_gain < 0">{{ money(u.lt_gain) }}</span><span class="sub">{{ some(u.lt_lots, 'lot') }}</span></div>
            <div class="tile"><span class="label">Short-term</span><span class="value" [class.bad]="u.st_gain < 0">{{ money(u.st_gain) }}</span><span class="sub">{{ some(u.st_lots, 'lot') }}{{ u.unknown_lots > 0 ? ', ' + some(u.unknown_lots, 'lot') + ' unclassified' : '' }}</span></div>
            <div class="tile"><span class="label">Estimated tax</span><span class="value">{{ money(u.tax_if_sold) }}</span><span class="sub">{{ u.slab_base > 0 ? 'plus slab rate on ' + money(u.slab_base) : 'with 4% cess, after netting' }}</span></div>
          </div>
          <details class="why"><summary>How this is worked out</summary><p class="note">Worked out per FIFO lot from the transactions in your book, at the rates in force on {{ day(rates()?.as_of ?? today) }}. An estimate, not a tax return. {{ plain(u.note) }}{{ u.exemption_used > 0 ? ' It uses ' + money(u.exemption_used) + " of this year's long-term equity exemption." : '' }}</p></details>
        }
        @if (people().length > 1) { <p class="note people">@for (p of people(); track p.owner; let last = $last) { <span><b>{{ auth.nameOf(p.owner) }}</b> about {{ money(p.total) }} this year, {{ money(p.exempt_left) }} tax-free left</span>{{ last ? '' : ' · ' }} }</p> }
      </section>

      <!-- 2. the exemption -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Section 112A</span><h2>{{ money(t.equity_exemption.remaining) }} of equity gains still tax-free this year</h2></div></div>
        <div class="meter" role="img" [attr.aria-label]="'Used ' + rupees(t.equity_exemption.used) + ' of ' + rupees(t.equity_exemption.limit)"><i [style.width.%]="usedPct()"></i></div>
        <div class="cap"><span>{{ rupees(t.equity_exemption.used) }} used of {{ rupees(t.equity_exemption.limit) }}</span><span>Resets on 1 April</span></div>
        @if (tip(); as tip) { <div class="inset tip"><app-icon name="info" [size]="18" /><div>{{ tip }}</div></div> }
        @if (t.opportunities; as op) {
          @if (op.harvest_plan.rows.length) {
            <details><summary>Make {{ money(op.harvest_plan.total_gain) }} of gains tax-free</summary>
              <p class="lead">Sell these before 31 March and buy them back on the next trading day, not the same day. The gain fits in this year's tax-free limit, so you never pay tax on it{{ op.harvest_plan.future_tax_saved > 0 ? ', which saves about ' + money(op.harvest_plan.future_tax_saved) + ' later at 12.5% before cess' : '' }}.</p>
              <div class="rows">@for (r of op.harvest_plan.rows; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>Sell {{ num(r.qty, 3) }}{{ who(r.instrument_id) }}</small></span><span class="r"><b>{{ money(r.gain) }}</b><small>gain</small></span></a> }</div>
              @if (planNote()) { <p class="note">{{ plain(planNote()) }}</p> }</details>
          }
          @if (op.loss_harvest_offsettable > 0.5) {
            <details><summary>Use {{ money(op.loss_harvest_offsettable) }} of losses to cut this year's tax</summary>
              <p class="lead">These are worth less than you paid. Selling one before 31 March cancels gains you are being taxed on this year. If you still want it, buy it back on the next trading day.</p>
              <div class="rows">@for (r of op.loss_harvest; track r.instrument_id) { <a [routerLink]="['/h', r.instrument_id]"><span class="l"><b>{{ r.name }}</b><small>{{ r.st_loss > 0 ? 'short-term ' + money(r.st_loss) : '' }}{{ r.st_loss > 0 && r.lt_loss > 0 ? ' · ' : '' }}{{ r.lt_loss > 0 ? 'long-term ' + money(r.lt_loss) : '' }}{{ who(r.instrument_id) }}</small></span><span class="r"><b>{{ money(r.st_loss + r.lt_loss) }}</b><small>loss</small></span></a> }</div></details>
          }
        }
        <details class="why"><summary>What this exemption is, and what selling costs</summary>
          <p class="note">Section 112A exempts the first {{ money(t.equity_exemption.limit / many()) }} of long-term equity gains realised in a financial year{{ many() > 1 ? ' for each person' : '' }}. It does not carry forward: on 1 April it resets whether you used it or not. {{ free(t) }}</p>
          <p class="note">These figures are arithmetic, not a recommendation. Selling costs exit load, STT, brokerage and the spread, resets the holding period, and takes the money out of the market until you buy back. None of that is counted here.</p></details>
      </section>

      <!-- 3. lots about to turn long-term -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Within 90 days</span><h2>{{ crossing().length ? some(crossing().length, 'lot') + ' about to turn long-term' : 'Nothing is about to turn long-term' }}</h2></div></div>
        @if (crossing().length) {
          <div class="table-wrap"><table class="grid">
            <thead><tr><th>Holding</th><th class="r hide-sm">Units</th><th class="r">Gain</th><th class="r">Long-term in</th><th class="r hide-sm" title="The gain at today's short-term rate, with 4% cess">Tax now</th><th class="r" title="The gain at the long-term rate with 4% cess, before the exemption">Tax after</th></tr></thead>
            <tbody>@for (w of crossing(); track w.instrument_id + w.date) {
              <tr><td><a class="name" [routerLink]="['/h', w.instrument_id]"><span><b>{{ w.name }}</b><small>bought {{ day(w.date) }}{{ who(w.instrument_id) }}</small></span></a></td>
                <td class="r hide-sm">{{ num(w.qty, 3) }}</td>
                <td class="r good">{{ money(w.gain) }}</td>
                <td class="r"><b>{{ some(w.days_to_lt, 'day') }}</b><small>{{ day(w.lt_on) }}</small></td>
                <td class="r hide-sm">{{ taxNow(w) === null ? 'slab' : money(taxNow(w)) }}@if (w.st_rate !== null) { <small>{{ pct(w.st_rate * 100) }}</small> }</td>
                <td class="r">{{ taxAfter(w) === null ? 'slab' : money(taxAfter(w)) }}@if (w.lt_rate !== null) { <small>{{ pct(w.lt_rate * 100) }}</small> }</td></tr>
            }</tbody>
          </table></div>
          <details class="why"><summary>How to read this</summary><p class="note">The holding period is "more than" the term: a sale on the anniversary is still short-term. These lots in gain change rate on a known date. Tax after ignores the exemption, so for shares and equity funds it is the most it could be.</p></details>
        }
      </section>

      <!-- 4. dividends and interest -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Income</span><h2>Dividend and interest income, {{ every() ? 'every year' : fyWord(t.fy) }}</h2></div>
          <label class="tick"><input type="checkbox" [checked]="every()" (change)="every.set($any($event.target).checked)" /> Show every year</label></div>
        @if (incomeTiles(); as i) {
          <div class="tiles three">
            <div class="tile"><span class="label">Dividends received</span><span class="value">{{ money(i.dividends) }}</span><span class="sub">{{ some(i.div_n, 'entry', 'entries') }}, net of TDS</span></div>
            <div class="tile"><span class="label">Interest received</span><span class="value">{{ money(i.interest) }}</span><span class="sub">{{ some(i.int_n, 'entry', 'entries') }}, net of TDS</span></div>
            <div class="tile"><span class="label">TDS withheld</span><span class="value">{{ money(i.tds) }}</span><span class="sub">a credit when you file</span></div>
          </div>
        }
        <details class="why" [open]="every() || !!iq()"><summary>Who paid it</summary>
        <div class="tools">
          <label class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" placeholder="Find a payer or goal" aria-label="Find a payer, by name, goal or source" [value]="iq()" (input)="iq.set($any($event.target).value)" /></label>
          <div class="seg" role="group" aria-label="Kind of income"><button [class.on]="kind() === 'all'" (click)="kind.set('all')">All income</button><button [class.on]="kind() === 'dividend'" (click)="kind.set('dividend')">Dividends</button><button [class.on]="kind() === 'interest'" (click)="kind.set('interest')">Interest</button></div>
          <span class="count">{{ some(entries().length, 'entry', 'entries') }}</span>
        </div>
        <div class="table-wrap"><table class="grid">
          <thead><tr><th class="nm">Payer</th><th class="hide-sm">Goals</th><th class="r hide-sm">Dividends</th><th class="r hide-sm">Interest</th><th class="r hide-sm">Gross</th><th class="r">TDS</th><th class="r">Net</th></tr></thead>
          <tbody>@for (p of payers(); track p.id) {
            <tr><td class="nm"><button class="name" (click)="togglePayer(p.id)" [attr.aria-expanded]="!!openPayer()[p.id]"><app-icon [name]="openPayer()[p.id] ? 'chevronDown' : 'chevronRight'" [size]="16" /><span><b>{{ p.name }}</b><small>{{ some(p.entries.length, 'entry', 'entries') }} · {{ p.source }}{{ who(p.id) }}</small></span></button></td>
              <td class="hide-sm goals" [class.dim]="!goalsOf(p.id).length">{{ goalText(p.id) }}</td>
              <td class="r hide-sm">{{ p.dividends ? money(p.dividends) : '–' }}</td>
              <td class="r hide-sm">{{ p.interest ? money(p.interest) : '–' }}</td>
              <td class="r hide-sm">{{ money(p.gross) }}</td>
              <td class="r">{{ p.tds ? money(p.tds) : '–' }}</td>
              <td class="r"><b>{{ money(p.net) }}</b></td></tr>
            @if (openPayer()[p.id]) {
              <tr class="open"><td colspan="7"><table class="grid inner">
                <thead><tr><th>Date</th><th>Kind</th><th class="hide-sm">Source</th><th class="r hide-sm">Gross</th><th class="r">TDS</th><th class="r">Net</th></tr></thead>
                <tbody>@for (e of p.entries; track e.txn_id) { <tr><td>{{ day(e.date) }}</td><td>{{ kindWord(e.kind) }}</td><td class="hide-sm">{{ from(e.source) }}</td><td class="r hide-sm">{{ rupees(e.gross) }}</td><td class="r">{{ e.tds ? rupees(e.tds) : '–' }}</td><td class="r">{{ rupees(e.net) }}</td></tr> }</tbody>
              </table></td></tr>
            }
          } @empty { <tr><td colspan="7"><p class="empty">{{ iq() || kind() !== 'all' ? 'Nothing matches that.' : every() ? 'No dividend or interest has been recorded yet.' : 'No dividend or interest recorded in ' + fyWord(t.fy) + '.' }}</p></td></tr> }</tbody>
          @if (payers().length > 1) {
            <tfoot><tr><td>{{ some(incomeTotals().entries, 'entry', 'entries') }} from {{ some(incomeTotals().payers, 'payer') }}</td><td class="hide-sm"></td><td class="r hide-sm">{{ money(incomeTotals().dividends) }}</td><td class="r hide-sm">{{ money(incomeTotals().interest) }}</td><td class="r hide-sm">{{ money(incomeTotals().gross) }}</td><td class="r">{{ money(incomeTotals().tds) }}</td><td class="r">{{ money(incomeTotals().net) }}</td></tr></tfoot>
          }
        </table></div>
        </details>
        <details class="why"><summary>How this income is taxed</summary><p class="note">Dividends and interest are not capital gains: they are income from other sources, added to your total income and taxed at your slab, and any TDS already withheld is a credit when you file. Tax-free bond interest and the small exemptions on some savings interest are not applied here; record what your statements and Form 26AS show, and check against them before you file. This is not tax advice.</p></details>
        @if (auth.canWrite()) { <a class="txt" routerLink="/import">Record a dividend or interest, with its TDS, on Import</a> }
      </section>

      <!-- 5. every position, or every lot -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Open book</span><h2>{{ lotMode() ? some(lotCount(), 'lot') : some(positions().length, 'position') + ' in ' + some(lotCount(), 'lot') }}, and the tax on each</h2></div>
          <div class="tools">
            <button class="btn sm" (click)="lotMode.set(!lotMode())" [attr.aria-pressed]="lotMode()"><app-icon [name]="lotMode() ? 'layers' : 'table'" [size]="14" /> {{ lotMode() ? 'Group into positions' : 'Show every lot separately' }}</button>
            @if (!lotMode() && expandable() > 0) { <button class="btn sm" (click)="anyOpen() ? collapseAll() : expandAll()">{{ anyOpen() ? 'Collapse all' : 'Expand all' }}</button> }
          </div></div>
        <div class="tools filters">
          <label class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" placeholder="Find a holding" aria-label="Find a holding by name or tax treatment" [value]="pq()" (input)="pq.set($any($event.target).value)" /></label>
          @if (goalList().length) { <select class="in field" aria-label="Goal" [value]="goalPick()" (change)="goalPick.set($any($event.target).value)"><option value="">All goals</option>@for (g of goalList(); track g.id) { <option [value]="g.id">{{ g.name }}</option> }<option value="none">Unassigned</option></select> }
          <div class="seg" role="group" aria-label="Term"><button [class.on]="term() === 'all'" (click)="term.set('all')">All terms</button><button [class.on]="term() === 'Long-term'" (click)="term.set('Long-term')">Long-term</button><button [class.on]="term() === 'Short-term'" (click)="term.set('Short-term')">Short-term</button>@if (un()?.unknown_lots) { <button [class.on]="term() === 'Unclassified'" (click)="term.set('Unclassified')">Unclassified</button> }</div>
          <span class="count">{{ lotMode() ? some(lotRows().length, 'lot') : some(sorted().length, 'position') }}</span>
        </div>
        <div class="table-wrap"><table class="grid">
          <thead><tr>
            <th class="nm"><button (click)="sortBy('name')">Holding @if (sort() === 'name') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="hide-sm">Goals</th>
            <th class="hide-sm"><button (click)="sortBy('bought')">Bought @if (sort() === 'bought') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r hide-sm"><button (click)="sortBy('qty')">Units @if (sort() === 'qty') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r hide-sm"><button (click)="sortBy('cost')">Cost @if (sort() === 'cost') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r"><button (click)="sortBy('value')">Value @if (sort() === 'value') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r"><button (click)="sortBy('gain')">Gain @if (sort() === 'gain') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="hide-sm"><button (click)="sortBy('term')">Term @if (sort() === 'term') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
            <th class="r"><button (click)="sortBy('tax')">Tax @if (sort() === 'tax') { <app-icon [name]="desc() ? 'chevronDown' : 'chevronUp'" [size]="12" /> }</button></th>
          </tr></thead>
          <tbody>
            @if (!lotMode()) {
              @for (p of sorted(); track key(p)) {
                <tr [class.on]="isOpen(p)">
                  <td class="nm">@if (p.purchases > 1) { <button class="name" (click)="toggleRow(p)" [attr.aria-expanded]="isOpen(p)"><app-icon [name]="isOpen(p) ? 'chevronDown' : 'chevronRight'" [size]="16" /><span><b>{{ p.name }}</b><small>{{ p.class_label }}{{ who(p.instrument_id) }}</small></span></button> }
                    @else { <a class="name" [routerLink]="['/h', p.instrument_id]"><span><b>{{ p.name }}</b><small>{{ p.class_label }}{{ who(p.instrument_id) }}</small></span></a> }</td>
                  <td class="hide-sm goals" [class.dim]="!goalsOf(p.instrument_id).length">{{ goalText(p.instrument_id) }}</td>
                  <td class="when hide-sm">{{ bought(p) }}@if (p.purchases > 1) { <small>{{ some(p.purchases, 'purchase') }}</small> }</td>
                  <td class="r hide-sm">{{ num(p.qty, 3) }}</td>
                  <td class="r hide-sm">{{ money(p.cost) }}</td>
                  <td class="r"><b>{{ money(p.value) }}</b></td>
                  <td class="r" [class.good]="p.gain > 0" [class.bad]="p.gain < 0">{{ money(p.gain) }}@if (p.gain_pct !== null) { <small>{{ pct(p.gain_pct) }}</small> }</td>
                  <td class="hide-sm term">{{ p.term }}@if (p.deemed_short) { <small title="Debt funds bought on or after 1 April 2023 are taxed at your slab however long they are held">deemed short, bought after Apr 2023</small> }@else if (p.term === 'Short-term' && ltOn(p); as d) { <small>long-term from {{ day(d) }}</small> }</td>
                  <td class="r">{{ taxCell(p) }}@if (p.rate !== null && p.term !== 'Unclassified') { <small>{{ pct(p.rate * 100) }}</small> }</td>
                </tr>
                @if (isOpen(p)) {
                  <tr class="open"><td colspan="9"><table class="grid inner">
                    <thead><tr><th>Bought</th><th class="r hide-sm">Units</th><th class="r hide-sm">Cost</th><th class="r">Value</th><th class="r">Gain</th><th class="hide-sm">Term</th><th class="r">Tax</th></tr></thead>
                    <tbody>@for (l of p.lots ?? []; track l.date + l.qty) {
                      <tr><td>{{ day(l.date) }}<small>{{ some(l.held_days, 'day') }} held{{ locked(l) }}</small></td><td class="r hide-sm">{{ num(l.qty, 3) }}</td><td class="r hide-sm">{{ money(l.cost) }}</td><td class="r">{{ money(l.value) }}</td>
                        <td class="r" [class.good]="l.gain > 0" [class.bad]="l.gain < 0">{{ money(l.gain) }}</td>
                        <td class="hide-sm">{{ termWord(l.term) }}@if (termWord(l.term) === 'Short-term' && l.lt_on) { <small>long-term on {{ day(l.lt_on) }}</small> }</td>
                        <td class="r">{{ lotTaxCell(p, l) }}</td></tr>
                    }</tbody>
                  </table></td></tr>
                }
              } @empty { <tr><td colspan="9"><p class="empty">{{ positions().length ? 'Nothing matches that.' : 'Nothing is held with a purchase on record yet.' }}</p></td></tr> }
            } @else {
              @for (r of lotsShown(); track r.key) {
                <tr>
                  <td class="nm"><a class="name" [routerLink]="['/h', r.p.instrument_id]"><span><b>{{ r.p.name }}</b><small class="only-sm">bought {{ day(r.l.date) }}{{ who(r.p.instrument_id) }}</small><small class="hide-sm">{{ r.p.class_label }}{{ who(r.p.instrument_id) }}</small></span></a></td>
                  <td class="hide-sm goals" [class.dim]="!goalsOf(r.p.instrument_id).length">{{ goalText(r.p.instrument_id) }}</td>
                  <td class="hide-sm">{{ day(r.l.date) }}<small>{{ some(r.l.held_days, 'day') }} held{{ locked(r.l) }}</small></td>
                  <td class="r hide-sm">{{ num(r.l.qty, 3) }}</td>
                  <td class="r hide-sm">{{ money(r.l.cost) }}</td>
                  <td class="r"><b>{{ money(r.l.value) }}</b></td>
                  <td class="r" [class.good]="r.l.gain > 0" [class.bad]="r.l.gain < 0">{{ money(r.l.gain) }}</td>
                  <td class="hide-sm term">{{ r.term }}@if (r.p.deemed_short) { <small title="Debt funds bought on or after 1 April 2023 are taxed at your slab however long they are held">deemed short, bought after Apr 2023</small> }@else if (r.term === 'Short-term' && r.l.lt_on) { <small>long-term on {{ day(r.l.lt_on) }}</small> }</td>
                  <td class="r">{{ r.term === 'Unclassified' ? '–' : r.p.rate === null ? 'slab' : r.tax === null ? '–' : money(r.tax) }}</td>
                </tr>
              } @empty { <tr><td colspan="9"><p class="empty">{{ positions().length ? 'Nothing matches that.' : 'Nothing is held with a purchase on record yet.' }}</p></td></tr> }
            }
          </tbody>
        </table></div>
        @if (lotMode() && lotRows().length > lotsShown().length) { <button class="txt" (click)="showAll.set(true)">Show all {{ some(lotRows().length, 'lot') }}</button> }
        <details class="why"><summary>How to read this table</summary><p class="note">{{ lotMode() ? lotLead : posLead }}</p><p class="note"><b>The Tax column prices each row on its own.</b> A row's tax is charged on that position's net gain: losing purchases cancel winning ones inside it, because units redeem FIFO and you cannot sell the profitable instalment while keeping the rest. These rows will not sum to the Estimated tax tile above, and should not: that tile nets across your whole book within each asset class and term, so a loss in one fund reduces the gain on another, and it applies the long-term equity exemption once.{{ lotMode() ? ' A lot inside a bigger position carries its share of that position’s tax.' : '' }}</p></details>
      </section>

      <!-- 6. after tax -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">After tax</span><h2>{{ at() && at()!.after_tax_xirr !== null ? pct(rate(at()!.after_tax_xirr)) + ' a year after tax, from ' + pct(rate(at()!.portfolio_xirr)) + ' before' : 'After-tax returns' }}</h2></div>
          <div class="seg" role="group" aria-label="Returns shown as"><button [class.on]="!theme.real()" [attr.aria-pressed]="!theme.real()" (click)="theme.setReal(false)">Nominal</button><button [class.on]="theme.real()" [attr.aria-pressed]="theme.real()" (click)="theme.setReal(true)">Real</button></div></div>
        @if (at(); as a) {
          @if (said()) { <p class="said" role="status">{{ said() }}</p> }
          @if (error()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><div>{{ error() }}</div></div> }
          <div class="controls">
            <label class="field"><span>Your income-tax slab</span><select class="in" aria-label="Your income-tax slab" [disabled]="!auth.canWrite() || saving()" (change)="saveSlab($any($event.target).value)">@for (s of slabs(); track s) { <option [value]="s" [selected]="s === slab()">{{ s }}%</option> }</select></label>
            <label class="field"><span>Surcharge</span><select class="in" aria-label="Surcharge band" [disabled]="!auth.canWrite() || saving()" (change)="saveBand($any($event.target).value)">@for (b of BANDS; track b.floor; let i = $index) { <option [value]="i" [selected]="i === band()">{{ b.word }}</option> }</select></label>
          </div>
          <p class="helper">Pick your own slab and band; they are saved with your settings{{ whose() }}. Applied here: {{ pct(a.slab_rate * 100, 0) }} slab and {{ pct(a.surcharge_rate * 100, 0) }} surcharge, plus 4% cess.</p>
          <details class="why"><summary>Each holding, before and after tax</summary>
          <div class="table-wrap"><table class="grid">
            <thead><tr><th class="nm">Holding</th><th class="r">Value</th><th class="r hide-sm">XIRR</th><th class="r">After tax</th><th class="r hide-sm">Tax drag</th><th class="r">Tax if sold today</th></tr></thead>
            <tbody>@for (r of atRows(); track r.instrument_id) {
              <tr><td class="nm"><a class="name" [routerLink]="['/h', r.instrument_id]"><span><b>{{ r.name }}</b>@if (r.note) { <small>{{ plain(r.note) }}</small> }</span></a></td>
                <td class="r">{{ money(r.value) }}</td>
                <td class="r hide-sm" [class.bad]="(rate(r.xirr) ?? 0) < 0">{{ pct(rate(r.xirr)) }}</td>
                <td class="r" [class.good]="(rate(r.after_tax) ?? 0) > 0" [class.bad]="(rate(r.after_tax) ?? 0) < 0">{{ pct(rate(r.after_tax)) }}<small class="only-sm">from {{ pct(rate(r.xirr)) }}</small></td>
                <td class="r hide-sm muted">{{ r.drag_pts === null ? '–' : drag(r.drag_pts) }}</td>
                <td class="r">{{ r.tax_if_sold === null ? '–' : money(r.tax_if_sold) }}</td></tr>
            } @empty { <tr><td colspan="6"><p class="empty">Nothing priced is held yet.</p></td></tr> }</tbody>
          </table></div>
          </details>
          <details class="why"><summary>How this is worked out</summary><p class="note">Each holding's yearly return beside what it comes to after tax: every sale taxed on the day it happened, and what you still hold priced as if sold today, a liquidation figure, not a bill you owe. For comparing holdings with each other and with a deposit; it never feeds a goal projection.{{ theme.real() ? ' Rates are after 6% inflation.' : '' }}</p><p class="note">Selling everything today would cost about {{ money(a.tax_if_sold_today) }}, gains taxed at your slab included. {{ plain(a.note) }}</p></details>
        } @else { <p class="empty">After-tax figures arrive with the next read.</p> }
      </section>

      <!-- 7. for the return -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">For your return</span><h2>ITR-ready capital gains, {{ fyWord(t.fy) }}</h2></div></div>
        @if (t.realized.length) {
          <p class="lead">{{ some(t.realized.length, 'sale') }} in the year, laid out the way the ITR asks: Schedule 112A with the 31 January 2018 grandfathering, Schedule CG, and the losses carried forward from your own history.</p>
          @for (k of repKeys; track k) {
            <details (toggle)="$any($event.target).open && loadRep(k)"><summary>{{ repTitle[k] }}</summary>
              @if (rep(k); as r) {
                @if (r === 'loading') { <p class="lead" role="status">Getting the schedule…</p> }
                @else if (isRep(r)) {
                  @if (r.rows.length) {
                    <div class="table-wrap"><table class="grid small">
                      <thead><tr>@for (c of r.columns; track c.key) { <th [class.r]="isNum(c.type)">{{ c.label }}</th> }</tr></thead>
                      <tbody>@for (row of r.rows; track $index) { <tr>@for (c of r.columns; track c.key) { <td [class.r]="isNum(c.type)">{{ cell(row[c.key], c.type) }}</td> }</tr> }</tbody>
                      @if (r.totals) { <tfoot><tr>@for (c of r.columns; track c.key) { <td [class.r]="isNum(c.type)">{{ r.totals[c.key] === undefined ? '' : cell(r.totals[c.key], c.type) }}</td> }</tr></tfoot> }
                    </table></div>
                  } @else { <p class="lead">Nothing for this schedule in {{ fyWord(t.fy) }}.</p> }
                  @if (r.note) { <p class="note">{{ plain(r.note) }}</p> }
                  <div class="row2"><button class="btn line" (click)="exportRep(k)"><app-icon name="download" [size]="16" /> Export to Excel</button></div>
                } @else { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><div>{{ r }} <button class="txt sm" (click)="loadRep(k, true)">Try again</button></div></div> }
              }
            </details>
          }
        } @else { <p class="lead">Once a sale is in your book, this lays the year's gains out the way the ITR asks for them: Schedule 112A with the 31 January 2018 grandfathering, Schedule CG and your carried-forward losses.</p> }
        <details><summary>How this year's estimate adds up</summary>
          <div class="rows">
            @for (l of t.tax_lines; track $index) { <div><span class="l"><b>{{ lineWord(l.group) }}</b><small>{{ l.slab ? 'your slab' : num(l.rate) + '%' }} on {{ rupees(l.taxable) }}</small></span><span class="r"><b>{{ rupees(l.tax) }}</b></span></div> }
            @if (t.income_total) { <div><span class="l"><b>Dividends and interest</b><small>{{ slabWord(t) }} on {{ rupees(t.income_total) }} gross, counted when it is paid to you</small></span><span class="r"><b>{{ rupees(t.estimate.income_tax) }}</b></span></div> }
            @if (t.estimate.surcharge) { <div><span class="l"><b>Surcharge</b></span><span class="r"><b>{{ rupees(t.estimate.surcharge) }}</b></span></div> }
            <div><span class="l"><b>Health and education cess</b><small>4% of the tax</small></span><span class="r"><b>{{ rupees(t.estimate.cess) }}</b></span></div>
            @if (t.estimate.foreign_tax) { <div><span class="l"><b>Already cut in the US</b><small>From your US dividends</small></span><span class="r"><b>{{ rupees(-t.estimate.foreign_tax) }}</b></span></div> }
            @if (t.estimate.tds_credit) { <div><span class="l"><b>TDS already withheld</b><small>A credit when you file</small></span><span class="r"><b>{{ rupees(-(t.estimate.tds_credit ?? 0)) }}</b></span></div> }
            <div><span class="l"><b>Total</b><small>An estimate for these investments only; {{ charges }}</small></span><span class="r"><b>{{ rupees(t.estimate.total) }}</b></span></div>
          </div>
        </details>
        @if (hasLosses()) {
          <div class="rows losses">
            @if (t.set_off.brought_forward_st || t.set_off.brought_forward_lt) { <div><span class="l"><b>Losses brought forward</b><small>{{ lossWords(t.set_off.brought_forward_st, t.set_off.brought_forward_lt) }}, from earlier years</small></span><span class="r"><b>{{ rupees(t.set_off.brought_forward_st + t.set_off.brought_forward_lt) }}</b></span></div> }
            @if (t.set_off.carry_forward_st || t.set_off.carry_forward_lt) { <div><span class="l"><b>Losses to carry forward</b><small>{{ lossWords(t.set_off.carry_forward_st, t.set_off.carry_forward_lt) }}. File your return on time to keep them, for up to 8 years</small></span><span class="r"><b>{{ rupees(t.set_off.carry_forward_st + t.set_off.carry_forward_lt) }}</b></span></div> }
          </div>
        }
      </section>

      <!-- 8. the rates -->
      <details class="panel fold">
        <summary><span><h2>The rates used</h2><small>As of {{ day(rates()?.as_of ?? today) }}, and what these estimates leave out</small></span></summary>
        @if (rates(); as rc) {
          <p class="lead">{{ plain(rc.mandate_note) }}</p>
          @if (rc.rows.length) {
            <div class="table-wrap"><table class="grid">
              <thead><tr><th class="nm">Asset</th><th class="hide-sm">Long-term after</th><th class="r">LTCG</th><th class="r">STCG</th></tr></thead>
              <tbody>@for (r of rc.rows; track r.key) {
                <tr><td class="nm"><b>{{ r.asset }}</b><small class="wrap">{{ plain(r.note) }}</small>@if (r.exemption) { <small class="wrap">{{ plain(r.exemption) }}</small> }<small class="only-sm">long-term after {{ months(r.lt_after_months) }}</small></td>
                  <td class="hide-sm">{{ months(r.lt_after_months) }}</td>
                  <td class="r">{{ r.ltcg_rate === null ? '–' : pct(r.ltcg_rate * 100) }}</td>
                  <td class="r">{{ r.stcg_rate === null ? 'your slab' : pct(r.stcg_rate * 100) }}</td></tr>
              }</tbody>
            </table></div>
          } @else { <p class="empty">The rate card arrives with the next read.</p> }
        }
        <p class="note"><b>Not tax advice, and not complete.</b> The estimates on this page ignore brokerage, STT, stamp duty and exit loads ({{ charges }}), marginal relief at the surcharge edges, and the grandfathering of equity gains accrued before 31 January 2018 except in the Schedule 112A table. The after-tax panel applies cess and the slab you choose. Indexation is not applied: it was withdrawn on 23 July 2024. Rates change with every Budget. Check against your own records before you act on any of it.</p>
      </details>
    } @else if (data.more()) {
      <section class="panel empty-state"><span class="eyebrow">Capital gains</span><h2>Nothing to tax yet</h2><p>Add holdings with their purchases, and any sales, and this page works out each lot's gain, its term and the tax a sale would cost.</p>@if (auth.canWrite()) { <a class="btn main" routerLink="/import">Add a holding</a> }</section>
    } @else if (data.problem()) { <section class="panel"><p class="err" role="alert">{{ data.problem() }}</p><button class="btn" (click)="data.load()">Try again</button></section> }
    @else { <section class="panel"><p role="status">Working out the year's gains…</p></section> }
  </div>`,
  styles: [`
    .seg.wrap { flex-wrap: wrap; border-radius: 18px; } .seg button { min-height: 38px; }
    .lead.dim { color: var(--muted); } .lead + .lead { margin-top: -4px; }
    .inset { padding: 12px 14px; margin-bottom: 14px; font-size: 14px; } .inset p { font-size: 14px; margin-top: 4px; } .inset > b { color: var(--text); }
    .callout { border-left: 4px solid var(--warn); }
    .tip { display: flex; gap: 10px; align-items: flex-start; margin-top: 12px; color: var(--text); } .tip app-icon { color: var(--accent); flex: none; margin-top: 2px; } .tip small { display: block; margin-top: 6px; color: var(--muted); }
    .tiles.four { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); } .tiles.three { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); margin: 14px 0; }
    .people span b { font-weight: 600; color: var(--text-2); }
    .meter { height: 10px; margin-top: 4px; } .cap { display: flex; justify-content: space-between; gap: 12px; margin: 6px 0 12px; font-size: 14px; color: var(--text-2); font-variant-numeric: tabular-nums; }
    details { margin-top: 6px; } details > summary { font-size: 15px; } details .lead { margin-top: 2px; } details .rows { margin-bottom: 8px; }
    .rows .l b { font-weight: 600; } .rows .r b { font-weight: 600; } .losses { margin-top: 8px; }
    .tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; } .filters { justify-content: flex-start; margin-bottom: 12px; }
    .find { position: relative; display: flex; align-items: center; flex: none; width: min(260px, 100%); color: var(--muted); } .find app-icon { position: absolute; left: 12px; } .find .in { padding-left: 36px; min-height: 42px; font-size: 15px; }
    .tools .btn.sm { min-height: 42px; white-space: nowrap; } .tools .field { width: auto; min-height: 42px; flex: none; } .count { font-size: 14px; color: var(--muted); white-space: nowrap; }
    .tick { font-size: 14px; }
    .panel-head .tick { flex: none; }
    .panel .tools:not(.filters) { margin: 2px 0 12px; }
    table.grid td.nm, table.grid th.nm { width: 100%; max-width: 0; } table.grid td small { font-size: 14px; color: var(--muted); } table.grid td.good small, table.grid td.bad small { color: inherit; }
    table.grid td.nm small.wrap { white-space: normal; }
    table.grid td.term, table.grid td.when { white-space: nowrap; } table.grid td.term small { display: block; white-space: normal; min-width: 130px; max-width: 150px; }
    .name { display: flex; align-items: center; gap: 8px; min-height: 44px; min-width: 0; text-align: left; font: inherit; color: inherit; width: 100%; } .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .name app-icon { color: var(--muted); flex: none; }
    tr.on td { background: var(--glass-2); } tr.open > td { padding: 0 10px 10px 30px; background: var(--glass-2); }
    table.inner { margin: 4px 0 0 0; font-size: 14px; } table.inner th { padding-top: 4px; } table.inner td { padding: 8px 10px; }
    table.small { font-size: 14px; } table.small th, table.small td { padding: 8px; } table.small td { white-space: nowrap; }
    .goals { font-size: 14px; min-width: 150px; max-width: 220px; } .dim { color: var(--muted); } .muted { color: var(--muted); }
    .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; }
    .controls { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; max-width: 640px; margin-bottom: 10px; } .controls .in { min-height: 46px; }
    .helper { font-size: 14px; color: var(--text-2); margin-bottom: 4px; } .helper .warn { font-weight: 700; } .said { font-size: 14px; font-weight: 600; color: var(--text-2); margin: 6px 0; } .notice.bad { margin: 8px 0; font-size: 14px; } .notice app-icon { flex: none; color: var(--bad); }
    .txt.sm { min-height: 36px; font-size: 14px; margin-left: 6px; } .row2 { margin: 10px 0 4px; }
    .only-sm { display: none; }
    .empty-state { display: grid; gap: 14px; justify-items: start; max-width: 560px; } .empty-state p { font-size: 15px; } .err { margin-bottom: 12px; }
    @media (max-width: 640px) {
      .panel-head { flex-wrap: wrap; } .tools { justify-content: flex-start; } .find { width: 100%; } .tools .btn.sm, .tools .field, .find .in { min-height: 44px; } .seg { flex-wrap: wrap; border-radius: 18px; } .seg button { min-height: 44px; }
      .tiles.four, .tiles.three { grid-template-columns: repeat(2, minmax(0, 1fr)); } .controls { grid-template-columns: 1fr; }
      .only-sm { display: block; } .name small.hide-sm { display: none; } td:first-child { min-width: 118px; } table.grid th, table.grid td { padding-left: 6px; padding-right: 6px; } .name { gap: 4px; } .goals { display: none; }
    }
  `],
})
export class TaxComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private api = inject(Api);
  money = money; rupees = rupees; pct = pct; num = num; day = day; plain = plain; some = some; from = from; fyWord = fyWord; termWord = termWord; BANDS = BANDS;
  readonly today = today();
  readonly charges = 'brokerage, STT and stamp duty from imports are not deducted';
  readonly repKeys: RepKey[] = ['schedule_112a', 'capital_gains'];
  readonly repTitle = REP_TITLE;
  readonly posLead = 'One row per holding and term. Lots merge only when nothing that changes their tax differs: a fund’s units bought in 2019 and last month stay on separate rows, because one is long-term and the other short. Open a row for the purchases behind it. Largest gain first; tap a heading to re-order.';
  readonly lotLead = 'One row per purchase, because that is how tax works: a fund’s units bought in 2019 and last month are two different tax positions, and averaging them is the error this table exists to prevent. Largest gain first; tap a heading to re-order. Lots with no purchase date have no term, so they stay at the bottom.';

  // ── the year ──
  private picked = signal('');
  taxes = computed(() => this.data.more()?.taxes ?? null);
  /** Newest first, as the server lists them. */
  years = computed(() => { const t = this.taxes(); if (!t) return []; const ys = Object.values(t)[0]?.years ?? []; return [...ys.filter(y => y in t), ...Object.keys(t).filter(k => !ys.includes(k))]; });
  fy = computed(() => { const ys = this.years(), p = this.picked(); return ys.includes(p) ? p : ys[0] ?? ''; });
  tax = computed<Tax | null>(() => this.taxes()?.[this.fy()] ?? null);
  current = computed(() => { const t = this.tax(); return !!t && t.fy === t.years[0]; });
  rates = computed(() => this.data.more()?.rates ?? null);
  pick(y: string) { this.picked.set(y); this.reps.set({}); }

  // ── the open book ──
  un = computed(() => this.tax()?.unrealised ?? null);
  people = computed(() => this.tax()?.people ?? []);
  many = computed(() => this.tax()?.people?.length || 1);
  private byId = computed(() => new Map(this.data.positions().map(p => [p.id, p])));
  /** Whose it is, when the whole family is on screen. */
  who(id: number) { const p = this.byId().get(id); return p && p.owner.toLowerCase() !== this.auth.user()?.email.toLowerCase() && this.auth.canSwitch() && !this.auth.member() && this.auth.members().length > 1 ? ' · ' + this.auth.nameOf(p.owner) : ''; }
  whose = computed(() => !this.auth.canSwitch() ? '' : this.auth.member() ? ` for ${this.auth.showing()}` : " for everyone who hasn't set their own");

  // ── the exemption ──
  harvest = computed<Harvest | null>(() => (this.tax()?.opportunities as unknown as { ltcg_harvest?: Harvest } | null)?.ltcg_harvest ?? null);
  planNote = computed(() => (this.tax()?.opportunities?.harvest_plan as unknown as { note?: string } | undefined)?.note ?? '');
  usedPct = computed(() => { const x = this.tax()?.equity_exemption; return x && x.limit > 0 ? Math.max(0, Math.min(100, x.used / x.limit * 100)) : 0; });
  free(t: Tax): string {
    const x = t.equity_exemption, many = t.people?.length ?? 1, now = t.fy === t.years[0];
    const rule = `Long-term gains on shares and equity funds are tax-free up to ${money(x.limit / many)} a year${many > 1 ? ' for each person' : ''}.`;
    if (many > 1) return `${rule} ${now ? 'Left until 31 March' : 'Left unused'}: ${t.people!.map(p => `${this.auth.nameOf(p.owner)} ${money(p.exempt_left)}`).join(', ')}.`;
    return `${rule} ${x.remaining < 1 ? (now ? "You've used all of this year's." : 'You used all of it.') : now ? `You have ${money(x.remaining)} left until 31 March.` : `You left ${money(x.remaining)} unused.`}`;
  }
  tip = computed(() => {
    const t = this.tax(), h = this.harvest();
    if (!t || !h || !this.current()) return '';
    const hold = h.unrealized_lt_equity_gain, left = t.equity_exemption.remaining;
    if (hold <= 0) return '';
    if (left < 1) return `You are holding ${money(hold)} of long-term equity gains. This year's exemption is used up; the next opens on 1 April.`;
    return `You are holding ${money(hold)} of long-term equity gains; realising up to ${money(Math.min(hold, left))} of them this financial year attracts no tax, because the exemption covers it.`;
  });

  // ── crossing into long-term ──
  crossing = computed(() => [...(this.tax()?.opportunities?.upcoming_long_term ?? [])].sort((a, b) => a.days_to_lt - b.days_to_lt));
  taxNow = (w: { gain: number; st_rate: number | null }) => w.st_rate === null ? null : w.gain * w.st_rate * CESS;
  taxAfter = (w: { gain: number; lt_rate: number | null }) => w.lt_rate === null ? null : w.gain * w.lt_rate * CESS;

  // ── goals, for the Goals columns and filter ──
  private goalMap = computed(() => {
    const m = new Map<number, { id: number; name: string; pct: number }[]>();
    for (const g of this.data.more()?.goals ?? []) for (const h of g.holdings ?? []) m.set(h.instrument_id, [...(m.get(h.instrument_id) ?? []), { id: g.id, name: g.name, pct: h.pct }]);
    return m;
  });
  goalList = computed(() => (this.data.more()?.goals ?? []).map(g => ({ id: g.id, name: g.name })));
  goalsOf = (id: number) => this.goalMap().get(id) ?? [];
  goalText = (id: number) => { const g = this.goalsOf(id); return g.length ? g.map(x => x.pct >= 99.995 ? x.name : `${x.name} ${num(x.pct, 0)}%`).join(' · ') : 'Unassigned'; };
  private inGoal(id: number, pick: string): boolean { if (!pick) return true; const g = this.goalsOf(id); return pick === 'none' ? !g.length : g.some(x => String(x.id) === pick); }

  // ── income ──
  kind = signal<Kind>('all');
  iq = signal('');
  every = signal(false);
  openPayer = signal<Record<number, boolean>>({});
  kindWord = (k: string) => KIND_WORD[k] ?? k;
  private isDiv = (e: IncomeEntry) => e.kind === 'dividend';
  /** The year's entries, or every year's when asked. */
  entriesAll = computed<IncomeEntry[]>(() => { const ts = this.taxes(); if (!ts) return []; return this.every() ? this.years().flatMap(y => ts[y]?.income_entries ?? []) : this.tax()?.income_entries ?? []; });
  entries = computed(() => {
    const k = this.kind(), q = this.iq().trim().toLowerCase();
    return this.entriesAll().filter(e => (k === 'all' || (k === 'dividend') === this.isDiv(e)) && (!q || lower(e.name).includes(q) || this.goalText(e.instrument_id).toLowerCase().includes(q) || from(e.source).toLowerCase().includes(q)));
  });
  payers = computed<Payer[]>(() => {
    const m = new Map<number, Payer>();
    for (const e of this.entries()) {
      const p = m.get(e.instrument_id) ?? { id: e.instrument_id, name: e.name, entries: [], dividends: 0, interest: 0, gross: 0, tds: 0, net: 0, source: '' };
      p.entries.push(e); p.gross += e.gross; p.tds += e.tds; p.net += e.net;
      if (this.isDiv(e)) p.dividends += e.gross; else p.interest += e.gross;
      m.set(e.instrument_id, p);
    }
    return [...m.values()].map(p => ({ ...p, entries: [...p.entries].sort((a, b) => b.date.localeCompare(a.date)), source: [...new Set(p.entries.map(e => from(e.source)))].join(', ') })).sort((a, b) => b.gross - a.gross);
  });
  incomeTotals = computed(() => this.payers().reduce((t, p) => ({ entries: t.entries + p.entries.length, payers: t.payers + 1, dividends: t.dividends + p.dividends, interest: t.interest + p.interest, gross: t.gross + p.gross, tds: t.tds + p.tds, net: t.net + p.net }), { entries: 0, payers: 0, dividends: 0, interest: 0, gross: 0, tds: 0, net: 0 }));
  /** The tiles follow the year, not the kind filter or the search. */
  incomeTiles = computed(() => this.entriesAll().reduce((t, e) => this.isDiv(e) ? { ...t, dividends: t.dividends + e.net, div_n: t.div_n + 1, tds: t.tds + e.tds } : { ...t, interest: t.interest + e.net, int_n: t.int_n + 1, tds: t.tds + e.tds }, { dividends: 0, div_n: 0, interest: 0, int_n: 0, tds: 0 }));
  togglePayer(id: number) { this.openPayer.update(o => ({ ...o, [id]: !o[id] })); }

  // ── every position, or every lot ──
  pq = signal('');
  goalPick = signal('');
  term = signal<Term>('all');
  lotMode = signal(false);
  expanded = signal<Record<string, boolean>>({});
  sort = signal<SortKey>('gain');
  desc = signal(true);
  showAll = signal(false);
  positions = computed<TaxPosition[]>(() => this.tax()?.positions ?? []);
  lotCount = computed(() => this.positions().reduce((n, p) => n + (p.lots?.length || p.purchases || 0), 0));
  key = (p: TaxPosition) => `${p.instrument_id}|${p.term}`;
  private filtered = computed(() => {
    const q = this.pq().trim().toLowerCase(), g = this.goalPick(), t = this.term();
    return this.positions().filter(p => (t === 'all' || p.term === t) && this.inGoal(p.instrument_id, g) && (!q || lower(p.name).includes(q) || lower(p.class_label).includes(q) || lower(p.tax_class).includes(q)));
  });
  private cmp(a: TaxPosition, b: TaxPosition, la?: TaxLot, lb?: TaxLot): number {
    const s = this.sort(), d = this.desc() ? -1 : 1;
    const v = (p: TaxPosition, l?: TaxLot): number | string => {
      switch (s) {
        case 'name': return lower(p.name);
        case 'bought': return l ? l.date : p.bought_from;
        case 'qty': return l ? l.qty : p.qty;
        case 'cost': return l ? l.cost : p.cost;
        case 'value': return l ? l.value : p.value;
        case 'term': return TERM_ORDER[l ? termWord(l.term) : p.term] ?? 3;
        case 'tax': return (l ? this.lotTax(p, l) : p.tax) ?? -Infinity;
        default: return l ? l.gain : p.gain;
      }
    };
    const x = v(a, la), y = v(b, lb);
    return (x < y ? -1 : x > y ? 1 : 0) * d || lower(a.name).localeCompare(lower(b.name));
  }
  sorted = computed(() => [...this.filtered()].sort((a, b) => this.cmp(a, b)));
  lotRows = computed<LotRow[]>(() => {
    const rows: LotRow[] = this.filtered().flatMap(p => (p.lots ?? []).map((l, i) => ({ key: `${this.key(p)}|${i}`, p, l, term: termWord(l.term), tax: this.lotTax(p, l) })));
    const last = (r: LotRow) => r.term === 'Unclassified' ? 1 : 0;
    return rows.sort((a, b) => last(a) - last(b) || this.cmp(a.p, b.p, a.l, b.l));
  });
  lotsShown = computed(() => this.showAll() ? this.lotRows() : this.lotRows().slice(0, 25));
  sortBy(k: SortKey) { if (this.sort() === k) this.desc.set(!this.desc()); else { this.sort.set(k); this.desc.set(k !== 'name' && k !== 'bought' && k !== 'term'); } }
  isOpen = (p: TaxPosition) => !!this.expanded()[this.key(p)];
  toggleRow(p: TaxPosition) { const k = this.key(p); this.expanded.update(e => ({ ...e, [k]: !e[k] })); }
  expandable = computed(() => this.sorted().filter(p => p.purchases > 1).length);
  anyOpen = computed(() => this.sorted().some(p => p.purchases > 1 && this.isOpen(p)));
  expandAll() { this.expanded.set(Object.fromEntries(this.sorted().filter(p => p.purchases > 1).map(p => [this.key(p), true]))); }
  collapseAll() { this.expanded.set({}); }
  bought = (p: TaxPosition) => p.bought_from === p.bought_to || !p.bought_to ? day(p.bought_from) : `${day(p.bought_from)} → ${day(p.bought_to)}`;
  ltOn = (p: TaxPosition) => (p.lots ?? []).map(l => l.lt_on).filter((d): d is string => !!d).sort()[0] ?? null;
  locked = (l: TaxLot) => l.locked_until && l.locked_until > this.today ? `, locked until ${day(l.locked_until)}` : '';
  taxCell = (p: TaxPosition) => p.term === 'Unclassified' ? '–' : p.rate === null ? 'slab' : p.tax === null ? '–' : money(p.tax);
  /** A lot's share of its position's tax: the position's own effective rate on the lot's gain, else the rate with cess. */
  lotTax(p: TaxPosition, l: TaxLot): number | null {
    if (p.rate === null || termWord(l.term) === 'Unclassified') return null;
    if ((p.lots?.length ?? 1) <= 1) return p.tax;
    if (l.gain <= 0) return 0;
    return l.gain * (p.gain > 0 && p.tax ? p.tax / p.gain : p.rate * CESS);
  }
  lotTaxCell = (p: TaxPosition, l: TaxLot) => { const t = this.lotTax(p, l); return termWord(l.term) === 'Unclassified' ? '–' : p.rate === null ? 'slab' : t === null ? '–' : money(t); };

  // ── after tax ──
  at = computed(() => this.data.more()?.after_tax ?? null);
  atRows = computed<AfterTaxRow[]>(() => [...(this.at()?.rows ?? [])].sort((a, b) => (a.tax_if_sold === null ? 1 : 0) - (b.tax_if_sold === null ? 1 : 0) || b.value - a.value));
  /** A rate after inflation, when the toggle asks for it. */
  rate = (r: number | null): number | null => this.theme.real() ? realOf(r) : r;
  drag = (pts: number) => `${pts > 0 ? '−' : pts < 0 ? '+' : ''}${num(Math.abs(pts), 1)} pts`;
  slab = computed(() => this.data.settings().taxSlabRate ?? 30);
  slabs = computed(() => { const s = this.slab(); return SLABS.includes(s) ? SLABS : [...SLABS, s].sort((a, b) => a - b); });
  band = computed(() => { const v = this.data.settings().annualIncome ?? 0; let i = 0; BANDS.forEach((b, j) => { if (v > b.floor) i = j; }); return i; });
  saving = signal(false);
  said = signal('');
  error = signal('');
  saveSlab(v: string) { return this.save(() => this.data.saveSetting('taxSlabRate', +v), `Slab saved: ${+v}%. The figures update with the next read.`); }
  saveBand(i: string) { const b = BANDS[+i]; if (!b) return; return this.save(() => this.data.saveSetting('annualIncome', b.floor ? b.floor + 1 : 0), `Surcharge band saved. Settings keeps your exact income if you prefer to type it.`); }
  private async save(f: () => Promise<unknown>, said: string) {
    this.saving.set(true); this.error.set(''); this.said.set('');
    try { await f(); this.said.set(said); } catch (e) { this.error.set(plain(reason(e))); } finally { this.saving.set(false); }
  }

  // ── for the return ──
  reps = signal<Record<string, Rep | 'loading' | string>>({});
  rep = (k: RepKey) => this.reps()[`${k}|${this.fy()}`];
  isRep = (r: Rep | string): r is Rep => typeof r !== 'string';
  async loadRep(k: RepKey, again = false) {
    const id = `${k}|${this.fy()}`, fy = this.fy();
    if (!again && this.reps()[id]) return;
    this.reps.update(r => ({ ...r, [id]: 'loading' }));
    try { const got = await this.api.get<Rep>(`/reports/${k}`, { fy }); this.reps.update(r => ({ ...r, [id]: got })); }
    catch (e) { this.reps.update(r => ({ ...r, [id]: plain(reason(e)) })); }
  }
  exportRep(k: RepKey) { return this.save(() => this.api.file(`/reports/${k}/export.xlsx`, `${REP_TITLE[k]} ${this.fy()} ${today()}.xlsx`, { fy: this.fy() }), ''); }
  isNum = (type: string) => ['inr', 'qty', 'num', 'pct'].includes(type);
  cell(v: unknown, type: string): string {
    if (v === null || v === undefined || v === '') return '–';
    switch (type) {
      case 'inr': return rupees(+(v as number));
      case 'qty': return num(+(v as number), 3);
      case 'num': return num(+(v as number), 2);
      case 'pct': return pct(+(v as number));
      case 'date': return day(String(v));
      default: return String(v);
    }
  }
  lineWord = (k: string) => ({ ST: 'Short-term gains', LT: 'Long-term gains', SP: 'Same-day trades' } as Record<string, string>)[k] ?? k;
  slabWord = (t: Tax) => t.slab_rate === null ? "Each person's slab" : num(t.slab_rate) + '%';
  hasLosses = computed(() => { const s = this.tax()?.set_off; return !!s && (s.brought_forward_st + s.brought_forward_lt + s.carry_forward_st + s.carry_forward_lt) > 0.5; });
  lossWords = (st: number, lt: number) => [st > 0 ? `short-term ${money(st)}` : '', lt > 0 ? `long-term ${money(lt)}` : ''].filter(Boolean).join(', ');
  months = (m: number | null) => m === null ? 'Never' : some(m, 'month');
}
