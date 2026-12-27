import { ChangeDetectionStrategy, Component, ElementRef, OnDestroy, computed, inject, input, output, signal } from '@angular/core';
import { Router } from '@angular/router';
import { GroupKey, GroupRow, Point } from '../data/types';
import { group, money, pct } from '../data/words';

const ROW = 60;

/** The whole portfolio in one picture: each group is a layer, as thick as it is worth, over the years. The layers lead
 *  to their names on the right, which open the group. Dragging across shows what everything was worth that day. */
@Component({
  selector: 'layers-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="wrap" [style.height.px]="height()">
      <svg [attr.width]="w()" [attr.height]="height()" role="img" [attr.aria-label]="label()"
        (pointerdown)="scrub($event)" (pointermove)="scrub($event)" (pointerleave)="done()" (pointercancel)="done()" (pointerup)="touchDone($event)">
        <g class="bands">
          @for (l of layers(); track l.key) { <path [attr.d]="l.area" [attr.fill]="l.color" /> }
        </g>
        @for (l of layers(); track l.key) { <path [attr.d]="l.lead" [attr.stroke]="l.color" stroke-width="2.5" fill="none" /> }
        @if (cursor(); as c) { <line [attr.x1]="c.x" [attr.x2]="c.x" [attr.y1]="0" [attr.y2]="height()" stroke="#f2ede2" stroke-width="2" /> }
      </svg>
      <div class="names" [class.tight]="w() < 345">
        @for (l of layers(); track l.key) {
          <button [style.height.px]="row" (click)="open(l.key)">
            <i [style.background]="l.color" [style.view-transition-name]="going() === l.key ? 'band' : null"></i>
            <span class="n">{{ l.name }}</span><span class="v">{{ money(l.value) }}</span><span class="x" [class.bad]="(l.xirr ?? 0) <= -0.05">@if (l.xirr !== null) { {{ pct(l.xirr) }}/yr }</span>
          </button>
        }
      </div>
    </div>`,
  styles: [`
    :host { display: block; }
    .wrap { position: relative; }
    svg { position: absolute; inset: 0; touch-action: pan-y; cursor: crosshair; }
    .names { position: absolute; right: 0; top: 0; width: 47%; }
    button { position: relative; display: grid; grid-template-columns: 1fr auto; align-content: center; column-gap: 8px; width: 100%; padding-left: 14px; line-height: 1.3; }
    i { position: absolute; left: 0; top: 12px; bottom: 12px; width: 5px; border-radius: 3px; }
    .n { grid-column: 1 / -1; font-weight: 650; }
    .v, .x { font-size: 15.5px; color: var(--soft); white-space: nowrap; } .tight { width: 52%; } .tight .v, .tight .x { font-size: 14px; } .x.bad { color: var(--bad); }
    .bands { animation: rise .9s cubic-bezier(.2, .8, .2, 1); transform-origin: bottom; transform-box: fill-box; }
    @keyframes rise { from { transform: scaleY(.02); } }
    @media (hover: hover) { button:hover .n { text-decoration: underline; text-underline-offset: 4px; } }
    @media (min-width: 960px) { .names { width: 250px; } }
  `],
})
export class LayersComponent implements OnDestroy {
  groups = input.required<GroupRow[]>();
  series = input.required<Point[]>();
  /** The day under the finger, or null when not dragging. */
  at = output<Point | null>();

  readonly row = ROW;
  money = money;
  pct = pct;
  w = signal(350);
  going = signal<string | null>(null);
  cursor = signal<{ x: number } | null>(null);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  private router = inject(Router);
  private watch = new ResizeObserver(([e]) => { const w = Math.round(e.contentRect.width); if (w) this.w.set(w); });

  constructor() { this.watch.observe(this.host.nativeElement); }
  ngOnDestroy() { this.watch.disconnect(); }

  /** Largest at the bottom, so the picture stands on the biggest layer. */
  private order = computed(() => this.groups().filter(g => g.value > 0.5).sort((a, b) => a.value - b.value));
  height = computed(() => Math.max(this.order().length, 1) * ROW);
  /** Where the picture ends and the names begin. */
  private edge = computed(() => this.w() - (matchMedia('(min-width: 960px)').matches ? 250 : this.w() * (this.w() < 345 ? 0.52 : 0.47)) - 26);

  /** The history, thinned to what the width can show, always ending on today's figures. */
  private points = computed(() => {
    const s = this.series(), gap = Math.max(1, Math.floor(s.length / (this.edge() / 3)));
    const past = s.filter((_, i) => i % gap === 0);
    const now: Point = { date: s.at(-1)?.date ?? '', value: 0, net_invested: 0, groups: Object.fromEntries(this.order().map(g => [g.key, g.value])) };
    return past.length > 1 ? [...past.slice(0, -1), now] : [now, now];
  });

  layers = computed(() => {
    const pts = this.points(), up = [...this.order()].reverse(), H = this.height(), W = this.edge(), top = 10;
    const max = Math.max(...pts.map(p => up.reduce((s, g) => s + (p.groups?.[g.key] ?? 0), 0)), 1);
    const x = (i: number) => (i / (pts.length - 1)) * W, y = (v: number) => H - (v / max) * (H - top);
    let base = pts.map(() => 0);
    const out = up.map((g, n) => {
      const next = pts.map((p, i) => base[i] + (p.groups?.[g.key] ?? 0));
      const line = (v: number[]) => v.map((a, i) => `${x(i).toFixed(1)},${y(a).toFixed(1)}`);
      const area = `M${line(next).join('L')}L${line(base).reverse().join('L')}Z`;
      const mid = (y(next.at(-1)!) + y(base.at(-1)!)) / 2, name = H - (n + 0.5) * ROW, x2 = W + 26;
      base = next;
      return { key: g.key, name: group(g.key).name, color: group(g.key).color, value: g.value, xirr: g.xirr, area,
        lead: `M${W},${mid.toFixed(1)}C${W + 15},${mid.toFixed(1)} ${W + 9},${name} ${x2},${name}` };
    });
    return out.reverse();
  });

  label = computed(() => 'What each group is worth over time. Now: ' + [...this.layers()].reverse().map(l => `${l.name} ${money(l.value)}`).join(', '));

  scrub(e: PointerEvent) {
    const s = this.series();
    if (s.length < 2 || (e.pointerType === 'pen' && !e.buttons)) return;
    const x = Math.max(0, Math.min(this.edge(), e.offsetX));
    if (e.offsetX > this.edge() + 4) return this.done();
    this.cursor.set({ x });
    this.at.emit(s[Math.round((x / this.edge()) * (s.length - 1))]);
  }
  touchDone(e: PointerEvent) { if (e.pointerType !== 'mouse') this.done(); }
  done() { this.cursor.set(null); this.at.emit(null); }

  open(key: GroupKey) {
    this.going.set(key);
    setTimeout(() => void this.router.navigate(['/g', key]));
  }
}
