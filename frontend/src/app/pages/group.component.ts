import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { group, grew, holds, made, money, pct, rupees, some, day } from '../data/words';

interface Explain { value: number; put_in: number; taken_out: number; gain: number; xirr: number | null; times_in: number; times_out: number; first_date: string | null;
  market: { where: string | null; xirr: number | null; end_value: number | null; how: string }; issues: { title: string; fix: string | null }[]; }

/** One layer opened: what it is worth, how it did against its market, and what is in it. */
@Component({
  selector: 'page-group',
  standalone: true,
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <header [style.--band]="g().color" [style.color]="g().ink">
    <svg viewBox="0 0 400 100" preserveAspectRatio="none" aria-hidden="true">@if (shape()) { <path [attr.d]="shape()" [attr.fill]="g().ink" opacity=".09" /> }</svg>
    <div class="in-h"><h1>{{ g().name }}</h1>
      <div class="big">{{ money(row()?.value ?? 0) }}</div>
      @if (row(); as r) { <p>{{ said() }}</p> }</div>
  </header>
  <div class="page">
    <div class="rows">
      @for (p of open(); track p.id) {
        @if (p.id > 0) { <a [routerLink]="['/h', p.id]"><span class="l"><b>{{ p.name }}</b><small>{{ holds(p) }}{{ who(p.owner) }}</small></span><span class="r"><b>{{ money(p.value) }}</b><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></a> }
        @else { <div><span class="l"><b>{{ p.name }}</b><small>{{ holds(p) }}{{ who(p.owner) }}</small></span><span class="r"><b>{{ money(p.value) }}</b><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></div> }
      } @empty { <p>Nothing here yet.</p> }
    </div>
    @if (past().length) {
      <button class="txt" (click)="old.set(!old())" [attr.aria-expanded]="old()">{{ old() ? 'Hide' : 'Show' }} {{ some(past().length, 'past holding') }}</button>
      @if (old()) { <div class="rows">@for (p of past(); track p.id) { <a [routerLink]="['/h', p.id]"><span class="l"><b>{{ p.name }}</b><small>{{ holds(p) }}{{ who(p.owner) }}</small></span><span class="r"><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></a> }</div> }
    }
    @if (why(); as w) {
      @for (i of w.issues; track i.title) { <div class="sheet fix"><b>{{ i.title }}</b><p>{{ i.fix }}</p></div> }
      <details><summary>How these figures are worked out</summary>
        <div class="rows">
          <div><span class="l"><b>Put in</b><small>{{ w.times_in === 1 ? 'One payment on ' : some(w.times_in, 'payment') + ' since ' }}{{ day(w.first_date) }}{{ into() }}</small></span><span class="r"><b>{{ rupees(w.put_in) }}</b></span></div>
          <div><span class="l"><b>Taken out</b><small>{{ w.times_out ? some(w.times_out, 'payment') + ' back to you' : 'Nothing yet' }}</small></span><span class="r"><b>{{ rupees(w.taken_out) }}</b></span></div>
          <div><span class="l"><b>Worth now</b></span><span class="r"><b>{{ rupees(w.value) }}</b></span></div>
          <div><span class="l"><b>Gain</b><small>Worth now, plus taken out, minus put in</small></span><span class="r"><b [class.bad]="w.gain < 0">{{ rupees(w.gain) }}</b></span></div>
          <div><span class="l"><b>Yearly return</b><small>Counts every payment from the day you made it (also called XIRR)</small></span><span class="r"><b>{{ pct(w.xirr) }}</b></span></div>
          @if (w.market.end_value !== null) { <div><span class="l"><b>Same money {{ w.market.where }}</b><small>Paid in and out on the same days, it would now be worth {{ rupees(w.market.end_value) }}</small></span><span class="r"><b>{{ pct(w.market.xirr) }}</b></span></div> }
        </div></details>
    }
  </div>`,
  styles: [`
    header { position: relative; margin-top: calc(-1 * var(--top, 68px)); padding: var(--top, 68px) var(--pad) 24px; view-transition-name: band; background: var(--band); box-shadow: 0 0 0 100vmax var(--band); clip-path: inset(0 -100vmax); }
    header svg { position: absolute; inset: auto 0 0; width: 100%; height: 75%; }
    .in-h { position: relative; max-width: 720px; } header p { color: inherit; font-size: 16.5px; margin-top: 8px; }
    .page { padding-top: 8px; max-width: calc(760px + 2 * var(--pad)); }
    .fix { margin: 16px 0 4px; }
  `],
})
export class GroupComponent {
  key = input.required<string>();
  private api = inject(Api);
  private data = inject(Data);
  private auth = inject(AuthService);
  money = money; pct = pct; holds = holds; grew = grew; some = some; rupees = rupees; day = day;
  old = signal(false);
  why = signal<Explain | null>(null);

  /** Where the money goes first, when that isn't the holding itself. */
  into = computed(() => ({ equity_global: ', to your US account', p2p: ', to your P2P wallet' } as Record<string, string>)[this.key()] ?? '');
  g = computed(() => group(this.key()));
  row = computed(() => this.data.overview()?.groups.find(r => r.key === this.key()));
  private mine = computed(() => this.data.positions().filter(p => p.group === this.key()).sort((a, b) => b.value - a.value));
  open = computed(() => this.mine().filter(p => p.is_open));
  past = computed(() => this.mine().filter(p => !p.is_open && p.id > 0));
  /** The group's worth over the years, drawn into its own header. */
  shape = computed(() => {
    const v = this.data.series().map(p => p.groups?.[this.key()] ?? 0), max = Math.max(...v, 1);
    return v.length < 3 ? '' : `M0,100L${v.map((a, i) => `${((i / (v.length - 1)) * 400).toFixed(1)},${(100 - (a / max) * 88).toFixed(1)}`).join('L')}L400,100Z`;
  });
  said = computed(() => {
    const r = this.row();
    if (!r) return '';
    const gain = `${money(Math.abs(r.gain))} ${r.gain < 0 ? 'less' : 'more'} than you put in`, b = r.bench;
    if (r.xirr === null) return gain + '.';
    if (!b || b.xirr === null || b.verdict === null) return `${gain}. You ${made(r.xirr)}.`;
    return `${gain}. You ${made(r.xirr)}${b.verdict === 'same' ? `, about the same as ${b.where}` : `; ${b.where} the same money would have ${made(b.xirr)}`}.`;
  });

  constructor() {
    effect(() => {
      const k = this.key();
      this.data.version();
      untracked(() => void this.api.get<Explain>(`/overview/group/${k}`).then(w => this.why.set(w)).catch(() => this.why.set(null)));
    });
  }
  /** Whose it is, when the whole family is on screen. */
  who(owner: string) { return this.auth.canSwitch() && !this.auth.member() && this.auth.members().length > 1 ? `, ${this.auth.nameOf(owner)}` : ''; }
}
