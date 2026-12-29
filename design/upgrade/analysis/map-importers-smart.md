# Importers, smart flow and "due" entries — backend map

All paths relative to `d:/IT/Investment-Tracker`. Every blueprint is mounted under `/api` (`backend/tracker/__init__.py:128`). All write endpoints carry `@write_required` (`backend/tracker/security.py`). Request bodies come through `body()` (`backend/tracker/api/ledger_api.py:27-30`), which reads `g.body` when `smart_api._call` is driving the endpoint, else the JSON body. File payloads are `{name, file_data}` where `file_data` is base64 (optionally with a `data:...,` prefix for CAS); decoded by `_decode` (`ledger_api.py:573-579`).

Dependencies: `casparser==1.4.1` (py>=3.11), `pypdfium2==5.14.0`, `openpyxl==3.1.5` (`backend/requirements.txt:4,11,14`).

Transaction `source` values written by importers: `import:csv`, `import:kite`, `import:epf`, `import:cas`, `import:lenden`, `expected` (smart confirm), `manual`, `auto` (linked cash), `migration` (`ledger_api.py:207,284,354,359,500,507,684,694`; `smart.py:20`; `migrations.py:277`).

---

## 1. CAS — `backend/tracker/importers/cas_import.py`

**Covers** (docstring lines 1-6): CAMS/KFintech detailed CAS (full MF transaction history), CAMS/KFintech summary CAS (closing units only → one opening BUY at cost), NSDL/CDSL CAS (demat holdings, used for reconciliation only, never written; plus NPS schemes).

**Recognition**: not by this module. `smart.detect` (`smart.py:30-38`) calls any PDF a `cas` unless the EPF test matches. The real check is `casparser.read_cas_pdf` succeeding (`cas_import.py:57-68`); `IncorrectPasswordError` → `CasError` with the PAN hint (line 66), `CASParseError` → `CasError` (line 68), nothing found → `CasError("No mutual funds, NPS or demat holdings…")` (line 79-80).

**Entry point**: `parse(pdf: bytes, password: str) -> dict` (`cas_import.py:57`). Output keys: `file_type`, `cas_type`, `investor`, `period{from,to}`, `funds[]`, `nps[]`, `demat[]`, `warnings[]` (line 71-74). Mutual funds handled when `folios` in data (`_mutual_funds`, line 84); NSDL path when `accounts`/`nps` present (`_nsdl`, line 127).

**Type maps** (lines 15-17): `BUY_TYPES = {PURCHASE, PURCHASE_SIP, SWITCH_IN, SWITCH_IN_MERGER, DIVIDEND_REINVEST, GIFT_IN}`; `SELL_TYPES = {REDEMPTION, SWITCH_OUT, SWITCH_OUT_MERGER, GIFT_OUT}`; `CHARGE_TYPES = {STAMP_DUTY_TAX}` (added to the same day's last BUY amount, lines 101-104); `DIVIDEND_PAYOUT` → `DIVIDEND` with `quantity=None` (line 99-100). Anything else is counted in `skipped` (line 106).

**Rows produced per fund** (`cas_import.py:119-124`): `{key: "<folio>|<amfi or name>", name, amc, folio, amfi, isin, category, closing_units, value, nav, opening_only, skipped, transactions[]}`; each transaction `{date, type (BUY|SELL|DIVIDEND), quantity (4dp), amount (2dp), notes (description[:120])}`. Summary CAS: no transactions but `close > 0` → one BUY `{quantity: close, amount: cost or value, notes: "Opening balance from CAS summary"}` and `opening_only=True` (lines 110-115). Category via `_category` (line 40-44): ELSS regex, else EQUITY/DEBT/HYBRID from scheme type.

**NPS rows** (`cas_import.py:137-142`): `{key: "<pran>|<scheme>", pran, name, tier, fund_manager, units, nav, value}`. **Demat rows** (lines 128-136): `{name, isin, symbol, units, price, value, account, mutual_fund?}`.

Helpers: `norm_name` (line 26, strips plan/growth/IDCW noise via `_NOISE` line 19), `clean_scheme_name` (line 32, drops RTA code prefix and ISIN/Advisor/Registrar tails), `_iso`, `_num`.

**API** — `backend/tracker/api/ledger_api.py`:
- `POST /api/import/cas/preview` → `cas_preview` (line 379-415). Body `{file (b64), password}`. Fund matching `_match_fund` (line 370-376): instrument `symbol == "AMFI:<amfi>"` first, else `norm_name` equality on MF instruments. Duplicate key `_cas_key = (date[:10], type, round(quantity, 3))` (line 366-367) against the matched instrument's transactions; adds per fund `matched_id, matched_name, new_count, duplicate_count, selected` and per txn `duplicate` (lines 393-401). NPS: matched by `norm_name` → `action: "update_nav"` else `"create"` (lines 402-406). Demat: matched against open UNITISED positions by base symbol or `norm_name`; sets `app_units, app_name, status ∈ {missing, match, differs}` (lines 407-414).
- `POST /api/import/cas/commit` → `cas_commit` (line 418-511). Body `{funds[], nps[], as_of}`. All-or-nothing (K5): every fund re-deduped with `_cas_key` against stored + already-planned txns (lines 449-459), `_validate_txn(check_holdings=False)`, FIFO check `run_fifo` → "redemptions exceed purchases" (lines 461-464). New MF instrument spec: `{symbol: "AMFI:<amfi>", category, platform: amc, notes: "Folio <folio>", asset_class: mutual_fund, name}` (lines 444-448). NPS: matched → `field_updates` `last_price` (+`price_source=manual`, `last_price_at`) (lines 477-487); new → instrument `{asset_class: nps, name, platform: fund_manager, ref: pran, category: tier, last_price…}` with one opening BUY at `as_of`, `quantity=units`, `amount=value`, note "Opening balance from NSDL CAS at market value…" (lines 488-501). Any failure → `_nothing_imported` 400 `{error, results}` (line 127-130). Success `{results, imported}`; written with `bulk_add(..., source="import:cas")` (line 506-510).

---

## 2. CSV template — `backend/tracker/importers/csv_import.py`

**Recognition**: `smart.detect` line 50-51: head of file contains `asset_class` and `amount`. `csv_import.parse` itself rejects a Zerodha tradebook if headers ⊇ `{trade_date, trade_type, symbol, quantity, price}` (line 179-181 of the concatenated listing; file lines 37-39) and requires `{date, type, name, amount}` (file lines 40-43).

`TEMPLATE_HEADERS = [date, type, asset_class, name, symbol, quantity, amount, amount_usd, market, sector, market_cap, category, notes]` (file line 10-11). `CLASS_ALIASES` (line 12-14): equity/stock/stocks → equity; mf/mutual_fund/"mutual fund" → mutual_fund; commodity/etf/gold → commodity. Date formats accepted in `_date` (line 23-31): `%Y-%m-%d, %d-%m-%Y, %d/%m/%Y, %Y/%m/%d, %d-%b-%Y, %d %b %Y`.

**Row produced** (file line 54-59): `{line, date, type (BUY|SELL|DIVIDEND), asset_class, name, symbol, quantity, amount, amount_fc (from amount_usd), market (USA if amount_usd else India), sector, market_cap, category, notes}`. Return `{format: "template", rows, errors[{line, error}]}`.

**API** — `ledger_api.py`:
- `POST /api/transactions/import/preview` → `import_preview` (line 105-124). Matches instrument by `(asset_class, name.lower())`; duplicate key `(instrument_id, date, type, round(qty,4), round(amount,2))` (line 115-122); sets `instrument_id, new_instrument, duplicate, selected = not duplicate`.
- `POST /api/transactions/import/commit` → `import_commit` (line 156-218). Body `{rows[]}`. Groups by `(asset_class, lower name)`, one new instrument per group with `CSV_INSTRUMENT_FIELDS = (symbol, market, sector, market_cap, category)` (line 153); `REPAYMENT` rows may give `interest` instead of `principal` (line 189-190); `_first_overdrawn_sale` FIFO guard (line 138-150); all-or-nothing; writes `source="import:csv"`; returns `{results[{name,date,ok,error?,id?}], imported}`.

---

## 3. Zerodha tradebook (Kite/Console) — `backend/tracker/importers/tradebook.py`

**Recognition**: `_rows` (line 48-58 of file; listing 283-293): bytes start `PK` or name ends `.xlsx/.xlsm` → openpyxl first sheet (with `ws.reset_dimensions()` because Kite declares A1:A1, line 54); else CSV (`utf-8-sig`). Header row = first row whose normalised keys ⊇ `REQUIRED = {symbol, trade_date, trade_type, quantity, price}` (line 19, 67-69). Meta scraped above the header: `from YYYY-MM-DD to YYYY-MM-DD` and `Client ID` (lines 70-76). No header → `TradebookError("This doesn't look like a Zerodha tradebook…")`. In `smart.detect` (`smart.py:39-49`): `PK` file that is not LenDen → `tradebook.parse` must succeed → `kite`; text file whose head has `trade_type` and `symbol` → `kite`.

**`parse(file_bytes, name) -> dict`** (file line 61-105): skips non-`EQ` segments into `skipped` (line 86-88), dedupes on `trade_id` (fallback `f"{name}:{row}"`, lines 89-92), side must be buy/sell (line 94-95). Trade row: `{symbol (upper), isin, date, type (BUY|SELL), exchange (default NSE), series (default EQ), quantity, price, trade_id}` (line 96-100). Returns `{client_id, from_date, to_date, trades, skipped}`.

**Reconciliation** `reconcile(books, instruments, transactions)` (file line 150-182): unions trades across books by `trade_id`; period = min from / max to; app instruments considered = equity+commodity with market India, keyed by `base_symbol` (line 108-111: strips `.NS/.BO` and `-RR/-IV/-BE/-BZ/-SM/-ST`) and by upper name; app BUY/SELL inside the period grouped per instrument. `_group` (line 122-138) collapses fills to one row per `(symbol, date, side)` with `quantity, amount=Σqty×price, fills, exchanges, series, isin, price`. Per stock plan: `{symbol, instrument_id, name, new_instrument (instrument_spec line 114-119: asset_class commodity if symbol ends BEES else equity, symbol "<SYM>[-RR|-IV].NS|.BO", market India, platform Zerodha, category Gold/Silver for BEES), isin, matched, add[], split[], corrections[], kept[], review[], kite_net, app_net}`.

`_match_side` (line 185-227), per side, in order: (1) same day+qty+amount (`QTY_EPS=1e-6`, `AMT_EPS=0.05`) → `matched`; (1b) several app rows on one day summing to Kite's day (`SUM_EPS=0.5`) → matched; (2) same day+qty, different amount → `corrections[{txn_id, date, type, quantity, app_amount, kite_amount, selected: False}]`; no Kite rows left → `kept` (e.g. IPO allotments); no app rows left → `add` (selected True); (3) app rows that equal Kite's first n trades → `split[{type, remove[], add[], selected: True}]` plus remaining `add`; (4) otherwise `review[{type, remove, add, selected: False, message: "App has … Kite shows …"}]`.

**API** — `ledger_api.py`:
- `POST /api/import/tradebook/preview` → `tradebook_preview` (line 223-241). Body `{files[]}`. Returns `reconcile(...)` output `{from_date, to_date, client_ids, trades, stocks[]}`.
- `POST /api/import/tradebook/commit` → `tradebook_commit` (line 251-295). Body `{stocks[{symbol, instrument_id, new_instrument, add, split, corrections, review}]}`. Removes `split[].remove` and `review[].remove` ids, adds `_kite_txn` rows (line 244-248: notes `"Kite tradebook · N fills on NSE[, BSE] · replaces a combined entry | replaces differing entries"`), applies `corrections` as `txn_updates` on `amount`; refuses a stock if any id to drop/fix no longer belongs to it (line 273-275) or FIFO leaves unmatched sells (line 276-282). New instrument gets `ref: "kite:<SYM>"`, `price_source: "yahoo"` (line 287). Not all-or-nothing per file: per-stock `results[{symbol, ok, added, removed, corrected | error}]`, totals `{added, removed, corrected}`; `source="import:kite"`.

---

## 4. EPF passbook — `backend/tracker/importers/epf_passbook.py`

**Covers** (docstring lines 1-10): EPFO member passbook PDFs from passbook.epfindia.gov.in, one per member ID and FY. Contributions → BUY, withdrawals → SELL, interest → CREDIT (employee+employer shares only; pension share excluded). Transfers between uploaded member IDs of one UAN cancel; transfer from a non-uploaded account counts as money in.

**Recognition**: `smart.detect` (`smart.py:30-38`): PDF text (via `pdf_text`, pypdfium2, line 34-40 of file) lowercased contains `passbook` and (`epf` | `provident fund` | `uan`) and not `consolidated account statement` → `epf`. Password failure in `pdf_text` raises `PassbookError("Couldn't open the PDF (it may need a password)")` → `detect` returns `locked`. `parse` requires `Member ID/Name` (line 46-48) else `PassbookError`.

**`parse(text) -> stmt`** (file line 43-102): regexes for `Establishment ID/Name`, `UAN <12 digits>`, `Financial Year - YYYY-YYYY`, `OB Int. Updated upto dd/mm/yyyy a b c`, `Int. Updated upto …`, `Closing Balance as on …` (lines 49-59). Row regex `ROW = ^(Mon-YYYY) (dd-mm-yyyy) (CR|DR) text` (line 17); wrapped lines are joined until `Total `, `Int. Updated` or `Closing Balance` (lines 62-77); amounts = last five numbers `FIVE` (line 19; employee = group 3, employer = 4, pension = 5). Kind: `transfer_in|transfer_out` if text has TRANSFER or PARA 57, else `withdrawal` (DR) / `contribution` (CR) (line 86-88); `counterpart` from `Old Member Id` (line 87). Entry: `{date, wage_month, kind, employee, employer, pension, amount (emp+er), note, counterpart}`. Statement: `{member_id, name, establishment, uan, fy ("2025-26"), opening{date,employee,employer}, interest{…}, closing{…}, entries, check}`; `_check` (line 105-116) verifies opening + credits − debits + interest == closing per share within 1.5.

**`plan(statements) -> dict`** (file line 119-176): one UAN only (else error), no duplicate `(member_id, fy)`; first statement per member with opening > 0.5 → BUY `kind: "opening"` note `"Opening balance, FY … (mid)"` plus a note string (lines 133-139); internal transfers dropped (lines 145-152); contribution → BUY note `"<Mon-YYYY> contribution: employee ₹x + employer ₹y · <establishment>"`; withdrawal → SELL; interest → CREDIT `"Interest for FY …"`. Sort by `(date, kind order opening<transfer_in<contribution<interest<withdrawal<transfer_out)`. Returns `{uan, name, transactions[{date,type,amount,kind,member_id,notes}], notes[], closing_balance, statements[{member_id, establishment, fy, entries, check, closing}]}`.

**API** — `ledger_api.py`:
- `_epf_plan` (line 310-332): parses every file (`password` per file), `plan`, finds the EPF instrument via `_epf_account` (line 304-307: `ref2 == uan`, else the single EPF holding without `ref2`). Duplicate key `_epf_key = (date[:10], type, round(amount))` (line 300-301).
- `POST /api/import/epf/preview` → `epf_preview` (line 335-343): plan + `duplicate` per txn, `account {id,name}|None`, `new_count`.
- `POST /api/import/epf/commit` → `epf_commit` (line 346-361): re-reads files, writes only non-duplicates; new instrument `{asset_class: epf, name: "EPF", platform: "EPFO", rate: EPF_DEFAULT_RATE, ref: "epf:<uan|account>", ref2: uan, notes: "UAN …"}`; `source="import:epf"`; returns `{imported, skipped, balance}`.

---

## 5. LenDenClub reports — `backend/tracker/importers/lenden.py`

**Covers** (docstring lines 1-5): xlsx ORDER_REPORT (one row per loan funded) and Investment Report (loan-level receipts, one file per lending type Manual/Lumpsum). Kinds `ORDER_REPORT="order_report"`, `INVESTMENT_REPORT="investment_report"` (line 12).

**Recognition**: `read_sheets` (line 33-38, openpyxl, `reset_dimensions`) → `detect(sheets)` (line 75-83): the first sheet whose some row contains both `Loan ID` and `Order ID` cells (`_table`, line 62-72, which also collects the key/value meta block above the header: `From Date`, `To Date`, and the `SUMMARY` labels line 27-30). `kind = investment_report` if a `Principal Received (₹)` column exists else `order_report` (line 81). Otherwise `ValueError("This doesn't look like a LenDenClub order report…")`. `smart.detect` tries this first for any `PK` file (`smart.py:39-44`). `COLUMNS` (line 17-26) lists every header variant per field: order_id, loan_id, lending_type, rate, tenure, score, date (Disbursement Date), first_emi (Repayment Start Date), amount (Disbursed/Invested Amount), status, dpd, principal, interest, npa_recovery, fee, recovery_fee, recovery_exp, net, outstanding, npa, closed_on.

**`parse(file_bytes) -> dict`** (line 117-151): skips rows with status PENDING/CANCELLED/FAILED or amount 0 (`skipped`); loan `{loan_id (upper), order_id, lending_type (Manual|Lumpsum via LENDING_TYPE line 14), date, amount, tenure, rate, score, status (STATUS line 13: DISBURSED/ACTIVE→active, CLOSED/FORECLOSED→closed, NPA→defaulted), first_emi, maturity_date (maturity_from line 91-101)}`; investment report adds `{principal (= principal+npa_recovery capped at amount), interest, fees (fee+recovery_fee+recovery_exp), net, dpd, closed_on}` and forces `status=closed` when principal fully back (line 146-147). Returns `{kind, from_date, to_date, summary, loans[], skipped}`.

**`reconcile(reports, loans, posted, today)`** (line 171-213): merges reports by loan_id (investment report wins, line 180-183, adds `as_of`); unknown loan → `new_loans[{…loan, notes: notes_for (line 154-157: "Rate: x%, Score: n, Order id"), repayment, selected: True}]`; known → `details[{instrument_id, loan_id, ref, fields}]` via `fill_in` on `FILLABLE = (rate, tenure_months, category, sub_category, maturity_date)` (line 161-168, never overwrites); `_repayment` (line 216-235) = report net/principal/fees minus already-posted totals, dated on `closed_on`, else `last_emi_due` (line 104-114), else report date, clamped ≥ last posted and ≤ today, `closes = status != active`; negative deltas or principal > cash → `review[{loan_id, instrument_id, ref, name, message}]`; status differences → `status_changes[{…, old_status, new_status, apply: True}]` (never active←closed); DPD on active loans → `overdue[]`. Returns `{new_loans, repayments, status_changes, details, review, overdue}`.

**API** — `ledger_api.py`:
- `_lenden_reports` (line 582-596): `files[]` or single `{name, file_data}`.
- `_p2p_state` (line 599-617): `loans = {ref2 (LOAN_ID) → instrument}`; `posted[instrument_id] = {amount, principal, fees, lent, last}` from REPAYMENT/BUY rows, **excluding `source == "expected"`** (line 607).
- `POST /api/p2p/import/preview` → `p2p_import_preview` (line 620-640): assigns `ref = "P2P-NNN"` to new loans (`_next_lending_number` line 544-547); returns `{files[{name, kind, from_date, to_date, loans, skipped, summary, app{loans,invested,principal,net,fee}, lending_types}], …reconcile output}`.
- `POST /api/p2p/import/commit` → `p2p_import_commit` (line 651-713): body `{new_loans, repayments, status_changes, details}`. New loan instrument `{asset_class: p2p, name: loan_id, platform: "LenDen", ref, ref2: loan_id, rate, tenure_months, maturity_date, category: lending_type, sub_category: order_id, status, notes, tax_class: income}` + BUY (+ repayment, note `"LenDen investment report as on <date>"`, `_repayment_txn` line 643-648); repayments on existing loans; `status_updates` limited to active/closed/defaulted; `field_updates` gap-fill only; **deletes every `source="expected"` txn on the loans that received real repayments** (line 709-711). Returns `{loans_added, repayments, status_updated, details_filled, errors[{loan_id, error}]}`.
- `POST /api/p2p/loans` → `add_loan` (line 550-570) uses `lenden.maturity_from` for manual loans.

---

## 6. Smart flow — `backend/tracker/smart.py` + `backend/tracker/api/smart_api.py`

### Detection — `smart.detect(name, data, password) -> "cas"|"epf"|"kite"|"lenden"|"csv"|"locked"` (`smart.py:27-52`)
1. `%PDF-` or `.pdf`: read text with `epf_passbook.pdf_text`; password error → `locked`; other failure → `ValueError("…this PDF can't be opened")`; EPF test (line 37-38) else `cas`.
2. `PK` (zip/xlsx): `lenden.detect(lenden.read_sheets(data))` → `lenden`; otherwise `tradebook.parse(data, name)` → `kite` (its error propagates).
3. Text head (4000 bytes, spaces→`_`): `trade_type`+`symbol` → `kite`; `asset_class`+`amount` → `csv`.
4. Else `ValueError("<name>: this isn't a statement the app knows. It reads mutual fund CAS, Zerodha tradebooks, EPF passbooks and LenDen reports")`.

### Statement endpoints — `smart_api.py`
- `LABELS` (line 16): cas → "Mutual fund statement (CAS)", epf → "EPF passbook", kite → "Zerodha tradebook", lenden → "LenDen report", csv → "App template".
- `_files()` (line 97-114): body `{files[{name, file_data}], password}`; detects each; mixed kinds (ignoring `locked`) → "These are different kinds of statement; add one kind at a time"; stamps `password` on each file.
- `_call(view, payload)` (line 20-31): runs a `ledger_api` view with `g.body = payload`; a ≥400 result becomes `ValidationError` carrying up to 3 row errors.
- `_preview(kind, files, password)` (line 38-94) → `{raw, new, lines[{text, value, fresh}], questions[{id, text, action}], notes[]}`: cas → `led.cas_preview` per file (merges funds/nps/demat/warnings, keeps last `period`); counts `new_count`; notes include demat mismatches. epf → `led.epf_preview`; lines Contributions/Interest credited/Withdrawals; notes balance + failed `check`. kite → `led.tradebook_preview`; `new = Σ(len(add)+len(split))`; questions ids `"<SYM>:c:<k>"` (corrections, action "Use Zerodha's amount") and `"<SYM>:r:<k>"` (review, action "Use Zerodha's trades"). lenden → `led.p2p_import_preview`; lines New loans / Repayments received / Loans closed or defaulted; notes from `review`. csv → decodes file text and calls `led.import_preview` with `{csv}`.
- `POST /api/smart/statement` → `read_statement` (line 117-124): `{locked: true, wrong: bool(password)}` or `{kind, label, new, lines, questions, notes}`.
- `POST /api/smart/statement/save` → `save_statement` (line 127-157): body adds `accept[]` (question ids). Re-reads files (nothing cached). cas → `led.cas_commit` with only non-duplicate txns of funds with `new_count` + `nps` + `as_of=period.to`; epf → `led.epf_commit`; kite → `led.tradebook_commit` with only accepted corrections/review blocks, returns `{saved: added+corrected, problems}`; lenden → `led.p2p_import_commit`, returns `{saved: loans_added+repayments+status_updated, problems}`; csv → `led.import_commit` selected rows. For cas/epf/csv returns `{saved, replaced: _replace_expected(last_id), problems: []}`.
- **Replacement of expected entries** `_replace_expected(last_id)` (line 160-174): for every txn with `source == "expected"` created before the import, finds one newly imported txn on the same instrument satisfying `smart.replaces(real, guess)` (`smart.py:167-172`: same type, date within 45 days for EPF / 8 days for mutual_fund / 0 otherwise, amount within 15%) and deletes the guess via `bulk_add(remove_txns=…)`. LenDen does its own replacement in `p2p_import_commit` (above). Kite does none.

### "Due" (expected) entries
- `smart.expected(instruments, txns, sips, positions, today, skipped)` (`smart.py:92-164`): window `BACK_DAYS=100` back, `AHEAD_DAYS=31` ahead (line 21). Row shape `{id: "<kind>:<instrument_id>:<date>", kind, owner, instrument_id, name, asset_class, date, amount, due: day <= today, entry{date, amount, type, …}}` (line 103-108); ids in `skipped` are dropped. Kinds:
  - `sip`: from SIP plans (`ledger.sips`, `plans.due_dates` `backend/tracker/analytics/plans.py:116`, `plans.planned_amount` line 109) for mutual_fund/EPF/NPS instruments, unless a BUY sits within `min(gap,5)` days before / `gap` days after (gap 3 weekly else 12) (line 113-122).
  - `sip` (MF) / `epf` (EPF) habit: no plan but `_monthly_habit` (line 67-80: last three months each one BUY, amounts within 25%, days within 10) → the months after the last BUY (line 129-136).
  - `interest`: FD/commodity with a `_payout_habit` (line 83-89: last two INTEREST gaps of 1/3/6/12 months) → next 3 payouts before maturity (line 137-145).
  - `maturity`: open FD position with `maturity_date` and `maturity_value` → `{type: MATURITY, principal}` (line 151-153).
  - `emi`: open P2P position with `emis_total > emis_paid` → each remaining EMI `{type: REPAYMENT, principal}` using `emi_principal_paid`, net-of-fees ratio (line 154-162).
- `corporate.expected(...)` (`backend/tracker/corporate.py:76-135`) adds kinds `split` (entry type BONUS|SPLIT, `options{BONUS: n, SPLIT: factor}`, `choices[{type, text}]`, `before`, `after`) and `dividend` (INR, or USD with `amount_fc`, `fees`, `tax_fc`).
- `due.entries(svc, scope, settings, today)` (`backend/tracker/due.py:50-61`) = `smart.expected` + `corporate.expected`, skipped ids from setting `expectedSkipped`; due rows get `with_units` (`due.py:34-47`: MF/NPS BUY/SELL without quantity → first NAV on/after the day within 6 days via `px.history_fast`, stamp duty `smart.STAMP_DUTY=0.00005` on MF buys, sets `quantity`, `nav`, shifts `date`; else `wait: "Waiting for the NAV of this day" | "Enter the units"`). `due.todo` (line 96-112) folds these into the Review page / reminder list as one `{id: "due", keys: ["due:<id>"…], link: "/add"}` item.
- `GET /api/smart/expected` → `list_expected` / `expected_view` (`smart_api.py:182-190`): `{due: [...], coming: [...]}`, each row = expected row minus `entry`/`options` plus `wait, quantity, type`.
- `POST /api/smart/expected/confirm` → `confirm_expected` (line 193-230): body `{ids[], amounts?{id: real}, types?{id: BONUS|SPLIT}}`; recomputes the list, saves only `due` rows; split needs a valid `type` from `choices`; an amount override rescales `amount_fc`/`fees` for USD dividends, re-derives units for MF/NPS, caps REPAYMENT principal; rows with `wait` are returned in `waiting[]`; written with `source="expected"`; `maturity` kind also closes the instrument (`status_updates`). Returns `{saved, waiting}`.
- `POST /api/smart/expected/skip` → `skip_expected` (line 233-241): adds ids to setting `expectedSkipped`; keeps `split:*` forever, other ids 200 days.

### Typed sentence parser — `smart.parse(text, instruments, today) -> dict` (`smart.py:177-315`)
Output keys: `text, date, quantity, price, amount, amount_fc, rate, maturity_date, instrument_id, name, asset_class, type, category?, choices[{id,name}], missing[]`.
- Units `_UNIT` (line 177): k/thousand, l/lac/lakh(s)/lacs, cr/crore(s); number regex `_NUM` (line 178) accepts rs/inr/₹/$ prefixes and commas.
- `_take_date` (line 193-215): "day before yesterday"/"yesterday"/"today"; `YYYY-M-D`; `D/M/YY(YY)` or `D-M-YY(YY)`; `D[st|nd|rd|th] Mon[ YYYY]`; `Mon D[ YYYY]`; a year-less date in the future rolls back a year; default today.
- Rate `(\d+)%|percent [p.a.]` (line 236-239); tenure `for N years|yrs|months|days` → `maturity_date` (line 240-244); USD `$N` or `N usd|dollars` (line 245-248).
- `_TYPES` (line 180-184) order: DIVIDEND (`dividend(s)`), INTEREST (`interest`), SELL (`sold|sell|sale|redeemed|redeem|withdrew|withdraw|withdrawn`), BUY (`bought|buy|purchased|purchase|invested|invest|added|add|sip|deposited|deposit|contributed|paid|put|opened|open`); default BUY.
- Price `at|@ N` (line 253-256); amount `for|worth|of|total N` not followed by shares/units/g (line 257-260); a bare number is `quantity` when followed by `shares|units|grams|gm|g|nos` or when a price/amount is already known, else `amount` (line 261-265).
- Remaining words minus `_STOP` (line 185-186) name the holding. Special kinds (line 268-288): `fd` or "fixed … deposit" → new FIXED_DEPOSIT `"<BANK> FD"` (INTEREST on an existing FD matches among FDs); USD with no other words → CASH `FX_IN`/`FX_OUT` "USD Wallet" `amount_fc`; `epf|pf|ppf|nps` → that class (PPF = EPF class with `category: "PPF"`, matched on `category == CAT_PPF`); else `_match` (line 218-225: every word must prefix a word of the name or the base ticker, fewest-word names first) over TRADABLE+NPS+FD instruments; no hit → `name = words.title()`, `asset_class = None`. Multiple hits → `choices` (up to 5).
- Post-rules (line 293-302): INTEREST on EPF → CREDIT; USD on equity → `amount_fc`; `amount = price×quantity` or `quantity = amount/price`.
- `missing` (line 304-314): `name`, `asset_class`, `amount`, `quantity` (BUY/SELL on equity/commodity/NPS/unknown), `rate`/`maturity_date` for FD buys.
- `POST /api/smart/parse` → `parse_text` (`smart_api.py:245-259`): text[:300], owner's instruments only; if a holding and amount are known and nothing is missing, `due.with_units` fills `quantity/date/wait` (wait → `missing += quantity`); unknown name → `suggestions = px.search_symbols(name)[:5]`.
- `POST /api/smart/entry` → `save_entry` (line 263-305): `{type, date, quantity, amount, amount_fc, principal, fees, notes, kind, instrument_id | instrument{name, asset_class, market, category, symbol, tax_class}}`; new equity market decided by `px.market_of(symbol)`; reuses an owner's instrument with the same class and name/symbol; MF/NPS BUY/SELL without units → `with_units` or 400 ("The NAV for that day isn't out yet…" / "Enter the units too…"); saved with `source="manual"` (new holding + first txn atomically via `bulk_add`), 201.

### Frontend callers
`frontend/src/app/pages/add.component.ts:134` (`/smart/statement`), `:139` (`/smart/statement/save` with `accept`), `:173` (`/smart/expected/confirm`), `:179` (`/smart/expected/skip`), `:187` (`/smart/parse`), `:199` (`/smart/entry`); `frontend/src/app/parts/entry-form.component.ts:156` (`/smart/entry`). `Read` interface at `add.component.ts:11`. Route `add` (`frontend/src/app/app.routes.ts:16`, `canWrite`); legacy `import` redirects to `add` (line 26). No frontend caller hits `/import/cas|epf|tradebook`, `/p2p/import` or `/transactions/import` directly.

---

## 7. Tests covering importers (`backend/tests`)

- `test_epf_import.py`: `test_parse_wrapped_rows_and_check_balances`, `test_plan_drops_internal_transfers_and_matches_the_closing_balance`, `test_epf_import_api_creates_one_holding_and_skips_repeats` (fixtures `HEAD`, `OLD`, `NEW` lines 8-38).
- `test_smart.py`: `test_a_monthly_fund_purchase_is_expected_and_confirmed_with_the_right_units`, `test_no_nav_yet_means_wait_not_guess`, `test_epf_and_skipping`, `test_irregular_buying_is_never_expected`, `test_a_matured_fd_is_confirmed_and_closed`, `test_loan_emis_split_principal_and_interest`, `test_the_app_recognises_each_statement`, `test_a_locked_pdf_asks_for_its_password`, `test_epf_passbook_end_to_end`, `test_a_statement_replaces_what_was_only_confirmed_as_expected`, `test_a_new_holding_and_its_first_entry_are_saved_together`, `test_fund_units_come_from_the_nav_of_the_day`, `test_sentences` (parametrised, 11 sentences, lines 176-191), `test_the_ticker_decides_the_market_of_a_new_share`.
- `test_api.py`: `test_csv_import_preview_and_commit`, `test_lenden_reports_reconcile_on_net_cash`, `test_lenden_flags_reports_showing_less_than_recorded`, `test_kite_tradebook_splits_combined_entries_and_adds_missing_trades`, `test_kite_tradebook_csv_and_guards` (fixtures `_xlsx` line 205, `KITE_HDR` line 296).
- `test_analytics.py`: `test_cas_name_normalisation` (`clean_scheme_name`, `norm_name`).
- `test_corporate.py` (expected/confirm/skip for splits, dividends, advance tax, premiums): `test_a_bonus_is_asked_about_and_one_tap_puts_the_value_right`, `test_the_owner_can_say_it_was_a_split`, `test_the_likelier_answer_comes_first`, `test_what_is_already_entered_is_not_asked_again`, `test_a_holding_copied_from_the_broker_in_new_shares_is_left_alone`, `test_shares_bought_on_the_ex_date_do_not_count_and_a_no_is_remembered`, `test_two_splits_are_asked_one_after_the_other`, `test_a_dividend_is_asked_about_once_it_should_be_paid`, `test_a_us_dividend_is_what_arrives_and_the_tax_kept_there_is_set_off`, `test_an_etf_split_is_offered_and_never_as_a_bonus`, `test_premiums_and_old_balances_are_in_the_same_list`.
- `test_security.py`: `test_huge_requests_are_refused` (30 MiB body to `/api/smart/statement`), `test_a_member_cannot_touch_someone_elses_money` (`/api/smart/entry` 404 on another owner's instrument).
- `test_start.py`: `test_same_figures_as_the_separate_reads` includes `/smart/expected` in the bundled start read.

No test file exercises `cas_import.parse` against a real PDF (CAS tests monkeypatch `cas_import.parse`, `test_smart.py:137`).
