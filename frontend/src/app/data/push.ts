import { Injectable, inject, signal } from '@angular/core';
import { SwPush } from '@angular/service-worker';
import { firstValueFrom } from 'rxjs';
import { Api, reason } from './api';

/** Alerts on this phone. They need the installed app, the browser's permission and keys on the server. */
@Injectable({ providedIn: 'root' })
export class Push {
  private api = inject(Api);
  private sw = inject(SwPush);
  readonly can = this.sw.isEnabled && 'PushManager' in window;
  readonly ready = signal(false);
  readonly on = signal(false);
  readonly problem = signal('');
  private key = '';

  constructor() { if (this.can) this.sw.subscription.subscribe(s => this.on.set(!!s)); }
  async load() {
    try { const c = await this.api.get<{ available: boolean; public_key: string }>('/push/config'); this.ready.set(c.available); this.key = c.public_key; } catch { this.ready.set(false); }
  }
  async toggle() {
    this.problem.set('');
    try {
      if (this.on()) {
        const s = await firstValueFrom(this.sw.subscription);
        await this.api.post('/push/unsubscribe', { endpoint: s?.endpoint ?? null, all: false });
        await this.sw.unsubscribe();
      } else {
        const s = await this.sw.requestSubscription({ serverPublicKey: this.key });
        await this.api.post('/push/subscribe', { subscription: s.toJSON() });
      }
    } catch (e) { this.problem.set(Notification.permission === 'denied' ? 'Notifications are blocked for this app in your phone settings.' : reason(e)); }
  }
}
