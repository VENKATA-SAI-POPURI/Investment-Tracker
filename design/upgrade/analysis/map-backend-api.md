# Backend API map — d:/IT/Investment-Tracker/backend

## Wiring

- `backend/app.py:1-7` — `app = create_app()`; `python app.py` runs on :5002, Render runs `gunicorn app:app`.
- `backend/tracker/__init__.py:43-138` `create_app(db=None)`:
  - `:19-21` forces `TZ=Asia/Kolkata` (env `APP_TIMEZONE`).
  - `:56-62` `connect_from_env` → `run_migrations` → `Directory(db)` → `directory.bootstrap_admin(ADMIN_EMAIL)` → `Ledger(db)` → `Services(ledger)`; all stored on `app.extensions` under keys `db`, `directory`, `ledger`, `services`.
  - `:64-67` CORS on `/api/*`: origins `DEFAULT_ORIGINS` (`:32-36`: localhost:4200, 127.0.0.1:4200, `https://my-investment-tracker.netlify.app`) + env `CORS_ORIGINS` (comma list). Allowed headers `Authorization, Content-Type, X-View-As, X-Portfolio`; exposed `X-Session-Token`.
  - `:69-74` `before_request guard`: every `/api/*` path except OPTIONS and `PUBLIC_PATHS` (`:40`: `/api/ping`, `/api/auth/google-login`, `/api/jobs/market-scan`, `/api/jobs/daily-digest`) goes through `security.authenticate`. Public paths capped at `MAX_PUBLIC=16 KB`; others `MAX_UPLOAD=30 MB` (413 → `{"error":"That file is too large (30 MB at most)"}`).
  - `:76-84` `after_request protect`: `Cache-Control: no-store`, nosniff, `Referrer-Policy: no-referrer`, CSP `default-src 'none'; frame-ancestors 'none'`, HSTS; sets `X-Session-Token` when `g.renewed`.
  - `:86-97` gzip for JSON > 1400 bytes.
  - `:99-101` `GET /api/ping` → `{ok: true, version: 2}`.
  - `:103-130` error handlers: `ValidationError`→400 `{error}`, `NotFound`→404, `Forbidden`→403, 404/405/413/500 generic `{error}`.
  - `:132-135` blueprints registered with `url_prefix="/api"`: auth, ledger, analytics, reports, markets, forecast, overview, activity, family, smart, start.
  - `:136-137` `Services.warm()` runs in a daemon thread when no db injected.
- `backend/tracker/api/family_api.py:147-161` `before_app_request daily_backup`: first request of the day runs `backups.daily(db)` in a thread (skipped when `app.testing`).
- Env (`backend/.env.example`): `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, `DATABASE_PATH` (default `backend/investments.db`), `JWT_SECRET` (≥32 chars; placeholder refused `security.py:160-166`), `GOOGLE_CLIENT_ID`, `ADMIN_EMAIL`, `CORS_ORIGINS`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`, `JOB_TOKEN`.
- `backend/manage.py` commands: `backup [out_dir]`, `migrate`, `verify`, `status`, `vapid-keys`, `job-token`.
- Requirements (`backend/requirements.txt`): flask 3.1.3, flask-cors, gunicorn, openpyxl, requests, google-auth, PyJWT, python-dotenv, pywebpush, pypdfium2, casparser (py ≥3.11).

## Request-scope globals (set by `security.authenticate`, `backend/tracker/security.py:277-308`)

| `g.*` | Meaning |
|---|---|
| `real_email`, `real_role` | from the JWT + allowlist |
| `email`, `role`, `impersonating` | effective identity; admin may send `X-View-As: <email>` to act as another allowlisted member (`:294-299`) |
| `owner` | email new rows are written under (`:301`, `:307`) |
| `scope` | `None` = whole family (admin/guest default); an email = one member. `user` role always own email. Admin/guest may send `X-Portfolio: <email>` (or `family`) to narrow (`:303-307`); unknown email → 400 |

Settings owner (`services.py:116-132`, `ledger.py:678-679`): `user` → own email; admin/guest → `"__global__"` unless `X-Portfolio` picks a member, then that member's email with role `user` (member rows override `__global__`, `ledger.py:681-692`).

## Endpoints

All paths prefixed `/api`. Auth column: `JWT` = any valid session; `write` = `@write_required` (guest → 403 `{"error":"Guests have read-only access"}`, `security.py:311-317`); `admin` = `@admin_required` (checks `g.real_role`, `:320-326`); `job` = `X-Job-Token` equals env `JOB_TOKEN` (`markets_api.py:585-590`); `public` = none.

### auth_api.py (`backend/tracker/api/auth_api.py`)

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| POST | `/auth/google-login` | public | `{token}` (Google ID token) | `{token, user:{email,name,picture,role}}`; 400 no token; 401 unverifiable; 403 not on allowlist | 13-26 |
| GET | `/auth/me` | JWT | – | `{email, role, name, picture, real_email, real_role, impersonating}` | 29-33 |
| POST | `/auth/sign-out-everywhere` | JWT | – | `{message}`; sets `users.signed_out_at`, deletes all push subs for `real_email` | 36-41 |
| GET | `/portfolios` | JWT | – | `members_view()`: `{family: bool, members:[{email,name,role,self}]}` (users see only themselves) | 44-56 |
| GET | `/admin/users` | admin | – | `{users:[{email,added_date,role,name,picture,last_login}]}` | 59-62 |
| POST | `/admin/users` | admin | `{email, role?='user'}` | 201 `{message}`; 400 bad email/role; 409 duplicate | 65-78 |
| PATCH | `/admin/users/<email>` | admin | `{role}` | `{message}`; 400 cannot demote self; 404 | 81-91 |
| DELETE | `/admin/users/<email>` | admin | – | `{message}`; 400 cannot remove self; 404 | 94-101 |

### ledger_api.py (`backend/tracker/api/ledger_api.py`) — `body()` at `:27-30` reads `g.body` when called internally by smart_api

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/instruments` | JWT | `?asset_class=` | `[instrument row…]` (schema cols; `last_price/prev_close/last_price_at` filled from another holding's price or `price_history` via `Ledger._known_prices` `ledger.py:155-180`) | 35-39 |
| POST | `/instruments` | write | `{asset_class (required, in ASSET_CLASSES), name (required), …INSTRUMENT_FIELDS}` | 201 instrument row | 42-45 |
| PUT | `/instruments/<iid>` | write | subset of INSTRUMENT_FIELDS | instrument row | 48-51 |
| DELETE | `/instruments/<iid>` | write | – | `{message}` (cascades txns + linked cash) | 54-58 |
| GET | `/transactions` | JWT | filters `asset_class, instrument_id, type, from, to`; with `page` also `size (10-200), q (≤100 chars), sort (date,-date,amount,-amount,name,-name)` | no page: `[txn + instrument_name, asset_class, segment, currency]` newest first. Paged: `{rows, total, page, size, pages, sums:{count,out,in,net}, months:[{month,count,out,in}]}` (`ledger.py:236-284`) | 63-73 |
| POST | `/transactions` | write | `{instrument_id}` or `{instrument:{name, asset_class ∈ TRADABLE+cash,epf,nps, …}}` + TXN_FIELDS; REPAYMENT may send `interest` instead of `principal` | 201 txn row | 76-86 |
| PUT | `/transactions/<tid>` | write | subset TXN_FIELDS | txn row (auto cash rows regenerated) | 89-92 |
| DELETE | `/transactions/<tid>` | write | – | `{message}`; 400 if a `link`ed move touches another owner and caller is `user` | 95-102 |
| POST | `/transactions/import/preview` | write | `{csv: text}` | `{format:"template", rows:[{line,date,type,asset_class,name,symbol,quantity,amount,amount_fc,market,sector,market_cap,category,notes, instrument_id, new_instrument, duplicate, selected}], errors:[{line,error}]}` | 105-124 |
| POST | `/transactions/import/commit` | write | `{rows:[preview rows]}` | `{results:[{name,date,ok,error?,id?}], imported}`; all-or-nothing 400 `{error, results}` | 156-218 |
| POST | `/import/tradebook/preview` | write | `{files:[{name, file_data(b64)}]}` | `{from_date,to_date,client_ids,trades, stocks:[{symbol,instrument_id,name,new_instrument,isin,matched,add[],split[{remove,add}],corrections[{txn_id,date,app_amount,kite_amount}],kept[],review[{message,remove,add}],kite_net,app_net}]}` | 223-241 |
| POST | `/import/tradebook/commit` | write | `{stocks:[{symbol,instrument_id,new_instrument,add,split,review,corrections}]}` | `{results:[{symbol,ok,error?,added,removed,corrected}], added, removed, corrected}` | 251-295 |
| POST | `/import/epf/preview` | write | `{files:[{name,file_data,password?}]}` | `{uan,name,transactions:[{date,type,amount,kind,member_id,notes,duplicate}],notes,closing_balance,statements:[{member_id,establishment,fy,entries,check,closing}], account:{id,name}|null, new_count}` | 335-343 |
| POST | `/import/epf/commit` | write | same files | `{imported, skipped, balance}` (creates EPF instrument `ref=epf:<uan>`, `ref2=uan` if none) | 346-361 |
| POST | `/import/cas/preview` | write | `{file (b64, data-URL ok), password}` | `{file_type,cas_type,investor,period:{from,to},funds:[{key,name,amc,folio,amfi,isin,category,closing_units,value,nav,opening_only,skipped,transactions:[{date,type,quantity,amount,notes,duplicate}],matched_id,matched_name,new_count,duplicate_count,selected}], nps:[{key,pran,name,tier,fund_manager,units,nav,value,matched_id,action:'update_nav'|'create',selected}], demat:[{name,isin,symbol,units,price,value,account,mutual_fund?,app_units,app_name,status:'match'|'differs'|'missing'}], warnings}` | 379-415 |
| POST | `/import/cas/commit` | write | `{funds:[…], nps:[…], as_of}` | `{results:[{name,ok,imported,updated?,error?}], imported}`; all-or-nothing 400 | 418-511 |
| GET | `/cash` | JWT | `?account=capital|p2p_escrow` | `[cash_movement rows]` newest first | 516-520 |
| POST | `/cash` | write | CASH_FIELDS | 201 row | 523-526 |
| PUT | `/cash/<cid>` | write | CASH_FIELDS | row; 400 if `source='auto'` linked to a txn | 529-532 |
| DELETE | `/cash/<cid>` | write | – | `{message}` | 535-539 |
| POST | `/p2p/loans` | write | `{ref?, ref2 (loan id), name?, platform?='LenDen', rate, tenure_months, maturity_date?, status?, notes?, date, amount}` | 201 instrument (auto `ref=P2P-NNN`, BUY txn) | 550-570 |
| POST | `/p2p/import/preview` | write | `{files:[{name,file_data}]}` or `{name,file_data}` | `{files:[{name,kind,from_date,to_date,loans,skipped,summary,app:{loans,invested,principal,net,fee},lending_types}], new_loans:[{loan_id,…,ref,notes,repayment,selected}], repayments:[{loan_id,instrument_id,ref,name,lending_type,date,principal,interest,fees,amount,closes,selected}], status_changes:[{loan_id,instrument_id,ref,name,old_status,new_status,apply}], details:[{instrument_id,loan_id,ref,fields}], review:[{loan_id,instrument_id,ref,name,message}], overdue:[{loan_id,ref,dpd}]}` | 620-640 |
| POST | `/p2p/import/commit` | write | `{new_loans, repayments, status_changes, details}` | `{loans_added, repayments, status_updated, details_filled, errors:[{loan_id,error}]}` | 651-713 |
| POST | `/fixed-deposits` | write | `{name|bank, platform, rate, maturity_date, ref2, notes, date, amount}` | 201 instrument | 718-731 |
| POST | `/fixed-deposits/<iid>/mature` | write | `{date?, amount}` | `{message:"FD closed"}` | 734-743 |
| POST | `/forex` | write | `{type: FX_IN|FX_OUT|WITHDRAWAL, date, amount (INR), amount_fc (USD)}` | 201 txn on "USD Wallet" cash instrument | 748-755 |
| POST | `/prices/refresh` | JWT | `{force?}` | `{refreshed, last_refresh, reason?, updated, failed[], usd_inr}` (15-min TTL `services.py:61-94`) | 760-762 |
| GET | `/symbols/search` | JWT | `?q=&asset_class=` | `[{symbol,name,exchange,type,source:'amfi'|'yahoo',market?}]` | 765-767 |

### analytics_api.py (`backend/tracker/api/analytics_api.py`)

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/portfolio` | JWT | – | `compute_portfolio` minus `realized_lots`: `{as_of, usd_inr, p2p_recovery, totals, segments, positions, contributions:{deposits,withdrawals,profit_withdrawals,net,p2p_escrow_balance}, prices:{last_refresh,usd_inr}}` (see Shapes) | 39-43 |
| GET | `/performance` | JWT | `?range=1M|3M|6M|1Y|3Y|5Y|ALL&segment=` | `{series:[{date,value,cost,net_invested,index,groups:{},<BENCH_KEY>…}], metrics:{range,start,end,days,start_value,end_value,net_flows,gain,twr,twr_annualised,xirr,volatility,max_drawdown,current_drawdown,sharpe,best_day,worst_day,positive_days_pct}, benchmarks:[{key,label,symbol,end_value,xirr,index_return,…}], contributors:[{id,name,group,asset_class,start_value,end_value,gain}], monthly:[{month,return}], segment}` | 46-52 |
| GET | `/tax` | JWT | `?fy=FY2026-27` | `compute_tax`/`family_tax` + `years[]`: `{fy,start,end,slab_rate,realized[],summary{equity_stcg…},total_realized,set_off{st_loss,lt_loss,brought_forward_st/lt,carry_forward_st/lt},equity_exemption{limit,used,remaining},tax_lines[{group,rate,taxable,tax,slab}],income{dividends,p2p_interest,fd_interest,gold_bond_interest},income_total,estimate{capital_gains_tax,income_tax,surcharge,surcharge_rate,cess,foreign_tax?,total},opportunities{loss_harvest[],loss_harvest_total,loss_harvest_offsettable,ltcg_harvest{unrealized_lt_equity_gain,remaining_exemption,suggested_booking,future_tax_saved,lots},upcoming_long_term[],open_lots[],harvest_plan{rows,total_gain,future_tax_saved,note}}, people?[{owner,total,exempt_left}], years}` | 55-60 |
| GET | `/tax/what-if` | JWT | `?instrument_id (req) &qty (req >0) &price? &date?` | `{instrument_id,name,qty,price,currency,sell_date,fy,proceeds,cost,gain,lots[{date,qty,cost,proceeds,gain,term,rate_pct,lt_on}],st_gain,lt_gain,exemption_used,exemption_left,tax_now,net_cash,effective_pct,wait{date,days,tax_then,saving}|null,note,amount_fc?,usd_inr?}`; 400 on WhatIfError | 78-99 |
| GET | `/instruments/<iid>/history` | JWT | – | `{symbol,currency,points:[[date,close]],trades:[{date,type,quantity,amount,price}]}` | 102-104 |
| GET | `/goals` | JWT | – | `[goal row + allocation:{segment:pct}, projection:{current,progress_pct,months_left,expected_return,volatility,projected,shortfall,required_sip,required_sip_typical,probability,status,p10,p50,p90,path,assumptions,honesty,note,linked_sips,linked_monthly,contribution_source}]` | 121-123 |
| POST | `/goals` | write | GOAL_FIELDS (`name,target_amount,target_date` required; `allocation` dict) | 201 full goals list | 126-130 |
| PUT | `/goals/<gid>` | write | subset | full goals list | 133-137 |
| DELETE | `/goals/<gid>` | write | – | `{message}` (SIPs unlinked) | 140-144 |
| GET | `/settings` | JWT | – | `settings_view()`: SETTING_KEYS present + `segments, groups, settings_owner, inherited[], emergencyFundSuggest:{candidates[{instrument_id,name,value,kind}],candidates_amount,monthly_expenses_hint}` | 149-172 |
| PUT | `/settings/<key>` | write | `{value}` | `{key, value}` as stored | 227-298 |

`SETTING_KEYS` (`:15-18`): `targetAllocation, taxSlabRate, lastReviewDate, reviewSnapshot, dismissedInsights, autoCapitalFlows, baseCurrencyDisplay, dashboardLayout, riskProfile, marketAlerts, retirementPlan, emergencyFund, assumptions, groupTargets, advancedFeatures, annualIncome, expectedSkipped, p2pDefaultRecovery`.
Per-key validation (`:235-296`): `targetAllocation` segment→% sum 100±0.5; `groupTargets` group→% sum 100; `advancedFeatures` bool; `p2pDefaultRecovery` 0-100; `marketAlerts` `{enabled,push,day 1-20,week 2-40,digest:bool}`; `annualIncome` 0-1e10|null; `taxSlabRate` 0-45; `riskProfile` ∈ conservative|balanced|growth|aggressive; `retirementPlan` numeric keys `current_age,retire_age,life_expectancy (15-110),monthly_expenses,inflation_pct,post_return_pct,monthly_sip,step_up_pct,return_pct,other_income_monthly`; `emergencyFund` `{months_target 3-24 (6), monthly_expenses 0-1e7|null, instrument_ids[int in scope], cash_amount 0-1e8}`; `assumptions` via `assumptions.validate_overrides` (return -5..25, vol 0..60, inflation 0..15).

### overview_api.py (`backend/tracker/api/overview_api.py`)

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/overview` | JWT | – | `{as_of, totals:{value,put_in,gain,gain_pct,xirr,day_change,day_change_pct,unrealized,realized,income,missing_prices,monthly_in}, market:{xirr,end_value,diff,groups_ahead,groups_compared,series[{date,market}],note}, targets:{mine,suggested:{profile,age,equity,mix,…},has_mine}, groups:[{key,label,value,pct,put_in,gain,unrealized,gain_pct,xirr,day_change,count,target,suggested,gap,bench:{key,where,xirr,end_value,diff,verdict:same|ahead|behind,estimate}}], suggestions:[{id,rank,tone,icon,title,detail,impact,value,cta,link,group?,instrument_id?}]}` (`analytics/overview.py:224-320`, `:405-484`) | 327-329 |
| GET | `/overview/rebalance` | JWT | `?new_money (0..1e9) &allow_sell=1 &targets=mine|suggested` | `{rows:[{key,label,current,target_pct,action:buy|sell|hold,amount,current_pct,after_pct,let_mature?,locked?,sells?,tax?}], total,new_money,allow_sell,sells_total,tax_total,tax_note,not_sold,shortfall,target_set}` (`overview.py:332-391`) | 332-344 |
| GET | `/overview/group/<key>` | JWT | key ∈ GROUPS or `all` | `{key,label,as_of,value,put_in,taken_out,gain,first_date,years,times_in,times_out,xirr,simple_pct,market:{where,end_value,xirr,diff_pts,dividend_yield,how},by_year[{year,put_in,taken_out}],holdings[{id,name,is_open,put_in,taken_out,value,gain,xirr,market,flows,first}],issues[{id,severity,title,detail,items,count,fix,link}]}` | 347-352 |
| GET | `/answers` | JWT | – | `{as_of, questions:[{id:money|market|mix|goals|dragging|returns|tax,q,answer,detail,tone,icon,link,badge?}], todo:[{id,title,detail,cta,link,tone?,icon?,flow?,steps?,value?,keys?}], dragging:[{kind,key?,id?,group,name,amount,text,why,cta,link}], goals:[{id,kind:goal|retirement,name,target,date,current,projected,status,probability,monthly_now,monthly_needed,extra,progress_pct,allocation?}], monthly_in}` (`analytics/answers.py:242-247`; todo merged with `due.todo` `due.py:96-112`) | 355-357 |

### activity_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/trace/txn/<tid>` | JWT | – | `{txn:{id,date,type,quantity,amount,amount_fc,principal,source,notes,type_label}, instrument:{id,name,asset_class,group}, steps:[{key,title,text,tone,icon,formula,code,items}], rule:{id,asset_class,type,entries,import_entries,note}}` (`analytics/trace.py:207-210`) | 112-114 |
| GET | `/trace/txns` | JWT | `?ids=1,2,3` (≤60) | `{<id>: steps[]}` | 117-123 |
| GET | `/checks` | JWT | – | `[{id,severity:bad|warn|info,title,detail,count,items[{instrument_id,name,detail,txn_id?}],fix,link}]`; ids: `unmatched-sells, missing-prices, fd-past-maturity, p2p-no-split, p2p-overdue, p2p-topups-missing, wallet-negative, duplicates, auto-cash-off` (`trace.py:213-278`) | 126-128 |

### family_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/networth` | JWT | – | `{rows:[{id,owner,kind,name,as_of,rate,emi,cover,due_date,notes,kind_label,value,saved_value,ends,stale_days}], owned, owed, investments, total}` (`assets.py:40-47`) | 165-173 |
| POST | `/assets` | write | `{kind ∈ bank|property|insurance|other|loan, name, value, rate?, emi?, cover?, as_of?, due_date?, notes?}` | 201 asset row | 176-179 |
| PUT | `/assets/<aid>` | write | same subset | asset row | 182-185 |
| DELETE | `/assets/<aid>` | write | – | `{deleted: aid}` | 188-192 |
| POST | `/instruments/<iid>/move/preview` | write | `{action: demerger|merger|transfer, date, ratio?, cost_pct? (demerger), quantity? (transfer), to_owner (transfer; `user` role refused), new:{name,symbol?,sector?}}` | `{action,from,to,date,units_before,units_received,cost_moved,cost_left,lots[{acquired_on,quantity,cost}]}` (`moves.py:111-176`) | 203-206 |
| POST | `/instruments/<iid>/move` | write | same | 201 same preview; writes two `link`ed sides | 209-212 |
| GET | `/backups` | admin | – | `[{id,at,rows,bytes}]` | 216-219 |
| POST | `/backups` | admin | – | 201 listing | 222-226 |
| GET | `/backups/<bid>/file` | admin | `bid` = id or `now` | gzip JSON download | 229-236 |
| POST | `/backups/restore` | admin | `{id}` or `{file: b64 gzip}` | `{restored_from, rows, undo_id}` | 239-255 |

### forecast_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/sips` | JWT | – | `{plans:[sip_plans row + instrument_name, asset_class]}` | 289-293 |
| POST | `/sips` | write | SIP_FIELDS (`name` or `instrument_id`, `amount` required) | 201 row | 296-299 |
| PUT | `/sips/<sid>` | write | subset | row | 302-305 |
| DELETE | `/sips/<sid>` | write | – | `{message}` | 308-312 |

### reports_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/reports` | JWT | – | `{reports:[{key,group,title,filters,description}], years:[FY… 6], asset_classes}`; `foreign_assets` only when a USD instrument exists | 383-394 |
| GET | `/reports/<key>` | JWT | query filters per `filters`: `fy`, `period` (from/to), `asset`, `group`, `view` | `{…catalog meta, columns:[{key,label,type}], rows, totals, note?, subtitle, generated_at, portfolio}` | 397-401 |
| GET | `/reports/<key>/export.xlsx` | JWT | same | xlsx download `<key>-<date>.xlsx` | 404-412 |

Report keys (`reports.py:26-44`): `summary, holdings, performance, capital_gains, schedule_112a, foreign_assets, income, transactions`.

### start_api.py (the app's two bulk reads)

| Method | Path | Auth | Response | Line |
|---|---|---|---|---|
| GET | `/start` | JWT | `{portfolio (no realized_lots), overview, answers, expected:{due[],coming[]}, net (networth_view), series:[{date,value,net_invested,groups}], settings (settings_view), members}` | 436-444 |
| GET | `/start/more` | JWT | `{txns:[TXN cols `:429-430`], cash[], checks[], taxes:{FY: tax with trimmed realized[SOLD cols `:431`]} (4 years), goals:[{id,allocation}], sips[], reports (catalog_view), groups:{group_key: group_explain}, lines:{iid:[closes ≤200]}, sales:{iid: what_if|null}}` | 447-461 |

### markets_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| GET | `/push/config` | JWT | – | `{available, public_key, devices}` | 515-517 |
| POST | `/push/subscribe` | JWT (guest allowed) | `{subscription:{endpoint,keys:{p256dh,auth}}}` | `{devices}`; endpoint host must be in `push.PUSH_HOSTS` | 520-528 |
| POST | `/push/unsubscribe` | JWT | `{endpoint?, all?}` | `{devices}` | 531-534 |
| POST | `/push/test` | JWT | – | `{sent}`; 400 if none | 537-543 |
| POST | `/jobs/market-scan` | job | `?force` | `{at, people:[{new_alerts,pushed}|{skipped}]}`; skipped outside Mon-Fri 09:00-16:00 IST unless force; refreshes prices, writes `market_alerts` | 598-608 |
| POST | `/jobs/daily-digest` | job | `?force` | `{at, people:[{new,pushed}|{skipped}|{error}]}`; hours 8-20 IST; `notices.digest_owner` sends ≤3 todo items once, logged in `action_log` ids `todo:*`/`sent:<date>` | 611-629 |

### smart_api.py

| Method | Path | Auth | Request | Response | Line |
|---|---|---|---|---|---|
| POST | `/smart/statement` | write | `{files:[{name,file_data}], password?}` | `{locked:true,wrong}` or `{kind: cas|epf|kite|lenden|csv, label, new, lines:[{text,value,fresh}], questions:[{id,text,action}], notes[]}`; kind by `smart.detect` (`smart.py:27-54`) | 415-422 |
| POST | `/smart/statement/save` | write | same + `{accept:[question ids]}` | `{saved, replaced?, problems[]}` | 425-455 |
| GET | `/smart/expected` | JWT | – | `{due:[…], coming:[…]}` rows `{id,kind:sip|epf|interest|maturity|emi|split|dividend,owner,instrument_id,name,asset_class,date,amount,due,wait?,quantity?,type?,choices?,before?,after?,amount_fc?,tax_fc?}` (`smart.py:92-165`, `corporate.py:76-136`) | 480-488 |
| POST | `/smart/expected/confirm` | write | `{ids[], amounts?:{id:amount}, types?:{id:BONUS|SPLIT}}` | `{saved, waiting[]}`; writes txns with `source='expected'`; maturity closes the FD | 491-528 |
| POST | `/smart/expected/skip` | write | `{ids[]}` | `{skipped}` → setting `expectedSkipped` | 531-539 |
| POST | `/smart/parse` | write | `{text ≤300}` | `{text,date,quantity,price,amount,amount_fc,rate,maturity_date,instrument_id,name,asset_class,type,category?,choices[{id,name}],missing[],wait?,suggestions?[]}` (`smart.py:228-315`) | 543-557 |
| POST | `/smart/entry` | write | `{instrument_id}` or `{instrument:{name,asset_class ∈ TRADABLE+epf,nps,market?,category?,symbol?,tax_class?}}` + `type,date,quantity,amount,amount_fc,principal,fees,notes,kind`; MF/NPS units derived from NAV when omitted | 201 txn row or `{saved:1}` | 561-603 |

## Schema (`backend/tracker/migrations.py`)

Migrations table `schema_migrations(version PK, name, applied_at)` (`:651-652`). `MIGRATIONS` list `:635-647`: 1 core_schema, 2 legacy_import, 3 markets, 4 planning, 5 actions_snapshots, 6 sip_goal, 7 us_dividends_in_wallet, 8 p2p_wallet, 9 moves_assets_backups, 10 sign_out_everywhere, 11 price_events.

| Table | Columns | Defined |
|---|---|---|
| `allowlist` | id PK, email, added_date, role NOT NULL DEFAULT 'user' | :24-26 |
| `users` | id PK, email, google_id, name, picture, created_at, last_login, **signed_out_at INTEGER** (m010) | :27-29, :625 |
| `instruments` | id PK, owner NN, asset_class NN, name NN, symbol, price_source, market, currency NN DEFAULT 'INR', sector, market_cap, category, sub_category, tax_class, platform, status NN DEFAULT 'active', ref, ref2, rate REAL, tenure_months REAL, maturity_date, notes, last_price REAL, prev_close REAL, last_price_at, created_at NN, updated_at NN, legacy_ref, **fmv_2018 REAL** (m009) | :30-57, :607-608 |
| indexes | `idx_instruments_owner(owner, asset_class)`, `idx_instruments_ref(owner, ref)`, `ux_instruments_name UNIQUE(owner, asset_class, name) WHERE asset_class IN ('equity','mutual_fund','commodity','cash')` | :58-61 |
| `transactions` | id PK, owner NN, instrument_id NN FK instruments ON DELETE CASCADE, date NN, type NN, quantity REAL, amount REAL NN DEFAULT 0, amount_fc REAL, principal REAL, fees REAL, notes, source NN DEFAULT 'manual', created_at NN, updated_at NN, legacy_ref, **kind TEXT, acquired_on TEXT, link TEXT** (m009) | :62-77, :605-606 |
| indexes | `idx_txn_owner(owner,date)`, `idx_txn_instrument(instrument_id,date)` | :78-79 |
| `cash_movements` | id PK, owner NN, account NN, date NN, direction NN, amount REAL NN, category, kind, notes, transaction_id FK transactions ON DELETE CASCADE, source NN DEFAULT 'manual', created_at NN, updated_at NN, legacy_ref | :80-94 |
| indexes | `idx_cash_owner(owner,account,date)`, `idx_cash_txn(transaction_id)` | :95-96 |
| `user_settings` | owner NN, key NN, value, updated_at; PK(owner,key). Owners: email, `__global__`, `__system__` (keys `legacy_import`, `fx:USDINR`, `quote:^NSEI`, `prices:last_refresh`) | :97-99 |
| `goals` | id PK, owner NN, name NN, target_amount REAL NN, target_date NN, monthly_contribution REAL NN DEFAULT 0, expected_return REAL, allocation (JSON segment→pct), priority, notes, created_at NN, updated_at NN; `idx_goals_owner` | :100-113 |
| `price_history` | symbol NN, date NN, close REAL NN; PK(symbol,date) | :114-116 |
| `price_meta` | symbol PK, fetched_at, first_date, last_date | :117-118 |
| `watchlist` | id PK, owner NN, symbol NN, name NN, target_buy, target_sell, added_price, notes, created_at NN, updated_at NN; UNIQUE(owner,symbol) — no API route reads it now | :452-455 |
| `ipos` | id PK, owner NN, name NN, symbol, board, open_date, close_date, allotment_date, listing_date, price_low, price_high, lot_size INT, issue_size_cr, gmp, subscription, applied INT NN 0, lots_applied INT, lots_allotted INT, listing_price, notes, created_at NN, updated_at NN — no API route | :456-461 |
| `market_alerts` | id PK, owner NN, key NN, kind NN, symbol, title NN, body, severity NN DEFAULT 'info', link, pushed INT NN 0, created_at NN; UNIQUE(owner,key); `ix_market_alerts_owner(owner,created_at)` | :462-466 |
| `push_subscriptions` | id PK, owner NN, endpoint NN UNIQUE, p256dh NN, auth NN, device, created_at NN, last_ok_at | :467-469 |
| `sip_plans` | id PK, owner NN, instrument_id FK instruments ON DELETE SET NULL, name NN, segment, amount REAL NN, frequency NN DEFAULT 'monthly', day_of_month INT NN DEFAULT 1, step_up_pct REAL, start_date, end_date, active INT NN 1, notes, created_at NN, updated_at NN, **goal_id INTEGER** (m006); `idx_sip_owner(owner,active)` | :480-486, :569 |
| `action_log` | owner NN, id NN, status NN DEFAULT 'open', first_seen, tier_first, category, title, impact REAL, impact_kind, due, snooze_until, planned_for, done_at, done_via, evidence, reason, note, seen_at, pushed_at, updated_at; PK(owner,id). Used now only by `notices.digest_owner` (`pushed_at`) and m005 snoozes | :497-501 |
| `kpi_snapshots` | owner NN, date NN, data NN, created_at; PK(owner,date) | :503-505 |
| `assets` | id PK, owner NN, kind NN, name NN, value REAL NN, as_of NN, rate, emi, cover, due_date, notes, created_at NN, updated_at NN | :610-613 |
| `asset_values` | asset_id FK assets ON DELETE CASCADE, date NN, value REAL NN; PK(asset_id,date) | :614-616 |
| `backups` | id PK, at NN, rows INT NN, bytes INT NN, data NN (base64 gzip JSON of TABLES `backups.py:202-203`) | :617-619 |
| `price_events` | symbol NN, date NN, kind NN (split|dividend), value REAL NN; PK(symbol,date,kind) | :630-632 |
| legacy (read-only, m002 source) | equity, mutual_funds, commodity, p2p, p2p_repayments, p2p_escrow, fixed_deposits, forex, capital_flows, equity_dividends, tickers, settings | :128-129 |

`db.py`: `Database` ABC (`:362-397`) with `query/one/execute/batch(atomic)`, `rev(kind)` counters per table kind (`_KIND` `:357-358`: market = price_history/price_meta/price_events, people = allowlist/users, None = action_log/market_alerts/push_subscriptions/backups, everything else = book). `SqliteDatabase` (`:400-438`, lock + per-call connection, `PRAGMA foreign_keys=ON`) and `TursoDatabase` (`:441-530`, Hrana v2 pipeline, atomic batch via BEGIN/COMMIT/ROLLBACK conditions). `connect_from_env` `:533-539`.

## Entry kinds and rules

### Vocabulary (`backend/tracker/domain.py`)

- `ASSET_CLASSES` `:16`: `equity, mutual_fund, commodity, p2p, fixed_deposit, cash, epf, nps`. `TRADABLE` = equity, mutual_fund, commodity; `UNITISED` = TRADABLE + nps.
- Transaction `type` `:21-31`: `BUY, SELL, DIVIDEND, INTEREST, REPAYMENT, MATURITY, FX_IN, FX_OUT, CREDIT, BONUS, SPLIT`; `CORPORATE_ACTIONS` = BONUS, SPLIT.
- `TXN_TYPES_BY_CLASS` `:47-56`: equity BUY/SELL/DIVIDEND/BONUS/SPLIT; mutual_fund BUY/SELL/DIVIDEND; commodity BUY/SELL/INTEREST/SPLIT; p2p BUY/REPAYMENT; fixed_deposit BUY/INTEREST/MATURITY; cash FX_IN/FX_OUT; epf BUY/CREDIT/SELL; nps BUY/SELL.
- `transactions.kind` `:35-41`: `buyback, redemption, demerger, merger, transfer`; `MOVES` = demerger, merger, transfer (no cash row; both sides share `link`; `acquired_on` keeps original purchase date).
- `transactions.source` values seen: `manual, migration, auto` (cash only), `expected`, `import:csv, import:kite, import:epf, import:cas, import:lenden`.
- Categories `:42-45`: `ppf` (epf class), `gold bond`, `gold bond (exchange)`, `physical`; `ELSS` category on MF triggers 3-year lock (`portfolio.py:17,24`).
- `SEGMENTS` `:59-67`: `Equity (India), Equity (USA), Mutual Funds, Commodity, P2P, Fixed Deposits, EPF, NPS`; `segment_of` `:70-78` (cash → Equity (USA)).
- `GROUPS` `:84-95`: `equity_india, equity_global, mutual_funds, p2p, commodities, epf, others` with `GROUP_LABELS` (India stocks, Global stocks, Mutual funds, P2P, Gold & silver, EPF, FDs & NPS); `SEGMENT_GROUP` maps segments.
- Tax classes `:113-139`: `equity, foreign_equity, debt, listed_other, physical, income, exempt`; `default_tax_class`, `currency_for` (`:142-147`: cash and US equity = USD).
- Cash accounts: `capital`, `p2p_escrow`; `direction` `in|out`; `kind` free text (`Deposit`, `Withdrawal`, `Profit Withdrawal`, `Loan funded`).

### Ledger field lists (`backend/tracker/ledger.py:27-47`)

- `INSTRUMENT_FIELDS`: name, symbol, price_source, market, currency, sector, market_cap, category, sub_category, tax_class, platform, status, ref, ref2, rate, tenure_months, maturity_date, notes, last_price, fmv_2018 (+ `last_price_at` for bulk).
- `TXN_FIELDS`: date, type, quantity, amount, amount_fc, principal, fees, notes, kind, acquired_on, link.
- `CASH_FIELDS`: account, date, direction, amount, category, kind, notes.
- `GOAL_FIELDS`: name, target_amount, target_date, monthly_contribution, expected_return, allocation, priority, notes.
- `SIP_FIELDS`: instrument_id, name, segment, amount, frequency, day_of_month, step_up_pct, start_date, end_date, active, notes, goal_id. `SIP_FREQUENCIES` monthly|quarterly|weekly|yearly.
- `NUMERIC` set coerced via `_num` (ValidationError on non-number).

### Validation rules

- Instrument create (`:287-311`): asset_class required; name required; maturity_date ISO; duplicate name per (owner, class) refused for TRADABLE+cash; currency/tax_class defaulted; `price_source` = `amfi` if symbol starts `AMFI:` else `yahoo`; status lowercased. Update (`:318-346`): changing symbol clears price fields; a `last_price` typed on a symbol-less holding stamps `price_source='manual'` + `last_price_at`; equity `market` change resets currency.
- `_validate_txn` (`:358-401`): type ∈ class list; date ISO, not after tomorrow; amount ≥ 0; quantity/amount_fc/principal/fees ≥ 0; `kind` ∈ KINDS and only on BUY/SELL; `acquired_on` ≤ date; UNITISED BUY/SELL need quantity (except demerger); BONUS/SPLIT need quantity and force amount 0; REPAYMENT principal ≤ amount; FX_* need amount_fc; UNITISED SELL cannot exceed FIFO holdings on that date (`run_fifo`) nor starve later sales.
- `add_transaction` (`:489-507`): `interest` → `principal = amount − interest` for REPAYMENT; auto cash rows if setting `autoCapitalFlows` ≠ "false"; `_touch_status` keeps FD status closed/active by MATURITY presence.
- Auto cash rules `_auto_cash` (`:403-446`), exposed through `cash_rules()`/trace `rule`: MF BUY→capital in "Mutual Funds"/Deposit; MF SELL→capital out; FD BUY→capital in; FD MATURITY→capital out; P2P BUY→p2p_escrow out "Loan funded"; P2P REPAYMENT→capital out "P2P"/Withdrawal; cash FX_IN/FX_OUT→capital in/out "Equity USA"; EPF/NPS BUY/SELL→capital in/out; DIVIDEND→capital out "Equity/Commodity" except USD dividend when owner has a wallet (no row); equity/commodity BUY/SELL, FD INTEREST, EPF CREDIT → no row. Move kinds → none.
- Delete txn (`:603-624`): BUY/BONUS/SPLIT on UNITISED refused if it would leave unmatched sells (unless linked); `link`ed rows deleted together, refused if moved units were since sold.
- Cash (`:644-651`): account ∈ capital|p2p_escrow; direction in|out; date ISO; amount required; auto rows not editable (`:658-659`).
- Goals (`:723-749`): name/target_amount/target_date required on create; target_amount > 0; allocation dict → JSON of non-zero floats. Delete nulls `sip_plans.goal_id`.
- SIPs (`:785-846`): goal_id must belong to plan owner; instrument_id must be in scope (sets name/segment); amount > 0; frequency valid; day_of_month 1-28; segment ∈ SEGMENTS; defaults monthly/1/active/start today.
- `bulk_add` (`:509-581`): one atomic batch of removes, txn_updates, new instruments (found again by (owner, class, ref) or lower(name)), txns, auto cash, status_updates, field_updates.
- Settings (`:699-705`): dict/list JSON-encoded; `set_system_value` for `__system__`.
- Cache: `Ledger.tables()` (`:110-129`) reads all book tables once per `db.rev("book")`; `_bump()` invalidates all memoised analytics (`services._memo` `services.py:231-233`).

### Portfolio position keys (`analytics/portfolio.py`)

Base `:246-258`: id, owner, name, asset_class, segment, group, market, currency, sector, market_cap, category, sub_category, tax_class, symbol, price_source, platform, status, ref, ref2, rate, tenure_months, maturity_date, notes, fmv_2018; all add `weight`.
- Tradable/NPS `:259-316`: quantity, avg_cost, avg_cost_fc, cost, cost_fc, price, prev_close, price_at, has_price, value, day_change, unrealized, unrealized_pct, invested, proceeds, income, realized, total_return, xirr, first_date, last_date, is_open, unmatched_sell_qty, open_lots[{date,qty,cost,age_days}], txn_count, fx_gain?, stock_gain?, elss?{unlocked_qty,locked_qty,unlocked_value,next_unlock}.
- P2P `:375-406` + schedules `:425-455`: cost, value, invested, principal_repaid, outstanding, interest, fees, income, realized, principal_loss, unrealized, written_down, total_return, xirr, last_repayment, overdue_days, at_risk, is_open, data_as_of, emis_total, emis_paid, emis_behind, next_due.
- FD `:493-523`: accrued_interest, income, realized, days_to_maturity, maturity_value, is_open.
- EPF `:586-612`: invested, proceeds, interest_credited, accrued_interest, rate.
- USD wallet `:613-640`: quantity, balance_usd, deposited_usd, withdrawn_usd, avg_rate, current_rate.
- P2P wallet pseudo-position `:707-726`: negative id, `status:'wallet'`, wallet{balance,added,topups,withdrawn,lent}, wallet_flows.
- Segments `:751-797`: segment, value, cost, invested, unrealized, realized, income, day_change, open_count, pct, target, mix_pct, drift, unrealized_pct, total_return, xirr. Totals `:798-817`: value, cost, unrealized, unrealized_pct, realized, income, total_gain, day_change, day_change_pct, xirr, open_positions, missing_prices.
- `realized_lots` (internal, stripped from `/portfolio`): instrument_id, buy_date, sell_date, qty, cost, proceeds, cost_fc, proceeds_fc, intraday, sell_txn_id, kind, gain, holding_days.

### Rates (`backend/tracker/rates.py`)

`CAPITAL_GAINS` by tax class with 2024-07-23 change, `EQUITY_EXEMPTION` 1L→1.25L (2024-04-01), `SPECIFIED_FROM` 2023-04-01, `CARRY_YEARS` 8, `GRANDFATHER_DAY` 2018-01-31, `BUYBACK` regime dates, `CESS` 0.04, `SURCHARGE` slabs, `ADVANCE_TAX` dates, `US_DIVIDEND_TAX` 0.25, `EPF` and `PPF` rate tables.

## Roles and auth (`backend/tracker/security.py`)

- `ROLES = ("admin", "user", "guest")` `:153` (there is no "member" role; the allowlist default is `user`).
- Login: `verify_google_token` `:169-185` (google-auth, `GOOGLE_CLIENT_ID`, verified email required) → `Directory.role(email)` must be non-null → `record_login` upserts `users` → `issue_token` `:188-193`: HS256 JWT `{email, role, iat, since, exp = min(iat+30d, since+180d)}`.
- `authenticate` `:277-308`: `Authorization: Bearer <jwt>`; 401 for missing/invalid/revoked (role not in ROLES) or `iat <= users.signed_out_at`; renews a token once per day (`RENEW_AFTER=86400`) via `X-Session-Token` response header while `since+180d` not passed. Role is re-read from the allowlist on every request (60-s cache `Directory._people` `:211-222`, invalidated by `db.rev("people")`).
- Scope rules: `user` → own data only (`g.scope = email`); `admin`/`guest` → family (`scope None`) or one member via `X-Portfolio`; admin only may `X-View-As` (impersonate; `g.real_*` keep the admin).
- Write gates: `write_required` blocks guests; `admin_required` checks `g.real_role` (impersonation cannot grant admin). Extra: transfers to another member need admin (`family_api.py:196-200`); deleting a cross-owner linked move needs admin (`ledger_api.py:98-100`).
- `Directory` methods `:203-274`: `role, canonical_email, signed_out_at, sign_out_everywhere, list, add, set_role, remove, record_login, profile, bootstrap_admin`.
- Jobs: `/jobs/*` bypass JWT; guarded by constant-time compare of `X-Job-Token` with `JOB_TOKEN` (`markets_api.py:585-590`); with no `JOB_TOKEN` set nothing is allowed.
- Push endpoints are keyed by `g.email` (not `g.owner`), so an impersonating admin manages the viewed member's devices (`markets_api.py:517-543`).
