import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { forget } from '../data/cache';
import { Data } from '../data/data';
import { Push } from '../data/push';
import { Feedback, GroupKey, Member, Report, User } from '../data/types';
import { GROUPS, clock, day, money, pct, plain, some, today } from '../data/words';

interface Backup { id: number; at: string; rows: number; bytes: number; }
/** A person on the allowlist: a Google login, or a name holdings are kept under. */
interface Person extends User { relation?: string | null; login?: boolean; }
/** What the typist has in the assumptions table; null means "use the default". */
interface Used { ret: number | null; vol: number | null; }
interface Overrides { segments?: Record<string, { return_pct: number; vol_pct: number }> | null; inflation_pct?: number | null; }

const RELATION: Record<string, string> = { self: 'Self', spouse: 'Spouse', child: 'Child', parent: 'Parent', other: 'Other' };
const KIND: Record<string, string> = { bug: 'Bug', idea: 'Idea', question: 'Question', other: 'Other' };

/** Things you set once: one line each with what it is set to now; a tap opens it, and each is saved on its own. */
@Component({
  selector: 'page-settings',
  standalone: true,
  imports: [FormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">

    @if (note()) { <p class="said" role="status">{{ note() }}</p> }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }

    @if (auth.canWrite()) {
      <!-- 1. the mix -->
      <details class="panel fold" id="set-plan">
        <summary><span><h2>Your plan for the mix</h2><small>{{ mixWord() }}</small></span></summary>
        <p class="lead">What share of your money each group should be. {{ who() }}</p>
        <form class="stack" (ngSubmit)="savePlan()">
          <div class="pair">@for (k of keys; track k) { <label class="field"><span>{{ groups[k].name }}, %</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" [name]="k" [ngModel]="plan()[k]" (ngModelChange)="part(k, $event)" /></label> }</div>
          <p class="helper" [class.err]="total() !== 100">{{ total() === 100 ? 'Adds up to 100%.' : 'Adds up to ' + total() + '%; it needs to be 100%.' }}</p>
          <div class="row2"><button class="btn main" [disabled]="total() !== 100">Save plan</button><button type="button" class="btn line" (click)="suggest()">Use the suggested mix</button></div></form></details>

      <!-- 2. tax -->
      <details class="panel fold" id="set-tax">
        <summary><span><h2>Tax slab and income</h2><small>{{ slab }}% slab{{ income ? ', other income ' + money(income) + ' a year' : '' }}</small></span></summary>
        <p class="lead">The Capital gains page works every estimate out at this slab. {{ whose() }}</p>
        <form class="stack" (ngSubmit)="saveTax()"><div class="pair">
          <label class="field"><span>Your slab</span><select class="in" name="slab" [(ngModel)]="slab">@for (s of slabs; track s) { <option [ngValue]="s">{{ s }}%</option> }</select></label>
          <label class="field"><span>Other income a year</span><input class="in" type="number" inputmode="numeric" min="0" name="inc" [(ngModel)]="income" /></label></div>
          <p class="helper">Income is used only to work out surcharge, which starts above ₹50 lakh.</p><div class="row2"><button class="btn main">Save tax details</button></div></form></details>

      <!-- 3. assumptions -->
      <details class="panel fold" id="set-assumptions">
        <summary><span><h2>Return and risk assumptions</h2><small>What every projection starts from</small></span></summary>
        @if (assumptions(); as a) {
          <p class="lead">{{ plain(a.note) }}</p>
          <form class="stack" (ngSubmit)="saveAssumptions()">
            <div class="table-wrap"><table class="grid">
              <thead><tr><th>Class</th><th class="r hide-sm">Default return</th><th class="r">Used return</th><th class="r hide-sm">Default swing</th><th class="r">Used swing</th></tr></thead>
              <tbody>@for (r of a.segments; track r.key) {
                <tr><td class="nm"><b>{{ r.label }}</b>@if (r.source === 'rate') { <small>from the holdings' rates, {{ pct(r.return_pct) }} in use</small> }</td>
                  <td class="r hide-sm">{{ pct(r.default_return_pct) }}</td>
                  <td class="r"><input class="in num" type="number" inputmode="decimal" step="0.1" min="-5" max="25" [name]="'r-' + r.key" [attr.aria-label]="r.label + ' return, % a year'" [ngModel]="used()[r.key]?.ret" (ngModelChange)="setUsed(r.key, 'ret', $event)" /><small class="only-sm">default {{ pct(r.default_return_pct) }}</small></td>
                  <td class="r hide-sm">{{ pct(r.default_vol_pct) }}</td>
                  <td class="r"><input class="in num" type="number" inputmode="decimal" step="0.1" min="0" max="60" [name]="'v-' + r.key" [attr.aria-label]="r.label + ' swing, % a year'" [ngModel]="used()[r.key]?.vol" (ngModelChange)="setUsed(r.key, 'vol', $event)" /><small class="only-sm">default {{ pct(r.default_vol_pct) }}</small></td></tr>
              }
                <tr><td class="nm"><b>Inflation</b><small>what a goal's cost grows by</small></td>
                  <td class="r hide-sm">{{ pct(a.inflation.default_pct) }}</td>
                  <td class="r"><input class="in num" type="number" inputmode="decimal" step="0.1" min="0" max="15" name="inflation" aria-label="Inflation, % a year" [(ngModel)]="inflation" /><small class="only-sm">default {{ pct(a.inflation.default_pct) }}</small></td>
                  <td class="r hide-sm">–</td><td class="r">–</td></tr>
              </tbody></table></div>
            <p class="helper">Return and swing are yearly, in percent: the swing is how far a year's return usually lands from the average. A row at its default is left out when you save, so a future change of ours reaches you.</p>
            <div class="row2"><button class="btn main">Save assumptions</button><button type="button" class="btn line" (click)="resetAssumptions()">Back to the defaults</button></div></form>
        } @else { <p class="lead">The figures every projection starts from. They load with the rest of your book.</p> }
      </details>

      <!-- 4. SIPs -->
      <details class="panel fold" id="set-sips">
        <summary><span><h2>SIPs</h2><small>Added and changed on their own page</small></span></summary>
        <p class="lead">SIPs are added, changed and stopped on their own page, which also shows the ones your statements already run.</p>
        <a class="btn line" routerLink="/sips">Open SIPs</a></details>

      <!-- 5. retirement -->
      <details class="panel fold" id="set-retire">
        <summary><span><h2>Retirement</h2><small>{{ retire['retire_age'] ? 'Stopping at ' + retire['retire_age'] : 'Not filled in yet' }}</small></span></summary>
        <p class="lead">Your age, when you stop and what you spend today: the plan is worked out from these and shown with your goals.</p>
        <form class="stack" (ngSubmit)="saveRetire()"><div class="pair">
          <label class="field"><span>Your age</span><input class="in" type="number" inputmode="numeric" name="ra" [(ngModel)]="retire['current_age']" required /></label><label class="field"><span>Retire at</span><input class="in" type="number" inputmode="numeric" name="rb" [(ngModel)]="retire['retire_age']" required /></label>
          <label class="field"><span>Plan until age</span><input class="in" type="number" inputmode="numeric" name="rc" [(ngModel)]="retire['life_expectancy']" required /></label><label class="field"><span>Spending a month, today</span><input class="in" type="number" inputmode="numeric" name="rd" [(ngModel)]="retire['monthly_expenses']" required /></label>
          <label class="field"><span>Investing a month</span><input class="in" type="number" inputmode="numeric" name="re" [(ngModel)]="retire['monthly_sip']" /></label></div>
          <div class="row2"><button class="btn main">Save retirement plan</button></div></form></details>

      <!-- 6. alerts -->
      <details class="panel fold" id="set-alerts">
        <summary><span><h2>Alerts</h2><small>{{ push.on() ? 'On for this phone' : 'Off on this device' }}{{ remind ? ', with morning reminders' : '' }}</small></span></summary>
        @if (!push.can) { <p class="lead">To get alerts, add this app to your phone's Home Screen and open it from there.</p> } @else if (!push.ready()) { <p class="lead">Alerts aren't set up on the server yet.</p> }
        @else { <p class="lead">A notification when one of your holdings moves sharply in a day.</p><button class="btn" [class.main]="!push.on()" [class.line]="push.on()" (click)="push.toggle()">{{ push.on() ? 'Turn off on this phone' : 'Turn on for this phone' }}</button>@if (push.problem()) { <p class="err" role="alert">{{ push.problem() }}</p> } }
        <form class="fill" (ngSubmit)="saveAlert()"><label class="field"><span>Move in a day, %</span><input class="in" type="number" inputmode="decimal" min="1" max="20" name="al" [(ngModel)]="alertDay" /></label><button class="btn line">Save</button></form>
        <label class="tick"><input type="checkbox" name="rem" [(ngModel)]="remind" (change)="saveAlert()" /> Remind me in the morning when something is due: entries, premiums, advance tax</label></details>
    }

    <!-- 7. prices -->
    <details class="panel fold" id="set-prices">
        <summary><span><h2>Prices</h2><small>Updated {{ clock(data.portfolio()?.prices?.last_refresh) }}{{ missing().length ? ', ' + some(missing().length, 'holding') + ' without a price' : '' }}</small></span></summary>
      <p class="lead">Last updated {{ clock(data.portfolio()?.prices?.last_refresh) }}.@if (missing().length) { No price for {{ missing().join(', ') }}; open it and add a ticker or a price. }</p>
      <div class="row2"><button class="btn line" [disabled]="data.busy()" (click)="data.prices(true)">{{ data.busy() ? 'Updating…' : 'Update prices now' }}</button></div>
      <a class="txt" routerLink="/own">Bank balances, property, insurance and loans are typed, not priced</a></details>

    <!-- 8. reports -->
    <details class="panel fold" id="set-reports">
        <summary><span><h2>Excel reports</h2><small>{{ some(reports().length, 'spreadsheet') }} for your records or your accountant</small></span></summary>
      <p class="lead">Each is a spreadsheet of what the app holds, for your records or your accountant.</p>
      <label class="field yr"><span>Tax year</span><select class="in" name="fy" [ngModel]="fy || years()[0]" (ngModelChange)="fy = $event">@for (y of years(); track y) { <option [value]="y">{{ y.slice(2) }}</option> }</select></label>
      <div class="rows">@for (r of reports(); track r.key) { <button (click)="report(r)"><span class="l"><b>{{ r.title }}</b><small>{{ r.description }}</small></span><span class="get">Download</span></button> }</div></details>

    @if (auth.isAdmin()) {
      <!-- 9. people -->
      <details class="panel fold" id="set-people">
        <summary><span><h2>People</h2><small>{{ some(people().length, 'person', 'people') }} on the list</small></span></summary>
        <p class="lead">Who can open the book and what each can do, and the names holdings are kept under. <a class="txt in-line" routerLink="/family">Who owns what is on the Family page</a></p>
        <div class="rows">@for (u of people(); track u.email) { <div><span class="l"><b>{{ u.name || u.email }}</b><small>{{ sub(u) }}</small></span>@if (u.email !== auth.user()?.email) { <button class="txt" (click)="removePerson(u)">{{ sure() === u.email ? 'Yes, remove' : 'Remove' }}</button> }</div> }</div>
        <form class="stack add" (ngSubmit)="addPerson()">
          <div class="pair">
            <label class="field"><span>Name</span><input class="in" type="text" name="pn" autocomplete="off" [(ngModel)]="person.name" [required]="!person.login" /></label>
            <label class="field"><span>Relation to you</span><select class="in" name="prl" [(ngModel)]="person.relation"><option value="">Not said</option>@for (k of relationKeys; track k) { <option [value]="k">{{ relations[k] }}</option> }</select></label></div>
          <label class="tick"><input type="checkbox" name="pl" [(ngModel)]="person.login" /> They can sign in with Google</label>
          @if (person.login) {
            <div class="pair">
              <label class="field"><span>Google email</span><input class="in" type="email" name="pe" [(ngModel)]="person.email" required /></label>
              <label class="field"><span>They can</span><select class="in" name="pr" [(ngModel)]="person.role"><option value="user">See and change only their own</option><option value="guest">See everyone's, change nothing</option><option value="admin">See and change everything</option></select></label></div>
          } @else { <p class="helper">A name only: holdings can be kept under it, and nobody can sign in as it. Choose the name at the top of any page to add entries under it.</p> }
          <div class="row2"><button class="btn main">{{ person.login ? 'Add member' : 'Add name' }}</button></div></form></details>

      <!-- 10. feedback -->
      <details class="panel fold" id="set-feedback">
        <summary><span><h2>Feedback inbox</h2><small>{{ unread() ? unread() + ' unread' : feedback().length ? 'All read' : 'Nothing yet' }}</small></span></summary>
        <p class="lead">What people sent from the Help page. Nothing from a holding comes with it: only the words, the page and the browser.</p>
        @if (feedback().length) {
          <div class="rows">@for (f of feedback(); track f.id) {
            <div [class.unread]="!f.read_at"><button class="l open" (click)="shown.set(shown() === f.id ? null : f.id)" [attr.aria-expanded]="shown() === f.id"><b>{{ first(f.message) }}</b><small>{{ meta(f) }}</small>@if (shown() === f.id) { <span class="msg">{{ f.message }}@if (f.ua) { <small>{{ f.ua }}</small> }</span> }</button>
              @if (!f.read_at) { <button class="txt" (click)="markRead(f)">Mark read</button> }</div>
          }</div>
        } @else { <p class="empty">Nothing yet.</p> }
      </details>

      <!-- 11. backups -->
      <details class="panel fold" id="set-backups">
        <summary><span><h2>Backups</h2><small>{{ backups().length ? 'Last one ' + clock(backups()[0].at) : 'One is kept every day' }}</small></span></summary>
        <p class="lead">One is kept every day for two weeks, then one a month for a year.</p>
        <div class="row2"><button class="btn line" (click)="download()">Download a copy</button><label class="btn line">Restore from a file<input class="sr" type="file" accept=".gz" (change)="fromFile($event)" /></label></div>
        @if (file()) { <div class="inset ask"><p>Replace everything in the app with <b>{{ file()!.name }}</b>? Today's data is backed up first.</p><div class="row2"><button class="btn bad" (click)="restore({ file: file()!.data })">Replace everything</button><button class="btn line" (click)="file.set(null)">Cancel</button></div></div> }
        <div class="rows">@for (b of backups(); track b.id) { <div><span class="l"><b>{{ clock(b.at) }}</b><small>{{ some(b.rows, 'record') }}</small></span><button class="txt" (click)="sure() === 'b' + b.id ? restore({ id: b.id }) : sure.set('b' + b.id)">{{ sure() === 'b' + b.id ? 'Yes, go back to this' : 'Go back to this' }}</button></div> }</div></details>
    }

    <!-- 12. where the data lives -->
    <details class="panel fold" id="set-data">
        <summary><span><h2>Your data and this device</h2><small>Where it lives, and signing out</small></span></summary>
      <p class="lead">The book is one SQLite file on the server this app runs from; nothing is sent anywhere else. Sign-in is Google, and only the emails an admin has added here can open it. A user sees only their own holdings, a guest sees everyone's and changes nothing, and an admin sees and changes everything. A backup is taken every day and kept for two weeks, then one a month for a year{{ auth.isAdmin() ? '; you can download one above' : '; an admin can download one' }}.</p>
      <p class="lead">This phone keeps a copy of the figures in its browser storage so the app opens at once; that copy is cleared when you sign out.</p>
      <div class="row2"><button class="btn line" (click)="clearDevice()">Clear this device's copy</button><button class="btn line" (click)="auth.signOut()">Sign out</button></div>
      <button class="txt" (click)="sure() === 'all' ? everywhere() : sure.set('all')">{{ sure() === 'all' ? 'Yes, sign out on every device' : 'Lost a phone? Sign out on every device' }}</button></details>
  </div>`,
  styles: [`
    .page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; }
    .page.stack { gap: 10px; } .panel { scroll-margin-top: calc(var(--topbar) + 12px); }
    .said { background: var(--glass-2); border: 1px solid var(--line); color: var(--text); font-weight: 600; border-radius: var(--radius-sm); padding: 12px 16px; font-size: 14px; }
    .page > .err { padding: 0 4px; font-size: 14px; }
    .lead + .stack, .lead + .fill, .helper + .row2 { margin-top: 2px; }
    .helper { font-size: 14px; color: var(--text-2); margin: 0; } .helper.err { color: var(--bad); }
    .lead .in-line { display: inline; min-height: 0; font-size: inherit; }
    .fill { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: end; margin-top: 14px; } .fill .btn { min-height: 46px; }
    .tick { font-size: 14px; }
    .get { color: var(--accent); font-weight: 600; flex: none; } .yr { max-width: 200px; margin-bottom: 4px; }
    label.btn { position: relative; } label.btn:focus-within { outline: 3px solid var(--accent); outline-offset: 3px; }
    .ask { padding: 12px 14px; margin: 12px 0; font-size: 14px; } .ask p { margin-bottom: 10px; }
    .rows .l b { font-weight: 600; } .rows .l small { color: var(--muted); font-size: 13.5px; } .rows > button { font: inherit; color: inherit; text-align: left; }
    .rows .open { display: block; text-align: left; font: inherit; color: inherit; flex: 1; min-width: 0; padding: 0; } .unread .l b { font-weight: 700; }
    .rows .msg { display: block; margin-top: 8px; font-size: 14px; color: var(--text-2); white-space: pre-wrap; overflow-wrap: anywhere; } .rows .msg small { display: block; margin-top: 6px; font-size: 13px; color: var(--muted); overflow-wrap: anywhere; }
    .empty { padding: 12px 0; color: var(--text-2); font-size: 14px; }
    .add { margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--line); } .add .helper { margin-top: -6px; }
    table.grid td.nm { width: 100%; max-width: 0; } table.grid td.nm small { font-size: 13.5px; color: var(--muted); white-space: normal; }
    table.grid td { vertical-align: top; } table.grid td.r { padding-top: 8px; padding-bottom: 8px; }
    table.grid .in.num { width: 92px; min-height: 44px; padding: 0 10px; font-size: 15px; text-align: right; font-variant-numeric: tabular-nums; }
    .only-sm { display: none; }
    .txt { padding: 0; }
    @media (max-width: 640px) {
      .only-sm { display: block; font-size: 13px; color: var(--muted); margin-top: 4px; text-align: right; }
      table.grid .in.num { width: 84px; } table.grid td.nm { min-width: 120px; }
      .panel-head { flex-wrap: wrap; } .pair .in { min-width: 0; width: 100%; }
    }
  `],
})
export class SettingsComponent {
  /** From a link: which panel to open and scroll to (plan, tax, assumptions, retire, alerts, people, feedback, backups, data). */
  open = input<string>();
  data = inject(Data);
  auth = inject(AuthService);
  push = inject(Push);
  private api = inject(Api);
  groups = GROUPS; keys = Object.keys(GROUPS) as GroupKey[]; slabs = [0, 5, 10, 15, 20, 25, 30];
  money = money; clock = clock; some = some; day = day; pct = pct; plain = plain;
  roles: Record<string, string> = { admin: 'Changes everything', user: 'Only their own', guest: "Sees everyone's" };
  relations = RELATION; relationKeys = Object.keys(RELATION);
  note = signal('');
  error = signal('');
  sure = signal('');
  missing = computed(() => this.data.portfolio()?.totals.missing_prices ?? []);
  who = computed(() => this.auth.canSwitch() ? (this.auth.member() ? `This is ${this.auth.showing()}'s plan.` : "This is the family's plan. To set one person's, choose their name at the top of any page first.") : '');

  whose = computed(() => !this.auth.canSwitch() ? '' : this.auth.member() ? `These are ${this.auth.showing()}'s. ` : "Used for everyone who hasn't set their own; to set one person's, choose their name at the top of any page first. ");

  private async act(f: () => Promise<unknown>, said = '') {
    this.error.set(''); this.note.set(''); this.sure.set('');
    try { await f(); this.note.set(said); if (said) scrollTo({ top: 0, behavior: 'smooth' }); } catch (e) { this.error.set(reason(e)); scrollTo({ top: 0, behavior: 'smooth' }); }
  }

  everywhere() { return this.act(() => this.auth.signOutEverywhere()); }
  /** Drops the figures this browser kept, then ends the session, which is what the figures were for. */
  clearDevice() { forget(); this.auth.signOut('Cleared this device'); }

  plan = signal<Record<string, number | null>>({});
  total = computed(() => Math.round(Object.values(this.plan()).reduce<number>((s, v) => s + (+(v ?? 0) || 0), 0) * 10) / 10);
  /** The three largest shares of the saved mix, for the folded line. */
  mixWord = computed(() => { const m = Object.entries(this.data.settings().groupTargets ?? {}).filter(([, v]) => +(v ?? 0) > 0).sort((a, b) => +(b[1] ?? 0) - +(a[1] ?? 0)); return m.length ? m.slice(0, 3).map(([k, v]) => `${GROUPS[k as GroupKey]?.name ?? k} ${v}%`).join(', ') + (m.length > 3 ? ` and ${m.length - 3} more` : '') : 'Not set; the suggested mix is used'; });
  part(k: string, v: number | null) { this.plan.update(p => ({ ...p, [k]: v })); }
  suggest() { this.plan.set({ ...(this.data.overview()?.targets.suggested.mix ?? {}) }); }
  savePlan() { return this.act(() => this.data.saveSetting('groupTargets', this.plan()), 'Plan saved.'); }

  slab = 30;
  income: number | null = null;
  saveTax() { return this.act(async () => { await this.api.put('/settings/annualIncome', { value: this.income }); await this.data.saveSetting('taxSlabRate', this.slab); }, 'Tax details saved.'); }

  // ── assumptions: the server's table, and what the typist has changed in it ──
  assumptions = computed(() => this.data.more()?.assumptions ?? null);
  used = signal<Record<string, Used>>({});
  inflation: number | null = null;
  setUsed(key: string, f: keyof Used, v: number | null) { this.used.update(u => ({ ...u, [key]: { ...(u[key] ?? { ret: null, vol: null }), [f]: v } })); }
  /** Only rows that differ from the default go to the server; an empty set is sent as null, which clears every override. */
  saveAssumptions() {
    const a = this.assumptions(); if (!a) return;
    const segments: Record<string, { return_pct: number; vol_pct: number }> = {};
    for (const r of a.segments) {
      const u = this.used()[r.key], ret = +(u?.ret ?? r.default_return_pct), vol = +(u?.vol ?? r.default_vol_pct);
      if (ret !== r.default_return_pct || vol !== r.default_vol_pct) segments[r.key] = { return_pct: ret, vol_pct: vol };
    }
    const inf = +(this.inflation ?? a.inflation.default_pct);
    const value: Overrides = {};
    if (Object.keys(segments).length) value.segments = segments;
    if (inf !== a.inflation.default_pct) value.inflation_pct = inf;
    return this.act(() => this.data.saveSetting('assumptions', Object.keys(value).length ? value : null), 'Assumptions saved. Every projection now uses them.');
  }
  resetAssumptions() { return this.act(() => this.data.saveSetting('assumptions', null), 'Back to the defaults.'); }

  retire: Record<string, number | null> = { life_expectancy: 85 };
  saveRetire() { return this.act(() => this.data.saveSetting('retirementPlan', this.retire), 'Retirement plan saved.'); }

  alertDay = 5; remind = false;
  saveAlert() { return this.act(() => this.data.saveSetting('marketAlerts', { enabled: true, push: true, week: 10, ...this.data.settings().marketAlerts, day: this.alertDay, digest: this.remind }), 'Alerts saved.'); }

  reports = computed(() => this.data.more()?.reports.reports ?? []);
  years = computed(() => this.data.more()?.reports.years ?? []);
  fy = '';
  report(r: Report) { return this.act(() => this.api.file(`/reports/${r.key}/export.xlsx`, `${r.title} ${today()}.xlsx`, r.filters.includes('fy') ? { fy: this.fy || this.years()[0] } : {})); }

  // ── people: logins and label-only names ──
  people = signal<Person[]>([]);
  person: { name: string; relation: string; email: string; role: string; login: boolean } = { name: '', relation: '', email: '', role: 'user', login: true };
  /** The line under a name: who they are, what they can do, and how they sign in; or that they never do. */
  sub(u: Person) {
    const rel = RELATION[u.relation ?? ''] ?? '';
    return (u.login === false ? ['label only', rel] : [rel, this.roles[u.role], u.email]).filter(Boolean).join(' · ');
  }
  loadPeople() { return this.act(async () => { this.people.set((await this.api.get<{ users: Person[] }>('/admin/users')).users); this.auth.members.set((await this.api.get<{ members: Member[] }>('/portfolios')).members); }); }
  addPerson() {
    const p = this.person, body = { name: p.name.trim() || undefined, relation: p.relation || null, login: p.login, ...(p.login ? { email: p.email, role: p.role } : {}) };
    const said = p.login ? `${p.email} can now sign in with Google.` : `${p.name.trim()} is on the list. Choose the name at the top of any page to add holdings under it.`;
    return this.act(async () => { await this.api.post('/admin/users', body); this.person = { name: '', relation: '', email: '', role: 'user', login: true }; await this.loadPeople(); }, said);
  }
  removePerson(u: Person) {
    if (this.sure() !== u.email) { this.sure.set(u.email); return; }
    const said = u.login === false ? `${u.name || u.email} is off the list.` : `${u.name || u.email} can't sign in any more.`;
    void this.act(async () => { await this.api.del(`/admin/users/${encodeURIComponent(u.email)}`); await this.loadPeople(); }, said);
  }

  // ── feedback inbox ──
  feedback = signal<Feedback[]>([]);
  unread = computed(() => this.feedback().filter(f => !f.read_at).length);
  shown = signal<number | null>(null);
  first = (m: string) => (m.trim().split('\n')[0] ?? '').slice(0, 140);
  meta = (f: Feedback) => [KIND[f.kind] ?? f.kind, f.name, clock(f.created_at), f.page].filter(Boolean).join(' · ');
  loadFeedback() { return this.act(async () => this.feedback.set((await this.api.get<{ items: Feedback[] }>('/feedback')).items)); }
  markRead(f: Feedback) { return this.act(async () => { const r = await this.api.post<{ id: number; read_at: string | null }>(`/feedback/${f.id}/read`); this.feedback.update(l => l.map(x => x.id === f.id ? { ...x, read_at: r.read_at ?? new Date().toISOString() } : x)); }); }

  backups = signal<Backup[]>([]);
  file = signal<{ name: string; data: string } | null>(null);
  loadBackups() { return this.act(async () => this.backups.set(await this.api.get<Backup[]>('/backups'))); }
  download() { return this.act(() => this.api.file('/backups/now/file', `investments-${today()}.json.gz`)); }
  fromFile(e: Event) { const f = (e.target as HTMLInputElement).files?.[0]; if (!f) return; const r = new FileReader(); r.onload = () => this.file.set({ name: f.name, data: String(r.result).split(',')[1] ?? '' }); r.readAsDataURL(f); }
  restore(what: { id?: number; file?: string }) { return this.act(async () => { await this.api.post('/backups/restore', what); this.file.set(null); await this.data.load(); await this.loadBackups(); }, 'Restored. The data from before is kept as the newest backup.'); }

  private filled = '';
  private filledA = '';
  constructor() {
    effect(() => {
      const s = this.data.settings(), o = this.data.overview();
      const now = JSON.stringify([s.groupTargets, s.taxSlabRate, s.annualIncome, s.marketAlerts, s.retirementPlan, o?.targets.suggested.mix]);
      if (now === this.filled) return;      // fresh prices must not wipe what is being typed
      this.filled = now;
      untracked(() => {
        this.plan.set({ ...(s.groupTargets ?? o?.targets.suggested.mix ?? {}) });
        this.slab = s.taxSlabRate ?? 30; this.income = s.annualIncome ?? null; this.alertDay = +(s.marketAlerts?.['day'] ?? 5); this.remind = !!s.marketAlerts?.['digest'];
        this.retire = { life_expectancy: 85, ...(s.retirementPlan ?? {}) };
      });
    });
    // The assumptions table: a row's input starts at the saved override, else at what the server uses; a row fed by
    // the holdings' own rates starts at the default, because the figure typed here only applies when there are none.
    effect(() => {
      const a = this.assumptions(), o = this.data.settings()['assumptions'] as Overrides | null | undefined;
      const now = JSON.stringify([a, o]);
      if (!a || now === this.filledA) return;
      this.filledA = now;
      untracked(() => {
        const u: Record<string, Used> = {};
        for (const r of a.segments) {
          const ov = o?.segments?.[r.key];
          u[r.key] = { ret: ov?.return_pct ?? (r.source === 'rate' ? r.default_return_pct : r.return_pct), vol: ov?.vol_pct ?? (r.source === 'rate' ? r.default_vol_pct : r.vol_pct) };
        }
        this.used.set(u);
        this.inflation = o?.inflation_pct ?? a.inflation.pct;
      });
    });
    // Each line says how things stand, so what it needs is loaded on arrival.
    if (this.auth.canWrite()) void this.push.load();
    if (this.auth.isAdmin()) { void this.loadPeople(); void this.loadFeedback(); void this.loadBackups(); }
    effect(() => {
      const o = this.open();
      if (o) setTimeout(() => { const p = document.getElementById('set-' + o) as HTMLDetailsElement | null; if (p) { p.open = true; p.scrollIntoView({ block: 'start', behavior: 'smooth' }); } }, 80);
    });
  }
}
