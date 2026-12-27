import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Draft, Expected } from '../data/types';
import { day, did, money, num, plain, some } from '../data/words';
import { EntryFormComponent } from '../parts/entry-form.component';

interface Read { locked?: boolean; wrong?: boolean; kind: string; label: string; new: number; lines: { text: string; value: string; fresh: boolean }[]; questions: { id: string; text: string; action: string }[]; notes: string[]; }
const WHY: Record<string, string> = { sip: 'Investment', epf: 'EPF contribution', emi: 'EMI', interest: 'Interest', maturity: 'Matures', dividend: 'Dividend', split: 'Bonus or split' };

/** Add: hand over a statement, say yes to what was expected, or type what happened. */
@Component({
  selector: 'page-add',
  standalone: true,
  imports: [FormsModule, RouterLink, EntryFormComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <h1>Add</h1>
    @if (auth.canSwitch() && !auth.member() && auth.members().length > 1) { <p class="whose">This goes to your own portfolio. To add for someone else, pick their name at the top first.</p> }
    @if (done()) { <p class="done" role="status">{{ done() }} <a class="txt" routerLink="/">See it on Home</a></p> }

    <section class="drop" [class.over]="over()" (dragover)="$event.preventDefault(); over.set(true)" (dragleave)="over.set(false)" (drop)="dropped($event)">
      @if (reading()) { <h2 role="status">{{ reading() }}</h2> }
      @else { @if (read(); as r) {
        @if (r.locked) {
          <form class="stack" (ngSubmit)="look()"><h2>This PDF has a password</h2><p>{{ r.wrong ? "That password didn't open it. " : '' }}It is often your PAN in capitals.</p>
            <label class="field"><span>Password</span><input class="in" type="password" name="pw" [(ngModel)]="password" autocomplete="off" required /></label>
            <div class="row2"><button class="btn main">Open it</button><button type="button" class="btn line" (click)="reset()">Cancel</button></div></form>
        } @else {
          <h2>{{ r.label }}: {{ r.new ? some(r.new, 'new entry', 'new entries') : 'nothing new' }}</h2>
          @if (!r.new && !r.questions.length) { <p>Everything in it is already here.</p> }
          <ul>@for (l of all() ? r.lines : r.lines.slice(0, 5); track $index) { <li><span>{{ l.text }}@if (l.fresh) { <em>, new</em> }</span><b>{{ plain(l.value) }}</b></li> }</ul>
          @if (r.lines.length > 5 && !all()) { <button class="txt" (click)="all.set(true)">Show {{ r.lines.length - 5 }} more</button> }
          @for (q of r.questions; track q.id) { <label class="tick"><input type="checkbox" [checked]="yes().has(q.id)" (change)="flip(q.id)" /><span>{{ q.text }}. {{ q.action }}?</span></label> }
          @for (n of r.notes; track $index) { <p>{{ plain(n) }}</p> }
          <div class="row2">@if (r.new || yes().size) { <button class="btn main" (click)="save()">Add {{ some(r.new || yes().size, 'entry', 'entries') }}</button> }<button class="btn line" (click)="reset()">{{ r.new ? 'Cancel' : 'Close' }}</button></div>
        }
      } @else {
        <h2>Choose any statement</h2><p>Mutual fund CAS, Zerodha tradebook, EPF passbook, LenDen report. The app works out which.</p>
        <label class="btn main">Choose file<input class="sr" type="file" multiple accept=".pdf,.xlsx,.xls,.csv,.zip" (change)="chosen($event)" /></label>
      } }
      @if (error()) { <p class="oops" role="alert">{{ error() }}</p> }
    </section>

    @if (ready().length) {
      <section><h2>Did these happen?</h2>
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
        <div class="row2 go"><button class="btn main" [disabled]="busy() || !picked().length || unsure()" (click)="confirm()">{{ picked().length === ready().length ? 'Yes, all of them' : 'Yes, ' + some(picked().length, 'entry', 'entries') }}</button>
          @if (off().size) { <button class="btn line" [disabled]="busy()" (click)="skip()">{{ some(off().size, 'entry', 'entries') }} didn't happen</button> }</div>
      </section>
    }

    <section id="typed"><h2>Or type it</h2>
      @if (draft(); as d) {
        @if (d.choices?.length) { <p>Which one do you mean?</p><div class="pick">@for (c of d.choices; track c.id) { <button (click)="settle(c)">{{ c.name }}</button> }</div> }
        @else if (d.missing?.length || form()) { <div class="sheet"><entry-form [draft]="d" (closed)="closeForm($event)" /></div> }
        @else {
          <div class="sheet stack"><p class="read"><b>{{ did($any(d)) }} {{ d.quantity ? num(d.quantity, 3) + ' ' : '' }}{{ d.name }}</b><br />{{ money(d.amount) }}{{ d.amount_fc ? ' ($' + num(d.amount_fc) + ')' : '' }} on {{ day(d.date) }}</p>
            <div class="row2"><button class="btn main" [disabled]="busy()" (click)="keep(d)">Save entry</button><button class="btn line" (click)="form.set(true)">Change something</button></div></div>
        }
      } @else {
        <form class="say" (ngSubmit)="parse()"><label class="sr" for="say">What happened</label><input id="say" class="in" name="t" [(ngModel)]="text" placeholder="bought 10 Infosys at 1500" autocomplete="off" enterkeyhint="go" /><button class="btn" [disabled]="busy()">Read it</button></form>
        <button class="txt" (click)="draft.set(blank); form.set(true)">Fill in a form instead</button>
      }
      @if (oops()) { <p class="err" role="alert">{{ oops() }}</p> }
    </section>

    @if (coming().length) { <details><summary>Expected in the next month</summary><div class="rows">@for (e of coming(); track e.id) { <div><span class="l"><b>{{ e.name }}{{ whose(e.owner) }}</b><small>{{ about(e) }}{{ e.wait ? '. ' + e.wait : '' }}</small></span><span class="r"><b>{{ money(e.amount) }}</b></span></div> }</div></details> }
    <a class="txt" routerLink="/own">Bank balances, property, insurance and loans</a>
  </div>`,
  styles: [`
    .page { max-width: calc(600px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 8px 0 18px; } section { margin-bottom: 32px; } section > h2 { margin-bottom: 8px; }
    .whose { margin: -8px 0 16px; } .done { background: var(--raised); color: var(--text); border-radius: 12px; padding: 8px 16px; margin-bottom: 18px; display: flex; flex-wrap: wrap; align-items: center; gap: 0 12px; font-weight: 600; }
    .drop { background: var(--raised); border: 1.5px dashed var(--edge); border-radius: 20px; padding: 22px 20px; display: grid; gap: 12px; justify-items: start; } .drop > * { max-width: 100%; } .drop form { width: 100%; } .drop.over { border: 1.5px solid var(--act); background: #2f363d; }
    .drop .btn { position: relative; } .drop label.btn:focus-within { outline: 3px solid var(--act); outline-offset: 3px; }
    .drop ul { list-style: none; padding: 0; width: 100%; } .drop li { display: flex; justify-content: space-between; gap: 14px; padding: 9px 0; border-bottom: 1px solid #414850; } .drop li b { text-align: right; } .drop em { font-style: normal; color: var(--act); }
    .oops { color: var(--bad); font-weight: 500; }
    .grow { flex: 1; min-width: 0; } .amt { width: 112px; flex: none; text-align: right; font-weight: 600; padding: 0 10px; } .kind { width: 148px; flex: none; font-weight: 600; } .only { flex: none; } .go { margin-top: 14px; }
    .say { display: grid; grid-template-columns: 1fr auto; gap: 10px; } .read { color: var(--text); }
    input[type=number] { appearance: textfield; } input::-webkit-inner-spin-button { appearance: none; }
  `],
})
export class AddComponent {
  data = inject(Data);
  auth = inject(AuthService);
  private api = inject(Api);
  some = some; day = day; money = money; num = num; plain = plain; did = did;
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
  dropped(e: DragEvent) { e.preventDefault(); this.over.set(false); void this.take([...e.dataTransfer?.files ?? []]); }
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
