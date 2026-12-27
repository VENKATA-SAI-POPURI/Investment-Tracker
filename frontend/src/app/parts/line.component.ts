import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** One line over time, with an optional level (what you paid) or a second line to compare with. */
@Component({
  selector: 'line-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 400 120" preserveAspectRatio="none" role="img" [attr.aria-label]="label()">
      @if (d(); as p) {
        @if (p.level !== null) { <line x1="0" x2="400" [attr.y1]="p.level" [attr.y2]="p.level" stroke="var(--dim)" stroke-width="1.5" stroke-dasharray="5 6" vector-effect="non-scaling-stroke" /> }
        @if (p.other) { <path [attr.d]="p.other" stroke="var(--dim)" stroke-width="2" /> }
        <path [attr.d]="p.line" [attr.stroke]="color()" stroke-width="2.5" />
      }</svg>`,
  styles: [`:host { display: block; } svg { width: 100%; height: 120px; display: block; overflow: visible; } path { fill: none; vector-effect: non-scaling-stroke; stroke-linejoin: round; }`],
})
export class LineComponent {
  values = input.required<number[]>();
  other = input<number[]>([]);
  level = input<number | null>(null);
  color = input('var(--act)');
  label = input('');
  d = computed(() => {
    const v = this.values(), o = this.other(), l = this.level();
    if (v.length < 2) return null;
    const all = [...v, ...o, ...(l === null ? [] : [l])], lo = Math.min(...all), hi = Math.max(...all), y = (a: number) => 116 - ((a - lo) / (hi - lo || 1)) * 112;
    const line = (q: number[]) => 'M' + q.map((a, i) => `${((i / (q.length - 1)) * 400).toFixed(1)},${y(a).toFixed(1)}`).join('L');
    return { line: line(v), other: o.length > 1 ? line(o) : '', level: l === null ? null : y(l) };
  });
}
