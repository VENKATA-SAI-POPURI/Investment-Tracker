import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Draft, Expected } from '../data/types';
import { day, did, hidden, money, num, plain, some } from '../data/words';
import { EntryFormComponent } from '../parts/entry-form.component';
import { IconComponent } from '../parts/icon.component';

interface Read { locked?: boolean; wrong?: boolean; kind: string; label: string; new: number; lines: { text: string; value: string; fresh: boolean }[]; questions: { id: string; text: string; action: string }[]; notes: string[]; }
const WHY: Record<string, string> = { sip: 'Investment', epf: 'EPF contribution', emi: 'EMI', interest: 'Interest', maturity: 'Matures', dividend: 'Dividend', split: 'Bonus or split' };
/** A server note that asks the user to look, not just to know. */
const CHECK = ['differ', "don't add up", 'not in this statement', 'zero'];
/** Where each statement comes from. */
const LINKS = {
  cams: 'https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement',
  kfin: 'https://mfs.kfintech.com/investor/General/ConsolidatedAccountStatement',
  epfo: 'https://passbook.epfindia.gov.in/MemberPassBook/login',
  kite: 'https://console.zerodha.com/reports/tradebook',
  lenden: 'https://www.lendenclub.com/',
  nsdl: 'https://nsdlcas.nsdl.com/',
};

/** Import: hand over a statement, say yes to what was expected, or type what happened. */
@Component({
  selector: 'page-add',
  standalone: true,
  imports: [FormsModule, RouterLink, EntryFormComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">

    @if (auth.canSwitch() && !auth.member() && auth.members().length > 1) { <div class="notice"><app-icon name="info" [size]="18" /><span>This goes to your own portfolio. To add for someone else, pick their name at the top first.</span></div> }
    @if (done()) { <div class="notice good" role="status"><app-icon name="check" [size]="18" /><span><b>Done.</b> {{ done() }} <a class="txt" routerLink="/">See it on the Dashboard</a></span></div> }

    <!-- a statement -->
    <section class="panel">
      <div class="panel-head"><div><span class="eyebrow">Import</span><h2>Drop any statement</h2></div></div>
      <div class="inset drop" [class.over]="over()" (dragover)="$event.preventDefault(); over.set(true)" (dragleave)="over.set(false)" (drop)="dropped($event)">
        @if (reading()) {
          <p class="reading" role="status"><app-icon name="refresh" [size]="20" class="spin" />{{ reading() }}</p>
        } @else if (read(); as r) {
          @if (r.locked) {
            <form class="stack" (ngSubmit)="look()">
              <div class="panel-head"><div><span class="eyebrow">Locked</span><h2><app-icon name="lock" [size]="18" /> This PDF has a password</h2></div></div>
              <p>{{ r.wrong ? "That password didn't open it. " : '' }}It is usually your PAN in capitals, or the one you set when asking for the statement. The password is used once and not kept.</p>
              <label class="field"><span>Password</span><input class="in" type="password" name="pw" [(ngModel)]="password" autocomplete="off" required /></label>
              <div class="row2"><button class="btn main">Open it</button><button type="button" class="btn line" (click)="reset()">Cancel</button></div>
            </form>
          } @else {
            <div class="panel-head"><div><span class="eyebrow">{{ r.label }}</span><h2>{{ r.new ? some(r.new, 'new entry', 'new entries') : 'Nothing new' }}</h2></div></div>
            @if (!r.new && !r.questions.length) { <p class="lead">Everything in it is already in the app.</p> }
            @else { <p class="lead">What would be added. Nothing is written until you press Add.</p> }
            @if (r.lines.length) {
              <div class="table-wrap">
                <table class="grid preview">
                  <thead><tr><th>Holding</th><th>What</th><th>New?</th></tr></thead>
                  <tbody>
                    @for (l of all() ? r.lines : r.lines.slice(0, 5); track $index) {
                      <tr><td class="who">{{ l.text }}</td><td class="what">{{ plain(l.value) }}</td><td class="new">@if (l.fresh) { <span class="chip accent">new holding</span> } @else { <small>{{ was(r) }}</small> }</td></tr>
                    }
                  </tbody>
                </table>
              </div>
              @if (r.lines.length > 5 && !all()) { <button class="txt" (click)="all.set(true)">Show {{ r.lines.length - 5 }} more</button> }
            }
            @if (r.questions.length) {
              <div class="asks">
                <p class="lead">Zerodha and the app disagree on these. Tick the ones to take from Zerodha.</p>
                @for (q of r.questions; track q.id) { <label class="tick"><input type="checkbox" [checked]="yes().has(q.id)" (change)="flip(q.id)" /><span>{{ plain(q.text) }}. {{ q.action }}?</span></label> }
              </div>
            }
            @for (n of r.notes; track $index) {
              <div class="notice" [class.warn]="check(n)"><app-icon [name]="check(n) ? 'alert' : 'info'" [size]="18" /><span>@if (check(n)) { <b>Check: </b> }{{ plain(n) }}</span></div>
            }
            <div class="row2">
              @if (auth.canWrite() && (r.new || yes().size)) { <button class="btn main" (click)="save()">Add {{ some(r.new || yes().size, 'entry', 'entries') }}</button> }
              <button class="btn line" (click)="reset()">{{ r.new ? 'Cancel' : 'Close' }}</button>
            </div>
          }
        } @else {
          <div class="empty">
            <app-icon name="import" [size]="28" />
            <h3>Choose a file or drop it here</h3>
            <p>PDF, XLSX or CSV. A password, if there is one, is asked for next.</p>
            @if (auth.canWrite()) { <label class="btn main">Choose file<input class="sr" type="file" multiple accept=".pdf,.xlsx,.csv" (change)="chosen($event)" /></label> }
          </div>
        }
        @if (error()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><span><b>Not added.</b> {{ error() }}</span></div> }
      </div>
      <p class="lead under">Mutual fund CAS, EPF passbook, Zerodha tradebook, LenDen report or the app's own template. One kind at a time; the app works out which.</p>
    </section>

    <!-- what was expected -->
    @if (ready().length) {
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Expected</span><h2>Did these happen?</h2></div></div>
        <p class="lead">Untick anything that did not. Change an amount if it was different.</p>
        <div class="rows">
          @for (e of ready(); track e.id) {
            <div><label class="tick grow"><input type="checkbox" [checked]="!off().has(e.id)" (change)="toggle(e.id)" /><span class="l"><b>{{ e.name }}{{ whose(e.owner) }}</b><small>{{ about(e) }}</small></span></label>
              @if (e.choices; as c) {
                @if (c.length > 1) { <select class="in kind" [attr.aria-label]="'What ' + e.name + ' did'" [ngModel]="types()[e.id] ?? e.type" (ngModelChange)="choose(e.id, $event)">@for (x of c; track x.type) { <option [value]="x.type">{{ x.text }}</option> }</select> }
                @else { <b class="only">{{ c[0].text }}</b> }
              } @else {
                <input class="in amt" type="number" inputmode="decimal" step="any" [attr.aria-label]="(e.amount_fc ? 'Dollars for ' : 'Rupees for ') + e.name" [ngModel]="amounts()[e.id] === undefined ? e.amount_fc ?? e.amount : amounts()[e.id]" (ngModelChange)="amend(e.id, $event)" />
              }</div>
          }
        </div>
        @if (auth.canWrite()) {
          <div class="row2 go"><button class="btn main" [disabled]="busy() || !picked().length || unsure()" (click)="confirm()">{{ picked().length === ready().length ? 'Yes, all of them' : 'Yes, ' + some(picked().length, 'entry', 'entries') }}</button>
            @if (off().size) { <button class="btn line" [disabled]="busy()" (click)="skip()">{{ some(off().size, 'entry', 'entries') }} didn't happen</button> }</div>
        }
        @if (unsure()) { <p class="note">An amount is empty. Type it, or untick that row.</p> }
      </section>
    }

    <!-- typed -->
    <section class="panel" id="typed">
      <div class="panel-head"><div><span class="eyebrow">By hand</span><h2>Or type it</h2></div></div>
      @if (draft(); as d) {
        @if (d.choices?.length) { <p class="lead">Which one do you mean?</p><div class="pick">@for (c of d.choices; track c.id) { <button (click)="settle(c)">{{ c.name }}</button> }</div> }
        @else if (d.missing?.length || form()) { <div class="inset sheet"><entry-form [draft]="d" (closed)="closeForm($event)" /></div> }
        @else {
          <div class="inset sheet stack"><p class="read"><b>{{ did($any(d)) }} {{ d.quantity ? num(d.quantity, 3) + ' ' : '' }}{{ d.name }}</b><br />{{ money(d.amount) }}{{ d.amount_fc ? ' ($' + (hidden() ? '••••' : num(d.amount_fc)) + ')' : '' }} on {{ day(d.date) }}</p>
            <div class="row2">@if (auth.canWrite()) { <button class="btn main" [disabled]="busy()" (click)="keep(d)">Save entry</button> }<button class="btn line" (click)="form.set(true)">Change something</button></div></div>
        }
      } @else {
        <p class="lead">One line, the way you would say it. The app reads the date, the name, the units and the amount.</p>
        <form class="say" (ngSubmit)="parse()"><label class="sr" for="say">What happened</label><input id="say" class="in" name="t" [(ngModel)]="text" placeholder="bought 10 Infosys at 1500" autocomplete="off" enterkeyhint="go" /><button class="btn" [disabled]="busy() || !auth.canWrite()">Read it</button></form>
        @if (auth.canWrite()) { <button class="txt" (click)="draft.set(blank); form.set(true)">Fill in a form instead</button> }
      }
      @if (oops()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><span><b>Not saved.</b> {{ oops() }}</span></div> }
    </section>

    @if (coming().length) {
      <section class="panel">
        <details><summary>Expected in the next month</summary>
          <div class="rows">@for (e of coming(); track e.id) { <div><span class="l"><b>{{ e.name }}{{ whose(e.owner) }}</b><small>{{ about(e) }}{{ e.wait ? '. ' + e.wait : '' }}</small></span><span class="r"><b>{{ money(e.amount) }}</b></span></div> }</div>
          <p class="note">The app asks about these when their day comes.</p>
        </details>
      </section>
    }

    <!-- where to get each statement -->
    <div class="cols-2">
      <section class="panel">
        <span class="eyebrow">Mutual fund CAS</span><h2>Every mutual fund you own, from one PDF.</h2>
        <details><summary>Where to get it</summary>
          <ol class="steps">
            <li>Ask CAMS or KFintech to email you a consolidated account statement. Either one covers every fund house.<br /><a [href]="links.cams" target="_blank" rel="noopener">CAMS <app-icon name="external" [size]="14" /></a><a [href]="links.kfin" target="_blank" rel="noopener">KFintech <app-icon name="external" [size]="14" /></a></li>
            <li>Choose the detailed statement, not the summary. The summary carries closing units only, so a fund would come in as a single opening entry.</li>
            <li>Set the period to since inception. A CAS replaces a fund's history rather than adding to it.</li>
            <li>Under folio listing, include zero-balance folios. Without them a fund you have fully exited stays open in the app at its last known units.</li>
            <li>The password is usually your PAN in capitals, or the one you typed when asking for it.</li>
          </ol>
        </details>
      </section>

      <section class="panel">
        <span class="eyebrow">EPF passbook</span><h2>One PDF per financial year, from the EPFO portal.</h2>
        <details><summary>Where to get it</summary>
          <ol class="steps">
            <li>Sign in with your UAN.<br /><a [href]="links.epfo" target="_blank" rel="noopener">passbook.epfindia.gov.in <app-icon name="external" [size]="14" /></a></li>
            <li>Pick the member ID, then download the passbook for one financial year as a PDF.</li>
            <li>Drop several years at once; they add up. The same year twice is refused, not counted twice.</li>
            <li>The passbook shows the pension share (EPS) separately. The app keeps it out of the EPF balance, so the balance here is the employee and employer shares only.</li>
          </ol>
        </details>
      </section>

      <section class="panel">
        <span class="eyebrow">Zerodha tradebook</span><h2>Every buy and sell, from Console.</h2>
        <details><summary>Where to get it</summary>
          <ol class="steps">
            <li>In Console, open Reports, then Tradebook.<br /><a [href]="links.kite" target="_blank" rel="noopener">console.zerodha.com <app-icon name="external" [size]="14" /></a></li>
            <li>Pick the equity segment and the full period from your first trade. A tradebook is a period export; trades outside the dates are left out.</li>
            <li>Export it as XLSX and drop it here.</li>
            <li>Amounts are units times price, without brokerage or charges.</li>
          </ol>
        </details>
      </section>

      <section class="panel">
        <span class="eyebrow">LenDen report</span><h2>Loans, repayments and closures from one spreadsheet.</h2>
        <details><summary>Where to get it</summary>
          <ol class="steps">
            <li>In your LenDen Club account, download the order report or the investment report as XLSX.<br /><a [href]="links.lenden" target="_blank" rel="noopener">lendenclub.com <app-icon name="external" [size]="14" /></a></li>
            <li>Either report works, and both can be dropped together.</li>
            <li>New loans, repayments received, and loans closed or defaulted are listed before anything is added.</li>
          </ol>
        </details>
      </section>

      <section class="panel">
        <span class="eyebrow">NPS</span><h2>Comes in with your NSDL CAS; nothing extra to download.</h2>
        <details><summary>Where to get it</summary>
          <ol class="steps">
            <li>Ask NSDL for a consolidated account statement. It lists your NPS schemes alongside demat holdings.<br /><a [href]="links.nsdl" target="_blank" rel="noopener">nsdlcas.nsdl.com <app-icon name="external" [size]="14" /></a></li>
            <li>Drop the PDF here like any CAS. The password is usually your PAN in capitals.</li>
            <li>The app adds the scheme the first time and updates its NAV each time after. Demat shares in the statement are compared with the app, not written.</li>
          </ol>
        </details>
      </section>

      <section class="panel">
        <span class="eyebrow">Everything else by hand</span><h2>EPF, PPF, an FD, the flat, gold, any fund or stock.</h2>
        <p class="lead">Type one line above, or use the form. Bank balances, property, insurance and loans live under Assets &amp; loans.</p>
        <div class="row2"><button class="btn line" (click)="toTyped()"><app-icon name="edit" [size]="16" />Type one line</button><a class="btn line" routerLink="/assets">Assets &amp; loans</a></div>
      </section>

      <section class="panel">
        <span class="eyebrow">The app's template</span><h2>A spreadsheet for what no statement covers.</h2>
        <p class="lead">Columns: date, type, asset_class, name, symbol, quantity, amount, amount_usd, market, category, notes. BUY and SELL need units in quantity; type is BUY, SELL or DIVIDEND.</p>
        <div class="row2"><button class="btn line" [disabled]="busy()" (click)="template()"><app-icon name="download" [size]="16" />Download the template</button></div>
        @if (tplOops()) { <div class="notice bad" role="alert"><app-icon name="alert" [size]="18" /><span><b>No file.</b> {{ tplOops() }}</span></div> }
      </section>
    </div>

    <!-- honesty about storage -->
    <section class="panel">
      <span class="eyebrow">Privacy</span><h2>Where your data lives</h2>
      <p class="lead">A statement is read on the server and only the entries it contains are kept, in the app's own database. The file and its password are not stored. Sign-in is through Google, so the app never holds a password of yours.{{ auth.role() === 'admin' ? ' Backups are yours to take under Settings.' : ' The admin can take a backup of everything under Settings.' }}</p>
      @if (auth.role() === 'admin') { <a class="btn line" routerLink="/settings"><app-icon name="shield" [size]="16" />Backups in Settings</a> }
    </section>
  </div>`,
  styles: [`
    .drop { border: 1.5px dashed var(--line-2); padding: 18px; display: grid; gap: 12px; transition: border-color .15s, background .15s; }
    .drop.over { border-color: var(--accent); background: var(--accent-soft); }
    .drop .panel-head { margin-bottom: 0; } .drop h2 { display: flex; align-items: center; gap: 8px; }
    .drop label.btn { position: relative; } .drop label.btn:focus-within { outline: 3px solid var(--accent); outline-offset: 3px; }
    .under { margin: 12px 0 0; }
    .empty { display: grid; justify-items: center; text-align: center; gap: 8px; padding: 14px 0; color: var(--muted); }
    .empty h3 { color: var(--text); } .empty p { max-width: 40ch; } .empty .btn { margin-top: 6px; }
    .reading { display: flex; align-items: center; gap: 10px; min-height: 44px; font-weight: 600; color: var(--text); }
    .spin { animation: turn 1.1s linear infinite; } @keyframes turn { to { transform: rotate(360deg); } }
    .preview td.who { font-weight: 600; } .preview td.what { font-variant-numeric: tabular-nums; } .preview td.new { white-space: nowrap; }
    .asks { display: grid; gap: 2px; } .asks .lead { margin-bottom: 4px; }
    .grow { flex: 1; min-width: 0; } .amt { width: 112px; flex: none; text-align: right; font-weight: 600; padding: 0 10px; } .kind { width: 148px; flex: none; font-weight: 600; } .only { flex: none; } .go { margin-top: 14px; }
    .say { display: grid; grid-template-columns: 1fr auto; gap: 10px; } .read { color: var(--text); }
    .sheet { box-shadow: none; }
    .cols-2 .panel > h2 { margin-bottom: 8px; } .cols-2 .panel > .eyebrow { margin-bottom: 4px; } .cols-2 .panel > .lead { margin-bottom: 10px; }
    .steps { margin: 0; padding: 0 0 6px 20px; display: grid; gap: 8px; font-size: 14px; color: var(--text-2); line-height: 1.5; }
    .steps a { display: inline-flex; align-items: center; gap: 5px; min-height: 44px; margin-right: 14px; color: var(--accent); font-weight: 600; }
    .panel > .lead:last-of-type { margin-bottom: 10px; }
    input[type=number] { appearance: textfield; } input::-webkit-inner-spin-button { appearance: none; }
    @media (max-width: 640px) {
      .preview thead { display: none; }
      .preview tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 12px; padding: 8px 0; border-bottom: 1px solid var(--line); }
      .preview tr:last-child { border-bottom: 0; }
      .preview td { padding: 1px 0; border: 0; }
      .preview td.what { font-size: 14px; color: var(--text-2); } .preview td.new { grid-column: 2; grid-row: 1 / 3; align-self: center; }
      .preview tbody tr:hover td { background: none; }
      .say { grid-template-columns: 1fr; }
    }
  `],
})
export class AddComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  some = some; day = day; money = money; num = num; plain = plain; did = did; hidden = hidden;
  links = LINKS;
  blank: Partial<Draft> = {};

  busy = signal(false);
  done = signal('');
  private say(t: string) { this.done.set(t); scrollTo({ top: 0, behavior: 'smooth' }); }

  // ── a statement ──
  over = signal(false);
  reading = signal('');
  read = signal<Read | null>(null);
  all = signal(false);
  yes = signal(new Set<string>());
  error = signal('');
  password = '';
  private files: { name: string; file_data: string }[] = [];

  /** Emptied once read, so the same file can be chosen again. */
  chosen(e: Event) { const i = e.target as HTMLInputElement; void this.take([...i.files ?? []]); i.value = ''; }
  dropped(e: DragEvent) { e.preventDefault(); this.over.set(false); if (!this.auth.canWrite()) return; void this.take([...e.dataTransfer?.files ?? []]); }
  private async take(list: File[]) {
    if (!list.length) return;
    this.reset();
    this.files = await Promise.all(list.map(f => new Promise<{ name: string; file_data: string }>((ok, no) => {
      const r = new FileReader();
      r.onload = () => ok({ name: f.name, file_data: String(r.result).split(',')[1] ?? '' });
      r.onerror = () => no(r.error);
      r.readAsDataURL(f);
    })));
    await this.look();
  }
  async look() {
    this.reading.set('Reading it…'); this.error.set('');
    try { this.read.set(await this.api.post<Read>('/smart/statement', { files: this.files, password: this.password })); } catch (e) { this.read.set(null); this.error.set(reason(e)); } finally { this.reading.set(''); }
  }
  async save() {
    this.reading.set('Adding…'); this.error.set('');
    try {
      const r = await this.api.post<{ saved: number; replaced?: number; problems: string[] }>('/smart/statement/save', { files: this.files, password: this.password, accept: [...this.yes()] });
      this.reset();
      if (r.problems.length) this.error.set('Not added: ' + r.problems.join('; '));
      this.say(`Added ${some(r.saved, 'entry', 'entries')}.`);
      void this.data.load().then(() => this.data.prices(true));
    } catch (e) { this.error.set(reason(e)); } finally { this.reading.set(''); }
  }
  flip(id: string) { this.yes.update(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n; }); }
  reset() { this.read.set(null); this.error.set(''); this.password = ''; this.all.set(false); this.yes.set(new Set()); this.done.set(''); }
  /** A note that needs a look, not just a read: something differs, is missing, or is at zero. */
  check(note: string) { const n = note.toLowerCase(); return CHECK.some(w => n.includes(w)); }
  /** What a row that is not a new holding is. EPF and LenDen rows are totals by kind, not holdings. */
  was(r: Read) { return r.kind === 'epf' || r.kind === 'lenden' ? '–' : 'already held'; }

  // ── the template ──
  tplOops = signal('');
  async template() {
    this.busy.set(true); this.tplOops.set('');
    try { await this.api.file('/import/template.xlsx', 'investments-template.xlsx'); } catch (e) { this.tplOops.set(reason(e)); } finally { this.busy.set(false); }
  }
  toTyped() { document.getElementById('typed')?.scrollIntoView({ block: 'start', behavior: 'smooth' }); setTimeout(() => document.getElementById('say')?.focus({ preventScroll: true }), 300); }

  // ── what was expected ──
  off = signal(new Set<string>());
  amounts = signal<Record<string, number | null | undefined>>({});
  ready = computed(() => this.auth.canWrite() ? this.data.expected().due.filter(e => !e.wait) : []);
  coming = computed<Expected[]>(() => [...this.data.expected().due.filter(e => e.wait), ...this.data.expected().coming]);
  picked = computed(() => this.ready().filter(e => !this.off().has(e.id)));
  /** An amount was cleared and not typed again. */
  unsure = computed(() => this.picked().some(e => { const a = this.amounts()[e.id]; return a !== undefined && !((a ?? 0) > 0); }));
  types = signal<Record<string, string>>({});
  /** Someone else's, when the list covers the family: ", Priya". */
  whose(owner: string): string {
    const o = owner.toLowerCase();
    return this.auth.member() || o === this.auth.user()?.email.toLowerCase() ? '' : ', ' + this.auth.nameOf(owner);
  }
  choose(id: string, type: string) { this.types.update(t => ({ ...t, [id]: type })); }
  /** The line under the name: what it was, when, and how many units. A dividend's day is a guess, so it says about. */
  about(e: Expected) {
    if (e.kind === 'split') return `${day(e.date)}, ${num(e.before, 3)} became ${num(e.after, 3)}`;
    return `${WHY[e.kind]}, ${e.kind === 'dividend' ? 'about ' : ''}${day(e.date)}${e.quantity ? `, ${num(e.quantity, 3)} units` : ''}${e.amount_fc ? ', in $ after US tax' : ''}`;
  }
  toggle(id: string) { this.off.update(s => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n; }); }
  amend(id: string, v: number | null) { this.amounts.update(a => ({ ...a, [id]: v })); }
  async confirm() {
    await this.act(async () => {
      const ids = this.picked().map(e => e.id), r = await this.api.post<{ saved: number }>('/smart/expected/confirm', { ids, amounts: this.amounts(), types: this.types() });
      this.data.dropExpected(ids);
      this.say(`Added ${some(r.saved, 'entry', 'entries')}.`);
    });
  }
  async skip() {
    await this.act(async () => { const ids = this.ready().filter(e => this.off().has(e.id)).map(e => e.id); await this.api.post('/smart/expected/skip', { ids }); this.data.dropExpected(ids); this.off.set(new Set()); this.say("Noted. The app won't ask about those again."); });
  }

  // ── typed ──
  text = '';
  draft = signal<Partial<Draft> | null>(null);
  form = signal(false);
  oops = signal('');
  async parse() { await this.act(async () => { const d = await this.api.post<Draft>('/smart/parse', { text: this.text }); this.form.set(false); this.draft.set(d); setTimeout(() => document.getElementById('typed')?.scrollIntoView({ block: 'center', behavior: 'smooth' })); }, false); }
  settle(c: { id: number; name: string }) {
    const p = this.data.positions().find(x => x.id === c.id);
    this.draft.update(d => ({ ...d, instrument_id: c.id, name: c.name, asset_class: p?.asset_class ?? null, choices: [] }));
    this.form.set(true);
  }
  closeForm(saved: boolean) { this.draft.set(null); this.form.set(false); if (saved) { this.text = ''; this.say('Saved.'); } }
  async keep(d: Partial<Draft>) {
    const entry = { type: d.type, date: d.date, quantity: d.quantity, amount: d.amount, amount_fc: d.amount_fc };
    await this.act(async () => {
      if (d.asset_class === 'cash') await this.api.post('/forex', entry);
      else if (d.asset_class === 'fixed_deposit' && !d.instrument_id) await this.api.post('/fixed-deposits', { ...entry, name: d.name, rate: d.rate, maturity_date: d.maturity_date });
      else await this.api.post('/smart/entry', { ...entry, ...(d.instrument_id ? { instrument_id: d.instrument_id } : { instrument: { name: d.name, asset_class: d.asset_class, category: d.category, symbol: d.symbol } }) });
      this.draft.set(null); this.text = ''; this.say('Saved.');
    });
  }
  private async act(f: () => Promise<void>, reload = true) {
    this.busy.set(true); this.oops.set('');
    try { await f(); if (reload) this.data.saved(); } catch (e) { this.oops.set(reason(e)); } finally { this.busy.set(false); }
  }
}
