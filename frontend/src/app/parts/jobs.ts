import { computed, inject } from '@angular/core';
import { Data } from '../data/data';
import { plain } from '../data/words';

export interface Job { id: string; title: string; detail: string; go: string; link: string[]; query?: Record<string, string>; }

/** What needs the owner, most pressing first: the server's list, which the morning reminder reads too. Each has one
 *  button, and the list is empty most days. */
export function jobs() {
  const data = inject(Data);
  return computed<Job[]>(() => {
    const out: Job[] = [];
    for (const t of data.answers()?.todo ?? []) {
      const q = new URLSearchParams(t.link.split('?')[1] ?? ''), job = { id: t.id, title: t.title, detail: plain(t.detail) };
      if (t.id === 'due') out.push({ ...job, go: 'Confirm', link: ['/import'] });
      else if (t.id.startsWith('premium:')) out.push({ ...job, go: 'Open', link: ['/insurance'] });
      else if (t.id.startsWith('balance:')) out.push({ ...job, go: 'Update', link: ['/assets'] });
      else if (t.id.startsWith('fd:maturing')) out.push({ ...job, go: 'See where', link: ['/tax'], query: { money: q.get('amount') ?? '' } });
      else if (t.id === 'p2p:overdue') out.push({ ...job, go: 'Open', link: q.get('holding') ? ['/h', q.get('holding')!] : ['/g', 'p2p'] });
      else if (t.id.startsWith('tax:') || t.id.startsWith('advance-tax:')) out.push({ ...job, go: 'See how', link: ['/tax'], query: { see: 'tax' } });
      else if (t.id.startsWith('review:') || t.id.startsWith('concentration:')) out.push({ ...job, title: t.title.replace(/^Review /, 'Look at '), go: 'Open', link: ['/h', q.get('holding')!] });
      else if (t.id.startsWith('data:') && !out.some(j => j.id.startsWith('data:'))) out.push({ ...job, go: 'Fix', link: ['/transactions'] });
    }
    return out;
  });
}
