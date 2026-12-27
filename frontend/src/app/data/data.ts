import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { Api, reason } from './api';
import { AuthService } from './auth';
import { recall, remember } from './cache';
import { Answers, Expected, Member, NetWorth, Overview, Point, Portfolio, Position } from './types';

export interface Settings { groupTargets?: Record<string, number>; taxSlabRate?: number; annualIncome?: number | null; autoCapitalFlows?: unknown; p2pDefaultRecovery?: number; retirementPlan?: Record<string, number>; marketAlerts?: Record<string, unknown>; [k: string]: unknown; }
interface Seen { portfolio: Portfolio; overview: Overview; answers: Answers; expected: { due: Expected[]; coming: Expected[] }; net: NetWorth; series: Point[]; settings: Settings; }

/** Everything the screens show. One read fills them all; every save reads again. */
@Injectable({ providedIn: 'root' })
export class Data {
  private api = inject(Api);
  private auth = inject(AuthService);
  private run = 0;

  readonly portfolio = signal<Portfolio | null>(null);
  readonly overview = signal<Overview | null>(null);
  readonly answers = signal<Answers | null>(null);
  readonly expected = signal<{ due: Expected[]; coming: Expected[] }>({ due: [], coming: [] });
  readonly net = signal<NetWorth | null>(null);
  readonly series = signal<Point[]>([]);
  readonly settings = signal<Settings>({});
  readonly busy = signal(false);
  readonly problem = signal<string | null>(null);
  /** Goes up after every save, for screens that hold data of their own. */
  readonly version = signal(0);

  readonly positions = computed<Position[]>(() => this.portfolio()?.positions ?? []);
  readonly hasAny = computed(() => this.positions().length > 0 || (this.net()?.rows.length ?? 0) > 0);

  constructor() {
    effect(() => {
      const scope = this.auth.scope();
      if (!this.auth.token()) return;
      untracked(() => { this.fill(recall<Seen>(scope)); void this.load().then(() => this.prices(false)); void this.family(); });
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
  }

  async load() {
    const run = ++this.run, scope = this.auth.scope();
    this.busy.set(true);
    try {
      const [portfolio, overview, answers, expected, net, perf, settings] = await Promise.all([
        this.api.get<Portfolio>('/portfolio'), this.api.get<Overview>('/overview'), this.api.get<Answers>('/answers'),
        this.api.get<Seen['expected']>('/smart/expected'), this.api.get<NetWorth>('/networth'),
        this.api.get<{ series: Point[] }>('/performance', { range: 'ALL' }), this.api.get<Settings>('/settings')]);
      if (run !== this.run) return;
      const series = perf.series.map(p => ({ date: p.date, value: p.value, net_invested: p.net_invested, groups: p.groups }));
      const seen = { portfolio, overview, answers, expected, net, series, settings };
      this.fill(seen);
      remember(scope, seen);
      this.problem.set(null);
      this.version.update(v => v + 1);
    } catch (e) {
      if (run === this.run) this.problem.set(reason(e));
    } finally {
      if (run === this.run) this.busy.set(false);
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
    await this.load();
  }

  private async family() {
    if (!this.auth.canSwitch()) return;
    try {
      const r = await this.api.get<{ members: Member[] }>('/portfolios');
      this.auth.members.set(r.members);
      const now = this.auth.member();
      if (now && !r.members.some(m => m.email.toLowerCase() === now.toLowerCase())) this.auth.show(null);
    } catch { /* the family list is optional */ }
  }
}
