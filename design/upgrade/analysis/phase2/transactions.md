# Transactions screen: code map

Repo root: `d:/IT/Investment-Tracker`. Route `transactions` -> `HistoryComponent` (`frontend/src/app/app.routes.ts:24`); `history` and `activity` redirect to it (`app.routes.ts:39,43`); nav entry `nav.ts:10`, bottom bar `nav.ts:30`. No file is modified.

## 1. The Txn row

### TypeScript type (`frontend/src/app/data/types.ts:51-55`)
```ts
export interface Txn {
  id: number; instrument_id: number; date: string; type: string; quantity: number | null; amount: number; amount_fc: number | null; principal: number | null;
  fees: number | null; notes: string | null; source: string; kind: string | null; acquired_on: string | null; link: string | null;
  instrument_name: string; asset_class: AssetClass; currency: string;
}
```
`AssetClass` (`types.ts:3`): `'equity' | 'mutual_fund' | 'commodity' | 'p2p' | 'fixed_deposit' | 'cash' | 'epf' | 'nps'`.

**Runtime caveat:** `/start/more` drops every key whose value is None (`backend/tracker/api/start_api.py:42`: `{k: t[k] for k in TXN if t[k] is not None}`), so `quantity`, `amount_fc`, `principal`, `fees`, `notes`, `kind`, `acquired_on`, `link` are *absent*, not `null`, on the client. Existing code uses `t.notes ?? ''` and `t.quantity &&`. The key list is `start_api.py:17-18` `TXN = ("id","instrument_id","date","type","quantity","amount","amount_fc","principal","fees","notes","source","kind","acquired_on","link","instrument_name","asset_class","currency")`. Note what is **not** sent: `owner`, `segment` (added by `transaction_rows` but filtered out by TXN), `created_at`, `updated_at`, `legacy_ref`.

### DB columns (`backend/tracker/migrations.py:62-77`, plus `:605`)
`id, owner, instrument_id, date (TEXT ISO), type, quantity REAL, amount REAL NOT NULL DEFAULT 0, amount_fc, principal, fees, notes, source TEXT NOT NULL DEFAULT 'manual', created_at, updated_at, legacy_ref`; later `ALTER TABLE transactions ADD COLUMN kind|acquired_on|link TEXT` (`migrations.py:605`). Writable fields: `TXN_FIELDS = ("date","type","quantity","amount","amount_fc","principal","fees","notes","kind","acquired_on","link")` (`ledger.py:30`).

### Field meaning (`backend/tracker/domain.py:19-45`)
| field | meaning |
|---|---|
| `date` | ISO `YYYY-MM-DD`, validated `<= today+1` (`ledger.py:363-365`) |
| `type` | one of 11 values below, uppercased on write (`ledger.py:492`) |
| `quantity` | units/shares/grams; for `SPLIT` = new shares per old share; for `BONUS` = shares received |
| `amount` | INR; cost incl. charges on BUY, proceeds on SELL, forced `0.0` on BONUS/SPLIT (`ledger.py:386`) |
| `amount_fc` | foreign-currency amount (USD) for US equity / cash wallet; required on FX_IN/FX_OUT (`ledger.py:389`) |
| `principal` | REPAYMENT: principal part (<= amount, `ledger.py:387`); MATURITY: deposit returned (`ledger_api.py:739-742`) |
| `fees` | P2P platform fee, reference only |
| `notes` | free text; importers write e.g. `"Kite tradebook · 3 fills on NSE"` (`ledger_api.py:248`), `"LenDen investment report as on …"` (`:675`) |
| `source` | who wrote it, see below |
| `kind` | sub-kind of a BUY/SELL only (`ledger.py:371-374`) |
| `acquired_on` | original purchase date carried by a move (`moves.py:66`) |
| `link` | uuid hex shared by both sides of a demerger/merger/transfer (`moves.py:57`) |
| `instrument_name`, `asset_class`, `currency` | joined from the instrument (`ledger.py:217-218`) |

### `type` values (`domain.py:19-33`, `TXN_TYPES_BY_CLASS` `:50-59`)
`BUY, SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY, FX_IN, FX_OUT, CREDIT, BONUS, SPLIT`. Per class:
```
equity: (BUY, SELL, DIVIDEND, BONUS, SPLIT)   mutual_fund: (BUY, SELL, DIVIDEND)
commodity: (BUY, SELL, INTEREST, SPLIT)       p2p: (BUY, REPAYMENT)
fixed_deposit: (BUY, INTEREST, MATURITY)      cash: (FX_IN, FX_OUT)
epf: (BUY, CREDIT, SELL)                      nps: (BUY, SELL)
```
Direction sets the server already defines (`ledger.py:39-40`):
```python
TXN_OUT_TYPES = (d.BUY, d.FX_IN)                                   # money put in
TXN_IN_TYPES = (d.SELL, d.DIVIDEND, d.INTEREST, d.REPAYMENT, d.MATURITY, d.FX_OUT)   # money back
```
`CREDIT`, `BONUS`, `SPLIT` are in neither.

### `kind` values (`domain.py:36-43`)
`buyback`, `redemption`, `demerger`, `merger`, `transfer`; `MOVES = (demerger, merger, transfer)` — a move "bought or sold nothing" so `_auto_cash` writes no cash row for it (`ledger.py:407-408`). Lower-cased on write (`ledger.py:372`).

### `source` values written anywhere in code
| value | where |
|---|---|
| `'manual'` | DB default; `add_transaction(..., source="manual")` (`ledger.py:489`) used by `POST /transactions`, `/smart/entry` existing holding (`smart_api.py:304-ish`), `/fixed-deposits` (`ledger_api.py:727`), `/p2p/loans` (`:566`), `/forex` (`:755`), `/fixed-deposits/<id>/mature` (`:741`); `bulk_add` default `e.get("source") or "manual"` (`ledger.py:562`) used by `/smart/entry` new holding (`smart_api.py:304` explicit `"source": "manual"`) and by moves (`moves.py:88` passes no source) |
| `'expected'` | `smart.SOURCE` (`backend/tracker/smart.py:20`); `/smart/expected/confirm` (`smart_api.py:226`); corporate actions confirmed there too (corporate.py only builds the questions) |
| `'import:csv'` | `ledger_api.py:208,213` |
| `'import:kite'` | `ledger_api.py:285,288` |
| `'import:epf'` | `ledger_api.py:354,359` |
| `'import:cas'` | `ledger_api.py:500,507` |
| `'import:lenden'` | `ledger_api.py:684,694`; legacy migration `migrations.py:277` |
| `'migration'` | legacy import `migrations.py:191,277` |
UI reads only `t.source === 'expected'` ("confirmed by you", `entries.component.ts:20`). Importers in `backend/tracker/importers/*` never set `source` themselves; the API layer does.

### Display labels (`frontend/src/app/data/words.ts:62-72`)
```ts
const TYPE = { BUY:'Bought', SELL:'Sold', DIVIDEND:'Dividend', INTEREST:'Interest', REPAYMENT:'Repayment', MATURITY:'Matured', FX_IN:'Sent to US account', FX_OUT:'Back from US account', CREDIT:'Interest added', BONUS:'Bonus shares', SPLIT:'Split' };
const KIND = { buyback:'Buyback', redemption:'Repaid at maturity', demerger:'Demerger', merger:'Merger', transfer:'Moved in the family' };
export function did(t) { if (t.kind) return KIND[t.kind] ?? t.kind; BUY+epf->'Contribution'; BUY+p2p->'Lent'; BUY+fixed_deposit->'Deposited'; SELL+epf->'Withdrawn'; return TYPE[t.type] ?? t.type; }
```
Money helpers: `money()` short form (₹16.21 L / ₹1.2 Cr, `words.ts:27-32`), `rupees()` full Indian grouping (`:34`), both return `'₹ ••••'` when `hidden()` is on (`:5-6`), `num(v, d=2)` (`:38`), `price(v, cur)` (`:39`), `day()` (`:43-47`), `month()` (`:48`), `plain()`/`mask()` (`:56-59`), `today()` (`:54`). `GROUPS` colours `:9-17`, `group(k)` `:20`.

## 2. Edit and delete today

Both live inside `EntriesComponent` (`frontend/src/app/parts/entries.component.ts`), shown only when a row is expanded and `auth.canWrite()` (`:30-35`).

**Edit** — "Correct it" button hidden when `t.link` is set (`:32`). Opens `<entry-form [draft]="t">` (`:25`). `EntryFormComponent.save()` (`entry-form.component.ts:145-160`) builds
```ts
const entry = { type, date, quantity, amount: x.amount ?? 0, amount_fc, principal: x.principal ?? null, kind: x.kind ?? null, notes: x.notes ?? null };
if (x.id) await this.api.put(`/transactions/${x.id}`, entry);          // :152
this.data.saved(() => { if (x.id) this.data.fixTxn(x.id, entry); });    // :157
```
`fees`, `acquired_on`, `link` are never sent; server `update_transaction` merges onto the stored row so they survive (`ledger.py:586-587`). Type choices per class come from `WHAT` (`entry-form.component.ts:20-25`); kind toggles: `buyback` on equity SELL (`:77`), `redemption` on gold-bond SELL (`:78`). `fixTxn` patches `more().txns` in place (`data.ts:94`), then `load()` re-reads `/start` and `/start/more`.

**Delete** — two-tap confirm (`entries.component.ts:89-92`): `await this.api.del(`/transactions/${t.id}`)`, then `data.saved(() => data.dropTxn(t.id, t.link))`; `dropTxn` also removes every row sharing the same `link` (`data.ts:93`). Button text: `'Yes, undo the whole move'` when linked, else `'Yes, delete it'` (`:33`).

**Server side**
- `PUT /transactions/<tid>` (`ledger_api.py:89-92`) -> `Ledger.update_transaction` (`ledger.py:583-601`): `_clean(data, TXN_FIELDS)` merged onto current row, `_validate_txn(exclude_id=tid)`, UPDATE of all TXN_FIELDS, then deletes and regenerates linked `cash_movements` with `source IN ('auto','migration')` (`:594-597`). Returns the raw DB row (no `instrument_name`).
- `DELETE /transactions/<tid>` (`ledger_api.py:95-102`): a `role == "user"` cannot delete a linked txn whose other side belongs to someone else (400 "This moved between two people…"). `Ledger.delete_transaction` (`ledger.py:603-624`): refuses deleting a BUY/BONUS/SPLIT on a unitised class if FIFO would go short (`"Deleting this would leave more units sold than held; delete the sale first"`), deletes every row with the same `link`, cascades `cash_movements WHERE transaction_id = ?`, re-syncs FD status. Response `{"message": "Transaction deleted"}`.
- Validation (`_validate_txn`, `ledger.py:358-401`): type must be in `TXN_TYPES_BY_CLASS[ac]`; date ISO and not after tomorrow; `amount >= 0`; `quantity/amount_fc/principal/fees` not negative; `kind` only in `KINDS` and only on BUY/SELL; `acquired_on <= date`; quantity required for BUY/SELL on `UNITISED` (equity, mutual_fund, commodity, nps) unless kind demerger; BONUS/SPLIT need quantity and get `amount = 0`; REPAYMENT `principal <= amount`; FX needs `amount_fc`; SELL checked against FIFO holdings on that date and against later sales.
- Other write routes the form uses: `POST /smart/entry` (`smart_api.py` "one entry", body `{type,date,quantity,amount,amount_fc,principal,fees,notes,kind, instrument_id | instrument:{name,asset_class,market,category,symbol,tax_class}}`, returns the row or `{"saved":1}`, 201), `POST /forex` (`ledger_api.py:748-755`, `type` 'FX_OUT'/'WITHDRAWAL' else FX_IN), `POST /fixed-deposits` (`:718-731`), `POST /p2p/loans` (`:550-570`), `POST /transactions` (`:76-86`, needs `instrument_id` or `instrument:{name, asset_class}`; 201).
- Trace used by the expanded row: `GET /trace/txn/<tid>` -> `{steps: Step[]}` and `GET /trace/txns?ids=1,2,3` (max 60) -> `{[id]: Step[]}` (`backend/tracker/api/activity_api.py:11-22`). `EntriesComponent` prefetches up to 60 unknown ids whenever `rows()` or `data.version()` changes (`entries.component.ts:66-78`) and clears its cache on every version bump (`:67`).

## 3. How the page groups, searches, renders

`HistoryComponent` (`frontend/src/app/pages/history.component.ts`):
- Data: `txns = computed(() => this.data.more()?.txns ?? [])` (`:45`), `cash` (`:46`), `checks` without `severity === 'info'` (`:47`). Everything comes from one `GET /start/more` (`data.ts:79`), cached on device (`data.ts:47,81`); the dedicated `GET /transactions` and `GET /cash` routes are **not** called by the frontend anywhere.
- Server order: newest first by `(date, id)` (`ledger.py:219`).
- Search (`:51`): `q` split on whitespace, every word must be a substring of `` `${t.instrument_name} ${did(t)} ${t.date} ${t.notes ?? ''}`.toLowerCase() `` — so type label, ISO date (hence year), name and notes match; symbol does not.
- Paging: `limit` signal starts at 40, "Show older" adds 100 (`:26,44,52`); search resets it to 40 (`:24`). The same `limit` is shared by both tabs.
- Rendering: `<entry-list [rows]="shown()" [named]="true">` (`:25`). `EntriesComponent` inserts an `<h3 class="m">` header whenever `when(t)` changes between consecutive rows (`entries.component.ts:17`); `when` = `month(t.date)` ("December 2026") when `named`, else the year (`:59`). Each row is one button: name (bold) + small `did(t), day(date), quantity+' shares'|' units'` (not for SPLIT), `', confirmed by you'` when `source === 'expected'`; right side `rupees(t.amount)` or blank when amount is 0 (`:20-21`). No columns, no sort, no totals.
- Tabs: `tab = signal<'entries' | 'cash'>('entries')` (`:42`), rendered as a `.pick.tabs` button group (`:22`).
- Checks banner above tabs (`:20-21`): `<details class="look">` listing `Check.items` with links to `/h/:instrument_id`.
- Writes from this page: only cash delete (`drop`, `:54-57`).

## 4. "Cash in and out"

`history.component.ts:27-32`. Copy: "Money you moved between your bank and your investments. The app writes most of these from your entries; add others under Add, "Fill in a form"." Rows = `more().cash` (first `limit`), each: `Money in` / `Money out` + `', P2P wallet'` when `account === 'p2p_escrow'`; small line `day(date)` + `', ' + notes` or `', from an entry'` when `transaction_id` set; right `money(amount)`; a Delete button only when `!c.transaction_id && auth.canWrite()`, calling `DELETE /cash/<id>` then `data.dropCash(id)` (`data.ts:95`).

Cash type (`types.ts:56`): `{ id, account, date, direction: 'in'|'out', amount, category, kind, notes, transaction_id }`. Server actually sends full rows (`start_api.py:43`: `sorted(data["cash_movements"], key=(date,id), reverse)`), so `owner`, `source`, `legacy_ref`, timestamps are also present. DB (`migrations.py:80-94`). Values: `account` in `('capital','p2p_escrow')`, `direction` in `('in','out')` (`ledger.py:645-648`); `source` in `'auto'` (written by `_auto_cash`, `ledger.py:414-416`), `'manual'` (`POST /cash`, `:637-639`), `'migration'`. Auto rows' `category`/`kind`/`notes` (`ledger.py:419-445`): `("capital","in","Mutual Funds","Deposit","<name> purchase")`, `("capital","out","Mutual Funds","Withdrawal",…)`, `("capital","in","Fixed Deposits","Deposit","FD at <name>")`, `("capital","out","Fixed Deposits","Withdrawal","FD maturity at …")`, `("p2p_escrow","out",<platform>,"Loan funded","Loan funded – <ref2>")`, `("capital","out","P2P","Withdrawal","P2P repayment – …")`, `("capital","in|out","Equity USA","Deposit|Withdrawal","Forex deposit: $… at ₹…/USD")`, `("capital","in|out","EPF"|"NPS",…)`, `("capital","out","Equity/Commodity","Withdrawal","<name> dividend")`. Equity/commodity BUY/SELL, FD INTEREST, EPF CREDIT and US dividends with a wallet create no cash row (`CASH_RULE_NOTES`, `ledger.py:448-460`).

Cash routes (`ledger_api.py:516-539`): `GET /cash?account=` (sorted newest), `POST /cash` body `{account, date, direction, amount, category?, kind?, notes?}` -> row 201, `PUT /cash/<cid>` (refused for `source == 'auto'` rows: "This entry is generated from a transaction; edit the transaction instead", `ledger.py:658-659`), `DELETE /cash/<cid>` -> `{"message":"Deleted"}`. The form posts `{account: 'p2p_escrow'|'capital', direction, date, amount}` (`entry-form.component.ts:151`).

## 5. What would block the new features

**Nothing hard-blocks; everything needed is already on the client in `more().txns`.** Specific points:

- **Stat tiles (count / invested / redeemed / net)**: compute client-side with the server's own sets: invested = sum `amount` where `type in ('BUY','FX_IN')`, redeemed = sum where `type in ('SELL','DIVIDEND','INTEREST','REPAYMENT','MATURITY','FX_OUT')`, net = invested − redeemed (`ledger.py:39-40,271,280-281`). Caveats: (a) exclude rows with `kind in ('demerger','merger','transfer')` — they carry cost but move no money (`domain.py:42`, `ledger.py:407`); the server's paged `sums` does **not** exclude them; (b) `amount` for US stocks is already INR (`amount_fc` is the USD); (c) P2P BUY is funded from the wallet, FX_IN is money to a US account, so "invested" double-counts wallet top-ups if cash rows are ever added in — keep tiles to txns only. A server equivalent exists but is unused: `GET /transactions?page=1&size=10..200&q=&sort=date|-date|amount|-amount|name|-name&asset_class=&instrument_id=&type=&from=&to=` -> `{rows, total, page, size, pages, sums:{count,out,in,net}, months:[{month:'YYYY-MM',count,out,in}]}` (`ledger_api.py:63-73`, `ledger.py:236-284`); 400 on bad page/size/sort. The comment at `ledger.py:38` names a `transactions.component.ts` that does not exist.
- **From/to date filter**: `t.date` is `'YYYY-MM-DD'`, so string comparison works (that is what the server does, `ledger.py:213-216`). Client-only, no API needed.
- **FY quick chips**: no frontend FY helper exists. Backend: `d.fy_of('2026-05-14') -> 'FY2026-27'` and `d.fy_bounds('FY2026-27') -> ('2026-04-01','2027-03-31')` (`domain.py:151-160`); `analytics/history.py:33-38` has the same April rule for the `rng == "FY"` range. Available FY strings on the client: `more().taxes[fy].years` (up to 4, same `'FYyyyy-yy'` format; `start_api.py:20,44`), shown with `y.slice(2)` in review/settings. Write a 6-line `fyOf/fyBounds` in `words.ts`; derive chips from the min/max txn date rather than tax years so pre-tax-history years are covered.
- **Holdings-kind filter (MF / Demat / Other)**: Txn carries `asset_class` only — no `market`, `group`, `category`, `segment` or `owner` (`start_api.py:17-18`). Join to `data.positions()` by `instrument_id` for `group`/`market`/`category`/`owner` (`types.ts:9-20`; closed holdings are still in positions with `is_open=false`; txns of deleted instruments are cascade-deleted, `ledger.py:350-353`). Suggested mapping: MF = `asset_class === 'mutual_fund'`; Demat = `'equity'` (India + USA) plus `'commodity'` whose position `category` is not `'Physical'` and not `'Gold bond'` (category strings are Title-case in the form, `entry-form.component.ts:14-15`, lower-case constants in `domain.py:44-47`, compared case-insensitively in `words.ts:74`); Other = `p2p, fixed_deposit, cash, epf, nps`. Alternatively use `position.group` (`equity_india | equity_global | mutual_funds | commodities | p2p | epf | others`).
- **Buys/sells direction**: use the two type sets above plus `kind`; treat `BONUS`, `SPLIT`, `CREDIT` as "neither" (amount 0 / no cash). `did()` already labels them.
- **Sortable columns**: all sortable keys are present (`date`, `instrument_name`, `type`, `quantity`, `amount`); derived unit price = `amount / quantity` for BUY/SELL (what the report does, `reports.py:381`). Quantity is absent for FD/P2P/EPF/cash rows; amount is 0 for BONUS/SPLIT. Replacing `<entry-list>` with a table loses the month headers (`entries.component.ts:17`) and the expand-to-trace/edit/delete rows unless the table re-uses `EntriesComponent` logic (`ask`, `toggle`, `remove`, `editing`).
- **Trace prefetch cost**: every change of the `rows` input re-runs the prefetch effect for up to 60 unknown ids (`entries.component.ts:68-77`); sorting/filtering a large list will fire `/trace/txns` per change. Harmless but worth debouncing or moving the prefetch to the expanded row only.
- **Scope/family**: on the family scope `more().txns` holds every member's rows with no `owner`; a per-member column needs the positions join (`Position.owner`).
- **Privacy mask**: `money`/`rupees` already dot out; tiles must go through them.
- **Type lies**: because None keys are dropped (`start_api.py:42`), use `??` on `quantity`, `kind`, `notes`, `link` in any new code.
- **Transactions report** already exists for export: `reports.py:367-391` (`filters: ["period","asset"]`, `reports.py:41`).