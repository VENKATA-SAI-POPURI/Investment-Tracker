import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { map } from 'rxjs';

/** A place that exists in the menu before its page is built: says what it will hold and where that lives today. */
@Component({
  selector: 'page-soon',
  standalone: true,
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="page">
      <section class="panel soon">
        <span class="eyebrow">{{ title() }}</span>
        <h1>{{ title() }} is on its way</h1>
        <p>{{ text() }}</p>
        @if (link(); as l) { <a class="btn" [routerLink]="l.path">{{ l.label }}</a> }
      </section>
    </div>`,
  styles: [`.soon { display: grid; gap: 12px; justify-items: start; max-width: 560px; margin-top: 8px; }`],
})
export class SoonComponent {
  private route = inject(ActivatedRoute);
  private data = toSignal(this.route.data.pipe(map(d => d as { title?: string; text?: string; link?: { path: string; label: string } })), { initialValue: {} as { title?: string; text?: string; link?: { path: string; label: string } } });
  title = computed(() => this.data().title ?? 'This page');
  text = computed(() => this.data().text ?? 'It is part of the upgrade now being built.');
  link = computed(() => this.data().link ?? null);
}
