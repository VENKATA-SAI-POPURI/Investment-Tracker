import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** One line over time, with an optional level to compare with (what you paid). */
@Component({
  selector: 'line-chart',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 400 130" preserveAspectRatio="none" role="img" [attr.aria-label]="label()">
      @if (d(); as p) {
        @if (p.level !== null) { <line x1="0" x2="400" [attr.y1]="p.level" [attr.y2]="p.level" stroke="var(--dim)" stroke-width="2" stroke-dasharray="6 6" vector-effect="non-scaling-stroke" /> }
        <path [attr.d]="p.line" fill="none" [attr.stroke]="color()" stroke-width="3" vector-effect="non-scaling-stroke" stroke-linejoin="round" />
      }</svg>`,
  styles: [`:host { display: block; } svg { width: 100%; height: 130px; display: block; overflow: visible; }`],
})
export class LineComponent {
  values = input.required<number[]>();
  level = input<number | null>(null);
  color = input('var(--act)');
  label = input('');
  d = computed(() => {
    const v = this.values(), l = this.level();
    if (v.length < 2) return null;
    const all = l === null ? v : [...v, l], lo = Math.min(...all), hi = Math.max(...all), y = (a: number) => 124 - ((a - lo) / (hi - lo || 1)) * 118;
    return { line: 'M' + v.map((a, i) => `${((i / (v.length - 1)) * 400).toFixed(1)},${y(a).toFixed(1)}`).join('L'), level: l === null ? null : y(l) };
  });
}
