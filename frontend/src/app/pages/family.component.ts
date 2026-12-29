import { ChangeDetectionStrategy, Component, HostListener, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { FamilyPerson, FamilyView, Mix } from '../data/types';
import { money, pct, plain, realOf, some } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type Role = 'admin' | 'user' | 'guest';
/** What the add and edit sheet holds while it is being typed. */
interface Form { name: string; relation: string; login: boolean; email: string; role: Role; }
const RELATIONS: { key: string; word: string }[] = [
  { key: 'self', word: 'Self' }, { key: 'spouse', word: 'Spouse' }, { key: 'child', word: 'Child' }, { key: 'parent', word: 'Parent' }, { key: 'other', word: 'Other' },
];
const RELATION_WORD: Record<string, string> = { self: 'account holder', spouse: 'spouse', child: 'child', parent: 'parent', other: 'family' };
/** The same plain words Settings uses for what each role may do. */
const ROLES: { key: Role; word: string }[] = [
  { key: 'user', word: 'See and change only their own' }, { key: 'guest', word: "See everyone's, change nothing" }, { key: 'admin', word: 'See and change everything' },
];
const ROLE_WORD: Record<Role, string> = { admin: 'admin', user: 'member', guest: 'viewer' };
const blank = (): Form => ({ name: '', relation: 'other', login: false, email: '', role: 'user' });

/** Who owns what across the household, and where its equity risk sits. An admin adds people here: a label on holdings, or a sign-in. */
@Component({
  selector: 'page-family',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    @if (view(); as v) {
      <!-- the household -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Family</span><h2>{{ v.people.length > 1 ? some(v.people.length, 'person', 'people') : 'Just you' }}</h2></div>
          <div class="seg" role="group" aria-label="Returns shown as"><button [class.on]="!theme.real()" [attr.aria-pressed]="!theme.real()" (click)="theme.setReal(false)">Nominal</button><button [class.on]="theme.real()" [attr.aria-pressed]="theme.real()" (click)="theme.setReal(true)">Real</button></div></div>
        <p class="lead big-lead">{{ leadText() }}</p>
        @if (theme.real()) { <p class="lead">XIRR after 6% inflation: what the money really grew by. Gain is the total since cost, so it is not adjusted.</p> }
        <div class="notice inset"><app-icon name="users" [size]="18" /><div>
          <p><b>A person here is a label on holdings, and can also be a sign-in.</b> Whoever imports or types an entry owns it. Someone who signs in as a user sees only their own; an admin sees everyone and can switch between people from the name at the top. A person added as a label only never signs in, and their statements are imported by an admin while viewing them.</p>
          <p>Nothing about a person's PAN is stored: a statement's PAN opens it and is dropped.</p>
        </div></div>
      </section>

      <!-- who owns what -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Who owns what</span><h2>Share of the household, by what it is worth today</h2></div>
          @if (auth.isAdmin()) { <button class="btn line" (click)="startAdd()" [attr.aria-expanded]="sheet() === 'add'"><app-icon name="plus" [size]="16" /> Add a person</button> }</div>
        @if (sheet()) {
          <form class="sheet stack editor" (ngSubmit)="save()">
            <h3>{{ editing() ? 'Change ' + editing()!.name : 'Add a person' }}</h3>
            <div class="pair">
              <label class="field"><span>Name</span><input class="in" name="fn" [(ngModel)]="f.name" required maxlength="60" placeholder="Their first name is enough" /></label>
              <label class="field"><span>Relation</span><select class="in" name="fr" [(ngModel)]="f.relation">@for (r of RELATIONS; track r.key) { <option [value]="r.key">{{ r.word }}</option> }</select></label>
            </div>
            @if (editing(); as e) {
              <p class="helper">{{ e.login ? 'Signs in with Google as ' + e.owner + '.' : 'A label only: never signs in. Their statements are imported by an admin while viewing them.' }}</p>
              @if (e.login && !e.self) { <label class="field"><span>They can</span><select class="in" name="fo" [(ngModel)]="f.role">@for (r of ROLES; track r.key) { <option [value]="r.key">{{ r.word }}</option> }</select></label> }
            } @else {
              <label class="tick"><input type="checkbox" name="fl" [(ngModel)]="f.login" /><span>They can sign in with Google</span></label>
              @if (f.login) {
                <div class="pair">
                  <label class="field"><span>Google email</span><input class="in" type="email" name="fe" [(ngModel)]="f.email" required placeholder="name@gmail.com" /></label>
                  <label class="field"><span>They can</span><select class="in" name="fo" [(ngModel)]="f.role">@for (r of ROLES; track r.key) { <option [value]="r.key">{{ r.word }}</option> }</select></label>
                </div>
              }
            }
            <p class="helper">A name is enough. Never type a PAN here.</p>
            @if (error()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><div>{{ error() }}</div></div> }
            <div class="row2">
              <button class="btn main" [disabled]="!valid() || busy()">{{ editing() ? 'Save' : 'Add' }}</button>
              <button type="button" class="btn line" (click)="close()">Cancel</button>
              @if (editing(); as e) { @if (!e.self) { <span class="grow"></span><button type="button" class="btn bad" (click)="remove(e)" [disabled]="busy()">{{ sure() === e.owner ? 'Yes, remove' : 'Remove' }}</button> } }
            </div>
          </form>
        }
        @if (said()) { <p class="said" role="status">{{ said() }}</p> }
        @if (error() && !sheet()) { <p class="err" role="alert">{{ error() }}</p> }
        <div class="table-wrap"><table class="grid">
          <thead><tr>
            <th class="nm">Person</th><th class="r hide-sm">Holdings</th><th class="r hide-sm">Put in</th><th class="r">Value</th><th class="r hide-sm">Today</th><th class="r hide-sm">Gain</th><th class="r">XIRR</th><th class="r">Share</th>@if (auth.isAdmin()) { <th class="r"><span class="sr">Change</span></th> }
          </tr></thead>
          <tbody>
            @for (p of v.people; track p.owner) {
              <tr [class.on]="editing()?.owner === p.owner">
                <td class="nm">
                  @if (auth.canSwitch()) {
                    <button type="button" class="name" (click)="see(p)" [title]="'See only ' + p.name"><span><b>{{ p.name }}</b><small>{{ who(p) }}</small><small class="only-sm">{{ some(p.count, 'holding') }} · {{ money(p.put_in) }} put in · {{ signed(p.gain) }} gain</small></span></button>
                  } @else {
                    <span class="name"><span><b>{{ p.name }}</b><small>{{ who(p) }}</small><small class="only-sm">{{ some(p.count, 'holding') }} · {{ money(p.put_in) }} put in · {{ signed(p.gain) }} gain</small></span></span>
                  }
                </td>
                <td class="r hide-sm">{{ p.count }}</td>
                <td class="r hide-sm">{{ money(p.put_in) }}</td>
                <td class="r"><b>{{ money(p.value) }}</b></td>
                <td class="r hide-sm" [class.good]="(p.day_change ?? 0) > 0" [class.bad]="(p.day_change ?? 0) < 0">{{ p.day_change === null ? '–' : signed(p.day_change) }}@if (p.day_change_pct !== null) { <small>{{ plus(p.day_change_pct) }}{{ pct(p.day_change_pct, 2) }}</small> }</td>
                <td class="r hide-sm" [class.good]="p.gain > 0" [class.bad]="p.gain < 0">{{ signed(p.gain) }}</td>
                <td class="r" [class.bad]="(rate(p.xirr) ?? 0) < 0">{{ pct(rate(p.xirr)) }}</td>
                <td class="r">{{ pct(p.share, 1) }}</td>
                @if (auth.isAdmin()) { <td class="r"><button type="button" class="txt sm" (click)="startEdit(p)" [attr.aria-expanded]="editing()?.owner === p.owner"><app-icon name="edit" [size]="14" /> Edit</button></td> }
              </tr>
            } @empty { <tr><td [attr.colspan]="cols()" class="empty">No one yet.</td></tr> }
          </tbody>
          <tfoot><tr>
            <td class="nm">Household</td>
            <td class="r hide-sm">{{ v.household.count }}</td>
            <td class="r hide-sm">{{ money(v.household.put_in) }}</td>
            <td class="r">{{ money(v.household.value) }}</td>
            <td class="r hide-sm" [class.good]="(v.household.day_change ?? 0) > 0" [class.bad]="(v.household.day_change ?? 0) < 0">{{ v.household.day_change === null ? '–' : signed(v.household.day_change) }}@if (v.household.day_change_pct !== null) { <small>{{ plus(v.household.day_change_pct) }}{{ pct(v.household.day_change_pct, 2) }}</small> }</td>
            <td class="r hide-sm" [class.good]="v.household.gain > 0" [class.bad]="v.household.gain < 0">{{ signed(v.household.gain) }}</td>
            <td class="r" [class.bad]="(rate(v.household.xirr) ?? 0) < 0">{{ pct(rate(v.household.xirr)) }}</td>
            <td class="r">{{ v.household.value > 0 ? pct(100, 1) : '–' }}</td>
            @if (auth.isAdmin()) { <td></td> }
          </tr></tfoot>
        </table></div>
        <p class="note">Gain is unrealised plus realised plus income, since cost. XIRR is pooled over the person's own cash flows, the same rule as the portfolio's. Share is value over the household's value.{{ auth.canSwitch() ? ' Tap a name to see only that person.' : '' }}</p>
      </section>

      <!-- where the risk sits -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Where the risk sits</span><h2>Effective equity, debt and alternate</h2></div></div>
        <p class="lead">After each fund's own equity share. A household that looks balanced can still be one person holding all the equity.</p>
        @if (withValue().length) {
          <div class="risk">
            @for (p of withValue(); track p.owner) {
              <div class="who">
                <div class="line"><b>{{ p.name }}</b><span>{{ money(p.value) }}</span></div>
                <div class="bar" role="img" [attr.aria-label]="p.name + ': ' + mixText(p.mix)">@if (p.mix.equity > 0) { <i [style.flex]="p.mix.equity" style="background: var(--s1)"></i> }@if (p.mix.debt > 0) { <i [style.flex]="p.mix.debt" style="background: var(--muted)"></i> }@if (p.mix.alternate > 0) { <i [style.flex]="p.mix.alternate" style="background: var(--s4)"></i> }</div>
                <small>{{ mixText(p.mix) }}</small>
              </div>
            }
            @if (withValue().length > 1 || v.people.length > 1) {
              <div class="who all">
                <div class="line"><b>Household</b><span>{{ money(v.household.value) }}</span></div>
                <div class="bar" role="img" [attr.aria-label]="'Household: ' + mixText(v.household.mix)">@if (v.household.mix.equity > 0) { <i [style.flex]="v.household.mix.equity" style="background: var(--s1)"></i> }@if (v.household.mix.debt > 0) { <i [style.flex]="v.household.mix.debt" style="background: var(--muted)"></i> }@if (v.household.mix.alternate > 0) { <i [style.flex]="v.household.mix.alternate" style="background: var(--s4)"></i> }</div>
                <small>{{ mixText(v.household.mix) }}</small>
              </div>
            }
          </div>
        } @else { <p class="empty">Nothing is held yet, so there is no risk to place. <a class="txt" routerLink="/add">Add a holding</a> or <a class="txt" routerLink="/import">import a statement</a>.</p> }
      </section>

      <div class="notice"><app-icon name="info" [size]="18" /><div>
        <p>Goals belong to whoever made them, and a goal can be funded by any member's holdings once an admin maps them. Buckets are the household's.</p>
        @if (v.note) { <p>{{ plain(v.note) }}</p> }
      </div></div>
    } @else {
      <section class="panel">
        <span class="eyebrow">Family</span>
        <h2>{{ data.problem() ? "Couldn't load the household" : 'Working it out…' }}</h2>
        <p class="lead">{{ data.problem() ? data.problem() : 'Each person\u2019s share of what the household holds, and everyone together.' }}</p>
        @if (data.problem()) { <button class="btn line" (click)="data.load()">Try again</button> }
      </section>
    }
  </div>`,
  styles: [`
    .big-lead { font-size: 15px; color: var(--text); }
    .notice.inset p + p { margin-top: 8px; } .notice app-icon { flex: none; color: var(--muted); margin-top: 1px; } .notice p { font-size: 14px; }
    .err { margin-bottom: 12px; } .said { font-weight: 600; margin-bottom: 12px; color: var(--text-2); font-size: 14px; }
    .editor { margin-bottom: 14px; gap: 12px; } .editor h3 { font-size: 16px; font-weight: 600; } .helper { font-size: 13.5px; color: var(--muted); } .grow { flex: 1; }
    table.grid { font-variant-numeric: tabular-nums; }
    table.grid td.nm, table.grid th.nm { width: 100%; max-width: 0; }
    .name { display: flex; align-items: center; min-height: 44px; min-width: 0; text-align: left; font: inherit; color: inherit; width: 100%; }
    .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text-2); }
    button.name b { color: var(--accent); }
    tr.on > td { background: var(--glass-2); }
    .txt.sm { min-height: 36px; gap: 5px; font-size: 14px; white-space: nowrap; }
    .only-sm { display: none; }
    .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; } td.empty { padding: 16px 10px; }
    .risk { display: grid; gap: 14px; }
    .who { display: grid; gap: 6px; } .who .line { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; } .who .line b { font-weight: 600; } .who .line span { font-variant-numeric: tabular-nums; }
    .who small { font-size: 13.5px; color: var(--text-2); } .who.all { padding-top: 12px; border-top: 1px solid var(--line); }
    @media (max-width: 640px) {
      .panel-head { flex-wrap: wrap; } .panel-head .btn { width: 100%; }
      .only-sm { display: block; } td.nm { min-width: 140px; } td.nm small { max-width: 52vw; } td small.good, td small.bad { font-size: 14px; }
      .pair { grid-template-columns: 1fr; } .txt.sm { min-height: 44px; }
    }
  `],
})
export class FamilyComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private api = inject(Api);
  private router = inject(Router);
  money = money; pct = pct; some = some; plain = plain; RELATIONS = RELATIONS; ROLES = ROLES;

  view = computed<FamilyView | null>(() => this.data.more()?.family ?? null);
  /** People who hold something, largest first, for the risk bars. */
  withValue = computed<FamilyPerson[]>(() => (this.view()?.people ?? []).filter(p => p.value > 0).sort((a, b) => b.value - a.value));
  cols = computed(() => this.auth.isAdmin() ? 9 : 8);
  leadText = computed(() => {
    const h = this.view()?.household;
    if (!h) return '';
    const base = `${money(h.value)} across the household, ${money(h.equity_value)} of it in equity risk.`;
    if (h.day_change === null) return base;
    return `${base} Today: ${this.signed(h.day_change)}${h.day_change_pct !== null ? ' (' + this.plus(h.day_change_pct) + pct(h.day_change_pct, 2) + ')' : ''}.`;
  });

  /** 'add', or the owner being edited. */
  sheet = signal<string | null>(null);
  editing = computed<FamilyPerson | null>(() => { const s = this.sheet(); return s && s !== 'add' ? this.view()?.people.find(p => p.owner === s) ?? null : null; });
  f: Form = blank();
  sure = signal<string | null>(null);
  busy = signal(false);
  error = signal('');
  said = signal('');

  // ── words and figures ──
  plus = (v: number) => v > 0 ? '+' : '';
  signed = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + money(Math.abs(v));
  /** A yearly rate as the Nominal | Real toggle wants it. */
  rate = (v: number | null) => this.theme.real() ? realOf(v) : v;
  /** The line under a name: who they are to the household, and whether they ever sign in. */
  who(p: FamilyPerson): string {
    const parts = [p.self ? 'account holder' : RELATION_WORD[p.relation ?? ''] ?? (p.relation || '')];
    if (!p.login) parts.push('label only'); else if (!p.self) parts.push(ROLE_WORD[p.role]);
    return parts.filter(Boolean).join(', ');
  }
  mixText = (m: Mix) => `${pct(m.equity, 1)} equity · ${pct(m.debt, 1)} debt · ${pct(m.alternate, 1)} alternate`;
  /** The whole app shows only this person, like picking them from the name at the top. */
  see(p: FamilyPerson) { if (!this.auth.canSwitch()) return; this.auth.show(p.owner); void this.router.navigate(['/']); }

  // ── the add and edit sheet ──
  valid(): boolean {
    const name = this.f.name.trim();
    if (!name) return false;
    if (!this.editing() && this.f.login && !this.f.email.trim().includes('@')) return false;
    return true;
  }
  startAdd() { if (this.sheet() === 'add') { this.close(); return; } this.f = blank(); this.error.set(''); this.said.set(''); this.sure.set(null); this.sheet.set('add'); }
  startEdit(p: FamilyPerson) {
    if (this.sheet() === p.owner) { this.close(); return; }
    this.f = { name: p.name, relation: p.relation ?? 'other', login: p.login, email: p.owner, role: p.role };
    this.error.set(''); this.said.set(''); this.sure.set(null); this.sheet.set(p.owner);
  }
  close() { this.sheet.set(null); this.sure.set(null); this.error.set(''); }
  save() {
    if (!this.valid()) return;
    const name = this.f.name.trim(), e = this.editing();
    if (e) {
      const to: Record<string, unknown> = {};
      if (name !== e.name) to['name'] = name;
      if (this.f.relation !== (e.relation ?? 'other')) to['relation'] = this.f.relation;
      if (e.login && !e.self && this.f.role !== e.role) to['role'] = this.f.role;
      if (!Object.keys(to).length) { this.close(); return; }
      void this.act(() => this.api.patch(`/admin/users/${encodeURIComponent(e.owner)}`, to), `${name} saved.`, () => this.close());
      return;
    }
    const body: Record<string, unknown> = this.f.login
      ? { name, relation: this.f.relation, login: true, email: this.f.email.trim(), role: this.f.role }
      : { name, relation: this.f.relation, login: false };
    void this.act(() => this.api.post('/admin/users', body), this.f.login ? `${name} added. They can sign in with Google as ${this.f.email.trim()}.` : `${name} added as a label. Pick their name at the top to import or type their holdings.`, () => this.close());
  }
  /** Two taps: the first asks, the second removes. The server refuses while they still own holdings. */
  remove(p: FamilyPerson) {
    if (this.sure() !== p.owner) { this.sure.set(p.owner); return; }
    void this.act(() => this.api.del(`/admin/users/${encodeURIComponent(p.owner)}`), `${p.name} removed.`, () => { this.close(); if (this.auth.member()?.toLowerCase() === p.owner.toLowerCase()) this.auth.show(null); });
  }

  private async act(f: () => Promise<unknown>, said: string, then?: () => void) {
    this.error.set(''); this.said.set(''); this.busy.set(true);
    try { await f(); then?.(); this.said.set(said); this.data.saved(); }
    catch (e) { this.error.set(reason(e)); }
    finally { this.busy.set(false); }
  }

  @HostListener('document:keydown.escape') esc() { if (this.sheet()) this.close(); }
}
