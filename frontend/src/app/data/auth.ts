import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../environments/environment';
import { forget } from './cache';
import { Member, User } from './types';

const TOKEN = 'auth_token', USER = 'auth_user', MEMBER = 'portfolio';
const get = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const set = (k: string, v: string | null) => { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* private window: this visit only */ } };
const user = (): User | null => { try { return JSON.parse(get(USER) ?? 'null'); } catch { return null; } };

/** Who is signed in, and whose money is on screen (one member, or the whole family). */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  readonly token = signal(get(TOKEN));
  readonly user = signal<User | null>(user());
  readonly member = signal(get(MEMBER));
  readonly members = signal<Member[]>([]);

  readonly role = computed(() => this.user()?.role ?? 'guest');
  readonly isAdmin = computed(() => this.role() === 'admin');
  readonly canWrite = computed(() => this.role() !== 'guest');
  readonly canSwitch = computed(() => this.role() !== 'user');
  readonly showing = computed(() => {
    const email = this.member()?.toLowerCase();
    if (!this.canSwitch()) return this.user()?.name?.split(' ')[0] || 'You';
    return email ? this.nameOf(email) : 'Family';
  });
  readonly scope = computed(() => `${this.user()?.email ?? ''}|${this.canSwitch() ? this.member() ?? '' : ''}`);

  nameOf(email: string) { return this.members().find(m => m.email.toLowerCase() === email.toLowerCase())?.name.split(' ')[0] ?? email.split('@')[0]; }
  show(email: string | null) { set(MEMBER, email); this.member.set(email); }

  async signIn(credential: string) {
    const r = await firstValueFrom(this.http.post<{ token: string; user: User }>(environment.apiUrl + '/auth/google-login', { token: credential }));
    set(TOKEN, r.token);
    set(USER, JSON.stringify(r.user));
    this.user.set(r.user);
    this.token.set(r.token);
  }

  /** The server hands out a fresh session once a day; ignored if this one has ended or changed meanwhile. */
  renew(old: string | null, fresh: string) { if (old && this.token() === old) { set(TOKEN, fresh); this.token.set(fresh); } }

  /** For a lost phone: ends this person's sessions everywhere, this one too. */
  async signOutEverywhere() {
    await firstValueFrom(this.http.post(environment.apiUrl + '/auth/sign-out-everywhere', {}));
    this.signOut('Signed out on every device');
  }

  signOut(why?: string) {
    for (const k of [TOKEN, USER, MEMBER]) set(k, null);
    this.token.set(null);
    this.user.set(null);
    this.member.set(null);
    this.members.set([]);
    forget();
    void this.router.navigate(['/login'], why ? { queryParams: { reason: why } } : {});
  }
}

export const signedIn: CanActivateFn = () => inject(AuthService).token() ? true : inject(Router).createUrlTree(['/login']);
export const canWrite: CanActivateFn = () => inject(AuthService).canWrite() ? true : inject(Router).createUrlTree(['/']);
