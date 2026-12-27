import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { Api, reason } from './api';
import { AuthService } from './auth';
import { MORE, recall, remember } from './cache';
import { Answers, Expected, Member, More, NetWorth, Overview, Point, Portfolio, Position, Txn } from './types';

export interface Settings { groupTargets?: Record<string, number>; taxSlabRate?: number; annualIncome?: number | null; autoCapitalFlows?: unknown; p2pDefaultRecovery?: number; retirementPlan?: Record<string, number>; marketAlerts?: Record<string, unknown>; [k: string]: unknown; }
interface Seen { portfolio: Portfolio; overview: Overview; answers: Answers; expected: { due: Expected[]; coming: Expected[] }; net: NetWorth; series: Point[]; settings: Settings; members?: Member[]; }

const same = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b);
const fig = <T>(v: T) => signal<T>(v, { equal: same });      // the same figures again redraw nothing
const idle = (f: () => void) => { if ('requestIdleCallback' in window) requestIdleCallback(f, { timeout: 2000 }); else setTimeout(f, 200); };

/** Everything the screens show, kept on this device. One read fills the first screens and a second everything behind
 *  them, so a tap never waits for the network; every save reads both again, behind what is on screen. */
@Injectable({ providedIn: 'root' })
export class Data {
  private api = inject(Api);
  private auth = inject(AuthService);
  private run = 0;

  readonly portfolio = fig<Portfolio | null>(null);
  readonly overview = fig<Overview | null>(null);
  readonly answers = fig<Answers | null>(null);
  readonly expected = fig<{ due: Expected[]; coming: Expected[] }>({ due: [], coming: [] });
  readonly net = fig<NetWorth | null>(null);
  readonly series = fig<Point[]>([]);
  readonly settings = fig<Settings>({});
  readonly more = fig<More | null>(null);
  readonly busy = signal(false);
  readonly problem = signal<string | null>(null);
  /** Goes up after every save and every read. */
  readonly version = signal(0);

  readonly positions = computed<Position[]>(() => this.portfolio()?.positions ?? []);
  readonly hasAny = computed(() => this.positions().length > 0 || (this.net()?.rows.length ?? 0) > 0);
  private signedIn = computed(() => !!this.auth.token());

  constructor() {
    effect(() => {
      const scope = this.auth.scope();
      if (!this.signedIn()) return;
      untracked(() => {
        this.fill(recall<Seen>(scope));
        this.more.set(recall<More>(scope + MORE));
        void this.load().then(() => this.prices(false)).then(() => idle(() => void this.others()));
      });
    });
  }

  private fill(s: Partial<Seen> | null) {
    this.portfolio.set(s?.portfolio ?? null);
    this.overview.set(s?.overview ?? null);
    this.answers.set(s?.answers ?? null);
    this.expected.set(s?.expected ?? { due: [], coming: [] });
    this.net.set(s?.net ?? null);
    this.series.set(s?.series ?? []);
    this.settings.set(s?.settings ?? {});
    if (s?.members) this.family(s.members);
  }

  /** Written when the phone has a moment, and never after that person has signed out. */
  private keep(key: string, value: unknown) {
    const who = this.auth.user()?.email;
    idle(() => { if (who && this.auth.token() && this.auth.user()?.email === who) remember(key, value); });
  }

  async load() {
    const run = ++this.run, scope = this.auth.scope();
    this.busy.set(true);
    try {
      const seen = await this.api.get<Seen>('/start');
      if (run !== this.run) return;
      this.fill(seen);
      this.keep(scope, seen);
      this.problem.set(null);
      this.version.update(v => v + 1);
      this.busy.set(false);
      const more = await this.api.get<More>('/start/more');
      if (run !== this.run) return;
      this.more.set(more);
      this.keep(scope + MORE, more);
    } catch (e) {
      if (run === this.run) this.problem.set(reason(e));
    } finally {
      if (run === this.run) this.busy.set(false);
    }
  }

  /** The server has it: what is on screen changes at once where that is certain, and every figure as soon as it is worked out. */
  saved(now?: () => void) { now?.(); this.version.update(v => v + 1); void this.load(); }
  /** Takes a deleted thing off the screen without waiting for the next read. */
  dropTxn(id: number, link: string | null) { this.more.update(m => m && { ...m, txns: m.txns.filter(t => t.id !== id && !(link && t.link === link)) }); }
  fixTxn(id: number, to: Partial<Txn>) { this.more.update(m => m && { ...m, txns: m.txns.map(t => t.id === id ? { ...t, ...to } : t) }); }
  dropCash(id: number) { this.more.update(m => m && { ...m, cash: m.cash.filter(c => c.id !== id) }); }
  dropPosition(id: number) { this.portfolio.update(p => p && { ...p, positions: p.positions.filter(x => x.id !== id) }); }
  dropExpected(ids: string[]) { this.expected.update(e => ({ due: e.due.filter(x => !ids.includes(x.id)), coming: e.coming.filter(x => !ids.includes(x.id)) })); }

  /** The other members' figures, so that choosing one shows them at once. Read once each time the app opens. */
  private looked = false;
  private async others() {
    if (this.looked || !this.auth.canSwitch() || this.auth.members().length < 2) return;
    this.looked = true;
    const me = this.auth.user()?.email ?? '', now = this.auth.member()?.toLowerCase() ?? '';
    for (const m of ['', ...this.auth.members().map(x => x.email)]) {
      if (m.toLowerCase() === now) continue;
      try {
        this.keep(`${me}|${m}`, await this.api.get<Seen>('/start', {}, m || 'family'));
        this.keep(`${me}|${m}${MORE}`, await this.api.get<More>('/start/more', {}, m || 'family'));
      } catch { return; /* they load when chosen instead */ }
    }
  }

  /** New prices; the server fetches them only when the last ones are old, unless forced. */
  async prices(force: boolean) {
    if (!this.auth.canWrite()) return;
    this.busy.set(true);
    try {
      const r = await this.api.post<{ refreshed: boolean }>('/prices/refresh', { force });
      if (r.refreshed) await this.load();
    } catch (e) {
      if (force) this.problem.set(reason(e));
    } finally { this.busy.set(false); }
  }

  async saveSetting(key: string, value: unknown) {
    await this.api.put(`/settings/${key}`, { value });
    this.saved(() => this.settings.update(s => ({ ...s, [key]: value })));
  }

  private family(members: Member[]) {
    if (!this.auth.canSwitch()) return;
    this.auth.members.set(members);
    const now = this.auth.member();
    if (now && !members.some(m => m.email.toLowerCase() === now.toLowerCase())) this.auth.show(null);
  }
}
