import { ChangeDetectionStrategy, Component, ElementRef, HostListener, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Location } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { SwUpdate } from '@angular/service-worker';
import { filter, map, startWith } from 'rxjs';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { clock, group } from '../data/words';

/** The frame: whose money this is at the top, three places to go at the bottom. */
@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to the page</a>
  <header [style.color]="ink()">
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
  <nav class="bottom" aria-label="Main">@for (l of links(); track l[0]) { <a [routerLink]="l[0]" routerLinkActive="on" [routerLinkActiveOptions]="{ exact: l[0] === '/' }" ariaCurrentWhenActive="page" [class.add]="l[0] === '/add'">{{ l[1] }}</a> }</nav>`,
  styles: [`
    :host { --top: calc(68px + env(safe-area-inset-top)); display: block; min-height: 100dvh; }
    header { position: relative; z-index: 5; display: flex; justify-content: space-between; align-items: center; gap: 14px; height: var(--top); padding: env(safe-area-inset-top) var(--pad) 0; max-width: 1280px; margin: 0 auto; }
    header button, .who button { min-height: 44px; display: inline-flex; align-items: center; gap: 10px; font-weight: 650; font-size: 17px; color: inherit; } .when { font-size: 15px; color: var(--dim); }
    .who { position: relative; } .menu { position: absolute; left: -10px; top: 48px; min-width: 230px; background: var(--paper); color: #1b2b3a; border-radius: 16px; padding: 8px; box-shadow: 0 14px 40px rgb(0 0 0 / .4); animation: drop .14s ease-out; } @keyframes drop { from { opacity: 0; transform: translateY(-6px); } }
    .menu > button, .menu > a { display: flex; align-items: center; width: 100%; min-height: 46px; padding: 0 14px; border-radius: 10px; font-size: 16.5px; font-weight: 600; } .menu .on { background: var(--act); } .menu > :hover:not(.on) { background: #e2dac8; } hr { border: 0; border-top: 1px solid #cfc8b8; margin: 6px 0; }
    .menu :focus-visible { outline-color: #a84c30; outline-offset: -3px; }
    main { max-width: 1280px; margin: 0 auto; outline: none; } .top { display: none; }
    .new { display: block; width: calc(100% - 2 * var(--pad)); max-width: 640px; margin: 0 auto 12px; background: var(--raised); border-radius: 12px; padding: 12px 16px; position: relative; z-index: 4; } .new b { color: var(--act); }
    .bottom { position: fixed; z-index: 10; inset: auto 0 0; display: grid; grid-template-columns: repeat(3, 1fr); justify-items: center; align-items: center; padding: 9px 14px calc(9px + env(safe-area-inset-bottom)); background: #15222e; }
    .bottom a { min-height: 48px; min-width: 88px; display: grid; place-items: center; font-weight: 600; font-size: 16.5px; color: var(--soft); border-radius: 99px; } .bottom a.on { color: var(--text); font-weight: 700; } .bottom a.on:not(.add) { box-shadow: inset 0 -3px 0 -0px transparent; text-decoration: underline; text-decoration-color: var(--act); text-decoration-thickness: 3px; text-underline-offset: 7px; }
    .bottom .add, .bottom .add.on { background: var(--act); color: var(--on-act); font-weight: 700; min-width: 104px; }
    .skip { position: fixed; z-index: 20; left: 12px; top: -80px; background: var(--paper); color: #1b2b3a; padding: 12px 18px; border-radius: 12px; font-weight: 700; } .skip:focus { top: 12px; }
    @media (min-width: 960px) { .bottom { display: none; } .top { display: flex; gap: 6px; margin-right: auto; margin-left: 22px; } .top a { min-height: 44px; display: grid; place-items: center; padding: 0 16px; border-radius: 99px; font-weight: 600; } .top a.on { background: rgb(255 255 255 / .16); } }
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
  menu = signal(false);
  fresh = signal(false);
  private went = 0;
  private url = toSignal(this.router.events.pipe(filter(e => e instanceof NavigationEnd), map(e => (e as NavigationEnd).urlAfterRedirects), startWith(this.router.url)), { initialValue: this.router.url });

  links = computed(() => (this.auth.canWrite() ? [['/', 'Home'], ['/add', 'Add'], ['/review', 'Review']] : [['/', 'Home'], ['/history', 'History'], ['/review', 'Review']]));
  sub = computed(() => /^\/(g|h|own|history|settings)(\/|\?|$)/.test(this.url()));
  /** On a group's own colour, the words at the top take the ink that reads on it. */
  ink = computed(() => {
    const [, at, id] = this.url().split(/[/?]/);
    return at === 'g' ? group(id).ink : at === 'h' ? group(this.data.positions().find(p => p.id === +id)?.group).ink : null;
  });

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
