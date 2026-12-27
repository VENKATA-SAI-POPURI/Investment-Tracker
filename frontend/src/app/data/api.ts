import { HttpClient, HttpErrorResponse, HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { catchError, firstValueFrom, tap, throwError } from 'rxjs';
import { environment } from '../../environments/environment';
import { AuthService } from './auth';

type Query = Record<string, string | number | boolean | null | undefined>;

/** Calls to the server, as promises. */
@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);
  private url = (path: string) => environment.apiUrl + path;

  /** `whose` reads another member's figures ("family" for everyone's) than the one on screen. */
  get<T>(path: string, q: Query = {}, whose?: string): Promise<T> {
    const params = Object.fromEntries(Object.entries(q).filter(([, v]) => v !== null && v !== undefined && v !== '')) as Record<string, string | number | boolean>;
    return firstValueFrom(this.http.get<T>(this.url(path), { params, headers: whose ? { 'X-Portfolio': whose } : {} }));
  }
  post<T>(path: string, body: unknown = {}): Promise<T> { return firstValueFrom(this.http.post<T>(this.url(path), body)); }
  put<T>(path: string, body: unknown): Promise<T> { return firstValueFrom(this.http.put<T>(this.url(path), body)); }
  patch<T>(path: string, body: unknown): Promise<T> { return firstValueFrom(this.http.patch<T>(this.url(path), body)); }
  del<T>(path: string): Promise<T> { return firstValueFrom(this.http.delete<T>(this.url(path))); }

  /** Download a file the server makes (a report, a backup). */
  async file(path: string, name: string, q: Query = {}) {
    const params = Object.fromEntries(Object.entries(q).filter(([, v]) => v !== null && v !== undefined && v !== '')) as Record<string, string | number | boolean>;
    const blob = await firstValueFrom(this.http.get(this.url(path), { params, responseType: 'blob' }));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const token = auth.token();
  const setHeaders: Record<string, string> = {};
  if (token) setHeaders['Authorization'] = `Bearer ${token}`;
  if (auth.canSwitch() && auth.member() && !req.headers.has('X-Portfolio')) setHeaders['X-Portfolio'] = auth.member()!;
  return next(req.clone({ setHeaders })).pipe(tap(r => {
    const fresh = r instanceof HttpResponse && r.headers.get('X-Session-Token');
    if (fresh) auth.renew(token, fresh);
  }), catchError((e: HttpErrorResponse) => {
    if (e.status === 401 && token && !req.url.endsWith('/auth/google-login')) auth.signOut(e.error?.error || 'Please sign in again');
    return throwError(() => e);
  }));
};

/** What went wrong, in words the reader can act on. */
export function reason(e: unknown): string {
  if (e instanceof HttpErrorResponse) return e.status === 0 ? "Can't reach the server. Check your connection and try again." : e.error?.error || 'The server had a problem. Try again.';
  return (e as Error)?.message || 'Something went wrong. Try again.';
}
