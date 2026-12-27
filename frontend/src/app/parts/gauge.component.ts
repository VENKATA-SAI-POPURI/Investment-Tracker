import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { arc } from './dial.component';

/** One or two small rings, each filled to its share, with an optional mark for where it should be. */
@Component({
  selector: 'ring-gauge',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 104 104" aria-hidden="true">@for (r of drawn(); track $index) { <path [attr.d]="r.track" class="track" />@if (r.fill) { <path [attr.d]="r.fill" [style.stroke]="r.color" stroke-linecap="round" /> }@if (r.mark) { <path [attr.d]="r.mark" class="mark" /> } }</svg>`,
  styles: [`:host { display: block; } svg { display: block; width: 100%; } path { fill: none; stroke-width: 9; } .track { stroke: var(--track); } .mark { stroke: var(--text); stroke-width: 13; }`],
})
export class GaugeComponent {
  rings = input.required<{ share: number; color: string; mark?: number | null }[]>();
  drawn = computed(() => this.rings().map((g, i) => {
    const r = 45 - i * 14, v = Math.max(0, Math.min(1, g.share)), m = g.mark ?? null;
    return { color: g.color, track: arc(r, 0, 1, 52), fill: v > 0.002 ? arc(r, 0, v, 52) : '', mark: m === null ? '' : arc(r, m - 0.35 / r, m + 0.35 / r, 52) };
  }));
}
