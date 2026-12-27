import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';

export interface Part { id: string | number; value: number; color: string; }
const C = 143, R = 122, LEAST = 0.008;
const at = (r: number, t: number, c = C) => `${(c + r * Math.sin(t * 2 * Math.PI)).toFixed(2)},${(c - r * Math.cos(t * 2 * Math.PI)).toFixed(2)}`;
/** Part of a circle, from and to given as shares of a full turn, starting at the top. */
export const arc = (r: number, a: number, b: number, c = C) => `M${at(r, a, c)}A${r},${r} 0 ${b - a > 0.5 ? 1 : 0} 1 ${at(r, Math.min(b, a + 0.9999), c)}`;
const TICKS = Array.from({ length: 60 }, (_, i) => `M${at(137, i / 60)}L${at(i % 5 ? 134 : 131.5, i / 60)}`).join('');

/** What a total is made of: one ring, cut in proportion, with the figure in the middle. */
@Component({
  selector: 'ring-dial',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[class.first]': 'first' },
  template: `<svg viewBox="0 0 286 286" aria-hidden="true"><path [attr.d]="ticks" class="ticks" />
      @for (a of arcs(); track a.id) { <path pathLength="1" [attr.d]="a.d" [style.stroke]="a.color" [style.--from]="a.from" [style.--share]="a.share" [class.tap]="taps()" (click)="picked.emit(a.id)" /> }</svg>
    <div class="c"><ng-content /></div>`,
  styles: [`
    :host { display: block; position: relative; width: min(270px, 74vw); margin: 0 auto; view-transition-name: dial; }
    svg { display: block; width: 100%; overflow: visible; } path { fill: none; stroke-width: 18; } :host(.first) path:not(.ticks) { animation: draw calc(var(--share) * .4s) linear calc(var(--from) * .4s) backwards; } .tap { cursor: pointer; transition: stroke-width .15s; }
    .ticks { stroke: #ffffff30; stroke-width: 1; }
    @media (hover: hover) { .tap:hover { stroke-width: 24; } }
    .c { position: absolute; inset: 0; display: grid; align-content: center; justify-items: center; gap: 2px; text-align: center; padding: 0 38px; pointer-events: none; }
    @keyframes draw { from { stroke-dasharray: 0 1; } to { stroke-dasharray: 1 0; } }
  `],
})
export class DialComponent {
  /** The ring draws itself when the app opens, and is simply there every time after. */
  private static drawn = false;
  first = !DialComponent.drawn;
  constructor() { DialComponent.drawn = true; }
  parts = input.required<Part[]>();
  /** Whether a part of the ring can be tapped. */
  taps = input(true);
  picked = output<string | number>();
  ticks = TICKS;
  arcs = computed(() => {
    const p = this.parts().filter(x => x.value > 0), sum = p.reduce((s, x) => s + x.value, 0) || 1;
    const size = p.map(x => Math.max(x.value / sum, LEAST)), all = size.reduce((s, x) => s + x, 0), gap = p.length > 1 ? Math.min(0.004, 0.1 / p.length) : 0;
    let from = 0;
    return p.map((x, i) => {
      const share = size[i] / all, a = from; from += share;
      const cut = Math.min(gap, share * 0.3);
      return { id: x.id, color: x.color, from: a, share, d: arc(R, a + cut, a + share - cut) };
    });
  });
}
