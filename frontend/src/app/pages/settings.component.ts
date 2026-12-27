import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Push } from '../data/push';
import { GroupKey, Member, User } from '../data/types';
import { GROUPS, clock, day, money, some, today } from '../data/words';

interface Report { key: string; title: string; description: string; filters: string[]; }
interface Backup { id: number; at: string; rows: number; bytes: number; }
interface Sip { id: number; name: string; amount: number; day_of_month: number | null; frequency: string; instrument_id: number | null; active: number; }

/** Things you set once: opened one at a time, saved one at a time. */
@Component({
  selector: 'page-settings',
  standalone: true,
  imports: [FormsModule, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <h1>Settings</h1>
    @if (note()) { <p class="note" role="status">{{ note() }}</p> }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }

    @if (auth.canWrite()) {
      <details name="set" [open]="open() === 'plan'"><summary>Your plan for the mix</summary>
        <form class="stack" (ngSubmit)="savePlan()"><p>What share of your money each group should be. {{ who() }}</p>
          <div class="pair">@for (k of keys; track k) { <label class="field"><span>{{ groups[k].name }}, %</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" [name]="k" [ngModel]="plan()[k]" (ngModelChange)="part(k, $event)" /></label> }</div>
          <p [class.err]="total() !== 100">{{ total() === 100 ? 'Adds up to 100%.' : 'Adds up to ' + total() + '%; it needs to be 100%.' }}</p>
          <div class="row2"><button class="btn main" [disabled]="total() !== 100">Save plan</button><button type="button" class="btn line" (click)="suggest()">Use the suggested mix</button></div></form></details>

      <details name="set" [open]="open() === 'tax'"><summary>Tax slab and income</summary>
        <form class="stack" (ngSubmit)="saveTax()"><div class="pair">
          <label class="field"><span>Your slab</span><select class="in" name="slab" [(ngModel)]="slab">@for (s of slabs; track s) { <option [ngValue]="s">{{ s }}%</option> }</select></label>
          <label class="field"><span>Other income a year</span><input class="in" type="number" inputmode="numeric" min="0" name="inc" [(ngModel)]="income" /></label></div>
          <p>{{ whose() }}Income is used only to work out surcharge, which starts above ₹50 lakh.</p><div class="row2"><button class="btn main">Save tax details</button></div></form></details>

      <details name="set" (toggle)="$any($event.target).open && loadSips()"><summary>Regular investments</summary>
        <p>The app asks you to confirm these each month. It also notices ones you make every month without setting them here.</p>
        <div class="rows">@for (s of sips(); track s.id) { <div><span class="l"><b>{{ s.name }}</b><small>{{ s.frequency === 'monthly' ? 'Day ' + s.day_of_month + ' of each month' : s.frequency }}</small></span><span class="r"><b>{{ money(s.amount) }}</b><button class="txt" (click)="stopSip(s)">{{ sure() === 'sip' + s.id ? 'Yes, stop it' : 'Stop' }}</button></span></div> }</div>
        <form class="stack" (ngSubmit)="addSip()"><label class="field"><span>Fund or account</span><select class="in" name="si" [(ngModel)]="sip.instrument_id" required><option [ngValue]="null" disabled>Choose</option>@for (p of funds(); track p.id) { <option [ngValue]="p.id">{{ p.name }}</option> }</select></label>
          <div class="pair"><label class="field"><span>Rupees</span><input class="in" type="number" inputmode="numeric" min="1" name="sa" [(ngModel)]="sip.amount" required /></label><label class="field"><span>Day of the month</span><input class="in" type="number" inputmode="numeric" min="1" max="31" name="sd" [(ngModel)]="sip.day_of_month" required /></label></div>
          <div class="row2"><button class="btn main">Add it</button></div></form></details>

      <details name="set" [open]="open() === 'retire'"><summary>Retirement</summary>
        <form class="stack" (ngSubmit)="saveRetire()"><div class="pair">
          <label class="field"><span>Your age</span><input class="in" type="number" inputmode="numeric" name="ra" [(ngModel)]="retire['current_age']" required /></label><label class="field"><span>Retire at</span><input class="in" type="number" inputmode="numeric" name="rb" [(ngModel)]="retire['retire_age']" required /></label>
          <label class="field"><span>Plan until age</span><input class="in" type="number" inputmode="numeric" name="rc" [(ngModel)]="retire['life_expectancy']" required /></label><label class="field"><span>Spending a month, today</span><input class="in" type="number" inputmode="numeric" name="rd" [(ngModel)]="retire['monthly_expenses']" required /></label>
          <label class="field"><span>Investing a month</span><input class="in" type="number" inputmode="numeric" name="re" [(ngModel)]="retire['monthly_sip']" /></label></div>
          <p>It then appears with your goals in Review.</p><div class="row2"><button class="btn main">Save retirement plan</button></div></form></details>

      <details name="set" (toggle)="$any($event.target).open && push.load()"><summary>Alerts</summary>
        @if (!push.can) { <p>To get alerts, add this app to your phone's Home Screen and open it from there.</p> } @else if (!push.ready()) { <p>Alerts aren't set up on the server yet.</p> }
        @else { <p>A notification when one of your holdings moves sharply in a day.</p><button class="btn" [class.main]="!push.on()" (click)="push.toggle()">{{ push.on() ? 'Turn off on this phone' : 'Turn on for this phone' }}</button>@if (push.problem()) { <p class="err" role="alert">{{ push.problem() }}</p> } }
        <form class="fill" (ngSubmit)="saveAlert()"><label class="field"><span>Move in a day, %</span><input class="in" type="number" inputmode="decimal" min="1" max="20" name="al" [(ngModel)]="alertDay" /></label><button class="btn">Save</button></form>
        <label class="tick"><input type="checkbox" name="rem" [(ngModel)]="remind" (change)="saveAlert()" /> Remind me in the morning when something is due: entries, premiums, advance tax</label></details>
    }

    <details name="set"><summary>Prices</summary>
      <p>Last updated {{ clock(data.portfolio()?.prices?.last_refresh) }}.@if (missing().length) { No price for {{ missing().join(', ') }}; open it and add a ticker or a price. }</p>
      <button class="btn" [disabled]="data.busy()" (click)="data.prices(true)">{{ data.busy() ? 'Updating…' : 'Update prices now' }}</button></details>

    <details name="set" (toggle)="$any($event.target).open && loadReports()"><summary>Excel reports</summary>
      <label class="field yr"><span>Tax year</span><select class="in" name="fy" [(ngModel)]="fy">@for (y of years(); track y) { <option [value]="y">{{ y.slice(2) }}</option> }</select></label>
      <div class="rows">@for (r of reports(); track r.key) { <button (click)="report(r)"><span class="l"><b>{{ r.title }}</b><small>{{ r.description }}</small></span><span class="get">Download</span></button> }</div></details>

    @if (auth.isAdmin()) {
      <details name="set" (toggle)="$any($event.target).open && loadPeople()"><summary>Family members</summary>
        <div class="rows">@for (u of people(); track u.email) { <div><span class="l"><b>{{ u.name || u.email }}</b><small>{{ roles[u.role] }}{{ u.name ? ', ' + u.email : '' }}</small></span>@if (u.email !== auth.user()?.email) { <button class="txt" (click)="removePerson(u)">{{ sure() === u.email ? 'Yes, remove' : 'Remove' }}</button> }</div> }</div>
        <form class="stack" (ngSubmit)="addPerson()"><label class="field"><span>Google email</span><input class="in" type="email" name="pe" [(ngModel)]="person.email" required /></label><label class="field"><span>They can</span><select class="in" name="pr" [(ngModel)]="person.role"><option value="user">See and change only their own</option><option value="guest">See everyone's, change nothing</option><option value="admin">See and change everything</option></select></label><div class="row2"><button class="btn main">Add member</button></div></form></details>

      <details name="set" (toggle)="$any($event.target).open && loadBackups()"><summary>Backups</summary>
        <p>One is kept every day for two weeks, then one a month for a year.</p>
        <div class="row2"><button class="btn" (click)="download()">Download a copy</button><label class="btn line">Restore from a file<input class="sr" type="file" accept=".gz" (change)="fromFile($event)" /></label></div>
        @if (file()) { <div class="sheet"><p>Replace everything in the app with <b>{{ file()!.name }}</b>? Today's data is backed up first.</p><div class="row2"><button class="btn bad" (click)="restore({ file: file()!.data })">Replace everything</button><button class="btn line" (click)="file.set(null)">Cancel</button></div></div> }
        <div class="rows">@for (b of backups(); track b.id) { <div><span class="l"><b>{{ clock(b.at) }}</b><small>{{ some(b.rows, 'record') }}</small></span><button class="txt" (click)="sure() === 'b' + b.id ? restore({ id: b.id }) : sure.set('b' + b.id)">{{ sure() === 'b' + b.id ? 'Yes, go back to this' : 'Go back to this' }}</button></div> }</div></details>
    }
    <a class="txt out" routerLink="/own">Bank balances, property, insurance and loans</a>
    <button class="btn line out" (click)="auth.signOut()">Sign out</button>
    <button class="txt out" (click)="sure() === 'all' ? everywhere() : sure.set('all')">{{ sure() === 'all' ? 'Yes, sign out on every device' : 'Lost a phone? Sign out on every device' }}</button>
  </div>`,
  styles: [`
    .page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 8px 0 12px; } .note { background: var(--raised); color: var(--text); font-weight: 600; border-radius: 12px; padding: 12px 16px; margin-bottom: 8px; }
    details { border-bottom: 1px solid var(--line); } summary { min-height: 52px !important; color: var(--text) !important; justify-content: space-between; } summary::after { content: ''; width: 8px; height: 8px; border: solid var(--act); border-width: 0 2px 2px 0; transform: rotate(45deg); margin: -4px 6px 0; transition: transform .15s; } details[open] summary::after { transform: rotate(-135deg); margin-top: 4px; }
    details > *:not(summary) { margin-bottom: 18px; } .fill { display: grid; grid-template-columns: 1fr auto; gap: 10px; align-items: end; margin-top: 16px; } .fill .btn { min-height: 46px; } .get { color: var(--act); font-weight: 600; flex: none; } .r .txt { justify-content: flex-end; width: 100%; } .yr { max-width: 200px; } .out { margin-top: 22px; display: flex; } label.btn { position: relative; } label.btn:focus-within { outline: 3px solid var(--act); outline-offset: 3px; }
  `],
})
export class SettingsComponent {
  /** From a link: which part to open. */
  open = input<string>();
  data = inject(Data);
  auth = inject(AuthService);
  push = inject(Push);
  private api = inject(Api);
  groups = GROUPS; keys = Object.keys(GROUPS) as GroupKey[]; slabs = [0, 5, 10, 15, 20, 25, 30];
  money = money; clock = clock; some = some; day = day;
  roles: Record<string, string> = { admin: 'Changes everything', user: 'Only their own', guest: "Sees everyone's" };
  note = signal('');
  error = signal('');
  sure = signal('');
  missing = computed(() => this.data.portfolio()?.totals.missing_prices ?? []);
  who = computed(() => this.auth.canSwitch() ? (this.auth.member() ? `This is ${this.auth.showing()}'s plan.` : "This is the family's plan. To set one person's, choose their name on Home first.") : '');

  whose = computed(() => !this.auth.canSwitch() ? '' : this.auth.member() ? `These are ${this.auth.showing()}'s. ` : "Used for everyone who hasn't set their own; to set one person's, choose their name on Home first. ");

  private async act(f: () => Promise<unknown>, said = '') {
    this.error.set(''); this.note.set(''); this.sure.set('');
    try { await f(); this.note.set(said); if (said) scrollTo({ top: 0, behavior: 'smooth' }); } catch (e) { this.error.set(reason(e)); scrollTo({ top: 0, behavior: 'smooth' }); }
  }

  everywhere() { return this.act(() => this.auth.signOutEverywhere()); }

  plan = signal<Record<string, number | null>>({});
  total = computed(() => Math.round(Object.values(this.plan()).reduce<number>((s, v) => s + (+(v ?? 0) || 0), 0) * 10) / 10);
  part(k: string, v: number | null) { this.plan.update(p => ({ ...p, [k]: v })); }
  suggest() { this.plan.set({ ...(this.data.overview()?.targets.suggested.mix ?? {}) }); }
  savePlan() { return this.act(() => this.data.saveSetting('groupTargets', this.plan()), 'Plan saved.'); }

  slab = 30;
  income: number | null = null;
  saveTax() { return this.act(async () => { await this.api.put('/settings/annualIncome', { value: this.income }); await this.data.saveSetting('taxSlabRate', this.slab); }, 'Tax details saved.'); }

  retire: Record<string, number | null> = { life_expectancy: 85 };
  saveRetire() { return this.act(() => this.data.saveSetting('retirementPlan', this.retire), 'Retirement plan saved.'); }

  alertDay = 5; remind = false;
  saveAlert() { return this.act(() => this.data.saveSetting('marketAlerts', { enabled: true, push: true, week: 10, ...this.data.settings().marketAlerts, day: this.alertDay, digest: this.remind }), 'Alerts saved.'); }

  sips = signal<Sip[]>([]);
  sip = { instrument_id: null as number | null, amount: null as number | null, day_of_month: 5 };
  funds = computed(() => this.data.positions().filter(p => p.id > 0 && ['mutual_fund', 'epf', 'nps'].includes(p.asset_class)));
  async loadSips() { const r = await this.api.get<{ sips?: Sip[]; plans?: Sip[] } | Sip[]>('/sips').catch(() => []); const l = Array.isArray(r) ? r : r.sips ?? r.plans ?? []; this.sips.set(l.filter(s => s.active)); }
  addSip() { return this.act(async () => { await this.api.post('/sips', { ...this.sip, frequency: 'monthly', start_date: today(), active: 1 }); this.sip = { instrument_id: null, amount: null, day_of_month: 5 }; await this.loadSips(); await this.data.load(); }, 'Added. The app will ask you to confirm it each month.'); }
  stopSip(s: Sip) { if (this.sure() !== 'sip' + s.id) { this.sure.set('sip' + s.id); return; } void this.act(async () => { await this.api.del(`/sips/${s.id}`); await this.loadSips(); await this.data.load(); }, `${s.name} stopped.`); }

  reports = signal<Report[]>([]);
  years = signal<string[]>([]);
  fy = '';
  async loadReports() { if (this.reports().length) return; await this.act(async () => { const r = await this.api.get<{ reports: Report[]; years: string[] }>('/reports'); this.reports.set(r.reports); this.years.set(r.years); this.fy = r.years[0]; }); }
  report(r: Report) { return this.act(() => this.api.file(`/reports/${r.key}/export.xlsx`, `${r.title} ${today()}.xlsx`, r.filters.includes('fy') ? { fy: this.fy } : {})); }

  people = signal<User[]>([]);
  person: { email: string; role: string } = { email: '', role: 'user' };
  loadPeople() { return this.act(async () => { this.people.set((await this.api.get<{ users: User[] }>('/admin/users')).users); this.auth.members.set((await this.api.get<{ members: Member[] }>('/portfolios')).members); }); }
  addPerson() { const e = this.person.email; return this.act(async () => { await this.api.post('/admin/users', this.person); this.person = { email: '', role: 'user' }; await this.loadPeople(); }, `${e} can now sign in with Google.`); }
  removePerson(u: User) { if (this.sure() !== u.email) { this.sure.set(u.email); return; } void this.act(async () => { await this.api.del(`/admin/users/${encodeURIComponent(u.email)}`); await this.loadPeople(); }, `${u.name || u.email} can't sign in any more.`); }

  backups = signal<Backup[]>([]);
  file = signal<{ name: string; data: string } | null>(null);
  loadBackups() { return this.act(async () => this.backups.set(await this.api.get<Backup[]>('/backups'))); }
  download() { return this.act(() => this.api.file('/backups/now/file', `investments-${today()}.json.gz`)); }
  fromFile(e: Event) { const f = (e.target as HTMLInputElement).files?.[0]; if (!f) return; const r = new FileReader(); r.onload = () => this.file.set({ name: f.name, data: String(r.result).split(',')[1] ?? '' }); r.readAsDataURL(f); }
  restore(what: { id?: number; file?: string }) { return this.act(async () => { await this.api.post('/backups/restore', what); this.file.set(null); await this.data.load(); await this.loadBackups(); }, 'Restored. The data from before is kept as the newest backup.'); }

  private filled = '';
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
  }
}
