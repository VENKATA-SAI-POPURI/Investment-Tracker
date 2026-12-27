import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Router, RouterLink } from '@angular/router';
import { fromEvent, map } from 'rxjs';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { group, money, pct } from '../data/words';
import { DialComponent } from '../parts/dial.component';
import { jobs } from '../parts/jobs';
import { ReviewComponent } from './review.component';

/** Home: what it is all worth, what it is made of, how each group did, and the one thing that needs you. */
@Component({
  selector: 'page-home',
  standalone: true,
  imports: [RouterLink, DialComponent, ReviewComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  @if (data.overview(); as o) {
    @if (data.hasAny()) {
    <div class="page home">
      <section class="left">
        <ring-dial [parts]="parts()" (picked)="open($event)">
          <h1 class="big"><span class="sr">Investments worth </span>{{ money(o.totals.value) }}</h1>
          @if (o.totals.value > 0) {
            <span [class]="o.totals.gain < 0 ? 'bad' : 'good'">{{ money(gain()) }} {{ o.totals.gain < 0 ? 'loss' : 'gain' }}</span>
            @if (o.totals.xirr !== null) { <small>{{ pct(o.totals.xirr) }} a year</small> }
          }
        </ring-dial>
        <div class="list">
          <div class="head" aria-hidden="true"><small>Worth</small><small>A year</small></div>
          @for (g of rows(); track g.key) {
            <a [routerLink]="['/g', g.key]"><i [style.background]="color(g.key)"></i><span>{{ name(g.key) }}</span><b>{{ money(g.value) }}</b><span class="x" [class.bad]="(g.xirr ?? 0) <= -0.05"><span class="sr">, yearly return </span>{{ pct(g.xirr) }}</span></a>
          }
        </div>
        @if (data.net()?.rows?.length) { <a class="own" routerLink="/own"><span>With bank, property and loans</span><b>{{ money(data.net()!.total) }}</b></a> }
        @if (next(); as j) {
          <div class="next"><div><b>{{ j.title }}</b><small>{{ j.detail }}</small></div><a class="btn main" [routerLink]="j.link" [queryParams]="j.query">{{ j.go }}</a></div>
        }
      </section>
      @if (wide()) { <aside class="right"><page-review [beside]="true" /></aside> }
    </div>
    } @else {
      <div class="page empty">
        <h1>Bring in what you already have</h1>
        <p>Upload a mutual fund statement, Zerodha tradebook, EPF passbook or LenDen report and the app fills itself in.</p>
        @if (auth.canWrite()) { <a class="btn main" routerLink="/add">Add a statement</a> }
      </div>
    }
  } @else if (data.problem()) {
    <div class="page empty"><h1>Your figures didn't load</h1><p>{{ data.problem() }}</p><button class="btn main" (click)="data.load()">Try again</button></div>
  } @else { <p class="page" role="status">Getting your figures…</p> }`,
  styles: [`
    .home { padding-bottom: 96px; }
    .list { margin-top: 6px; } .head, .list a { display: grid; grid-template-columns: 4px minmax(0, 1fr) auto 62px; gap: 12px; align-items: center; } .head { height: 24px; text-align: right; } .head small:first-child { grid-column: 3; }
    .list a { min-height: 44px; } .list a + a { border-top: 1px solid var(--line); } i { height: 18px; border-radius: 2px; } .x { text-align: right; color: var(--soft); }
    @media (hover: hover) { .list a:hover > span:first-of-type { text-decoration: underline; text-underline-offset: 4px; } }
    .own { display: flex; justify-content: space-between; align-items: center; gap: 14px; min-height: 46px; border-top: 1px solid var(--line); color: var(--soft); } .own b { color: var(--text); }
    .next { display: flex; justify-content: space-between; align-items: center; gap: 14px; margin-top: 12px; } .next b, .next small { display: block; } .next .btn { flex: none; }
    .empty { display: grid; gap: 14px; justify-items: start; padding-top: 12vh; max-width: 480px; }
    @media (min-width: 960px) {
      .home { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 72px; padding: 14px var(--pad) 48px; }
      .left { position: sticky; top: 14px; align-self: start; } ring-dial { width: 300px; } .list { margin-top: 16px; }
    }
  `],
})
export class HomeComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private router = inject(Router);
  money = money; pct = pct;
  name = (k: string) => group(k).name;
  color = (k: string) => group(k).color;
  /** Review sits beside Home on a wide screen; a phone never builds it. */
  private room = matchMedia('(min-width: 960px)');
  wide = toSignal(fromEvent<MediaQueryListEvent>(this.room, 'change').pipe(map(e => e.matches)), { initialValue: this.room.matches });
  private all = jobs();
  next = computed(() => this.auth.canWrite() ? this.all()[0] ?? null : null);
  rows = computed(() => (this.data.overview()?.groups ?? []).filter(g => g.value > 0.5).sort((a, b) => b.value - a.value));
  parts = computed(() => this.rows().map(g => ({ id: g.key, value: g.value, color: group(g.key).color })));
  gain = computed(() => Math.abs(this.data.overview()?.totals.gain ?? 0));
  open(key: string | number) { void this.router.navigate(['/g', key]); }
}
