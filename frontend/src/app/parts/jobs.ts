import { computed, inject } from '@angular/core';
import { Data } from '../data/data';
import { plain, some } from '../data/words';

export interface Job { id: string; title: string; detail: string; go: string; link: string[]; query?: Record<string, string>; }

/** What needs the owner, most pressing first. Each has one button, and the list is empty most days. */
export function jobs() {
  const data = inject(Data);
  return computed<Job[]>(() => {
    const out: Job[] = [], ready = data.expected().due.filter(e => !e.wait);
    if (ready.length) out.push({ id: 'due', title: `${some(ready.length, 'entry', 'entries')} to confirm`, detail: [...new Set(ready.map(e => e.name))].slice(0, 2).join(', ') + (ready.length > 2 ? ' and more' : ''), go: 'Confirm', link: ['/add'] });
    for (const t of data.answers()?.todo ?? []) {
      const q = new URLSearchParams(t.link.split('?')[1] ?? ''), detail = plain(t.detail);
      if (t.id.startsWith('fd:maturing')) out.push({ id: t.id, title: t.title, detail, go: 'See where', link: ['/review'], query: { money: q.get('amount') ?? '' } });
      else if (t.id === 'p2p:overdue') out.push({ id: t.id, title: t.title, detail, go: 'Open', link: q.get('holding') ? ['/h', q.get('holding')!] : ['/g', 'p2p'] });
      else if (t.id.startsWith('tax:')) out.push({ id: t.id, title: t.title, detail, go: 'See how', link: ['/review'], query: { see: 'tax' } });
      else if (t.id.startsWith('review:') || t.id.startsWith('concentration:')) out.push({ id: t.id, title: t.title.replace(/^Review /, 'Look at '), detail, go: 'Open', link: ['/h', q.get('holding')!] });
      else if (t.id.startsWith('data:') && !out.some(j => j.id.startsWith('data:'))) out.push({ id: t.id, title: t.title, detail, go: 'Fix', link: ['/history'] });
    }
    for (const a of data.net()?.rows ?? []) {
      if (a.due_date && new Date(a.due_date).getTime() - Date.now() < 30 * 864e5) out.push({ id: `asset:${a.id}`, title: `${a.name} is due ${new Date(a.due_date) < new Date() ? 'now' : 'soon'}`, detail: a.kind_label, go: 'Open', link: ['/own'] });
      else if (a.kind === 'bank' && a.stale_days > 60) out.push({ id: `asset:${a.id}`, title: `${a.name}: is the balance still right?`, detail: `Last updated ${a.stale_days} days ago`, go: 'Update', link: ['/own'] });
    }
    return out;
  });
}
