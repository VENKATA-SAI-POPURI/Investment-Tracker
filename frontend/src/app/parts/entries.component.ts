import { ChangeDetectionStrategy, Component, inject, input, output, signal } from '@angular/core';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Step, Txn } from '../data/types';
import { day, did, month, num, plain, rupees } from '../data/words';
import { EntryFormComponent } from './entry-form.component';

/** A list of entries: by month when mixed, by year for one holding. Opening one shows everything it did to the numbers, and lets you correct it. */
@Component({
  selector: 'entry-list',
  standalone: true,
  imports: [EntryFormComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  @for (t of rows(); track t.id; let i = $index) {
    @if (i === 0 || when(rows()[i - 1]) !== when(t)) { <h3 class="m">{{ when(t) }}</h3> }
    <div class="e" [class.on]="open() === t.id">
      <button (click)="toggle(t)" [attr.aria-expanded]="open() === t.id">
        <span class="l"><b>{{ named() ? t.instrument_name : did(t) }}</b><small>{{ named() ? did(t) + ', ' : '' }}{{ day(t.date) }}{{ t.quantity && t.type !== 'SPLIT' ? ', ' + num(t.quantity, 3) + (t.asset_class === 'equity' ? ' shares' : ' units') : '' }}{{ t.source === 'expected' ? ', confirmed by you' : '' }}</small></span>
        <b class="a">{{ t.amount ? rupees(t.amount) : '' }}</b>
      </button>
      @if (open() === t.id) {
        <div class="in-e">
          @if (editing()) { <entry-form [draft]="$any(t)" (closed)="editing.set(false); $event && changed.emit()" /> }
          @else {
            <h3>What this entry did</h3>
            <ol>@for (s of steps(); track s.key) { <li><b>{{ s.title }}</b><p>{{ plain(s.text) }}</p>@if (s.formula) { <p class="f">{{ plain(s.formula) }}</p> }@for (x of s.items; track $index) { <p>{{ plain(x) }}</p> }</li> } @empty { <li>Working it out…</li> }</ol>
            @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
            @if (auth.canWrite()) {
              <div class="row2">
                @if (!t.link) { <button class="btn line" (click)="editing.set(true)">Correct it</button> }
                <button class="btn bad" (click)="remove(t)">{{ sure() ? (t.link ? 'Yes, undo the whole move' : 'Yes, delete it') : 'Delete' }}</button>
              </div>
            }
          }
        </div>
      }
    </div>
  } @empty { <p>{{ empty() }}</p> }`,
  styles: [`
    .m { padding: 22px 0 4px; }
    .e { border-bottom: 1px solid var(--line); }
    .e > button { width: 100%; min-height: 54px; padding: 7px 0; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
    .l { min-width: 0; } .l b { display: block; font-weight: 500; } .a { flex: none; }
    .in-e { padding: 4px 0 20px; display: grid; gap: 14px; }
    ol { list-style: none; padding: 0; display: grid; gap: 12px; } li { padding-left: 16px; border-left: 2px solid var(--act); } .f { color: var(--text); font-weight: 600; }
  `],
})
export class EntriesComponent {
  rows = input.required<Txn[]>();
  /** Show what each entry was for (a mixed list), not just what happened. */
  named = input(false);
  empty = input('No entries yet.');
  changed = output<void>();
  auth = inject(AuthService);
  private api = inject(Api);
  private data = inject(Data);
  did = did; day = day; rupees = rupees; num = num; plain = plain;
  when = (t: Txn) => this.named() ? month(t.date) : t.date.slice(0, 4);
  open = signal<number | null>(null);
  steps = signal<Step[]>([]);
  editing = signal(false);
  sure = signal(false);
  error = signal('');

  async toggle(t: Txn) {
    this.editing.set(false); this.sure.set(false); this.error.set(''); this.steps.set([]);
    if (this.open() === t.id) { this.open.set(null); return; }
    this.open.set(t.id);
    try { const r = await this.api.get<{ steps: Step[] }>(`/trace/txn/${t.id}`); if (this.open() === t.id) this.steps.set(r.steps); } catch (e) { this.error.set(reason(e)); }
  }
  async remove(t: Txn) {
    if (!this.sure()) { this.sure.set(true); return; }
    try { await this.api.del(`/transactions/${t.id}`); this.open.set(null); await this.data.load(); this.changed.emit(); } catch (e) { this.error.set(reason(e)); this.sure.set(false); }
  }
}
