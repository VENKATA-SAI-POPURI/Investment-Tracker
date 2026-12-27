import { ChangeDetectionStrategy, Component, NgZone, OnInit, inject, input, signal } from '@angular/core';
import { Router } from '@angular/router';
import { reason } from '../data/api';
import { AuthService } from '../data/auth';
import { GROUPS } from '../data/words';

declare global { interface Window { google?: any; } }
const CLIENT_ID = '264259769121-grmgud6svdqkbi2o58rsoqmjg6f04cka.apps.googleusercontent.com';

@Component({
  selector: 'page-login',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <main><div class="in-l"><h1>All your family's money, in one picture</h1>
    @if (why()) { <p role="status">{{ why() }}.</p> }
    <div id="google" class="g"></div>
    @if (busy()) { <p role="status">Signing you in…</p> }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }</div></main>
  <svg viewBox="0 0 400 300" preserveAspectRatio="none" aria-hidden="true">@for (l of layers; track l.d) { <path [attr.d]="l.d" [attr.fill]="l.c" /> }</svg>`,
  styles: [`:host { display: grid; grid-template-rows: 1fr 42vh; min-height: 100dvh; } main { display: grid; align-content: center; padding: 32px var(--pad); } .in-l { display: grid; gap: 22px; max-width: 420px; } h1 { font-size: 36px; } .g { min-height: 44px; color-scheme: light; } svg { width: 100%; height: 100%; display: block; }`],
})
export class LoginComponent implements OnInit {
  why = input<string | undefined>(undefined, { alias: 'reason' });
  private auth = inject(AuthService);
  private router = inject(Router);
  private zone = inject(NgZone);
  busy = signal(false);
  error = signal('');
  layers = Object.values(GROUPS).map((g, i) => ({ c: g.color, d: `M0,300L0,${280 - i * 9}C120,${270 - i * 17} 240,${262 - i * 30} 400,${250 - i * 41}L400,300Z` })).reverse();

  ngOnInit() {
    if (this.auth.token()) { void this.router.navigate(['/']); return; }
    const s = document.createElement('script');
    s.src = 'https://accounts.google.com/gsi/client';
    s.async = true;
    s.onload = () => {
      window.google?.accounts.id.initialize({ client_id: CLIENT_ID, callback: (r: any) => this.zone.run(() => this.signIn(r?.credential)) });
      const el = document.getElementById('google');
      if (el) window.google?.accounts.id.renderButton(el, { theme: 'outline', size: 'large', shape: 'pill', width: 300, text: 'signin_with' });
    };
    s.onerror = () => this.zone.run(() => this.error.set("Google sign-in didn't load. Check your connection and reload."));
    document.head.appendChild(s);
  }
  private async signIn(credential?: string) {
    if (!credential) return;
    this.busy.set(true); this.error.set('');
    try { await this.auth.signIn(credential); void this.router.navigate(['/']); } catch (e) { this.error.set(reason(e)); } finally { this.busy.set(false); }
  }
}
