# Import screen map (as of 2026-12-28, no files modified)

All paths are repo-relative to d:/IT/Investment-Tracker. Frontend API calls go through `Api` (frontend/src/app/data/api.ts:13, `environment.apiUrl + path`); backend Blueprints register routes without a prefix in the files cited.

## 0. Frontend: frontend/src/app/pages/add.component.ts (208 lines)

**Interfaces / constants**
- L11 `interface Read { locked?: boolean; wrong?: boolean; kind: string; label: string; new: number; lines: { text: string; value: string; fresh: boolean }[]; questions: { id: string; text: string; action: string }[]; notes: string[]; }`
- L12 `WHY` labels for expected kinds: `sip: 'Investment', epf: 'EPF contribution', emi: 'EMI', interest: 'Interest', maturity: 'Matures', dividend: 'Dividend', split: 'Bonus or split'`.
- Imports `Draft, Expected` from frontend/src/app/data/types.ts (L42-43 `Expected`, L60-65 `Draft`).

**Template sections**
1. L23 "whose" note when admin has no member picked. L24 `done()` status with link to `/`.
2. L26-47 **statement drop zone** (`section.drop`, drag/drop + `<input type="file" multiple accept=".pdf,.xlsx,.xls,.csv,.zip">` at L44; `.zip` is accepted by the input but nothing on the backend handles zip). States: `reading()` text; `r.locked` password form (L29-32, copy "It is often your PAN in capitals", `r.wrong` adds "That password didn't open it"); else heading `{{ r.label }}: N new entries | nothing new` (L34), lines list truncated to 5 with "Show N more" (L36-37), `questions` as checkboxes `{{ q.text }}. {{ q.action }}?` (L38), `notes` paragraphs (L39), buttons "Add N entries" (shown when `r.new || yes().size`) and Cancel/Close (L40). Empty state L43: "Choose any statement" / "Mutual fund CAS, Zerodha tradebook, EPF passbook, LenDen report. The app works out which."
3. L49-65 **"Did these happen?"** expected list: checkbox per `Expected`, select for split `choices` (L55), or amount input `amount_fc ?? amount` (L58); buttons "Yes, all of them" / "Yes, N entries" and "N entries didn't happen" (L62-63).
4. L67-80 **"Or type it"** sentence parser + `entry-form`.
5. L82 `<details>` "Expected in the next month" (`coming()`), L83 link to `/own`.

**API calls (exact)**
- L134 `POST /smart/statement` body `{ files: [{name, file_data}], password }` → `Read`. `file_data` is the base64 half of a `readAsDataURL` result (L124-129, `split(',')[1]`).
- L139 `POST /smart/statement/save` body `{ files, password, accept: string[] }` (accept = checked question ids) → `{ saved: number; replaced?: number; problems: string[] }`. On success: `reset()`, "Not added: …" if problems, "Added N entries.", then `data.load()` + `data.prices(true)`.
- L173 `POST /smart/expected/confirm` body `{ ids: string[], amounts: Record<id, number|null|undefined>, types: Record<id, string> }` → `{ saved: number }`; then `data.dropExpected(ids)`.
- L179 `POST /smart/expected/skip` body `{ ids: string[] }`; then `dropExpected(ids)`.
- L187 `POST /smart/parse` body `{ text }` → `Draft`.
- L197-199 `keep()`: `asset_class === 'cash'` → `POST /forex`; `fixed_deposit` without `instrument_id` → `POST /fixed-deposits { type,date,quantity,amount,amount_fc,name,rate,maturity_date }`; else `POST /smart/entry { ...entry, instrument_id | instrument: {name, asset_class, category, symbol} }`.
- `ready` (L152) = `data.expected().due.filter(e => !e.wait)` when `auth.canWrite()`; `coming` (L153) = due-with-wait + `coming`. `unsure` (L156) blocks confirm when an amount was cleared.

**entry-form** (frontend/src/app/parts/entry-form.component.ts): L10-17 `NEW` kinds (`in, mf, us, usd, fd, p2p, etf, metal, sgb, sgx, epf, ppf, nps` → asset_class/market/category); L19 cash-only `p2p_escrow`, `capital`; L20-25 `WHAT` type lists per class. Save at L149-156: wallet → `POST /cash {account, direction, date, amount}`; edit → `PUT /transactions/:id`; cash → `POST /forex`; new FD → `POST /fixed-deposits`; new P2P → `POST /p2p/loans {…, name, rate, maturity_date, tenure_months}`; else `POST /smart/entry`.

## 1. Supported sources: detection and kind strings

backend/tracker/smart.py `detect(name, data, password)` L27-52 returns `'cas' | 'epf' | 'kite' | 'lenden' | 'csv' | 'locked'`:
- L30 PDF when `data[:5] == b"%PDF-"` or name ends `.pdf`. Text is extracted via `epf_passbook.pdf_text` (pypdfium2) with the password; a password error → `"locked"` (L33-35); other failure → `ValueError "<name>: this PDF can't be opened"`. L37-38: `epf` if text contains `"passbook"` and one of `"epf" | "provident fund" | "uan"` and NOT `"consolidated account statement"`; otherwise **every other PDF is `"cas"`**.
- L39-46 `data[:2] == b"PK"` (xlsx): try `lenden.detect(lenden.read_sheets(data))` → `"lenden"`; else `tradebook.parse(data, name)` → `"kite"` (raises `TradebookError` if neither).
- L47-51 text head (first 4000 bytes, lower, spaces→`_`): contains `"trade_type"` and `"symbol"` → `"kite"`; contains `"asset_class"` and `"amount"` → `"csv"`.
- L52 otherwise `ValueError "<name>: this isn't a statement the app knows. It reads mutual fund CAS, Zerodha tradebooks, EPF passbooks and LenDen reports"`.

Labels: backend/tracker/api/smart_api.py:16 `LABELS = {"cas": "Mutual fund statement (CAS)", "epf": "EPF passbook", "kite": "Zerodha tradebook", "lenden": "LenDen report", "csv": "App template"}`.

Mixing: smart_api.py `_files()` L97-114 detects every file; `len(kinds - {"locked"}) > 1` → `"These are different kinds of statement; add one kind at a time"`. If any file is locked the whole read returns locked. The password (trimmed) is copied onto each file dict as `f["password"]` (L110-111).

| kind | importer module | file types | what the user must know |
|---|---|---|---|
| `cas` | backend/tracker/importers/cas_import.py (casparser) | PDF | Docstring L1-6: CAMS/KFintech **detailed** CAS = full history; **summary** CAS = closing units only, imported as one opening BUY `"Opening balance from CAS summary"` (L110-115, `opening_only: True`); NSDL/CDSL CAS gives demat holdings (reconcile only, never written) and NPS schemes. Password: L66 message "CAS files usually use your PAN in capitals, or the password you set when requesting the statement." Txn type mapping L15-17: `BUY_TYPES = {PURCHASE, PURCHASE_SIP, SWITCH_IN, SWITCH_IN_MERGER, DIVIDEND_REINVEST, GIFT_IN}`, `SELL_TYPES = {REDEMPTION, SWITCH_OUT, SWITCH_OUT_MERGER, GIFT_OUT}`, `DIVIDEND_PAYOUT` → DIVIDEND, `STAMP_DUTY_TAX` added to same-day BUY. Category: ELSS by name, else EQUITY/DEBT/HYBRID (L40-44). Commit refuses when redemptions exceed purchases: ledger_api.py:464 "import the full-history (detailed) CAS". |
| `epf` | backend/tracker/importers/epf_passbook.py (pypdfium2 text + regex) | PDF, one per member ID per FY from passbook.epfindia.gov.in; several files at once | Needs `Member ID/Name`, `UAN`, `Financial Year - YYYY-YYYY` lines (L250-255). Multiple UANs in one upload → error L326-327; same member+FY twice → L331-332. Opening balance of the earliest statement per member ID becomes one BUY `kind: "opening"` (L338-343). Transfers between uploaded member IDs cancel; from an un-uploaded one count as money in (L349-356). Password: passed per file to `pdf_text` (ledger_api.py:318). |
| `kite` | backend/tracker/importers/tradebook.py | `.xlsx`/`.xlsm` (openpyxl) or `.csv` | Header must contain `REQUIRED = {symbol, trade_date, trade_type, quantity, price}` (L254, after `_key` normalisation). Non-`EQ` segments skipped (L321-323). Amounts = qty × price without charges (docstring). Fills grouped per symbol/day/side. New instruments: `instrument_spec` L349-354 (`*BEES` → commodity, `-RR/-IV` series suffix, `.NS`/`.BO`, platform "Zerodha"). |
| `lenden` | backend/tracker/importers/lenden.py | xlsx (openpyxl), any mix of ORDER_REPORT and Investment Report (Manual or Lumpsum) | Sheet must contain a header row with `"Loan ID"` and `"Order ID"` (L67); kind `investment_report` if a `Principal Received (₹)` column exists else `order_report` (L81). Column aliases L17-26; summary labels L27-30. |
| `csv` | backend/tracker/importers/csv_import.py | CSV text (first file only, smart_api.py:89) | See section 5. |

Only xlsx/csv/pdf are actually parsed; `.xls` and `.zip` from the file input fall through to the L52 error.

## 2. Preview shape the UI gets, and per-holding change lines

`POST /smart/statement` (smart_api.py L117-124, `@write_required`): returns `{locked: true, wrong: bool(password)}` for a locked PDF, else `{kind, label, new, lines, questions, notes}` built by `_preview()` L38-94. `raw` (the underlying endpoint preview) is **not** sent to the UI.

Per kind (lines = `{text, value, fresh}`):
- **cas** L42-56: calls `led.cas_preview` per file with `{file: file_data, password}` and merges `funds/nps/demat/warnings` (`period` from the last file). One line per fund with `new_count > 0`: `text = fund name`, `value = "N new entries"`, `fresh = not matched_id`. NPS lines: `value = "NAV updated" | "added"`. `new = sum(new_count) + len(nps)`. Notes = parse warnings + `"N shares in your demat account differ from the app: A, B, C, D"` for demat rows whose `status != "match"`. **No per-transaction or per-holding delta (units/value before→after) lines**; only counts. The raw `cas_preview` (ledger_api.py L379-415) does carry per fund: `key, name, amc, folio, amfi, isin, category, closing_units, value, nav, opening_only, skipped, transactions[{date,type,quantity,amount,notes,duplicate}], matched_id, matched_name, new_count, duplicate_count, selected`; per nps `{key, pran, name, tier, fund_manager, units, nav, value, matched_id, action: "update_nav"|"create", selected}`; per demat `{name, isin, symbol, units, price, value, account, mutual_fund?, app_units, app_name, status: "missing"|"match"|"differs"}`; plus `file_type, cas_type, investor, period{from,to}, warnings`.
- **epf** L57-66: `led.epf_preview {files}`; lines grouped by type, not per month: `("BUY","Contributions"), ("CREDIT","Interest credited"), ("SELL","Withdrawals")` with `value = "N · ₹total"`, `fresh: False`. Notes: `"Balance in the passbook: ₹X"`, plan notes, and `"{establishment} {fy}: the rows don't add up to the closing balance"` when `check.ok` is false. Raw epf_preview (ledger_api.py L335-343) = `plan()` output `{uan, name, transactions[{date,type,amount,kind: opening|transfer_in|contribution|interest|withdrawal|transfer_out, member_id, notes, duplicate}], notes, closing_balance, statements[{member_id, establishment, fy, entries, check{employee{computed,statement,ok}, employer{…}, ok}, closing}], account: {id,name}|null, new_count}`.
- **kite** L67-79: `led.tradebook_preview {files}`; per stock line `text = s.name`, `value = "N new trades"` (N = len(add)+len(split)), `fresh = not instrument_id`. **Questions** (the only kind that produces them): `id = "{symbol}:c:{k}"` for corrections ("{name} on {date}: you have ₹A, Zerodha has ₹B" / action "Use Zerodha's amount") and `id = "{symbol}:r:{k}"` for review ("{name}: {message}" / "Use Zerodha's trades"). Raw `tradebook.reconcile` (tradebook.py L385-417): `{from_date, to_date, client_ids, trades, stocks[{symbol, instrument_id, name, new_instrument, isin, matched, add[], split[{type, remove[], add[], selected}], corrections[{txn_id,date,type,quantity,app_amount,kite_amount,selected}], kept[], review[{type, remove, add, selected, message}], kite_net, app_net}]}`.
- **lenden** L80-87: `led.p2p_import_preview {files}`; lines `"New loans" | "Repayments received" | "Loans closed or defaulted"` with `value = "N · ₹total"`. Notes from `review[] = "{ref or loan_id}: {message}"`. Raw (ledger_api.py L620-640): `{files[{name, kind, from_date, to_date, loans, skipped, summary, app{loans,invested,principal,net,fee}, lending_types}], new_loans[{…loan, ref: "P2P-NNN", notes, repayment, selected}], repayments[{loan_id, instrument_id, ref, name, lending_type, date, principal, interest, fees, amount, closes, selected}], status_changes[{loan_id, instrument_id, ref, name, old_status, new_status, apply}], details[{instrument_id, loan_id, ref, fields}], review[], overdue[{loan_id, ref, dpd}]}`.
- **csv** L88-93: decodes first file as utf-8-sig, `led.import_preview {csv: text}`; one line per selected row `text = name`, `value = "Buy · ₹amount"`, `fresh = new_instrument`; notes `"Line N: error"`.

Answer to "per-holding change lines exist?": **No.** The UI only receives counts per fund/stock (cas, kite) or per category (epf, lenden); the raw previews with per-transaction detail stay server-side (`_preview()["raw"]` is used only by save).

## 3. The exact save call

`POST /smart/statement/save` (smart_api.py L127-157, `@write_required`), body `{files, password, accept: [question ids]}`. Nothing is cached: files are re-detected and re-previewed (L133-136), then:
- cas L138-140: `led.cas_commit {funds: [funds with new_count, transactions filtered to non-duplicate], nps: raw.nps, as_of: raw.period.to}` → uses `imported`.
- epf L141-142: `led.epf_commit {files}` → `imported`.
- kite L143-151: `led.tradebook_commit {stocks: [{symbol, instrument_id, new_instrument, add, split, corrections (only accepted "sym:c:k"), review (only accepted "sym:r:k")}]}`; returns early `{saved: added + corrected, problems: ["SYM: error"…]}`; raises if everything failed.
- lenden L152-154: `led.p2p_import_commit {new_loans, repayments, status_changes, details}` → `{saved: loans_added + repayments + status_updated, problems: ["loan_id: error"]}`.
- csv L155-156: `led.import_commit {rows: selected rows}` → `imported`.
- Non-kite/lenden return L157 `{saved, replaced: _replace_expected(last), problems: []}`. `_replace_expected` L160-174 deletes `source == "expected"` entries that `smart.replaces()` (smart.py L167-172: same type, within 45 days for EPF / 8 for MF, amount within 15%) matches against newly imported rows.

Underlying commit routes (all in backend/tracker/api/ledger_api.py, all `@write_required`): `POST /import/cas/commit` L418-511 (all-or-nothing, 400 `{error, results}` via `_nothing_imported` L127-130; sources `import:cas`; NPS NAV goes into `last_price`); `POST /import/epf/commit` L346-361 (source `import:epf`, new instrument `{asset_class: "epf", name: "EPF", platform: "EPFO", rate: EPF_DEFAULT_RATE, ref: "epf:<uan>", ref2: uan}`; dedupe key `_epf_key = (date, type, round(amount))` L300-302; matches EPF holding by `ref2 == uan` or the single un-keyed EPF holding L304-307); `POST /import/tradebook/commit` L251-295 (source `import:kite`, new instrument `ref: "kite:SYM", price_source: "yahoo"`, FIFO guard L276-283, rejects when preview-era txn ids vanished L273-275); `POST /p2p/import/commit` L651-713 (source `import:lenden`, loans keyed by `ref2 = LOAN_ID`, removes `source == "expected"` rows for repaid loans L709-711).

## 4. Expected entries confirm / skip

- `GET /smart/expected` (smart_api.py L182-190) → `{due: [...], coming: [...]}`; each row = `due.entries()` row minus `entry`/`options`, plus `wait, quantity, type` lifted from `entry`. Row fields: `id = "{kind}:{instrument_id}:{date}"`, `kind` ∈ `sip | epf | interest | maturity | emi` (smart.py L92-164) or `split` / `dividend` (corporate.py), `owner, instrument_id, name, asset_class, date, amount, due, wait, quantity, type, amount_fc?, before?, after?, choices?: [{type: "BONUS"|"SPLIT", text}]` (corporate.py:108 `options={BONUS: new, SPLIT: factor}`). `with_units` (due.py L34-47) fills a fund's `quantity` from NAV less `STAMP_DUTY = 0.00005` or sets `wait = "Waiting for the NAV of this day" | "Enter the units"`.
- `POST /smart/expected/confirm` (L193-230) body `{ids, amounts?: {id: number}, types?: {id: "BONUS"|"SPLIT"}}`. Recomputes expectations server-side; only `due` rows in `ids` are saved. Split: type must be in `choices` else `"{name}: choose bonus or split"`; `quantity = options[type]`. Amount override: for `amount_fc` rows scales `amount` and `fees` by `real/amount_fc`; for MF/NPS re-runs `with_units`; REPAYMENT clamps `principal`. Rows still `wait`-ing go to `waiting`. Saves via `L().bulk_add(..., source "expected")`, closes the FD on `kind == "maturity"`. Returns `{saved, waiting: [names]}`.
- `POST /smart/expected/skip` (L233-241) body `{ids}`; stores in setting `expectedSkipped` (keeps `split:*` forever, others for 200 days by the date suffix); returns `{skipped: n}`.

## 5. CSV template the CSV route imports

Parser: backend/tracker/importers/csv_import.py. `TEMPLATE_HEADERS` L10-11 = `date, type, asset_class, name, symbol, quantity, amount, amount_usd, market, sector, market_cap, category, notes`. Required headers L40: `{date, type, name, amount}` (header match is case-insensitive, stripped; BOM tolerated). Rules:
- `type` must be `BUY | SELL | DIVIDEND` (L49-50; uppercased).
- `asset_class` default `equity`; aliases L12-14: `equity, stock, stocks → equity`; `mf, mutual_fund, "mutual fund" → mutual_fund`; `commodity, etf, gold → commodity`. Anything else → "asset_class must be equity, mutual_fund or commodity". So EPF/NPS/FD/P2P/cash cannot come in via the template, even though commit (ledger_api.py:175) would accept any `d.ASSET_CLASSES`.
- `date` formats L25: `%Y-%m-%d, %d-%m-%Y, %d/%m/%Y, %Y/%m/%d, %d-%b-%Y, %d %b %Y`.
- Numbers strip `,`, `₹`, `$` (L17-20). `amount_usd` → `amount_fc`; `market` defaults to `"USA"` if `amount_usd` present else `"India"` (L57).
- A Zerodha tradebook header set (`trade_date, trade_type, symbol, quantity, price`) is refused with "This is a Zerodha tradebook…" (L37-39).
- Detection in smart.py L50 needs the literal words `asset_class` and `amount` in the first 4000 bytes, so **`asset_class` must be present in the header even though the parser treats it as optional**.

Preview `POST /transactions/import/preview` (ledger_api.py L105-124) body `{csv: text}`: matches instrument by `(asset_class, name.lower())`; dedupe key L115 `(instrument_id, date, type, round(quantity,4), round(amount,2))`; adds `instrument_id, new_instrument, duplicate, selected = not duplicate` per row; returns `{format: "template", rows, errors[{line, error}]}`.
Commit `POST /transactions/import/commit` (L156-218) body `{rows}`: all-or-nothing; groups by `(asset_class, lower name)`; new-instrument spec from `CSV_INSTRUMENT_FIELDS = (symbol, market, sector, market_cap, category)` L153; cleans to `TXN_FIELDS` (ledger.py:30 `date, type, quantity, amount, amount_fc, principal, fees, notes, kind, acquired_on, link`); `_validate_txn` (ledger.py L358-401) enforces `TXN_TYPES_BY_CLASS` (domain.py L47-57), date ≤ tomorrow, amount ≥ 0, **quantity required for BUY/SELL on equity/mutual_fund/commodity/nps** (L379-381); FIFO oversell check L139-150; source `import:csv`; returns `{results[{name,date,ok,error?,id?}], imported}` or 400.

**Minimum Excel/CSV template** therefore: columns `date,type,asset_class,name,symbol,quantity,amount,amount_usd,market,sector,market_cap,category,notes`; rows with ISO date, `BUY/SELL/DIVIDEND`, `equity|mutual_fund|commodity`, name, quantity (mandatory for BUY/SELL), INR amount; optional `symbol` (e.g. `INFY.NS`, `AMFI:120503`), `amount_usd` for US shares, `category` (e.g. `ELSS`, `Gold bond`, `Physical`). It must be saved as **CSV** — an `.xlsx` with these headers would be routed to `lenden`/`kite` detection and rejected.

**Template download**: none exists. `grep template` finds only the header constant (csv_import.py:10), the error message (L43), `format: "template"` (L62) and the `"App template"` label (smart_api.py:16). No route serves a sample file.

## Backup / export routes (backend/tracker/api/family_api.py, all `@admin_required`)
- `GET /backups` L88-91 → `[{id, at, rows, bytes}]`.
- `POST /backups` L94-98 → takes one, returns listing, 201.
- `GET /backups/<bid>/file` L101-108: `bid == "now"` dumps live, else loads kept id; `application/gzip`, `Content-Disposition: attachment; filename="investments-YYYY-MM-DD.json.gz"`. Format (backups.py L32-35): gzip of `{"format": 1, "at", "tables": {instruments, transactions, cash_movements, goals, sip_plans, assets, asset_values, user_settings, action_log, kpi_snapshots, watchlist}}`.
- `POST /backups/restore` L111-127 body `{id}` or `{file: base64}` → `backups.restore()` output.
- Daily automatic backup on the first request of the day L19-33.
- Frontend: frontend/src/app/pages/settings.component.ts L74-76, L148-151 (`api.file('/backups/now/file', …)`, restore input `accept=".gz"`).
- Other export: `GET /reports/<key>/export.xlsx` (backend/tracker/api/reports_api.py L47-55). No CSV export of transactions exists.

## 6. EPF pension (EPS) share handling

backend/tracker/importers/epf_passbook.py:
- Docstring L5-7: "interest CREDIT (employee + employer shares; the pension share is a separate scheme and is not part of the EPF balance)".
- L83 `employee, employer, pension = _n(m.group(3)), _n(m.group(4)), _n(m.group(5))` — the fifth number on each row is read as pension.
- L89-90 each entry keeps `"pension": pension` but `"amount": round(employee + employer, 2)`; pension is **excluded** from the amount.
- `_check` L108-119 reconciles only `employee` and `employer`; `plan()` L336-367 sums only employee+employer for opening, contributions, interest and `closing_balance` (L374). The opening-balance and closing-balance regexes (L61-62) capture three numbers, with the third being pension, but only groups 2-3 are used.
- The `pension` value is never surfaced in the preview `lines`/`notes` (smart_api.py L57-66) nor in `epf_commit` txns (ledger_api.py L351: `type, date, amount, notes` only). No other importer or smart module mentions pension/EPS.