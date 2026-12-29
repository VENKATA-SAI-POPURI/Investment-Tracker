# Phase 5 contract

The foundation agent writes this verbatim; every builder codes against it.

## A. Schema

Migration 14 "household" (m014_household in backend/tracker/migrations.py, idempotent like m012/m013):
- assets ADD COLUMNS type TEXT, insurer TEXT, policy_no TEXT, covers TEXT, nominee TEXT, premium REAL, frequency TEXT, ends TEXT, status TEXT (all nullable; used only when kind = 'insurance').
- allowlist ADD COLUMNS name TEXT, relation TEXT, login INTEGER NOT NULL DEFAULT 1 (0 = a person who is a label only and can never sign in).
- CREATE TABLE feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL, page TEXT, ua TEXT, created_at TEXT NOT NULL, read_at TEXT).
Tests that enumerate migration versions (grep tests for "12, 13" or "[-1] == 13") are updated to 14.

## B. Insurance (backend/tracker/assets.py; the existing kind 'insurance' becomes a policy record)

- Fields on an insurance asset: type in ('health','term','life','vehicle','other') default 'other'; insurer (text, optional); name = the plan name (required as today); policy_no, covers, nominee (text, optional); cover (sum assured, >= 0, optional); premium (>= 0, optional); frequency in ('monthly','quarterly','half-yearly','yearly') default 'yearly'; due_date (next premium due, ISO, optional); ends (cover-until date, ISO, optional); status in ('active','lapsed','matured') default 'active'; value = surrender value, OPTIONAL for insurance (default 0; term, health and vehicle cover have none; it still counts in net worth when > 0 because an endowment or ULIP has one). For every other kind nothing changes. Unknown values -> ValidationError with a plain message.
- listing() rows carry the new fields plus type_label ('Health'|'Term life'|'Life (endowment/ULIP)'|'Vehicle'|'Other'), premium_year (premium × 12/4/2/1 by frequency, 0 when no premium), days_to_due (int or null). Totals owned/owed unchanged.
- insurance_view(ledger, scope, today) -> Insurance = { policies: [rows of kind insurance, active first then by due_date asc, nulls last], life_cover (Σ cover of active type term or life), health_cover (Σ cover of active health), premiums_year (Σ premium_year of active), active (count), total (count), due: [policy rows with status active and a due_date within 60 days of today, overdue included, each with days_left (negative when overdue)] sorted by due_date, note: 'Totals count active policies only: a lapsed policy's cover is not cover you have. Mark paid moves the next due date on by one premium period from the due date, not from today, so paying a few days late does not move the anniversary.' }.
- mark_paid(ledger, aid, scope, today) -> the updated row: requires kind insurance and a due_date (else ValidationError 'Set the next due date first'); new due_date = add_months(old due_date, months by frequency: monthly 1, quarterly 3, half-yearly 6, yearly 12); bumps the ledger version. Does not touch value or as_of.
- due.py premium reminders link to '/insurance' and say 'Mark paid once it is' (upcoming) / 'Paid? Mark it paid' (overdue). frontend parts/jobs.ts premium jobs link to ['/insurance'].
- Routes (backend/tracker/api/household_api.py, blueprint 'household', url_prefix /api like the others): GET /insurance -> Insurance; POST /assets/<int:aid>/paid (write_required) -> the updated asset row. /start/more gains "insurance": Insurance. POST/PUT /assets accept the new fields.

## C. Family (backend/tracker/analytics/family.py + Services.family(scope, settings), memoised like buckets_view)

- FamilyView = { people: [{ owner (email or synthetic id), name, relation (string or null), self (bool), login (bool), role, count (open holdings), put_in (cost of what they hold), value, day_change, day_change_pct, gain (total gain = unrealized + realized + income), xirr (pooled, like reports.r_summary group=member), share (value ÷ household value × 100), equity_value (Σ position value × effective equity share, using buckets.equity_of), mix: {equity, debt, alternate} (percent of value, the buckets._mix rule: commodities are alternate) }], household: { count, put_in, value, day_change, day_change_pct, gain, xirr (the family scope's pooled XIRR from the overview totals), equity_value, mix }, note: 'A person is a label on holdings: whoever imports or types an entry owns it. Someone who can sign in sees only their own; an admin sees everyone.' }.
- People = members_view()['members'] for the caller (everyone for admin/guest, just themselves for a user), including people with no holdings (zeros, share 0, xirr null). Sorted: self first, then by value desc.
- Per-person figures come from compute_portfolio over that owner's instruments/transactions/cash exactly as reports.r_summary(group='member') does, with usd_inr and p2p_recovery from the family portfolio; day_change_pct = day_change ÷ (value − day_change) × 100 when that base > 0.
- Routes: GET /family -> FamilyView (in household_api.py). /start/more gains "family": FamilyView.

## D. People as labels or logins (backend/tracker/security.py Directory, api/auth_api.py)

- Directory.list() rows gain name, relation, login (bool). New Directory.can_login(email) -> bool. role() is unchanged (a label person has role 'user' so scopes and X-Portfolio keep working); google_login refuses when not can_login (403 'This name is a label for holdings, not a sign-in').
- members_view() members gain relation (string|null), login (bool), role; name = allowlist.name, else users.name, else the email's local part.
- POST /admin/users (admin): body {email?, role?, name?, relation?, login?}. login false or no email -> a label person: name required (400 'Give the person a name'), relation in ('self','spouse','child','parent','other') or null, email = slug(name) + '@family.invalid' (lower-case letters/digits/hyphens; 409 if that email exists), role 'user', login 0. Otherwise as today plus optional name and relation stored on the allowlist row. Returns 201 {message, member: {email, name, relation, login, role}}.
- PATCH /admin/users/<email> (admin): any of role, name, relation (role rules unchanged).
- DELETE /admin/users/<email> (admin): refuse with 409 'Move or delete their holdings first' when instruments, assets or sip_plans rows still carry that owner; otherwise as today.

## E. Feedback (household_api.py)

- POST /feedback (any signed-in role, guests included): body {kind: 'bug'|'idea'|'question'|'other', message (5..4000 chars after trim), page (<= 120 chars, optional), ua (<= 300 chars, optional)}; stored with owner = g.real_email, created_at now_iso(); then push.send to every admin's devices with {title: 'Feedback from <name>', body: first 120 chars, url: '/settings', tag: 'feedback'} (ignore push errors and the 0 count when push is off). 201 {id, message: 'Sent. The admin will see it in Settings.'}. Never store or accept any other field.
- GET /feedback (admin) -> {items: [{id, owner, name, kind, message, page, ua, created_at, read_at}]} newest first, name via the directory. POST /feedback/<int:fid>/read (admin) -> {id, read_at}. GET /feedback/count (admin) -> {unread}.

## F. Assumptions (household_api.py assumptions_view(settings))

- GET /assumptions -> Assumptions = { segments: [{ key (assumptions.KEYS order), label, default_return_pct, default_vol_pct, return_pct, vol_pct, source: 'default'|'override'|'rate' }], inflation: { default_pct, pct, source }, note: 'Used by every projection: goal paths, the extra SIP a goal needs, each bucket's expected return and the ranges Goal analysis draws. FD, EPF and P2P returns come from the rates typed on the holdings when there are any; the figure here applies only when there are none.' } where labels are domain segment labels (reports.SEGMENT_LABEL or domain) and MF_DEBT -> 'Debt mutual funds'; defaults from assumptions.ASSUMPTIONS (P2P net of P2P_LOSS), used from assumptions.effective_book(settings), source 'override' when settings.assumptions sets the row. Percentages as numbers (12.0 not 0.12). PUT /settings/assumptions already exists and validates {segments: {key: {return_pct, vol_pct}}, inflation_pct}; null or {} clears. /start/more gains "assumptions": Assumptions.

## G. Frontend routes, nav and types (foundation; builders do not edit these files)

- app.routes.ts: 'insurance' loads pages/insurance.component.ts (InsuranceComponent, selector page-insurance, title Insurance); 'family' loads pages/family.component.ts (FamilyComponent, page-family) replacing soon('family', ...); 'help' loads pages/help.component.ts (HelpComponent, page-help) replacing soon('help', ...). soon.component.ts stays (nothing else uses it is fine).
- parts/nav.ts: Portfolio group gains { path: '/insurance', label: 'Insurance', icon: 'shield' } after Assets & loans. parts/jobs.ts: premium jobs link to ['/insurance'].
- types.ts additions:

```ts
export type PolicyType = 'health' | 'term' | 'life' | 'vehicle' | 'other';
export type PolicyStatus = 'active' | 'lapsed' | 'matured';
export type Frequency = 'monthly' | 'quarterly' | 'half-yearly' | 'yearly';
Asset gains: type: PolicyType | null; type_label: string | null; insurer: string | null; policy_no: string | null; covers: string | null; nominee: string | null; premium: number | null; frequency: Frequency | null; ends: string | null; status: PolicyStatus | null; premium_year: number; days_to_due: number | null;
export interface Insurance { policies: Asset[]; life_cover: number; health_cover: number; premiums_year: number; active: number; total: number; due: (Asset & { days_left: number })[]; note: string; }
export interface Mix { equity: number; debt: number; alternate: number; } (already exists from Phase 3: reuse, do not redeclare)
export interface FamilyPerson { owner: string; name: string; relation: string | null; self: boolean; login: boolean; role: 'admin' | 'user' | 'guest'; count: number; put_in: number; value: number; day_change: number | null; day_change_pct: number | null; gain: number; xirr: number | null; share: number; equity_value: number; mix: Mix; }
export interface FamilyView { people: FamilyPerson[]; household: { count: number; put_in: number; value: number; day_change: number | null; day_change_pct: number | null; gain: number; xirr: number | null; equity_value: number; mix: Mix }; note: string; }
Member gains relation?: string | null; login?: boolean; role?: 'admin' | 'user' | 'guest';
export interface AssumptionRow { key: string; label: string; default_return_pct: number; default_vol_pct: number; return_pct: number; vol_pct: number; source: 'default' | 'override' | 'rate'; }
export interface Assumptions { segments: AssumptionRow[]; inflation: { default_pct: number; pct: number; source: 'default' | 'override' }; note: string; }
export interface Feedback { id: number; owner: string; name: string; kind: 'bug' | 'idea' | 'question' | 'other'; message: string; page: string | null; ua: string | null; created_at: string; read_at: string | null; }
More gains insurance: Insurance; family: FamilyView; assumptions: Assumptions.
```

- Settings interface in data/data.ts already allows any key; assumptions is read from data.more()?.assumptions and saved with data.saveSetting('assumptions', value).

## Foundation notes (what the foundation actually laid; see the foundation report for signatures)

- household_api.py: blueprint `household`, functions `insurance()`, `mark_paid(aid)`, `family()`, `family_view()`, `feedback_post()`, `feedback_list()`, `feedback_read(fid)`, `feedback_count()`, `assumptions()`, `assumptions_view(settings)`. Feedback and assumptions are neutral stubs until their builders fill them in.
- analytics/family.py: `view(members, data, port, usd_inr, p2p_recovery, today)` stub.
- Services.family(scope, settings, members) memoised on ('family', scope, settings, today).
- assets.py: stub `insurance_view(ledger, scope, today)` and `mark_paid(ledger, aid, scope, today)` (raises ValidationError('Not built yet')).
