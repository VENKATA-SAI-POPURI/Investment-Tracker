# Investment Tracker

A family's investments in one picture: Indian and US stocks, mutual funds, gold and silver, P2P loans, fixed deposits,
EPF, PPF and NPS, with bank balances, property, insurance and loans beside them. Made for a handful of people, mostly
on a phone.

- **Frontend:** Angular 22 on Netlify, installable on a phone.
- **Backend:** Flask on Render. Data in Turso (libSQL) or a local SQLite file.

## The app

| Screen | What it is for |
|---|---|
| **Home** | One ring: what everything is worth and what it is made of, how each group did, and the one thing that needs you |
| **Add** | Hand over any statement (mutual fund CAS, Zerodha tradebook, EPF passbook, LenDen report), confirm what was due, or type "bought 10 Infosys at 1500" |
| **Review** | Four small rings that open: the market on the same days, your mix against your plan and where new money should go, tax, goals. Then everything that needs you |
| A group, a holding | Tap part of the ring or a row, then a holding: its price against your cost, tax if you sold, every entry and what that entry did |
| **History, Settings** | Behind the name at the top, with the family switcher, Excel reports and backups |

Each person signs in with Google and sees their own; an admin can see and change everyone's; a guest can only look.

## How the figures are worked out

- Everything comes from dated entries. **Gain = worth now + taken out − put in**, for one holding, a group or the family.
- **A year** is XIRR: the yearly rate that turns those dated payments into today's worth.
- **The market** is the same payments put in the matching index on the same days (Nifty 500, S&P 500 in rupees, gold,
  an FD rate, the declared EPF and PPF rates).
- **Tax** is an estimate on first-in-first-out lots: holding periods, set-off, losses carried forward, the yearly
  exemption, prices on 31 January 2018, buybacks, surcharge and cess.
- **Every government rate is in `backend/tracker/rates.py`, by date.** After a Budget or an EPFO announcement, add a row there.
- Bank balances, property, insurance and loans count in what you are worth, never in returns.

## Project layout

```
backend/
  app.py, manage.py      entry point; backup, migrate, verify, key commands
  tracker/
    ledger.py            validated reads and writes of entries
    migrations.py        versioned schema
    rates.py             tax rules and declared rates, by date
    smart.py             which statement is this, what is due, typed sentences
    corporate.py         splits, bonuses and dividends the price source reports and nobody entered
    due.py               the one to-do list behind the Review page and the reminder
    foreign.py           US shares and broker cash for Schedule FA
    moves.py, assets.py  demergers, mergers, transfers; what you own outside investments
    backups.py           daily copies and restore
    prices.py            Yahoo Finance and AMFI prices, splits and dividends, SBI's dollar rate
    services.py          one shared, cached read of the portfolio behind every screen
    notices.py, push.py, markets.py   reminders and price alerts
    reports.py           Excel reports
    analytics/           the calculations, with no I/O: portfolio, history, overview, xirr, tax, goals, trace, answers;
                         forecast, simulate and mc for the retirement and goal estimates
    importers/           statement readers
    api/                 routes; start_api.py is what the app reads
  tests/                 offline tests
frontend/src/app/
  data/                  server calls, sign-in, the shared store, wording and number formats
  parts/                 the ring, small gauges, line chart, entry form, entry list, frame
  pages/                 one file per screen
design/redesign/PROGRESS.md   decisions and what is left; design/next-gen and the mockups are history
```

## Data

`instruments` (what you hold) and `transactions` (what happened to it) are the ledger. `cash_movements` keeps money
moved between your bank and your investments; rows made from an entry follow its edits and deletion. `assets` keeps what
you own and owe outside investments. The two sides of a demerger, merger or family transfer are linked and undone together.
An entry you confirmed because it was due is replaced by the real one when a statement brings it.

The original per-asset tables were copied into the ledger once by migration 2 and are never changed.
`python manage.py verify` re-checks their totals.

A copy of all data is saved daily (two weeks of days, a year of months) and can be restored in Settings.

## Security

- Google signs people in, and only addresses an admin has added get a session. Every request checks the family list again.
- Members reach only their own entries, guests can only look, and only admins manage people and backups. `tests/test_security.py`
  attacks each of these rules on every push.
- A session ends after 30 days unused and after 180 days at most. Settings can end every session at once, for a lost phone.
- `netlify.toml` limits what the page may run and contact. If the API's address changes, change it there too.
- Keys belong in the hosts' settings, never in this repository. A key that was ever committed must be replaced: deleting the
  file leaves it in the history.
- `.github/workflows/security.yml` checks the packages for known problems every week.

## Run locally

```bash
# backend (http://localhost:5002)
cd backend
pip install -r requirements-dev.txt
cp .env.example .env          # fill in JWT_SECRET; leave TURSO_* empty to use local SQLite
python app.py

# frontend (http://localhost:4200, proxies /api to :5002)
cd frontend
npm install
npx ng serve --proxy-config proxy.conf.json
```

On Windows, `start.vbs` / `stop.vbs` start and stop both.

## Why it is quick, and what to keep that way

- The app shows the figures kept on the device first and freshens them behind. `GET /start` fills the first screens and
  `GET /start/more` everything behind them, so moving around never waits for the network. A new screen should read from
  `frontend/src/app/data/data.ts`, not call the server when it opens.
- The server keeps the whole book, the stored prices and the member list in memory. `Database.rev()` goes up on every
  write, which is how those copies know they are old, so all writes must go through `Database` and **one** server
  process must serve the API (`--workers 1`, as in `render.yaml`).
- Forms close when the server confirms the save; the figures follow from the next read.

## Tests

```bash
cd backend && python -m pytest -q        # offline; includes a reconciliation test against backups/turso-*.sqlite if present
cd frontend && npx ng build              # strict template type-checking
```

For a UI check against mocked data, build with `npx ng build --configuration development`; the default build points
at the hosted API.

## Operations

```bash
python manage.py backup      # read-only copy of every table into backups/backup-<timestamp>.sqlite
python manage.py migrate     # apply pending migrations (also runs automatically at start-up)
python manage.py verify      # legacy tables vs ledger control totals
python manage.py status
python manage.py vapid-keys  # key pair for push notifications
python manage.py job-token   # secret for the scheduled jobs
```

### Scheduled jobs, price alerts and push notifications

Two GitHub workflows call the API with the job token:

- `.github/workflows/market-scan.yml` calls `POST /api/jobs/market-scan` every 30 minutes while NSE is open. It
  refreshes prices and sends an alert when a holding moves sharply.
- `.github/workflows/daily-digest.yml` calls `POST /api/jobs/daily-digest` every hour from late evening to noon IST,
  because GitHub starts scheduled jobs hours late and drops some. The first call after 08:00 IST reminds each person who
  turned it on of up to three things that newly need doing, each sent once; the rest of that day is quiet. GitHub still
  gives no guarantee of the time: for an exact one, have another scheduler make the same call with the `X-Job-Token` header.

To turn them on:

1. On the API host, set `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` (from `manage.py vapid-keys`) and `JOB_TOKEN`
   (from `manage.py job-token`).
2. In the GitHub repository, add the secrets `API_URL` (the API's base URL) and `JOB_TOKEN` (the same value).
3. On each phone or computer, open Settings, then Alerts, and turn them on (and the morning reminder if wanted). On an
   iPhone, add the app to the Home Screen first and open it from there.

Without the keys or the secrets nothing is sent; what needs doing still shows on Home.

### Where outside figures come from

- Splits, bonuses and dividends: Yahoo Finance, read once a day for each share. Nothing is saved without a yes on the Add
  page. Yahoo reports a bonus as a split and leaves some events out, so the owner says which it was.
- Schedule FA: SBI's telegraphic transfer buying rate, from the public archive
  [sbi-fx-ratekeeper](https://github.com/sahilgupta/sbi-fx-ratekeeper) (January 2020 on). Check the report before filing.

Environment variables are listed in `backend/.env.example`. Secrets (Turso token, JWT secret) belong in the
Render dashboard or a local `.env`, never in the repository.
