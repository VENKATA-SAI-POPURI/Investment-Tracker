import { ChangeDetectionStrategy, Component, ElementRef, HostListener, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Location } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { SwUpdate } from '@angular/service-worker';
import { filter, map, startWith } from 'rxjs';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { clock } from '../data/words';
import { jobs } from './jobs';

/** The frame: whose money this is at the top, three places to go at the bottom. */
@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to the page</a>
  <header>
    @if (sub()) { <button class="back" (click)="back()"><svg width="11" height="18" viewBox="0 0 11 18" aria-hidden="true"><path d="M9 2L2 9l7 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" /></svg>Back</button> }
    @else {
      <div class="who"><button (click)="menu.set(!menu())" [attr.aria-expanded]="menu()" aria-controls="menu">{{ auth.showing() }}<svg width="13" height="8" viewBox="0 0 13 8" aria-hidden="true"><path d="M1.5 1.5l5 5 5-5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" /></svg></button>
        @if (menu()) {
          <div class="menu" id="menu">
            @if (auth.canSwitch() && auth.members().length > 1) {
              <button [class.on]="!auth.member()" (click)="show(null)">Family</button>
              @for (m of auth.members(); track m.email) { <button [class.on]="auth.member()?.toLowerCase() === m.email.toLowerCase()" (click)="show(m.email)">{{ m.name }}</button> }
              <hr />
            }
            <a routerLink="/history" (click)="menu.set(false)">History</a><a routerLink="/settings" (click)="menu.set(false)">Settings and reports</a>
          </div>
        }</div>
    }
    <nav class="top" aria-label="Main">@for (l of links(); track l[0]) { <a [routerLink]="l[0]" routerLinkActive="on" [routerLinkActiveOptions]="{ exact: l[0] === '/' }" ariaCurrentWhenActive="page">{{ l[1] }}</a> }</nav>
    @if (!sub()) { <small class="when" role="status">{{ data.busy() ? 'Updating…' : data.problem() ? "Couldn't update" : 'Updated ' + clock(data.portfolio()?.prices?.last_refresh) }}</small> }
  </header>
  @if (fresh()) { <button class="new" (click)="reload()">A newer version is ready. <b>Use it</b></button> }
  @if (data.problem() && data.portfolio()) { <button class="new" (click)="data.load()">{{ data.problem() }} <b>Try again</b></button> }
  <main id="main" #main tabindex="-1"><router-outlet /></main>
  <nav class="bottom" aria-label="Main">@for (l of links(); track l[0]) { <a [routerLink]="l[0]" routerLinkActive="on" [routerLinkActiveOptions]="{ exact: l[0] === '/' }" ariaCurrentWhenActive="page"><svg width="23" height="23" viewBox="0 0 24 24" aria-hidden="true"><path [attr.d]="icon[l[1]]" /></svg>{{ l[1] }}@if (l[1] === 'Review' && count()) { <i>{{ count() }}<span class="sr"> to look at</span></i> }</a> }</nav>`,
  styles: [`
    :host { --top: calc(60px + env(safe-area-inset-top)); display: block; min-height: 100dvh; }
    header { position: relative; z-index: 5; display: flex; justify-content: space-between; align-items: center; gap: 14px; height: var(--top); padding: env(safe-area-inset-top) var(--pad) 0; max-width: 1200px; margin: 0 auto; }
    header button, .who button { min-height: 44px; display: inline-flex; align-items: center; gap: 9px; font-weight: 600; color: inherit; }
    .who { position: relative; } .menu { position: absolute; left: -10px; top: 46px; min-width: 220px; background: #30363d; border-radius: 16px; padding: 6px; box-shadow: 0 14px 40px rgb(0 0 0 / .45); animation: drop .14s ease-out; } @keyframes drop { from { opacity: 0; transform: translateY(-6px); } }
    .menu > button, .menu > a { display: flex; align-items: center; width: 100%; min-height: 44px; padding: 0 14px; border-radius: 11px; font-weight: 500; } .menu .on { background: var(--act); color: var(--on-act); font-weight: 600; } .menu > :hover:not(.on) { background: #3d444c; } hr { border: 0; border-top: 1px solid #454c54; margin: 6px 0; }
    .menu :focus-visible { outline-offset: -3px; } .menu .on:focus-visible { outline-color: var(--on-act); }
    main { max-width: 1200px; margin: 0 auto; outline: none; } .top { display: none; }
    .new { display: block; width: calc(100% - 2 * var(--pad)); max-width: 640px; margin: 0 auto 12px; background: var(--raised); border-radius: 12px; padding: 12px 16px; position: relative; z-index: 4; } .new b { color: var(--act); }
    .bottom { position: fixed; z-index: 10; inset: auto 0 0; display: grid; grid-template-columns: repeat(3, 1fr); justify-items: center; padding: 7px 24px calc(7px + env(safe-area-inset-bottom)); background: var(--bg); box-shadow: 0 -1px 0 #ffffff12; }
    .bottom a { position: relative; min-height: 50px; min-width: 76px; display: grid; justify-items: center; align-content: center; gap: 3px; font-size: 13px; color: var(--dim); } .bottom a.on { color: var(--act); font-weight: 600; }
    .bottom svg { fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; } .bottom i { position: absolute; top: 0; left: calc(50% + 8px); min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--act); color: var(--on-act); font: 600 13px/18px 'Geist Variable', sans-serif; text-align: center; }
    .skip { position: fixed; z-index: 20; left: 12px; top: -80px; background: var(--paper); color: var(--on-act); padding: 12px 18px; border-radius: 12px; font-weight: 600; } .skip:focus { top: 12px; }
    @media (min-width: 960px) { .bottom { display: none; } .top { display: flex; gap: 4px; margin-right: auto; margin-left: 22px; } .top a { min-height: 44px; display: grid; place-items: center; padding: 0 16px; border-radius: 99px; font-weight: 500; } .top a.on { background: var(--raised); color: var(--act); } }
  `],
})
export class ShellComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private router = inject(Router);
  private location = inject(Location);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  private sw = inject(SwUpdate);
  clock = clock;
  icon: Record<string, string> = { Home: 'M4 11l8-7 8 7v9H4z', Add: 'M12 5v14M5 12h14', Review: 'M5 20V11M12 20V4M19 20v-6', History: 'M12 7v5l3 2M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0' };
  menu = signal(false);
  fresh = signal(false);
  private went = 0;
  private url = toSignal(this.router.events.pipe(filter(e => e instanceof NavigationEnd), map(e => (e as NavigationEnd).urlAfterRedirects), startWith(this.router.url)), { initialValue: this.router.url });

  links = computed(() => (this.auth.canWrite() ? [['/', 'Home'], ['/add', 'Add'], ['/review', 'Review']] : [['/', 'Home'], ['/history', 'History'], ['/review', 'Review']]));
  sub = computed(() => /^\/(g|h|own|history|settings)(\/|\?|$)/.test(this.url()));
  /** What is waiting in Review, shown as a number on its button. */
  private waiting = jobs();
  count = computed(() => this.auth.canWrite() ? this.waiting().length : 0);

  constructor() {
    this.router.events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => { this.went++; this.menu.set(false); });
    if (this.sw.isEnabled) this.sw.versionUpdates.subscribe(e => { if (e.type === 'VERSION_READY') this.fresh.set(true); });
  }
  show(email: string | null) { this.auth.show(email); this.menu.set(false); }
  back() {
    if (this.went > 1) { this.location.back(); return; }
    const [, at, id] = this.url().split(/[/?]/), g = at === 'h' ? this.data.positions().find(p => p.id === +id)?.group : null;
    void this.router.navigate(g ? ['/g', g] : ['/']);
  }
  reload() { document.location.reload(); }

  @HostListener('document:click', ['$event'])
  outside(e: Event) { if (this.menu() && !this.host.nativeElement.querySelector('.who')?.contains(e.target as Node)) this.menu.set(false); }
  @HostListener('document:keydown.escape')
  esc() { this.menu.set(false); }
}
