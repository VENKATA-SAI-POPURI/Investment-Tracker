import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Asset, Frequency, PolicyStatus, PolicyType } from '../data/types';
import { day, money, plain, some, today } from '../data/words';
import { IconComponent } from '../parts/icon.component';

/** The five kinds of policy, in the words the page uses. */
const TYPES: { key: PolicyType; word: string }[] = [
  { key: 'health', word: 'Health' }, { key: 'term', word: 'Term life' }, { key: 'life', word: 'Life (endowment/ULIP)' }, { key: 'vehicle', word: 'Vehicle' }, { key: 'other', word: 'Other' },
];
const FREQ: { key: Frequency; word: string }[] = [{ key: 'monthly', word: 'Monthly' }, { key: 'quarterly', word: 'Quarterly' }, { key: 'half-yearly', word: 'Half-yearly' }, { key: 'yearly', word: 'Yearly' }];
const STATUS: { key: PolicyStatus; word: string }[] = [{ key: 'active', word: 'Active' }, { key: 'lapsed', word: 'Lapsed' }, { key: 'matured', word: 'Matured' }];
const word = <K extends string>(list: { key: K; word: string }[], k: K | null | undefined, fallback = '') => list.find(x => x.key === k)?.word ?? fallback;

interface Form {
  id?: number; type: PolicyType; insurer: string; name: string; policy_no: string; covers: string; nominee: string; cover: number | null;
  premium: number | null; frequency: Frequency; due_date: string | null; ends: string | null; status: PolicyStatus; value: number | null;
}
type Due = Asset & { days_left: number };

/** Every policy in one place: what each covers, what it costs a year and which premiums are coming due. Protection, not
 *  an investment: only a surrender value, when a policy has one, counts in net worth. */
@Component({
  selector: 'page-insurance',
  standalone: true,
  imports: [FormsModule, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    @if (view(); as v) {
      <!-- the figures -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Insurance</span><h2>Every policy in one place</h2></div>
          @if (auth.canWrite()) { <button class="btn main" (click)="edit(null)" [attr.aria-expanded]="!!f()"><app-icon name="plus" [size]="16" /> Add a policy</button> }
        </div>
        <p class="lead">What each policy covers, what it costs a year, and which premiums are coming due. Policies are protection, not investments: cover and premiums never touch your returns; only a surrender value, when a policy has one, counts in net worth.</p>
        <div class="tiles">
          <div class="tile"><span class="label">Life cover</span><span class="value">{{ money(v.life_cover) }}</span><span class="sub">term and life, active</span></div>
          <div class="tile"><span class="label">Health cover</span><span class="value">{{ money(v.health_cover) }}</span><span class="sub">active health plans</span></div>
          <div class="tile"><span class="label">Premiums a year</span><span class="value">{{ money(v.premiums_year) }}</span><span class="sub">across active policies</span></div>
          <div class="tile"><span class="label">Active policies</span><span class="value">{{ v.active }} of {{ v.total }}</span><span class="sub">{{ v.total - v.active > 0 ? some(v.total - v.active, 'policy', 'policies') + ' lapsed or matured' : 'every policy is active' }}</span></div>
        </div>
      </section>

      <!-- the form -->
      @if (f(); as x) {
        <form class="sheet stack" (ngSubmit)="save()" aria-label="Policy">
          <div><span class="eyebrow">{{ x.id ? 'Edit policy' : 'New policy' }}</span></div>
          <div class="pick" role="group" aria-label="Type of policy">@for (t of types; track t.key) { <button type="button" [class.on]="x.type === t.key" [attr.aria-pressed]="x.type === t.key" (click)="x.type = t.key">{{ t.word }}</button> }</div>
          <div class="pair">
            <label class="field"><span>Insurer</span><input class="in" name="insurer" [(ngModel)]="x.insurer" placeholder="HDFC Ergo" /></label>
            <label class="field"><span>Plan name</span><input class="in" name="name" [(ngModel)]="x.name" required [placeholder]="x.type === 'vehicle' ? 'Comprehensive car' : x.type === 'health' ? 'Family floater' : 'Term plan'" /></label>
            <label class="field"><span>Policy number</span><input class="in" name="policy_no" [(ngModel)]="x.policy_no" /></label>
            <label class="field"><span>Covers</span><input class="in" name="covers" [(ngModel)]="x.covers" [placeholder]="x.type === 'vehicle' ? 'KA-01-AB-1234' : 'You, spouse, 1 child'" /></label>
            @if (x.type === 'term' || x.type === 'life') { <label class="field"><span>Nominee</span><input class="in" name="nominee" [(ngModel)]="x.nominee" placeholder="Spouse" /></label> }
            <label class="field"><span>Cover (sum assured)</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="cover" [(ngModel)]="x.cover" /></label>
            <label class="field"><span>Premium</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="premium" [(ngModel)]="x.premium" /></label>
            <label class="field"><span>Paid</span><select class="in" name="frequency" [(ngModel)]="x.frequency">@for (q of freqs; track q.key) { <option [value]="q.key">{{ q.word }}</option> }</select></label>
            <label class="field"><span>Next premium due</span><input class="in" type="date" name="due_date" [(ngModel)]="x.due_date" /></label>
            @if (x.type === 'term' || x.type === 'life' || x.type === 'vehicle') { <label class="field"><span>Cover until</span><input class="in" type="date" name="ends" [(ngModel)]="x.ends" /></label> }
            <label class="field"><span>Status</span><select class="in" name="status" [(ngModel)]="x.status">@for (s of statuses; track s.key) { <option [value]="s.key">{{ s.word }}</option> }</select></label>
            @if (x.type === 'life' || x.type === 'other') { <label class="field"><span>Surrender value</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="value" [(ngModel)]="x.value" placeholder="0" /></label> }
          </div>
          @if (x.type === 'life' || x.type === 'other') { <p class="help">Counts in net worth; leave 0 for a pure term or health plan.</p> }
          @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
          <div class="row2"><button class="btn main" [disabled]="busy()">Save</button><button type="button" class="btn line" (click)="f.set(null)">Cancel</button>@if (x.id) { <button type="button" class="btn bad" (click)="remove()" [disabled]="busy()">{{ sure() ? 'Yes, delete it' : 'Delete' }}</button> }</div>
        </form>
      }

      <!-- premiums due -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Premiums due in the next 60 days</span><h2>{{ v.due.length ? some(v.due.length, 'premium') : 'Nothing due' }}</h2></div></div>
        @if (paidError()) { <p class="err" role="alert">{{ paidError() }}</p> }
        <div class="rows">
          @for (d of v.due; track d.id) {
            <div>
              <span class="l"><b>{{ title(d) }}</b><small>{{ d.type_label }}{{ d.policy_no ? ' · ' + d.policy_no : '' }}</small></span>
              <span class="r"><b>{{ money(d.premium) }}</b><small [class.bad]="d.days_left < 0">{{ when(d) }}</small></span>
              @if (auth.canWrite()) { <button type="button" class="btn sm line" (click)="paid(d)" [disabled]="paying() === d.id">{{ paying() === d.id ? 'Saving' : 'Mark paid' }}</button> }
            </div>
          } @empty { <p class="empty">Nothing due in the next 60 days.</p> }
        </div>
      </section>

      <!-- every policy -->
      @if (v.policies.length) {
        <section class="panel">
          <div class="panel-head"><div><span class="eyebrow">All policies</span><h2>{{ some(v.policies.length, 'policy', 'policies') }}</h2></div></div>
          <div class="table-wrap"><table class="grid">
            <thead><tr><th>Policy</th><th class="r hide-sm">Cover</th><th class="r">Premium</th><th class="r hide-sm">A year</th><th class="hide-sm">Next due</th><th>Status</th>@if (auth.canWrite()) { <th><span class="sr">Edit</span></th> }</tr></thead>
            <tbody>
              @for (p of v.policies; track p.id) {
                <tr [class.dim]="p.status !== 'active'">
                  <td><b>{{ title(p) }}</b><small>{{ about(p) }}<span class="sm-only">{{ fold(p) }}</span></small></td>
                  <td class="r hide-sm">{{ p.cover ? money(p.cover) : '–' }}</td>
                  <td class="r">{{ p.premium ? money(p.premium) : '–' }}@if (p.premium) { <small>{{ freq(p.frequency) }}</small> }</td>
                  <td class="r hide-sm">{{ p.premium_year ? money(p.premium_year) : '–' }}</td>
                  <td class="hide-sm">{{ p.due_date ? day(p.due_date) : '–' }}</td>
                  <td><b [class.good]="p.status === 'active'" [class.muted]="p.status !== 'active'">{{ status(p.status) }}</b>@if (p.ends) { <small>to {{ day(p.ends) }}</small> }</td>
                  @if (auth.canWrite()) { <td class="r"><button type="button" class="txt" (click)="edit(p)">Edit</button></td> }
                </tr>
              }
            </tbody>
          </table></div>
          <p class="note">{{ plain(v.note) }}</p>
        </section>
      } @else {
        <section class="panel empty-state"><span class="eyebrow">All policies</span><h2>No policies yet</h2>
          <p>Add each health, term, life and vehicle policy the family holds. The page then adds up the cover you have, what it costs a year, and reminds you when a premium is due.</p>
          @if (auth.canWrite()) { <button class="btn main" (click)="edit(null)">Add a policy</button> }</section>
      }
    }
  </div>`,
  styles: [`
    .page { max-width: calc(880px + 2 * var(--pad)); margin: 0 auto; }
    .rows .l { flex: 1 1 50%; } .rows .r { margin-left: auto; } .rows .btn { flex: none; }
    .empty { padding: 12px 0; color: var(--text-2); font-size: 14px; }
    .empty-state { display: grid; gap: 14px; justify-items: start; max-width: 560px; } .empty-state p { font-size: 15px; }
    .help { font-size: 13.5px; color: var(--text-2); margin-top: -6px; }
    .muted { color: var(--muted); } tr.dim td { color: var(--text-2); }
    .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
    .sm-only { display: none; }
    @media (max-width: 640px) { .sm-only { display: inline; } .rows > * { flex-wrap: wrap; } .rows .l { flex-basis: 100%; } .rows .r { margin-left: 0; flex: 1; text-align: left; } }
  `],
})
export class InsuranceComponent {
  private api = inject(Api);
  private data = inject(Data);
  auth = inject(AuthService);
  money = money; plain = plain; day = day; some = some;
  types = TYPES; freqs = FREQ; statuses = STATUS;
  view = computed(() => this.data.more()?.insurance ?? null);
  f = signal<Form | null>(null);
  sure = signal(false);
  busy = signal(false);
  error = signal('');
  paying = signal<number | null>(null);
  paidError = signal('');

  /** 'Insurer · Plan', or the plan alone when no insurer is named. */
  title(a: Asset) { return a.insurer ? `${a.insurer} · ${a.name}` : a.name; }
  /** The sub-line: type, policy number, what it covers and the nominee, each only when it is there. */
  about(a: Asset) { return [a.type_label, a.policy_no, a.covers ? `covers ${a.covers}` : '', a.nominee ? `nominee ${a.nominee}` : ''].filter(Boolean).join(' · '); }
  /** On a phone the cover and next due columns are hidden, so they fold into the name cell. */
  fold(a: Asset) { const bits = [a.cover ? `cover ${money(a.cover)}` : '', a.due_date ? `due ${day(a.due_date)}` : '']; return bits.filter(Boolean).map(b => ' · ' + b).join(''); }
  when(d: Due) { return d.days_left < 0 ? `${some(-d.days_left, 'day')} overdue` : d.days_left === 0 ? 'Due today' : `Due ${day(d.due_date)} · ${some(d.days_left, 'day')}`; }
  freq(k: Frequency | null) { return word(FREQ, k, 'Yearly'); }
  status(k: PolicyStatus | null) { return word(STATUS, k, 'Active'); }

  edit(a: Asset | null) {
    this.sure.set(false); this.error.set('');
    this.f.set(a
      ? { id: a.id, type: a.type ?? 'other', insurer: a.insurer ?? '', name: a.name, policy_no: a.policy_no ?? '', covers: a.covers ?? '', nominee: a.nominee ?? '', cover: a.cover, premium: a.premium,
          frequency: a.frequency ?? 'yearly', due_date: a.due_date, ends: a.ends, status: a.status ?? 'active', value: a.saved_value || null }
      : { type: 'health', insurer: '', name: '', policy_no: '', covers: '', nominee: '', cover: null, premium: null, frequency: 'yearly', due_date: null, ends: null, status: 'active', value: null });
    setTimeout(() => document.querySelector('form.sheet')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }));
  }
  async save() {
    const { id, ...x } = this.f()!;
    const text = (s: string) => s.trim() || null;
    const life = x.type === 'term' || x.type === 'life';
    const b = {
      kind: 'insurance', type: x.type, insurer: text(x.insurer), name: x.name.trim(), policy_no: text(x.policy_no), covers: text(x.covers), nominee: life ? text(x.nominee) : null,
      cover: x.cover, premium: x.premium, frequency: x.frequency, due_date: x.due_date || null, ends: x.type === 'health' || x.type === 'other' ? null : x.ends || null, status: x.status,
      value: x.type === 'life' || x.type === 'other' ? x.value ?? 0 : 0, as_of: today(),
    };
    this.busy.set(true); this.error.set('');
    try { if (id) await this.api.put(`/assets/${id}`, b); else await this.api.post('/assets', b); this.f.set(null); this.data.saved(); }
    catch (e) { this.error.set(reason(e)); }
    finally { this.busy.set(false); }
  }
  async remove() {
    if (!this.sure()) { this.sure.set(true); return; }
    this.busy.set(true);
    try { await this.api.del(`/assets/${this.f()!.id}`); this.f.set(null); this.data.saved(); } catch (e) { this.error.set(reason(e)); } finally { this.busy.set(false); }
  }
  async paid(d: Due) {
    this.paying.set(d.id); this.paidError.set('');
    try { await this.api.post(`/assets/${d.id}/paid`); this.data.saved(); } catch (e) { this.paidError.set(reason(e)); } finally { this.paying.set(null); }
  }
}
