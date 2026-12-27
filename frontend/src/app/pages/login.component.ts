import { ChangeDetectionStrategy, Component, NgZone, OnInit, inject, input, signal } from '@angular/core';
import { Router } from '@angular/router';
import { reason } from '../data/api';
import { AuthService } from '../data/auth';
import { GROUPS } from '../data/words';
import { DialComponent } from '../parts/dial.component';

declare global { interface Window { google?: any; } }
const CLIENT_ID = '264259769121-grmgud6svdqkbi2o58rsoqmjg6f04cka.apps.googleusercontent.com';

@Component({
  selector: 'page-login',
  standalone: true,
  imports: [DialComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <main><ring-dial [parts]="ring" [taps]="false" /><div class="in-l"><h1>All your family's money, in one picture</h1>
    @if (why()) { <p role="status">{{ why() }}.</p> }
    <div id="google" class="g"></div>
    @if (busy()) { <p role="status">Signing you in…</p> }
    @if (error()) { <p class="err" role="alert">{{ error() }}</p> }</div></main>`,
  styles: [`main { display: grid; gap: 40px; align-content: center; justify-items: center; min-height: 100dvh; padding: 32px var(--pad); } .in-l { display: grid; gap: 20px; justify-items: center; text-align: center; max-width: 340px; } h1 { text-wrap: balance; } .g { min-height: 44px; color-scheme: light; }`],
})
export class LoginComponent implements OnInit {
  why = input<string | undefined>(undefined, { alias: 'reason' });
  private auth = inject(AuthService);
  private router = inject(Router);
  private zone = inject(NgZone);
  busy = signal(false);
  error = signal('');
  ring = Object.values(GROUPS).map((g, i) => ({ id: i, value: [32, 21, 14, 12, 11, 8, 4][i], color: g.color }));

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
