import { Injectable, effect, signal } from '@angular/core';
import { hidden } from './words';

type Theme = 'dark' | 'light';
const THEME = 'theme', HIDE = 'hide_amounts', REAL = 'real_returns', SIDEBAR = 'sidebar', MENU = 'menu_open';
const get = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const set = (k: string, v: string | null) => { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* this visit only */ } };

/** How the app looks for this person on this device: dark or light, amounts shown or masked, nominal or real returns,
 *  the sidebar open or narrow, and which of its groups are open. All kept on the device; none of it is sent anywhere. */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private system = matchMedia('(prefers-color-scheme: light)');
  readonly theme = signal<Theme>((get(THEME) as Theme | null) ?? (this.system.matches ? 'light' : 'dark'));
  /** Rupee amounts replaced by dots, for a screenshot or a shoulder-surfer. */
  readonly hide = hidden;
  /** Returns after inflation instead of as printed. */
  readonly real = signal(get(REAL) === '1');
  readonly narrow = signal(get(SIDEBAR) === 'narrow');
  /** The menu groups that are open, by label. */
  readonly menuOpen = signal<string[]>((get(MENU) ?? '').split('|').filter(Boolean));

  constructor() {
    this.hide.set(get(HIDE) === '1');
    effect(() => {
      const t = this.theme();
      document.documentElement.dataset['theme'] = t;
      document.querySelector('meta[name=theme-color]')?.setAttribute('content', t === 'light' ? '#eef2f8' : '#070b16');
    });
    this.system.addEventListener('change', e => { if (!get(THEME)) this.theme.set(e.matches ? 'light' : 'dark'); });
  }
  toggleTheme() { const t = this.theme() === 'dark' ? 'light' : 'dark'; set(THEME, t); this.theme.set(t); }
  toggleHide() { const h = !this.hide(); set(HIDE, h ? '1' : null); this.hide.set(h); }
  setReal(r: boolean) { set(REAL, r ? '1' : null); this.real.set(r); }
  toggleMenu(label: string) { const o = this.menuOpen(), n = o.includes(label) ? o.filter(l => l !== label) : [...o, label]; set(MENU, n.join('|') || null); this.menuOpen.set(n); }
  /** Open the group of the page being shown; not kept, so a visit does not leave every group open for next time. */
  showMenu(label: string) { this.menuOpen.update(o => o.includes(label) ? o : [...o, label]); }
  toggleSidebar() { const n = !this.narrow(); set(SIDEBAR, n ? 'narrow' : null); this.narrow.set(n); }
}
