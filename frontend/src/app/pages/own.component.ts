import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { Asset, NetPoint } from '../data/types';
import { day, money, month, plain, today } from '../data/words';
import { ChartComponent, Series } from '../parts/chart.component';

const KINDS: [string, string][] = [['bank', 'Bank balance'], ['property', 'Property'], ['loan', 'Loan'], ['other', 'Something else']];
type Form = { id?: number; kind: string; name: string; value: number | null; as_of: string; rate: number | null; emi: number | null };

/** Net worth, investments and other assets month by month, as lines on one axis. Null until there are two month-ends. */
function netLines(pts: NetPoint[]): { dates: string[]; series: Series[] } | null {
  if (pts.length < 2) return null;
  return { dates: pts.map(p => p.date), series: [
    { name: 'Net worth', color: 'var(--s1)', values: pts.map(p => p.total) },
    { name: 'Investments', color: 'var(--muted)', dash: '6 5', values: pts.map(p => p.investments) },
    { name: 'Other assets', color: 'var(--text-2)', dash: '2 4', thin: true, values: pts.map(p => p.owned) },
  ] };
}

/** What you own and owe outside investments. It counts in your worth, never in your returns. Insurance policies have their
 *  own page: only a surrender value reaches the net worth figure here. */
@Component({
  selector: 'page-own',
  standalone: true,
  imports: [FormsModule, RouterLink, ChartComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    @if (net(); as n) {
      <section class="panel nwp">
        <div class="panel-head"><div><span class="eyebrow">Net worth over time</span><h2>{{ money(n.total) }}</h2></div></div>
        @if (chart(); as c) { <time-chart [dates]="c.dates" [series]="c.series" label="Net worth, investments and other assets at each month-end" /> }
        @else { <p class="lead">The line appears once there is more than one month-end of history.</p> }
        @if (n.net_note) { <p class="note">{{ plain(n.net_note) }}</p> }
      </section>
    }

    <p class="w">These count in what you're worth, but not in how your investments did.</p>
    <p class="w"><a class="txt" routerLink="/insurance">Insurance policies have their own page</a></p>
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
          <label class="field"><span>{{ x.kind === 'loan' ? 'Still owed' : 'Worth' }}</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="v" [(ngModel)]="x.value" required /></label>
          <label class="field"><span>As of</span><input class="in" type="date" name="d" [(ngModel)]="x.as_of" [max]="max" required /></label>
          @if (x.kind === 'loan') { <label class="field"><span>Interest, % a year</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="r" [(ngModel)]="x.rate" /></label><label class="field"><span>EMI</span><input class="in" type="number" inputmode="decimal" step="any" min="0" name="e" [(ngModel)]="x.emi" /></label> }
        </div>
        @if (x.kind === 'loan') { <p>With the rate and EMI, the balance goes down by itself each month.</p> }
        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
        <div class="row2"><button class="btn main">Save</button><button type="button" class="btn line" (click)="f.set(null)">Cancel</button>@if (x.id) { <button type="button" class="btn bad" (click)="remove()">{{ sure() ? 'Yes, delete it' : 'Delete' }}</button> }</div>
      </form>
    } @else if (auth.canWrite()) { <button class="btn main add" (click)="edit(null)">Add something</button> }
  </div>`,
  styles: [`.page { max-width: calc(640px + 2 * var(--pad)); margin: 0 auto; } h1 { margin: 8px 0 6px; } .w { margin-bottom: 14px; } .w + .w { margin-top: -10px; } .w .txt { min-height: 44px; } .rows button { opacity: 1; } .sheet, .add { margin-top: 18px; } .nwp { margin-bottom: 18px; } .nwp .lead { margin-bottom: 0; }`],
})
export class OwnComponent {
  private api = inject(Api);
  private data = inject(Data);
  auth = inject(AuthService);
  money = money; plain = plain; kinds = KINDS; max = today();
  net = computed(() => this.data.net());
  rows = computed(() => (this.net()?.rows ?? []).filter(a => a.kind !== 'insurance'));
  chart = computed(() => netLines(this.net()?.history ?? []));
  f = signal<Form | null>(null);
  sure = signal(false);
  error = signal('');
  kind(k: string) { this.f()!.kind = k; }
  about(a: Asset) {
    if (a.kind === 'loan') return a.ends ? `Paid off in ${month(a.ends)}` : `Loan, as of ${day(a.as_of)}`;
    return `${a.kind_label}, as of ${day(a.as_of)}`;
  }
  edit(a: Asset | null) {
    this.sure.set(false); this.error.set('');
    this.f.set(a ? { id: a.id, kind: a.kind, name: a.name, value: a.kind === 'loan' ? Math.round(a.value) : a.saved_value, as_of: today(), rate: a.rate, emi: a.emi }
      : { kind: 'bank', name: '', value: null, as_of: today(), rate: null, emi: null });
  }
  async save() { const { id, ...b } = this.f()!; try { if (id) await this.api.put(`/assets/${id}`, b); else await this.api.post('/assets', b); this.f.set(null); this.data.saved(); } catch (e) { this.error.set(reason(e)); } }
  async remove() { if (!this.sure()) { this.sure.set(true); return; } try { await this.api.del(`/assets/${this.f()!.id}`); this.f.set(null); this.data.saved(); } catch (e) { this.error.set(reason(e)); } }
}
