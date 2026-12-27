import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Point } from '../data/types';
import { day, money, pct } from '../data/words';
import { jobs } from '../parts/jobs';
import { LayersComponent } from '../parts/layers.component';
import { ReviewComponent } from './review.component';

/** Home: what it is all worth, how it grew, what it is made of, and the one thing that needs you. */
@Component({
  selector: 'page-home',
  standalone: true,
  imports: [RouterLink, LayersComponent, ReviewComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  @if (data.overview(); as o) {
    @if (data.hasAny()) {
    <div class="page home">
      <section class="left">
        <h1 class="big"><span class="sr">Worth </span>{{ money(shown()) }}</h1>
        <p class="say" aria-live="off">
          @if (then(); as t) { {{ data.net()?.rows?.length ? 'in investments ' : '' }}on {{ day(t.date) }}, {{ money(Math.abs(t.value - t.net_invested)) }} {{ t.value < t.net_invested ? 'less' : 'more' }} than you put in }
          @else if (o.totals.value > 0) { @if (data.net()?.rows?.length) { {{ money(o.totals.value) }} invested, }{{ money(gain()) }} {{ o.totals.gain < 0 ? 'less' : 'more' }} than you put in@if (o.totals.xirr !== null) {@if (o.totals.xirr >= 0) {, {{ pct(o.totals.xirr) }} a year} } }
        </p>
        @if (o.totals.value > 0) { <layers-chart [groups]="o.groups" [series]="data.series()" (at)="then.set($event)" /> }
        @if (data.net()?.rows?.length) {
          <a class="own" routerLink="/own"><span>@if (data.net()!.owned) { {{ money(data.net()!.owned) }} in bank, property and others }@if (data.net()!.owned && data.net()!.owed) {<br>}@if (data.net()!.owed) { {{ money(data.net()!.owed) }} owed on loans }</span><b>Open</b></a>
        }
        @if (next(); as j) {
          <div class="next">
            <div><b>{{ j.title }}</b><small>{{ j.detail }}</small></div>
            <a class="btn" [routerLink]="j.link" [queryParams]="j.query">{{ j.go }}</a>
          </div>
          @if (all().length > 1) { <a class="txt" routerLink="/review">{{ all().length - 1 }} more to look at</a> }
        }
      </section>
      <aside class="right"><page-review [beside]="true" /></aside>
    </div>
    } @else {
      <div class="page empty">
        <h1>Bring in what you already have</h1>
        <p>Upload a mutual fund statement, Zerodha tradebook, EPF passbook or LenDen report and the app fills itself in.</p>
        @if (auth.canWrite()) { <a class="btn main" routerLink="/add">Add a statement</a> }
      </div>
    }
  } @else if (data.problem()) {
    <div class="page empty"><h1>Your figures didn't load</h1><p>{{ data.problem() }}</p><button class="btn" (click)="data.load()">Try again</button></div>
  } @else { <p class="page" role="status">Getting your figures…</p> }`,
  styles: [`
    .home { padding-top: 10px; }
    .say { font-size: 17px; margin: 6px 0 22px; min-height: 24px; }
    .own { display: flex; justify-content: space-between; align-items: center; gap: 16px; min-height: 60px; margin-top: 18px; padding: 10px 0; border-top: 1px solid var(--line); color: var(--soft); } .own b { color: var(--act); }
    .next { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-top: 24px; } .next b { display: block; font-size: 17px; } .next small { font-size: 15.5px; }
    .empty { display: grid; gap: 14px; justify-items: start; padding-top: 12vh; max-width: 480px; } .empty p { font-size: 17px; }
    .right { display: none; }
    @media (min-width: 960px) {
      .home { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 72px; padding-top: 26px; }
      .right { display: block; }
      .left { position: sticky; top: 26px; align-self: start; }
      .left > .txt { display: none; }
    }
  `],
})
export class HomeComponent {
  data = inject(Data);
  auth = inject(AuthService);
  Math = Math;
  money = money;
  pct = pct;
  day = day;
  then = signal<Point | null>(null);
  all = jobs();
  next = computed(() => this.auth.canWrite() ? this.all()[0] ?? null : null);
  shown = computed(() => this.then()?.value ?? this.data.net()?.total ?? this.data.overview()?.totals.value ?? 0);
  gain = computed(() => Math.abs(this.data.overview()?.totals.gain ?? 0));
}
