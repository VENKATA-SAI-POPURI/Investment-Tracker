import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Asset } from '../data/types';
import { day, money, month, today } from '../data/words';

const KINDS: [string, string][] = [['bank', 'Bank balance'], ['property', 'Property'], ['insurance', 'Insurance'], ['loan', 'Loan'], ['other', 'Something else']];
type Form = { id?: number; kind: string; name: string; value: number | null; as_of: string; rate: number | null; emi: number | null; cover: number | null; due_date: string | null };

/** What you own and owe outside investments. It counts in your worth, never in your returns. */
@Component({
  selector: 'page-own',
  standalone: true,
  imports: [FormsModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <h1>Everything else</h1>
    <p class="w">These count in what you're worth, but not in how your investments did.</p>
    <div class="rows">
      @for (a of rows(); track a.id) {
        <button (click)="edit(a)" [disabled]="!auth.canWrite()"><span class="l"><b>{{ a.name }}</b><small>{{ about(a) }}</small></span><span class="r"><b [class.bad]="a.kind === 'loan'">{{ a.kind === 'loan' ? 'owe ' : '' }}{{ money(a.value) }}</b></span></button>
      }
    </div>
    @if (f(); as x) {
      <form class="sheet stack" (ngSubmit)="save()">
        @if (!x.id) { <div class="pick" role="group" aria-label="Kind">@for (k of kinds; track k[0]) { <button type="button" [class.on]="x.kind === k[0]" [attr.aria-pressed]="x.kind === k[0]" (click)="kind(k[0])">{{ k[1] }}</button> }</div> }
        <label class="field"><span>Name</span><input class="in" name="n" [(ngModel)]="x.name" required [placeholder]="x.kind === 'loan' ? 'Home loan' : x.kind === 'bank' ? 'HDFC savings' : ''" /></label>
        <div class="pair">
          <label class="field"><span>{{ x.kind === 'loan' ? 'Still owed' : x.kind === 'insurance' ? 'Surrender value' : 'Worth' }}</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="v" [(ngModel)]="x.value" required /></label>
          <label class="field"><span>As of</span><input class="in" type="date" name="d" [(ngModel)]="x.as_of" [max]="max" required /></label>
          @if (x.kind === 'loan') { <label class="field"><span>Interest, % a year</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="r" [(ngModel)]="x.rate" /></label><label class="field"><span>EMI</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="e" [(ngModel)]="x.emi" /></label> }
          @if (x.kind === 'insurance') { <label class="field"><span>Cover</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="c" [(ngModel)]="x.cover" /></label><label class="field"><span>Premium due</span><input class="in" type="date" name="u" [(ngModel)]="x.due_date" /></label> }
        </div>
        @if (x.kind === 'loan') { <p>With the rate and EMI, the balance goes down by itself each month.</p> }
        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
        <div class="row2"><button class="btn main">Save</button><button type="button" class="btn line" (click)="f.set(null)">Cancel</button>@if (x.id) { <button type="button" class="btn bad" (click)="remove()">{{ sure() ? 'Yes, delete it' : 'Delete' }}</button> }</div>
      </form>
    } @else if (auth.canWrite()) { <button class="btn main add" (click)="edit(null)">Add something</button> }
  </div>`,
  styles: [`.page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 8px 0 6px; } .w { margin-bottom: 14px; } .rows button { opacity: 1; } .sheet, .add { margin-top: 18px; }`],
})
export class OwnComponent {
  private api = inject(Api);
  private data = inject(Data);
  auth = inject(AuthService);
  money = money; kinds = KINDS; max = today();
  rows = computed(() => this.data.net()?.rows ?? []);
  f = signal<Form | null>(null);
  sure = signal(false);
  error = signal('');
  kind(k: string) { this.f()!.kind = k; }
  about(a: Asset) {
    if (a.kind === 'loan') return a.ends ? `Paid off in ${month(a.ends)}` : `Loan, as of ${day(a.as_of)}`;
    const extra = a.kind === 'insurance' && a.cover ? `, covers ${money(a.cover)}` : '';
    return `${a.kind_label}${extra}${a.due_date ? `, premium due ${day(a.due_date)}` : `, as of ${day(a.as_of)}`}`;
  }
  edit(a: Asset | null) {
    this.sure.set(false); this.error.set('');
    this.f.set(a ? { id: a.id, kind: a.kind, name: a.name, value: a.kind === 'loan' ? Math.round(a.value) : a.saved_value, as_of: today(), rate: a.rate, emi: a.emi, cover: a.cover, due_date: a.due_date }
      : { kind: 'bank', name: '', value: null, as_of: today(), rate: null, emi: null, cover: null, due_date: null });
  }
  async save() { const { id, ...b } = this.f()!; try { if (id) await this.api.put(`/assets/${id}`, b); else await this.api.post('/assets', b); this.f.set(null); await this.data.load(); } catch (e) { this.error.set(reason(e)); } }
  async remove() { if (!this.sure()) { this.sure.set(true); return; } try { await this.api.del(`/assets/${this.f()!.id}`); this.f.set(null); await this.data.load(); } catch (e) { this.error.set(reason(e)); } }
}
