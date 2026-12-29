import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Api, reason } from '../data/api';
import { AuthService } from '../data/auth';
import { FAQ, FaqItem, FaqSection } from '../data/faq';
import { some } from '../data/words';
import { IconComponent } from '../parts/icon.component';

type Kind = 'bug' | 'idea' | 'question' | 'other';
interface Hit { section: FaqSection; item: FaqItem; }

const KINDS: { key: Kind; label: string; hint: string }[] = [
  { key: 'bug', label: 'Bug', hint: 'Something is wrong or broken. Say what you did, what you expected and what you saw instead.' },
  { key: 'idea', label: 'Idea', hint: 'Something the app could do, or do better.' },
  { key: 'question', label: 'Question', hint: 'Something the answers above did not cover.' },
  { key: 'other', label: 'Other', hint: 'Anything else the admin should hear.' },
];
const MIN = 5, MAX = 4000;

/** Help: how every number is worked out, searchable, in the app's own words; and a way to tell the admin what you saw
 *  that sends no figure from the book. */
@Component({
  selector: 'page-help',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page stack">
    <section class="panel">
      <span class="eyebrow">Help</span>
      <h2>How the numbers are worked out</h2>
      <p class="lead">What each page measures, what it leaves out and why, and what to do when something looks wrong. {{ some(count, 'question') }} in {{ some(faq.length, 'section') }}, written for this app and its own engines; nothing here is advice.</p>
      <label class="field search"><span class="sr">Search the questions</span>
        <app-icon name="search" [size]="18" aria-hidden="true" />
        <input class="in" type="search" name="q" autocomplete="off" placeholder='Search: try "XIRR", "CAS", "112A"' [ngModel]="q()" (ngModelChange)="q.set($event)" />
      </label>
    </section>

    @if (q().trim()) {
      <section class="panel" aria-live="polite">
        <div class="panel-head"><div><span class="eyebrow">Search</span><h2>{{ hits().length ? some(hits().length, 'question') + ' match' : 'Nothing matches' }}</h2></div>
          <button class="txt sm" (click)="q.set('')">Clear</button></div>
        @if (hits().length) {
          <div class="qs">@for (h of hits(); track h.section.key + h.item.q) {
            <details open>
              <summary><span class="chip">{{ h.section.title }}</span><span class="qt">{{ h.item.q }}</span></summary>
              <div class="ans">@for (p of h.item.a; track $index) { <p>{{ p }}</p> }</div>
            </details>
          }</div>
        } @else {
          <p class="empty">No question mentions "{{ q().trim() }}". Try a shorter word, or ask below and the admin will answer.</p>
        }
      </section>
    } @else {
      @for (s of faq; track s.key) {
        <section class="panel sec" [id]="'faq-' + s.key">
          <button class="sec-head" (click)="toggle(s.key)" [attr.aria-expanded]="open() === s.key" [attr.aria-controls]="'qs-' + s.key">
            <span class="ic"><app-icon [name]="s.icon" [size]="20" /></span>
            <span class="l"><span class="eyebrow">{{ s.title }}</span><span class="n">{{ some(s.items.length, 'question') }}</span></span>
            <app-icon [name]="open() === s.key ? 'chevronLeft' : 'chevronRight'" [size]="18" class="chev" />
          </button>
          @if (open() === s.key) {
            <div class="qs" [id]="'qs-' + s.key">@for (i of s.items; track i.q) {
              <details>
                <summary><span class="qt">{{ i.q }}</span></summary>
                <div class="ans">@for (p of i.a; track $index) { <p>{{ p }}</p> }</div>
              </details>
            }</div>
          }
        </section>
      }
    }

    <section class="panel">
      <span class="eyebrow">Still stuck?</span>
      <h2>Two things fix nearly everything.</h2>
      <p class="lead">Most wrong figures come from a missing statement: a year of CAS, a passbook, a split that was never entered. Import it and the number mends itself. If it does not, say what you saw.</p>
      <div class="row2">
        <a class="btn" routerLink="/import"><app-icon name="import" [size]="16" /> Go to Import</a>
        <button class="btn main" type="button" (click)="toForm()"><app-icon name="edit" [size]="16" /> Report what you saw</button>
      </div>
    </section>

    <section class="panel" id="feedback">
      <span class="eyebrow">Feedback</span>
      <h2>Tell the admin</h2>
      <div class="notice"><app-icon name="lock" [size]="18" /><div>Nothing from your book is attached: this sends your message, the page you were on and your browser's version. No holding, folio, balance or PAN leaves here, so describe a number rather than pasting it.</div></div>
      <form class="sheet form" (ngSubmit)="send()">
        <div class="field">
          <span>What is this?</span>
          <div class="seg kinds" role="group" aria-label="What is this?">@for (k of kinds; track k.key) { <button type="button" [class.on]="kind() === k.key" [attr.aria-pressed]="kind() === k.key" (click)="kind.set(k.key)">{{ k.label }}</button> }</div>
          <p class="hint">{{ hint() }}</p>
        </div>
        <label class="field"><span>Your message</span>
          <textarea class="in" name="message" rows="5" [maxlength]="max" [ngModel]="message()" (ngModelChange)="message.set($event)" placeholder="What happened, on which page, and what you expected"></textarea>
          <span class="hint">{{ left() }}</span></label>
        @if (error()) { <p class="err" role="alert">{{ error() }}</p> }
        @if (said()) { <p class="said" role="status"><app-icon name="check" [size]="16" /> {{ said() }}</p> }
        <div class="row2">
          <button class="btn main" type="submit" [disabled]="!ready() || busy()">{{ busy() ? 'Sending' : 'Send' }}</button>
          <span class="who">Read by {{ readers() }}.</span>
        </div>
      </form>
    </section>
  </div>`,
  styles: [`
    .search { position: relative; margin-top: 12px; }
    .search app-icon { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); color: var(--muted); pointer-events: none; }
    .search .in { padding-left: 42px; }
    .sec { padding: 0; } .sec .qs { padding: 0 20px 10px; }
    .sec-head { display: flex; align-items: center; gap: 14px; width: 100%; min-height: 64px; padding: 14px 20px; text-align: left; border-radius: var(--radius); }
    .sec-head .ic { display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 12px; background: var(--accent-soft); color: var(--accent); flex: none; }
    .sec-head .l { flex: 1; min-width: 0; display: grid; gap: 2px; } .sec-head .n { font-size: 14px; color: var(--text-2); }
    .sec-head .chev { color: var(--muted); } .sec-head[aria-expanded="true"] .chev { transform: rotate(90deg); } .sec-head[aria-expanded="false"] .chev { transform: rotate(0); }
    .qs details { border-top: 1px solid var(--line); } .qs details:first-child { border-top: 0; }
    .qs summary { min-height: 48px; padding: 10px 0; gap: 10px; font-size: 15px; font-weight: 600; color: var(--text); line-height: 1.35; align-items: flex-start; }
    .qs summary .qt { flex: 1; padding-top: 2px; } .qs summary::before { content: '+'; width: 22px; flex: none; color: var(--accent); font-size: 18px; line-height: 1.2; }
    .qs details[open] summary::before { content: '\u2212'; }
    .qs summary::after { display: none; } .qs summary .chip { flex: none; margin-top: 1px; }
    .ans { padding: 0 0 14px 22px; } .ans p { font-size: 14.5px; line-height: 1.55; color: var(--text-2); } .ans p + p { margin-top: 8px; }
    .form { margin-top: 14px; display: grid; gap: 14px; }
    .kinds { flex-wrap: wrap; } .kinds button { min-height: 44px; flex: 1 1 auto; }
    .hint { font-size: 14px; color: var(--muted); }
    textarea.in { min-height: 140px; resize: vertical; line-height: 1.45; }
    .said { display: inline-flex; align-items: center; gap: 8px; color: var(--good); font-weight: 600; }
    .who { font-size: 14px; color: var(--muted); }
    .empty { font-size: 14.5px; color: var(--text-2); }
    .row2 .btn { flex: 1 1 200px; }
    @media (max-width: 640px) { .ans { padding-left: 0; } .row2 { flex-direction: column; align-items: stretch; } .row2 .btn { width: 100%; flex: 0 0 auto; } }
  `],
})
export class HelpComponent {
  private api = inject(Api);
  private router = inject(Router);
  readonly auth = inject(AuthService);

  readonly faq = FAQ;
  readonly count = FAQ.reduce((n, s) => n + s.items.length, 0);
  readonly kinds = KINDS;
  readonly max = MAX;
  some = some;

  /** The page the reader came from, for the admin; the title when there is none. */
  private readonly from = this.router.getCurrentNavigation()?.previousNavigation?.finalUrl?.toString() || document.title;

  q = signal('');
  open = signal<string>(FAQ[0].key);
  hits = computed<Hit[]>(() => {
    const words = this.q().trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const out: Hit[] = [];
    for (const section of FAQ) for (const item of section.items) {
      const text = (item.q + ' ' + item.a.join(' ')).toLowerCase();
      if (words.every(w => text.includes(w))) out.push({ section, item });
    }
    // a hit in the question itself first
    const inQ = (h: Hit) => words.some(w => h.item.q.toLowerCase().includes(w));
    return out.sort((a, b) => Number(inQ(b)) - Number(inQ(a)));
  });
  toggle(key: string) { this.open.set(this.open() === key ? '' : key); }

  kind = signal<Kind>('bug');
  message = signal('');
  busy = signal(false);
  said = signal('');
  error = signal('');
  hint = computed(() => KINDS.find(k => k.key === this.kind())!.hint);
  ready = computed(() => this.message().trim().length >= MIN);
  left = computed(() => { const n = this.message().trim().length; return n < MIN ? `At least ${MIN} characters.` : n > MAX - 200 ? `${MAX - n} characters left.` : ''; });
  /** Who reads it: the admins by first name, or "the admin" when the list is not known. */
  readers = computed(() => {
    const names = this.auth.members().filter(m => m.role === 'admin').map(m => m.name.split(' ')[0]);
    return names.length ? (names.length === 1 ? names[0] : names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1]) : 'the admin';
  });

  toForm() {
    document.getElementById('feedback')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
    setTimeout(() => (document.querySelector('#feedback textarea') as HTMLTextAreaElement | null)?.focus({ preventScroll: true }), 350);
  }

  async send() {
    if (!this.ready() || this.busy()) return;
    this.busy.set(true); this.error.set(''); this.said.set('');
    try {
      const r = await this.api.post<{ id: number; message: string }>('/feedback', {
        kind: this.kind(), message: this.message().trim(), page: this.from.slice(0, 120), ua: navigator.userAgent.slice(0, 300),
      });
      this.said.set(r.message || 'Sent.');
      this.message.set('');
    } catch (e) { this.error.set(reason(e)); }
    finally { this.busy.set(false); }
  }
}
