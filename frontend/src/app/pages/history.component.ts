import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Cash, Check, Txn } from '../data/types';
import { day, did, money, num, plain } from '../data/words';
import { EntriesComponent } from '../parts/entries.component';

/** Every entry, what each one did, the cash behind them, and anything that looks wrong. */
@Component({
  selector: 'page-history',
  standalone: true,
  imports: [FormsModule, RouterLink, EntriesComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <h1>History</h1>
    @if (checks().length) { <details class="look" [open]="checks().length < 3"><summary>{{ num(checks().length) }} {{ checks().length === 1 ? 'thing looks' : 'things look' }} off</summary>
      @for (c of checks(); track c.id) { <div class="c"><b>{{ c.title }}</b><p>{{ plain(c.detail) }}</p>@for (i of c.items.slice(0, 4); track $index) { <a class="txt" [routerLink]="['/h', i.instrument_id]">{{ i.name }}: {{ plain(i.detail) }}</a> }<p>{{ plain(c.fix) }}</p></div> }</details> }
    <div class="pick tabs" role="group" aria-label="Show"><button [class.on]="tab() === 'entries'" [attr.aria-pressed]="tab() === 'entries'" (click)="tab.set('entries')">Entries</button><button [class.on]="tab() === 'cash'" [attr.aria-pressed]="tab() === 'cash'" (click)="tab.set('cash')">Cash in and out</button></div>
    @if (tab() === 'entries') {
      <h2 class="sr">Entries</h2><label class="sr" for="q">Find an entry</label><input id="q" class="in" type="search" [ngModel]="q()" (ngModelChange)="q.set($event); limit.set(40)" placeholder="Find by name, type or year" />
      <entry-list [rows]="shown()" [named]="true" [empty]="loaded() ? (q() ? 'Nothing matches.' : 'No entries yet.') : 'Loading…'" (changed)="load()" />
      @if (found().length > limit()) { <button class="btn line more" (click)="limit.set(limit() + 100)">Show older</button> }
    } @else {
      <p class="w">Money you moved between your bank and your investments. The app writes most of these from your entries; add others under Add, "Fill in a form".</p>
      <div class="rows">@for (c of cash().slice(0, limit()); track c.id) {
        <div><span class="l"><b>{{ c.direction === 'in' ? 'Money in' : 'Money out' }}{{ c.account === 'p2p_escrow' ? ', P2P wallet' : '' }}</b><small>{{ day(c.date) }}{{ c.notes ? ', ' + c.notes : c.transaction_id ? ', from an entry' : '' }}</small></span><span class="r"><b>{{ money(c.amount) }}</b>@if (!c.transaction_id && auth.canWrite()) { <button class="txt" (click)="drop(c)">{{ sure() === c.id ? 'Yes, delete' : 'Delete' }}</button> }</span></div> } @empty { <p>{{ loaded() ? 'None yet.' : 'Loading…' }}</p> }</div>
      @if (cash().length > limit()) { <button class="btn line more" (click)="limit.set(limit() + 100)">Show older</button> }
    }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
  </div>`,
  styles: [`.page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 8px 0 16px; } .tabs { margin-bottom: 14px; } .look { margin-bottom: 18px; } .c { padding: 10px 0 14px; border-bottom: 1px solid var(--line); } .c .txt { display: flex; } .more { margin-top: 18px; } .w { margin-bottom: 8px; }`],
})
export class HistoryComponent {
  private api = inject(Api);
  private data = inject(Data);
  auth = inject(AuthService);
  day = day; money = money; num = num; plain = plain;
  tab = signal<'entries' | 'cash'>('entries');
  q = signal('');
  limit = signal(40);
  txns = signal<Txn[]>([]);
  cash = signal<Cash[]>([]);
  checks = signal<Check[]>([]);
  loaded = signal(false);
  sure = signal(0);
  error = signal('');
  found = computed(() => { const w = this.q().toLowerCase().split(/\s+/).filter(Boolean); return this.txns().filter(t => { const s = `${t.instrument_name} ${did(t)} ${t.date} ${t.notes ?? ''}`.toLowerCase(); return w.every(x => s.includes(x)); }); });
  shown = computed(() => this.found().slice(0, this.limit()));

  constructor() { effect(() => { this.data.version(); untracked(() => void this.load()); }); }
  async load() {
    try {
      const [t, c, k] = await Promise.all([this.api.get<Txn[]>('/transactions'), this.api.get<Cash[]>('/cash'), this.api.get<Check[]>('/checks').catch(() => [])]);
      this.txns.set(t); this.cash.set(c); this.checks.set(k.filter(x => x.severity !== 'info')); this.loaded.set(true); this.error.set('');
    } catch (e) { this.error.set(reason(e)); }
  }
  async drop(c: Cash) {
    if (this.sure() !== c.id) { this.sure.set(c.id); return; }
    try { await this.api.del(`/cash/${c.id}`); await this.data.load(); } catch (e) { this.error.set(reason(e)); }
  }
}
