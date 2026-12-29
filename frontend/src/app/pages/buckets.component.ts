import { ChangeDetectionStrategy, Component, HostListener, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { Data } from '../data/data';
import { ThemeService } from '../data/theme';
import { Bucket, BucketsView, Position } from '../data/types';
import { group, money, pct, realOf, some } from '../data/words';
import { IconComponent } from '../parts/icon.component';

/** One bucket as it is being edited in the Manage sheet: the typed values beside what the server has. */
interface Draft { id: number; name: string; expected: string; description: string; was: { name: string; expected: string; description: string }; count: number; value: number; }
/** Names people reach for first; the description says what the lens is for. The expected return stays theirs to type. */
const PRESETS: { name: string; description: string }[] = [
  { name: 'Core', description: 'The part that must work. Boring on purpose.' },
  { name: 'Growth', description: 'Higher risk for a higher expected return.' },
  { name: 'Experimental', description: 'Small bets I can afford to be wrong about.' },
  { name: 'Equity', description: 'Shares and equity funds.' },
  { name: 'Debt', description: 'Fixed income: deposits, debt funds, EPF, bonds.' },
  { name: 'Real estate', description: 'Property, REITs and InvITs.' },
];
const EMPTY: BucketsView = { buckets: [], unbucketed: { id: null, name: 'Not in a bucket', description: null, expected_return: null, position: 0, members: [], value: 0, day_change: 0, day_change_pct: null, gain: 0, gain_pct: null, xirr: null, xirr_est: false, count: 0, share_pct: 0, vs_expected: null, mix: { equity: 0, debt: 0, alternate: 0 }, holdings: [] }, totals: { value: 0, grouped: 0, not_in_bucket: 0, count: 0 } };
const str = (v: number | null | undefined) => v === null || v === undefined ? '' : String(v);

/** Lenses on what is owned: each bucket's own return against the return expected of it. A holding may sit in several. */
@Component({
  selector: 'page-buckets',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <!-- the figures -->
    <section class="panel">
      <div class="panel-head"><div><span class="eyebrow">Your buckets</span><h2>Lenses on what you own</h2></div>
        @if (auth.canWrite()) { <button class="btn main" (click)="openManage()"><app-icon name="buckets" [size]="16" /> Manage buckets</button> }</div>
      <p class="lead">Group whatever you own, Core / Growth / Experimental or Equity / Debt / Real estate, and read each group's own return against what you expected of it. A holding can sit in more than one bucket: they are lenses, not a filing cabinet.</p>
      <div class="tiles three">
        <div class="tile"><span class="label">Buckets</span><span class="value">{{ view().buckets.length }}</span><span class="sub">{{ view().buckets.length ? some(view().totals.count, 'holding') + ' grouped' : 'none yet' }}</span></div>
        <div class="tile"><span class="label">Grouped</span><span class="value">{{ money(view().totals.grouped) }}</span><span class="sub">in at least one bucket</span></div>
        <div class="tile"><span class="label">Not in a bucket</span><span class="value" [class.warn]="view().totals.not_in_bucket > 0">{{ money(view().totals.not_in_bucket) }}</span><span class="sub">{{ view().totals.not_in_bucket > 0 ? some(view().unbucketed.count, 'holding') + ' with no lens on it' : 'everything is grouped' }}</span></div>
      </div>
      @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
      @if (said()) { <p class="said" role="status">{{ said() }}</p> }
    </section>

    @if (view().buckets.length) {
      <!-- the table -->
      <section class="panel">
        <div class="panel-head"><div><span class="eyebrow">Each bucket</span><h2>{{ some(view().buckets.length, 'bucket') }}, {{ money(view().totals.grouped) }} grouped</h2></div>
          <div class="seg" role="group" aria-label="Returns shown as"><button [class.on]="!theme.real()" [attr.aria-pressed]="!theme.real()" (click)="theme.setReal(false)">Nominal</button><button [class.on]="theme.real()" [attr.aria-pressed]="theme.real()" (click)="theme.setReal(true)">Real</button></div></div>
        @if (theme.real()) { <p class="lead">Returns after 6% inflation: what the money really grew by. Gain is the total since cost, so it is not adjusted.</p> }
        <div class="table-wrap"><table class="grid">
          <thead><tr>
            <th class="nm">Bucket</th><th class="r">Value</th><th class="r hide-sm">Gain</th><th class="r">Return</th><th class="r hide-sm">Expected</th><th class="r hide-sm">Vs expected</th><th class="hide-sm">Mix</th>@if (auth.canWrite()) { <th class="r"><span class="sr">Change</span></th> }
          </tr></thead>
          <tbody>
            @for (b of rows(); track b.id ?? 'none') {
              <tr [class.on]="open() === key(b)">
                <td class="nm"><button class="name" (click)="toggle(b)" [attr.aria-expanded]="open() === key(b)"><app-icon [name]="open() === key(b) ? 'chevronDown' : 'chevronRight'" [size]="16" />
                  <span><b>{{ b.name }}</b><small>{{ sub(b) }}</small></span></button></td>
                <td class="r"><b>{{ money(b.value) }}</b>
                  @if (b.day_change) { <small [class.good]="b.day_change > 0" [class.bad]="b.day_change < 0">1D {{ signed(b.day_change) }}{{ b.day_change_pct !== null ? ' (' + plus(b.day_change_pct) + pct(b.day_change_pct, 2) + ')' : '' }}</small> }</td>
                <td class="r hide-sm" [class.good]="b.gain > 0" [class.bad]="b.gain < 0">{{ b.gain_pct !== null ? plus(b.gain_pct) + pct(b.gain_pct) : '–' }}
                  @if (b.gain) { <small>{{ money(abs(b.gain)) }} {{ b.gain < 0 ? 'loss' : 'gain' }}</small> }</td>
                <td class="r" [class.bad]="(ret(b) ?? 0) < 0">{{ pct(ret(b)) }}
                  @if (b.xirr !== null && b.xirr_est) { <span class="chip est" title="No cash flow history, so this is the gain spread over the holding period, not a true XIRR.">est.</span> }</td>
                <td class="r hide-sm">{{ pct(expected(b)) }}</td>
                <td class="r hide-sm" [class.good]="(vs(b) ?? 0) > 0.05" [class.bad]="(vs(b) ?? 0) < -0.05">{{ vsText(b) }}</td>
                <td class="hide-sm"><div class="bar mix" [title]="mixText(b)" role="img" [attr.aria-label]="mixText(b)">@if (b.mix.equity > 0) { <i [style.flex]="b.mix.equity" style="background: var(--s1)"></i> }@if (b.mix.debt > 0) { <i [style.flex]="b.mix.debt" style="background: var(--s7)"></i> }@if (b.mix.alternate > 0) { <i [style.flex]="b.mix.alternate" style="background: var(--s4)"></i> }</div></td>
                @if (auth.canWrite()) { <td class="r">@if (b.id !== null) { <button class="txt sm" (click)="startMembers(b)" [attr.aria-expanded]="picking() === b.id"><app-icon name="edit" [size]="14" /> <span class="long">Edit holdings</span><span class="short">Edit</span></button> }</td> }
              </tr>
              @if (open() === key(b)) {
                <tr class="open"><td [attr.colspan]="cols()">
                  @if (b.holdings.length) {
                    <table class="grid inner">
                      <thead><tr><th>Holding</th><th class="r">Value</th><th class="r hide-sm">Gain</th><th class="r">A year</th><th class="r hide-sm">Of the bucket</th></tr></thead>
                      <tbody>@for (h of b.holdings; track h.instrument_id) {
                        <tr>
                          <td><a class="name link" [routerLink]="['/h', h.instrument_id]"><i class="dot" [style.background]="group(h.group).color"></i><span><b>{{ h.name }}</b><small>{{ group(h.group).name }}</small></span></a></td>
                          <td class="r">{{ money(h.value) }}</td>
                          <td class="r hide-sm" [class.bad]="h.gain < 0">{{ h.gain_pct !== null ? plus(h.gain_pct) + pct(h.gain_pct) : '–' }}</td>
                          <td class="r" [class.bad]="(h.xirr ?? 0) < 0">{{ pct(real(h.xirr)) }}</td>
                          <td class="r hide-sm">{{ pct(h.weight_pct) }}</td>
                        </tr>
                      }</tbody>
                    </table>
                  } @else { <p class="empty">{{ b.id === null ? 'Every holding sits in a bucket.' : 'Nothing in this bucket yet. Edit holdings to add some.' }}</p> }
                </td></tr>
              }
              @if (picking() === b.id && b.id !== null) {
                <tr class="open"><td [attr.colspan]="cols()">
                  <form class="sheet stack picker" (ngSubmit)="saveMembers(b)">
                    <h3>Holdings in {{ b.name }}</h3>
                    <p class="lead">Tick what belongs in this lens. A holding may sit in several buckets, so nothing here takes it out of another.</p>
                    <label class="find"><app-icon name="search" [size]="16" /><input class="in" type="search" placeholder="Find a holding" [value]="q()" (input)="q.set($any($event.target).value)" aria-label="Find a holding by name" /></label>
                    <div class="list">
                      @for (p of candidates(); track p.id) {
                        <label class="tick"><input type="checkbox" [checked]="ticked().has(p.id)" (change)="tick(p.id, $any($event.target).checked)" />
                          <i class="dot" [style.background]="group(p.group).color"></i>
                          <span class="l"><b>{{ p.name }}</b><small>{{ group(p.group).name }}{{ elsewhere(p.id, b) ? ' · also in ' + elsewhere(p.id, b) : '' }}</small></span>
                          <span class="r">{{ money(p.value) }}</span></label>
                      } @empty { <p class="empty">{{ q() ? 'Nothing matches that.' : 'No open holding to pick from.' }}</p> }
                    </div>
                    <div class="row2">
                      <button class="btn main" [disabled]="busy()">Save {{ some(ticked().size, 'holding') }}</button>
                      <button type="button" class="btn line" (click)="picking.set(null)">Cancel</button>
                      <span class="grow"></span>
                      <span class="sumline">{{ money(tickedValue()) }} in this bucket</span>
                    </div>
                  </form>
                </td></tr>
              }
            }
          </tbody>
        </table></div>
        <p class="note">Bucket values can add up to more than the portfolio because a holding may sit in several. Return is XIRR over the bucket's own cash flows; "est." means there is no cash flow history, so it is the gain spread over the holding period. Vs expected is the return minus the expected return you typed, in percentage points.</p>
      </section>
    } @else {
      <!-- nothing yet -->
      <section class="panel">
        <span class="eyebrow">How it works</span><h2>No buckets yet</h2>
        <p class="lead">A bucket is a lens: a group of holdings you want to read together, with the return you expected of it. Core and Growth, or Equity and Debt, or any split that matches how you think. The page then shows each bucket's value, its XIRR and how far that is from what you expected.</p>
        <p class="lead">Nothing is moved and nothing is recommended. A holding can sit in several buckets at once, and the ones in none show up under "Not in a bucket".</p>
        @if (auth.canWrite()) { <button class="btn main" (click)="openManage()"><app-icon name="buckets" [size]="16" /> Manage buckets</button> }
        @else { <p class="note">Only a member who can write to this portfolio can add buckets.</p> }
      </section>
    }
  </div>

  <!-- Manage buckets -->
  @if (manage()) {
    <div class="scrim" (click)="away($event)">
      <div class="modal wide" role="dialog" aria-modal="true" aria-labelledby="manage-h">
        <div class="modal-head"><div><span class="eyebrow">Manage buckets</span><h2 id="manage-h">{{ drafts().length ? some(drafts().length, 'bucket') : 'Add your first bucket' }}</h2></div>
          <button class="btn icon line" aria-label="Close" (click)="manage.set(false)"><app-icon name="close" [size]="18" /></button></div>
        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
        @if (said()) { <p class="said" role="status">{{ said() }}</p> }

        <div class="drafts">
          @for (d of drafts(); track d.id; let i = $index) {
            <div class="draft" [class.dirty]="dirty(d)">
              <div class="fields">
                <label class="field"><span>Name</span><input class="in" maxlength="60" [name]="'n' + d.id" [(ngModel)]="d.name" required /></label>
                <label class="field"><span>Expected return, % a year</span><input class="in" type="number" inputmode="decimal" step="0.1" min="-5" max="25" [name]="'e' + d.id" [(ngModel)]="d.expected" placeholder="Leave blank for no verdict" /></label>
                <label class="field wide"><span>What this bucket is for</span><input class="in" maxlength="200" [name]="'d' + d.id" [(ngModel)]="d.description" placeholder="One line, optional" /></label>
              </div>
              <div class="acts">
                <span class="facts">{{ some(d.count, 'holding') }} · {{ money(d.value) }}</span>
                <span class="grow"></span>
                <button type="button" class="btn icon line" aria-label="Move up" [disabled]="i === 0 || busy()" (click)="move(i, -1)"><app-icon name="chevronUp" [size]="16" /></button>
                <button type="button" class="btn icon line" aria-label="Move down" [disabled]="i === drafts().length - 1 || busy()" (click)="move(i, 1)"><app-icon name="chevronDown" [size]="16" /></button>
                <button type="button" class="btn line danger" (click)="remove(d)" [disabled]="busy()">{{ sure() === d.id ? 'Yes, delete it' : 'Delete' }}</button>
                <button type="button" class="btn" [class.main]="dirty(d)" (click)="saveDraft(d)" [disabled]="!dirty(d) || !d.name.trim() || busy()">{{ dirty(d) ? 'Save' : 'Saved' }}</button>
              </div>
            </div>
          } @empty { <p class="empty">No bucket yet. Add one below.</p> }
        </div>

        <form class="sheet stack adder" (ngSubmit)="add()">
          <h3>Add a bucket</h3>
          <div class="pick presets" role="group" aria-label="Common names">@for (p of PRESETS; track p.name) { <button type="button" [class.on]="fresh.name === p.name" (click)="preset(p)">{{ p.name }}</button> }</div>
          <div class="fields">
            <label class="field"><span>Name</span><input class="in" maxlength="60" name="newName" [(ngModel)]="fresh.name" placeholder="Core, Growth, Real estate…" required /></label>
            <label class="field"><span>Expected return, % a year</span><input class="in" type="number" inputmode="decimal" step="0.1" min="-5" max="25" name="newExp" [(ngModel)]="fresh.expected" placeholder="Optional" /></label>
            <label class="field wide"><span>What this bucket is for</span><input class="in" maxlength="200" name="newDesc" [(ngModel)]="fresh.description" placeholder="One line, optional" /></label>
          </div>
          <div class="row2"><button class="btn main" [disabled]="!fresh.name.trim() || busy()"><app-icon name="plus" [size]="14" /> Add it</button></div>
          <p class="note">The expected return is what you signed up for when you put money in this bucket; each bucket's realised XIRR is measured against it. Leave it blank and the XIRR still shows, there is just no verdict beside it. Holdings go in from the table's Edit holdings.</p>
        </form>
        <div class="modal-foot"><button class="btn" (click)="manage.set(false)">Close</button></div>
      </div>
    </div>
  }`,
  styles: [`
    .panel-head .btn.main app-icon { margin-left: -2px; }
    .tiles.three { grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 4px; }
    .err { margin-top: 12px; } .said { font-weight: 600; margin-top: 12px; color: var(--text-2); font-size: 14px; }
    table.grid { font-variant-numeric: tabular-nums; }
    table.grid td.nm, table.grid th.nm { width: 100%; max-width: 0; }
    .name { display: flex; align-items: center; gap: 8px; min-height: 44px; min-width: 0; text-align: left; font: inherit; color: inherit; width: 100%; }
    .name > span { display: grid; min-width: 0; } .name b { font-weight: 600; } .name small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text-2); }
    .name app-icon { color: var(--muted); } .name.link b { color: var(--accent); }
    tr.on > td { background: var(--glass-2); }
    tr.open > td { background: none !important; padding: 0 0 12px; }
    table.inner { margin: 4px 0 0 0; font-size: 14px; } table.inner th { padding-top: 4px; } table.inner td { padding: 8px 10px; } table.inner .name { min-height: 40px; gap: 10px; }
    .bar.mix { width: 96px; height: 10px; } td .chip.est { min-height: 22px; font-size: 14px; padding: 0 7px; margin-left: 6px; color: var(--muted); cursor: help; vertical-align: 1px; }
    .txt.sm { min-height: 36px; gap: 5px; font-size: 14px; white-space: nowrap; } .short { display: none; }
    .empty { padding: 16px 0; text-align: center; color: var(--text-2); font-size: 14px; }
    .picker { margin-top: 8px; gap: 12px; } .picker h3, .adder h3 { font-size: 16px; font-weight: 600; } .picker .lead { margin-bottom: 0; }
    .find { position: relative; display: block; } .find app-icon { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); color: var(--muted); } .find .in { padding-left: 40px; }
    .list { max-height: min(50vh, 420px); overflow: auto; padding-right: 4px; } .list .tick { gap: 10px; padding: 2px 0; border-bottom: 1px solid var(--line); } .list .tick:last-child { border-bottom: 0; }
    .tick .l { flex: 1; min-width: 0; display: grid; } .tick .l b { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .tick .l small { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .tick .r { flex: none; font-variant-numeric: tabular-nums; } .grow { flex: 1; } .sumline { font-size: 14px; color: var(--text-2); }
    .drafts { display: grid; gap: 12px; margin-bottom: 16px; }
    .draft { display: grid; gap: 10px; padding: 14px; border-radius: var(--radius-sm); border: 1px solid var(--line); background: var(--glass-2); }
    .draft.dirty { border-color: color-mix(in srgb, var(--accent) 50%, transparent); }
    .fields { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 10px 12px; } .fields .wide { grid-column: 1 / -1; }
    .acts { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; } .facts { font-size: 14px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .btn.danger { color: var(--bad); border-color: color-mix(in srgb, var(--bad) 50%, transparent); }
    .adder { gap: 12px; } .presets button { min-height: 40px; font-size: 14px; }
    .modal .note { margin-top: 0; }
    @media (max-width: 640px) {
      .hide-sm { display: none; } .tiles.three { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .panel-head { flex-wrap: wrap; } .panel-head .btn.main { width: 100%; }
      td.nm { min-width: 130px; } td.nm small { max-width: 34vw; } td small.good, td small.bad { font-size: 14px; }
      .long { display: none; } .short { display: inline; } .txt.sm { min-height: 44px; }
      .fields { grid-template-columns: 1fr; } .acts .btn { min-height: 44px; } .presets button { min-height: 44px; }
    }
  `],
})
export class BucketsComponent {
  data = inject(Data);
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private api = inject(Api);
  money = money; pct = pct; some = some; group = group; PRESETS = PRESETS;
  abs = Math.abs;

  view = computed<BucketsView>(() => this.data.more()?.buckets ?? EMPTY);
  /** Buckets in the owner's order, then the computed row for what is in none. */
  rows = computed<Bucket[]>(() => [...this.view().buckets, this.view().unbucketed]);
  cols = computed(() => this.auth.canWrite() ? 8 : 7);

  /** The row whose holdings are listed, by key. */
  open = signal<string | null>(null);
  /** The bucket whose members are being picked. */
  picking = signal<number | null>(null);
  ticked = signal<Set<number>>(new Set());
  q = signal('');
  manage = signal(false);
  drafts = signal<Draft[]>([]);
  fresh = { name: '', expected: '', description: '' };
  sure = signal<number | null>(null);
  busy = signal(false);
  error = signal('');
  said = signal('');

  constructor() {
    // the Manage sheet follows the server's rows but keeps what is being typed
    effect(() => { const v = this.view(); untracked(() => this.sync(v)); });
  }

  key = (b: Bucket) => b.id === null ? 'none' : String(b.id);
  toggle(b: Bucket) { this.open.set(this.open() === this.key(b) ? null : this.key(b)); }

  // ── words and figures ──
  sub = (b: Bucket) => [some(b.count, 'holding'), pct(b.share_pct, 0) + ' of the portfolio', b.description].filter(Boolean).join(' · ');
  plus = (v: number) => v > 0 ? '+' : '';
  signed = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + money(Math.abs(v));
  /** A yearly rate as the Nominal | Real toggle wants it. */
  real = (v: number | null) => this.theme.real() ? realOf(v) : v;
  ret = (b: Bucket) => this.real(b.xirr);
  expected = (b: Bucket) => this.real(b.expected_return);
  /** Return minus expected, both on the same footing, so the column still adds up under Real. */
  vs = (b: Bucket): number | null => { const r = this.ret(b), e = this.expected(b); return r === null || e === null ? null : r - e; };
  vsText(b: Bucket): string {
    const v = this.vs(b);
    if (v === null) return '–';
    if (Math.abs(v) < 0.05) return 'on target';
    return `${v > 0 ? '+' : '−'}${Math.abs(v).toFixed(1)} pp ${v > 0 ? 'ahead' : 'behind'}`;
  }
  mixText = (b: Bucket) => `Equity ${pct(b.mix.equity, 0)} · Debt ${pct(b.mix.debt, 0)} · Alternate ${pct(b.mix.alternate, 0)}`;

  // ── picking members ──
  /** Open holdings a bucket can hold, largest first; cash and the wallet are not holdings. */
  private openPositions = computed<Position[]>(() => this.data.positions().filter(p => p.id > 0 && p.is_open && p.asset_class !== 'cash' && p.status !== 'wallet').sort((a, b) => b.value - a.value));
  candidates = computed(() => { const q = this.q().trim().toLowerCase(); return q ? this.openPositions().filter(p => p.name.toLowerCase().includes(q)) : this.openPositions(); });
  tickedValue = computed(() => { const t = this.ticked(); return this.openPositions().filter(p => t.has(p.id)).reduce((s, p) => s + p.value, 0); });
  /** The other buckets a holding already sits in, as names. */
  elsewhere(id: number, b: Bucket): string { return this.view().buckets.filter(x => x.id !== b.id && x.members.includes(id)).map(x => x.name).join(', '); }
  startMembers(b: Bucket) {
    if (b.id === null) return;
    if (this.picking() === b.id) { this.picking.set(null); return; }
    this.error.set(''); this.said.set(''); this.q.set('');
    this.ticked.set(new Set(b.members)); this.picking.set(b.id);
  }
  tick(id: number, on: boolean) { this.ticked.update(s => { const n = new Set(s); if (on) n.add(id); else n.delete(id); return n; }); }
  saveMembers(b: Bucket) {
    if (b.id === null) return;
    const members = [...this.ticked()];
    void this.act(() => this.api.put(`/buckets/${b.id}`, { members }), `${b.name} now holds ${some(members.length, 'holding')}.`, () => this.picking.set(null));
  }

  // ── the Manage sheet ──
  openManage() { this.error.set(''); this.said.set(''); this.sure.set(null); this.fresh = { name: '', expected: '', description: '' }; this.sync(this.view()); this.manage.set(true); }
  private sync(v: BucketsView) {
    const old = new Map(this.drafts().map(d => [d.id, d]));
    this.drafts.set(v.buckets.filter(b => b.id !== null).map(b => {
      const was = { name: b.name, expected: str(b.expected_return), description: b.description ?? '' }, o = old.get(b.id!);
      const keep = o && this.dirty(o);   // what is being typed survives a refresh
      return { id: b.id!, name: keep ? o.name : was.name, expected: keep ? o.expected : was.expected, description: keep ? o.description : was.description, was, count: b.count, value: b.value };
    }));
  }
  dirty = (d: Draft) => d.name.trim() !== d.was.name || (d.expected.trim() || '') !== d.was.expected || d.description.trim() !== d.was.description;
  private num(s: string): number | null { const t = s.trim(); return t === '' ? null : +t; }
  saveDraft(d: Draft) {
    if (!this.dirty(d) || !d.name.trim()) return;
    const to: Record<string, unknown> = {};
    if (d.name.trim() !== d.was.name) to['name'] = d.name.trim();
    if ((d.expected.trim() || '') !== d.was.expected) to['expected_return'] = this.num(d.expected);
    if (d.description.trim() !== d.was.description) to['description'] = d.description.trim() || null;
    void this.act(() => this.api.put(`/buckets/${d.id}`, to), `${d.name.trim()} saved.`, () => { d.was = { name: d.name.trim(), expected: d.expected.trim(), description: d.description.trim() }; this.drafts.set([...this.drafts()]); });
  }
  move(i: number, by: number) {
    const ids = this.drafts().map(d => d.id), j = i + by;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    const byId = new Map(this.drafts().map(d => [d.id, d]));
    this.drafts.set(ids.map(id => byId.get(id)!));   // reorder at once, then tell the server
    void this.act(() => this.api.put('/buckets/order', { ids }), 'Order saved.');
  }
  remove(d: Draft) {
    if (this.sure() !== d.id) { this.sure.set(d.id); return; }
    void this.act(() => this.api.del(`/buckets/${d.id}`), `${d.was.name} deleted. Its holdings are untouched.`, () => { this.sure.set(null); if (this.open() === String(d.id)) this.open.set(null); if (this.picking() === d.id) this.picking.set(null); });
  }
  preset(p: { name: string; description: string }) { this.fresh = { ...this.fresh, name: p.name, description: p.description }; }
  add() {
    const name = this.fresh.name.trim();
    if (!name) return;
    const body = { name, expected_return: this.num(this.fresh.expected), description: this.fresh.description.trim() || null, members: [] as number[] };
    void this.act(() => this.api.post('/buckets', body), `${name} added. Use Edit holdings in the table to put holdings in it.`, () => { this.fresh = { name: '', expected: '', description: '' }; });
  }

  private async act(f: () => Promise<unknown>, said: string, then?: () => void) {
    this.error.set(''); this.said.set(''); this.busy.set(true);
    try { await f(); this.said.set(said); then?.(); this.data.saved(); }
    catch (e) { this.error.set(reason(e)); }
    finally { this.busy.set(false); }
  }

  away(ev: Event) { if (ev.target === ev.currentTarget) this.manage.set(false); }
  @HostListener('document:keydown.escape') esc() { if (this.manage()) this.manage.set(false); else if (this.picking() !== null) this.picking.set(null); }
}
