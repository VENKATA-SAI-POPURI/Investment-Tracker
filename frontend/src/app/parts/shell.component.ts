import { ChangeDetectionStrategy, Component, ElementRef, HostListener, computed, effect, inject, signal, untracked } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { Location } from '@angular/common';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { SwUpdate } from '@angular/service-worker';
import { filter, map, startWith } from 'rxjs';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { clock, group } from '../data/words';
import { IconComponent } from './icon.component';
import { ALL_ITEMS, BOTTOM, NAV, NavGroup, NavItem, active, titleOf } from './nav';
import { jobs } from './jobs';

/** The frame around every page: a sidebar of places on a wide screen, a drawer and a bottom bar on a phone, and a
 *  top bar that says where you are, whose money this is, and lets you mask amounts, switch the theme or refresh prices. */
@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [RouterOutlet, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to the page</a>

  <!-- sidebar (wide screens) and drawer (phone) share one list -->
  @if (drawer()) { <button class="scrim-nav" aria-label="Close the menu" (click)="drawer.set(false)"></button> }
  <aside class="side glassbar" [class.narrow]="theme.narrow()" [class.open]="drawer()" aria-label="Places in the app">
    <div class="brand">
      <a routerLink="/" class="logo" (click)="drawer.set(false)"><span class="mark" aria-hidden="true">₹</span>@if (!slim()) { <span class="name">Investments</span> }</a>
      <button class="ic only-phone" aria-label="Close the menu" (click)="drawer.set(false)"><app-icon name="close" /></button>
      <button class="ic only-wide" [attr.aria-label]="theme.narrow() ? 'Widen the sidebar' : 'Narrow the sidebar'" (click)="fly.set(null); theme.toggleSidebar()"><app-icon [name]="theme.narrow() ? 'chevronRight' : 'chevronLeft'" /></button>
    </div>
    <nav class="places">
      @for (r of rows(); track (r.place ?? r.group)!.label) {
        @if (r.place; as i) {
          <a class="row" [class.rule]="r.rule" [routerLink]="i.path" [class.on]="active(i, path())" [attr.aria-current]="active(i, path()) ? 'page' : null" [title]="theme.narrow() ? i.label : ''" (click)="drawer.set(false)">
            <app-icon [name]="i.icon" [size]="20" />@if (!slim()) { <span>{{ i.label }}</span> }@else { <span class="sr">{{ i.label }}</span> }
            @if (i.path === '/' && count()) { <i class="count">{{ count() }}<span class="sr"> to look at</span></i> }
          </a>
        }
        @if (r.group; as g) {
          <button class="row head" [class.within]="holds(g)" [class.open]="isOpen(g)" [attr.aria-expanded]="isOpen(g)" [title]="slim() ? g.label : ''" (click)="press(g, $event)">
            <app-icon [name]="g.icon" [size]="20" />@if (!slim()) { <span>{{ g.label }}</span><app-icon class="turn" name="chevronDown" [size]="16" /> }@else { <span class="sr">{{ g.label }}</span> }
          </button>
          @if (!slim()) {
            <div class="kids" [class.open]="isOpen(g)" [attr.inert]="isOpen(g) ? null : ''"><div>
              @for (i of g.items; track i.path) { <a class="row kid" [routerLink]="i.path" [class.on]="active(i, path())" [attr.aria-current]="active(i, path()) ? 'page' : null" (click)="drawer.set(false)">{{ i.label }}</a> }
            </div></div>
          }
        }
      }
    </nav>
    <div class="side-foot">
      @if (auth.user(); as u) {
        <div class="me" [title]="u.email">
          <span class="avatar" aria-hidden="true">{{ initials() }}</span>
          @if (!slim()) { <span class="l"><b>{{ u.name || 'You' }}</b><small>{{ roleWord() }}</small></span> }
        </div>
      }
      <button class="out only-phone" (click)="theme.toggleTheme()"><app-icon [name]="theme.theme() === 'dark' ? 'sun' : 'moon'" [size]="20" /><span>{{ theme.theme() === 'dark' ? 'Light theme' : 'Dark theme' }}</span></button>
      <button class="out" (click)="auth.signOut()" [title]="theme.narrow() ? 'Sign out' : null"><app-icon name="logout" [size]="20" />@if (!slim()) { <span>Sign out</span> }</button>
    </div>
  </aside>
  @if (fly(); as f) {
    <div class="fly pop" [style.top.px]="f.top" role="group" [attr.aria-label]="f.group.label"><span class="eyebrow">{{ f.group.label }}</span>
      @for (i of f.group.items; track i.path) { <a class="row" [routerLink]="i.path" [class.on]="active(i, path())" [attr.aria-current]="active(i, path()) ? 'page' : null" (click)="fly.set(null)"><app-icon [name]="i.icon" [size]="18" /><span>{{ i.label }}</span></a> }
    </div>
  }

  <div class="frame">
    <header class="top glassbar">
      @if (sub()) { <button class="ic only-phone" aria-label="Back" (click)="back()"><app-icon name="chevronLeft" [size]="22" /></button> }
      @else { <button class="ic only-phone" aria-label="Open the menu" [attr.aria-expanded]="drawer()" (click)="drawer.set(true)"><app-icon name="menu" [size]="22" /></button> }
      <div class="where">
        <h1>{{ title() }}</h1>
        <small class="when" role="status">{{ data.busy() ? 'Updating…' : data.problem() ? "Couldn't update" : 'Prices ' + clock(data.portfolio()?.prices?.last_refresh) }}</small>
      </div>
      <div class="tools">
        @if (auth.canSwitch() && auth.members().length > 1) {
          <div class="who">
            <button class="pill" (click)="menu.set(!menu())" [attr.aria-expanded]="menu()" aria-controls="menu"><app-icon class="only-wide" name="users" [size]="18" /><span>{{ auth.showing() }}</span><app-icon name="chevronDown" [size]="14" /></button>
            @if (menu()) {
              <div class="menu pop" id="menu">
                <button [class.on]="!auth.member()" (click)="show(null)">Family</button>
                @for (m of auth.members(); track m.email) { <button [class.on]="auth.member()?.toLowerCase() === m.email.toLowerCase()" (click)="show(m.email)">{{ m.name }}</button> }
              </div>
            }
          </div>
        }
        <button class="ic" (click)="theme.toggleHide()" [attr.aria-pressed]="theme.hide()" [attr.aria-label]="theme.hide() ? 'Show amounts' : 'Hide amounts'" [title]="theme.hide() ? 'Show amounts' : 'Hide amounts'"><app-icon [name]="theme.hide() ? 'eyeOff' : 'eye'" [size]="20" /></button>
        <button class="ic only-wide" (click)="theme.toggleTheme()" [attr.aria-label]="theme.theme() === 'dark' ? 'Light theme' : 'Dark theme'" [title]="theme.theme() === 'dark' ? 'Light theme' : 'Dark theme'"><app-icon [name]="theme.theme() === 'dark' ? 'sun' : 'moon'" [size]="20" /></button>
        @if (auth.canWrite()) { <button class="ic only-wide" (click)="data.prices(true)" [disabled]="data.busy()" aria-label="Refresh prices" title="Refresh prices"><app-icon name="refresh" [size]="20" /></button> }
      </div>
    </header>

    @if (fresh()) { <button class="new" (click)="reload()">A newer version is ready. <b>Use it</b></button> }
    @if (data.problem() && data.portfolio()) { <button class="new" (click)="data.load()">{{ data.problem() }} <b>Try again</b></button> }
    <main id="main" #main tabindex="-1"><router-outlet /></main>
  </div>

  <nav class="bottom glassbar" aria-label="Main">
    @for (i of bottom(); track i.path) {
      <a [routerLink]="i.path" [class.on]="active(i, path())" [attr.aria-current]="active(i, path()) ? 'page' : null"><app-icon [name]="i.icon" [size]="22" />{{ i.label }}</a>
    }
    <button [class.on]="drawer()" (click)="drawer.set(true)" aria-label="More places"><app-icon name="menu" [size]="22" />More</button>
  </nav>`,
  styles: [`
    :host { display: block; min-height: 100dvh; }
    .glassbar { background: var(--glass); backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%); }

    /* sidebar / drawer */
    .side { position: fixed; z-index: 40; top: 0; bottom: 0; left: 0; width: min(300px, 86vw); display: flex; flex-direction: column; border-right: 1px solid var(--line);
      padding: calc(10px + env(safe-area-inset-top)) 12px calc(14px + env(safe-area-inset-bottom)); transform: translateX(-104%); transition: transform .22s ease, width .18s ease; overflow-y: auto; }
    .side.open { transform: none; box-shadow: var(--shadow); }
    .scrim-nav { position: fixed; inset: 0; z-index: 39; background: rgba(3, 6, 14, .5); backdrop-filter: blur(3px); }
    .brand { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 48px; padding: 0 4px 10px; }
    .logo { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; font-weight: 700; letter-spacing: -.01em; font-size: 17px; }
    .mark { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 10px; background: var(--accent); color: var(--accent-ink); font-weight: 800; font-size: 18px; box-shadow: 0 6px 18px color-mix(in srgb, var(--accent) 35%, transparent); }
    .places { display: grid; gap: 2px; align-content: start; flex: 1; }
    .row { position: relative; display: flex; align-items: center; gap: 12px; width: 100%; min-height: 44px; padding: 0 12px; border-radius: 12px; font-weight: 500; text-align: left; color: var(--text-2); transition: background .12s; }
    .row:hover { background: var(--glass-2); color: var(--text); }
    .row.on { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
    .places > .row.on::before { content: ''; position: absolute; left: 0; top: 10px; bottom: 10px; width: 3px; border-radius: 3px; background: var(--accent); }
    .row.rule { margin-top: 17px; } .row.rule::after { content: ''; position: absolute; left: 4px; right: 4px; top: -9px; height: 1px; background: var(--line); }
    .head.within { color: var(--text); font-weight: 600; } .head.within > app-icon:first-child { color: var(--accent); } .head.within:not(.open) { background: var(--accent-soft); color: var(--accent); }
    .turn { margin-left: auto; color: var(--muted); transition: transform .18s ease; } .open > .turn { transform: rotate(180deg); }
    .kids { display: grid; grid-template-rows: 0fr; transition: grid-template-rows .18s ease; } .kids.open { grid-template-rows: 1fr; }
    .kids > div { min-height: 0; overflow: hidden; margin-left: 21px; padding-left: 10px; border-left: 1px solid var(--line-2); }
    .fly { position: fixed; z-index: 45; left: calc(var(--sidebar-min) + 6px); min-width: 200px; padding: 8px; background: var(--card-solid); } .fly .eyebrow { padding: 4px 12px 6px; }
    .count { margin-left: auto; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; background: var(--accent); color: var(--accent-ink); font: 600 12.5px/20px 'Geist Variable', sans-serif; text-align: center; font-style: normal; }
    .side-foot { display: grid; gap: 4px; padding-top: 12px; border-top: 1px solid var(--line); margin-top: 12px; }
    .me { display: flex; align-items: center; gap: 10px; min-height: 48px; padding: 0 8px; }
    .avatar { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; background: var(--glass-2); border: 1px solid var(--line-2); font-size: 13px; font-weight: 700; flex: none; }
    .me .l { display: grid; min-width: 0; } .me b { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .out { display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 0 12px; border-radius: 12px; color: var(--text-2); font-weight: 500; } .out:hover { background: var(--glass-2); color: var(--text); }

    /* top bar */
    .top { position: sticky; top: 0; z-index: 30; display: flex; align-items: center; gap: 10px; min-height: calc(var(--topbar) + env(safe-area-inset-top)); padding: env(safe-area-inset-top) var(--pad) 0; border-bottom: 1px solid var(--line); }
    .where { min-width: 0; flex: 1; display: grid; } .where h1 { font-size: 19px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .when { font-size: 12.5px; white-space: nowrap; }
    .tools { display: flex; align-items: center; gap: 4px; }
    .ic { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 12px; color: var(--text-2); } .ic:hover { background: var(--glass-2); color: var(--text); }
    .ic[aria-pressed="true"] { color: var(--accent); background: var(--accent-soft); }
    .pill { display: inline-flex; align-items: center; gap: 7px; min-height: 40px; padding: 0 12px; border-radius: 999px; border: 1px solid var(--line-2); background: var(--glass-2); font-weight: 600; font-size: 14px; max-width: 46vw; }
    .pill span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .who { position: relative; }
    .menu { position: absolute; right: 0; top: 48px; min-width: 220px; padding: 6px; animation: drop .14s ease-out; } @keyframes drop { from { opacity: 0; transform: translateY(-6px); } }
    .menu > button { display: flex; align-items: center; width: 100%; min-height: 44px; padding: 0 14px; border-radius: 11px; font-weight: 500; } .menu .on { background: var(--accent); color: var(--accent-ink); font-weight: 600; } .menu > :hover:not(.on) { background: var(--glass-2); }

    .frame { min-height: 100dvh; display: flex; flex-direction: column; }
    main { outline: none; max-width: 1280px; width: 100%; margin: 0 auto; padding-top: 16px; }
    .new { display: block; width: calc(100% - 2 * var(--pad)); max-width: 640px; margin: 12px auto 0; background: var(--glass); border: 1px solid var(--line); border-radius: 12px; padding: 12px 16px; position: relative; z-index: 4; } .new b { color: var(--accent); }

    /* bottom bar */
    .bottom { position: fixed; z-index: 20; inset: auto 0 0; display: grid; grid-template-columns: repeat(5, 1fr); justify-items: center; padding: 6px 8px calc(6px + env(safe-area-inset-bottom)); border-top: 1px solid var(--line); }
    .bottom a, .bottom button { position: relative; min-height: 50px; width: 100%; display: grid; justify-items: center; align-content: center; gap: 3px; font-size: 12.5px; font-weight: 500; color: var(--muted); border-radius: 12px; }
    .bottom .on { color: var(--accent); font-weight: 600; }
    .skip { position: fixed; z-index: 60; left: 12px; top: -80px; background: var(--accent); color: var(--accent-ink); padding: 12px 18px; border-radius: 12px; font-weight: 600; } .skip:focus { top: 12px; }
    .only-wide { display: none !important; }

    @media (min-width: 900px) {
      .side { transform: none; width: var(--sidebar); box-shadow: none; } .side.narrow { width: var(--sidebar-min); padding-left: 10px; padding-right: 10px; }
      .row.kid { min-height: 38px; } .side.narrow .row, .side.narrow .out, .side.narrow .me { justify-content: center; padding: 0; } .side.narrow .brand { justify-content: center; flex-direction: column; gap: 4px; }
      .side.narrow .count { position: absolute; top: 8px; right: 10px; margin: 0; min-width: 9px; width: 9px; height: 9px; padding: 0; font-size: 0; }
      .scrim-nav, .bottom, .only-phone { display: none !important; } .only-wide { display: grid !important; }
      .frame { margin-left: var(--sidebar); transition: margin-left .18s ease; } :host-context(.narrow) .frame { margin-left: var(--sidebar-min); }
      .where h1 { font-size: 21px; }
    }
    @media (prefers-reduced-motion: reduce) { .side, .frame, .kids, .turn { transition: none; } }
  `],
  host: { '[class.narrow]': 'theme.narrow()' },
})
export class ShellComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private router = inject(Router);
  private location = inject(Location);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  private sw = inject(SwUpdate);
  clock = clock;
  active = active;
  menu = signal(false);
  drawer = signal(false);
  fresh = signal(false);
  private went = 0;
  private url = toSignal(this.router.events.pipe(filter(e => e instanceof NavigationEnd), map(e => (e as NavigationEnd).urlAfterRedirects), startWith(this.router.url)), { initialValue: this.router.url });
  path = computed(() => this.url().split(/[?#]/)[0] || '/');
  title = computed(() => this.sub() ? this.subTitle() : titleOf(this.path()));

  /** Rows of the menu this account may use: Import needs an account that can write. */
  rows = computed(() => NAV.map(r => r.group ? { ...r, group: { ...r.group, items: r.group.items.filter(i => !i.write || this.auth.canWrite()) } } : r));
  bottom = computed<NavItem[]>(() => BOTTOM.map(p => ALL_ITEMS.find(i => i.path === p)!));
  /** Icons only: the narrow sidebar on a wide screen. The phone's drawer always has its words. */
  slim = computed(() => this.theme.narrow() && !this.drawer());
  /** The narrow sidebar's open group, listed beside its icon. */
  fly = signal<{ group: NavGroup; top: number } | null>(null);
  holds = (g: NavGroup) => g.items.some(i => active(i, this.path()));
  isOpen = (g: NavGroup) => this.slim() ? this.fly()?.group.label === g.label : this.theme.menuOpen().includes(g.label);
  press(g: NavGroup, e: Event) {
    if (!this.slim()) { this.theme.toggleMenu(g.label); return; }
    const y = (e.currentTarget as HTMLElement).getBoundingClientRect().top;
    this.fly.set(this.isOpen(g) ? null : { group: g, top: Math.max(8, Math.min(y, innerHeight - 60 - g.items.length * 46)) });
  }
  /** Inside one group or one holding: on a phone the top bar shows Back instead of the menu. */
  sub = computed(() => /^\/(g|h)\//.test(this.path()));
  private subTitle = computed(() => {
    const [, at, id] = this.path().split('/');
    if (at === 'h') return this.data.positions().find(p => p.id === +id)?.name ?? 'Holding';
    return group(id).name;
  });
  initials = computed(() => (this.auth.user()?.name ?? 'You').split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase());
  roleWord = computed(() => ({ admin: 'Admin', user: 'Member', guest: 'Viewer' } as Record<string, string>)[this.auth.role()] ?? 'Viewer');
  /** What is waiting to be looked at, shown as a number on Dashboard. */
  private waiting = jobs();
  count = computed(() => this.auth.canWrite() ? this.waiting().length : 0);

  constructor() {
    // The group of the page on screen opens by itself, however the page was reached.
    effect(() => { const p = this.path(), g = NAV.find(r => r.group?.items.some(i => active(i, p)))?.group; if (g) untracked(() => this.theme.showMenu(g.label)); });
    this.router.events.pipe(filter(e => e instanceof NavigationEnd)).subscribe(() => { this.went++; this.menu.set(false); this.drawer.set(false); this.fly.set(null); });
    if (this.sw.isEnabled) this.sw.versionUpdates.subscribe(e => { if (e.type === 'VERSION_READY') this.fresh.set(true); });
  }
  show(email: string | null) { this.auth.show(email); this.menu.set(false); }
  back() {
    if (this.went > 1) { this.location.back(); return; }
    const [, at, id] = this.path().split('/'), g = at === 'h' ? this.data.positions().find(p => p.id === +id)?.group : null;
    void this.router.navigate(g ? ['/g', g] : ['/holdings']);
  }
  reload() { document.location.reload(); }

  @HostListener('document:click', ['$event'])
  outside(e: Event) { if (this.menu() && !this.host.nativeElement.querySelector('.who')?.contains(e.target as Node)) this.menu.set(false);
    if (this.fly() && !(e.target as HTMLElement).closest?.('.fly, .head')) this.fly.set(null); }
  @HostListener('document:keydown.escape')
  esc() { this.menu.set(false); this.fly.set(null); this.drawer.set(false); }
}
