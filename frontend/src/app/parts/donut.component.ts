import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { Part, arc } from './dial.component';

/** A small ring cut in proportion, with room in the middle for the total. The names live in the table beside it. */
@Component({
  selector: 'ring-donut',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 104 104" role="img" [attr.aria-label]="label()">
      <circle cx="52" cy="52" r="42" class="track" />
      @for (a of arcs(); track a.id) { <path [attr.d]="a.d" [style.stroke]="a.color" [class.dim]="lit() !== null && lit() !== a.id" (click)="picked.emit(a.id)" /> }
    </svg><div class="c"><ng-content /></div>`,
  styles: [`
    :host { display: block; position: relative; width: 100%; max-width: 200px; margin: 0 auto; }
    svg { display: block; width: 100%; overflow: visible; } path, circle { fill: none; stroke-width: 14; } .track { stroke: var(--track); }
    path { cursor: pointer; transition: opacity .12s, stroke-width .12s; } path:hover { stroke-width: 17; } path.dim { opacity: .35; }
    .c { position: absolute; inset: 0; display: grid; align-content: center; justify-items: center; text-align: center; padding: 0 28px; pointer-events: none; }
  `],
})
export class DonutComponent {
  parts = input.required<Part[]>();
  label = input('');
  /** The part the table is pointing at, so the ring can dim the rest. */
  lit = input<string | number | null>(null);
  picked = output<string | number>();
  arcs = computed(() => {
    const p = this.parts().filter(x => x.value > 0), sum = p.reduce((s, x) => s + x.value, 0) || 1, gap = p.length > 1 ? 0.006 : 0;
    let from = 0;
    return p.map(x => { const share = x.value / sum, a = from; from += share; const cut = Math.min(gap, share * 0.3); return { id: x.id, color: x.color, d: arc(42, a + cut, Math.max(a + cut + 0.002, a + share - cut), 52) }; });
  });
}
