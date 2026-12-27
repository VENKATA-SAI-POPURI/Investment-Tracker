import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Api } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { group, grew, holds, money, pct, rupees, shade, some, day } from '../data/words';
import { DialComponent } from '../parts/dial.component';

interface Explain { value: number; put_in: number; taken_out: number; gain: number; xirr: number | null; times_in: number; times_out: number; first_date: string | null;
  market: { where: string | null; xirr: number | null; end_value: number | null; how: string }; issues: { title: string; fix: string | null }[]; }

/** One group opened: the ring becomes its holdings, with how it did against its market. */
@Component({
  selector: 'page-group',
  standalone: true,
  imports: [RouterLink, DialComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <ring-dial [parts]="parts()" [taps]="open().length > 1" (picked)="go($event)">
      <h1>{{ g().name }}</h1><div class="big">{{ money(row()?.value ?? 0) }}</div>
      @if (row(); as r) { <span [class]="r.gain < 0 ? 'bad' : 'good'">{{ money(abs(r.gain)) }} {{ r.gain < 0 ? 'loss' : 'gain' }}</span> }
    </ring-dial>
    @if (row(); as r) { @if (r.xirr !== null) { <p class="vs"><span>You <b [class.bad]="r.xirr < 0">{{ pct(r.xirr) }}</b> a year</span>@if (r.bench && r.bench.xirr !== null) { <span>{{ market(r.bench.where) }} <b>{{ pct(r.bench.xirr) }}</b></span> }</p> } }
    <div class="rows">
      @for (p of open(); track p.id; let i = $index) {
        @if (p.id > 0) { <a [routerLink]="['/h', p.id]"><i class="t" [style.background]="tint(i)"></i><span class="l"><b>{{ p.name }}</b><small>{{ holds(p) }}{{ who(p.owner) }}</small></span><span class="r"><b>{{ money(p.value) }}</b><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></a> }
        @else { <div><i class="t" [style.background]="tint(i)"></i><span class="l"><b>{{ p.name }}</b><small>{{ holds(p) }}{{ who(p.owner) }}</small></span><span class="r"><b>{{ money(p.value) }}</b><small [class.bad]="grew(p).bad">{{ grew(p).text }}</small></span></div> }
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
    .page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { font-size: 15px; font-weight: 400; letter-spacing: 0; }
    .vs { display: flex; flex-wrap: wrap; justify-content: center; gap: 2px 24px; margin: 14px 0 8px; color: var(--dim); } .vs b { color: var(--text); }
    .fix { margin: 14px 0 4px; }
  `],
})
export class GroupComponent {
  key = input.required<string>();
  private api = inject(Api);
  private data = inject(Data);
  private auth = inject(AuthService);
  private router = inject(Router);
  money = money; pct = pct; holds = holds; grew = grew; some = some; rupees = rupees; day = day; abs = Math.abs;
  old = signal(false);
  why = signal<Explain | null>(null);

  /** Where the money goes first, when that isn't the holding itself. */
  into = computed(() => ({ equity_global: ', to your US account', p2p: ', to your P2P wallet' } as Record<string, string>)[this.key()] ?? '');
  g = computed(() => group(this.key()));
  row = computed(() => this.data.overview()?.groups.find(r => r.key === this.key()));
  private mine = computed(() => this.data.positions().filter(p => p.group === this.key()).sort((a, b) => b.value - a.value));
  open = computed(() => this.mine().filter(p => p.is_open));
  past = computed(() => this.mine().filter(p => !p.is_open && p.id > 0));
  parts = computed(() => this.open().map((p, i) => ({ id: p.id, value: p.value, color: this.tint(i) })));
  tint(i: number) { return shade(this.g().color, i, this.open().length); }
  /** "in the Nifty 500" as a label: "Nifty 500". */
  market(where: string) { const w = where.replace(/^(in|at) (the |a )?/, ''); return w[0].toUpperCase() + w.slice(1); }
  go(id: string | number) { if (+id > 0) void this.router.navigate(['/h', id]); }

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
