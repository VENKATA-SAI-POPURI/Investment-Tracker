import { ChangeDetectionStrategy, Component, ElementRef, afterNextRender, computed, inject, input, signal } from '@angular/core';
import { money } from '../data/words';

export interface Series { name: string; color: string; values: (number | null)[]; dash?: string; thin?: boolean; }
const PL = 60, PR = 14, PT = 12, PB = 26, H = 240;

/** Nice round steps for an axis: 1, 2, 2.5, 5 times a power of ten. */
function step(range: number, n: number): number {
  const raw = range / n, p = Math.pow(10, Math.floor(Math.log10(raw || 1))), r = raw / p;
  return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * p;
}
const when = (iso: string, long = false) => new Date(iso.length === 10 ? iso + 'T00:00:00' : iso).toLocaleDateString('en-IN', long ? { day: 'numeric', month: 'short', year: 'numeric' } : { month: 'short', year: '2-digit' });

/** Lines over time on one axis, with a crosshair that reads every line at the pointer, a legend and the same figures as a table. */
@Component({
  selector: 'time-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="wrap" (pointermove)="move($event)" (pointerleave)="hover.set(null)" (pointerdown)="move($event)">
    <svg [attr.viewBox]="'0 0 ' + w() + ' ' + H" [attr.width]="w()" [attr.height]="H" role="img" [attr.aria-label]="label()">
      @for (t of ticks(); track t.v) { <line [attr.x1]="PL" [attr.x2]="w() - PR" [attr.y1]="t.y" [attr.y2]="t.y" class="grid" /><text [attr.x]="PL - 8" [attr.y]="t.y + 4" class="tick" text-anchor="end">{{ t.text }}</text> }
      @for (x of xs(); track x.i) { <text [attr.x]="x.x" [attr.y]="H - 6" class="tick" text-anchor="middle">{{ x.text }}</text> }
      @for (s of paths(); track s.name) { <path [attr.d]="s.d" [attr.stroke]="s.color" [attr.stroke-dasharray]="s.dash ?? null" [attr.stroke-width]="s.thin ? 1.5 : 2" fill="none" stroke-linejoin="round" stroke-linecap="round" /> }
      @if (hover(); as h) {
        <line [attr.x1]="h.x" [attr.x2]="h.x" [attr.y1]="PT" [attr.y2]="H - PB" class="cross" />
        @for (p of h.points; track p.name) { <circle [attr.cx]="h.x" [attr.cy]="p.y" r="4.5" [attr.fill]="p.color" class="dot" /> }
      }
    </svg>
    @if (hover(); as h) {
      <div class="viz-tip" [style.left.px]="h.tipX" [style.top.px]="h.tipY"><div class="t-title">{{ h.date }}</div>
        @for (p of h.points; track p.name) { <div class="t-row"><small><i class="swatch" [style.background]="p.color"></i>{{ p.name }}</small><b>{{ fmt()(p.value) }}</b></div> }</div>
    }
  </div>
  @if (series().length > 1) {
    <div class="legend">@for (s of series(); track s.name) { <span><svg class="key" width="24" height="8" aria-hidden="true"><line x1="1" x2="23" y1="4" y2="4" [attr.stroke]="s.color" [attr.stroke-dasharray]="s.dash ?? null" [attr.stroke-width]="s.thin ? 1.5 : 2.5" stroke-linecap="round" /></svg>{{ s.name }}</span> }</div>
  }
  <details class="as-table"><summary>Show as a table</summary>
    <div class="table-wrap"><table class="grid"><thead><tr><th>Date</th>@for (s of series(); track s.name) { <th class="r">{{ s.name }}</th> }</tr></thead>
      <tbody>@for (r of rows(); track r.date) { <tr><td>{{ r.date }}</td>@for (v of r.values; track $index) { <td class="r">{{ v === null ? '–' : fmt()(v) }}</td> }</tr> }</tbody></table></div>
  </details>`,
  styles: [`
    :host { display: block; } .wrap { position: relative; } svg { display: block; width: 100%; height: auto; overflow: visible; }
    .grid { stroke: var(--grid); } .cross { stroke: var(--axis); stroke-dasharray: 3 3; } .dot { stroke: var(--card-solid); stroke-width: 2; }
    .legend { margin-top: 6px; } .legend span { display: inline-flex; align-items: center; } .key { display: inline-block; width: 24px; height: 8px; margin-right: 7px; flex: none; }
    .as-table summary { min-height: 40px; font-size: 14px; } .as-table table { font-size: 13.5px; }
  `],
})
export class ChartComponent {
  dates = input.required<string[]>();
  series = input.required<Series[]>();
  label = input('');
  fmt = input<(v: number) => string>(money);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly PL = PL; readonly PR = PR; readonly PT = PT; readonly PB = PB; readonly H = H;
  w = signal(640);
  hover = signal<{ x: number; i: number; date: string; tipX: number; tipY: number; points: { name: string; color: string; value: number; y: number }[] } | null>(null);

  constructor() {
    afterNextRender(() => {
      const ro = new ResizeObserver(es => { const cw = Math.round(es[0].contentRect.width); if (cw > 100) this.w.set(cw); });
      ro.observe(this.host.nativeElement);
    });
  }
  private range = computed(() => {
    const all = this.series().flatMap(s => s.values).filter((v): v is number => v !== null && isFinite(v));
    if (!all.length) return { lo: 0, hi: 1, st: 0.25 };
    let lo = Math.min(...all), hi = Math.max(...all);
    if (hi === lo) { hi = lo + 1; }
    const st = step(hi - lo, 4);
    lo = Math.floor(lo / st) * st; hi = Math.ceil(hi / st) * st;
    return { lo, hi, st };
  });
  private y = (v: number) => { const { lo, hi } = this.range(); return PT + (1 - (v - lo) / (hi - lo || 1)) * (H - PT - PB); };
  private x = (i: number) => { const n = this.dates().length; return PL + (n < 2 ? 0 : (i / (n - 1)) * (this.w() - PL - PR)); };
  ticks = computed(() => { const { lo, hi, st } = this.range(), out = []; for (let v = lo; v <= hi + st / 2; v += st) out.push({ v, y: this.y(v), text: this.fmt()(v) }); return out; });
  xs = computed(() => {
    const d = this.dates(), n = d.length, k = Math.min(n, Math.max(2, Math.floor((this.w() - PL - PR) / 110)));
    if (n < 2) return [];
    return Array.from({ length: k }, (_, j) => { const i = Math.round((j / (k - 1)) * (n - 1)); return { i, x: this.x(i), text: when(d[i]) }; });
  });
  paths = computed(() => this.series().map(s => {
    let d = '', pen = false;
    s.values.forEach((v, i) => { if (v === null || !isFinite(v)) { pen = false; return; } d += `${pen ? 'L' : 'M'}${this.x(i).toFixed(1)},${this.y(v).toFixed(1)}`; pen = true; });
    return { name: s.name, color: s.color, dash: s.dash, thin: s.thin, d };
  }));
  rows = computed(() => {
    const d = this.dates(), n = d.length, every = Math.max(1, Math.ceil(n / 24)), out = [];
    for (let i = 0; i < n; i += every) out.push({ date: when(d[i], true), values: this.series().map(s => s.values[i] ?? null) });
    if (n && (n - 1) % every) out.push({ date: when(d[n - 1], true), values: this.series().map(s => s.values[n - 1] ?? null) });
    return out;
  });

  move(e: PointerEvent) {
    const n = this.dates().length; if (n < 2) return;
    const box = (e.currentTarget as HTMLElement).getBoundingClientRect(), px = e.clientX - box.left;
    const i = Math.max(0, Math.min(n - 1, Math.round(((px - PL) / (this.w() - PL - PR)) * (n - 1))));
    const points = this.series().flatMap(s => { const v = s.values[i]; return v === null || v === undefined ? [] : [{ name: s.name, color: s.color, value: v, y: this.y(v) }]; });
    const tipX = e.clientX + 16 + 180 > innerWidth ? e.clientX - 196 : e.clientX + 16;
    this.hover.set({ x: this.x(i), i, date: when(this.dates()[i], true), tipX, tipY: e.clientY + 12, points });
  }
}
