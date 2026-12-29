# Reference: InvestApps Investment Tracker (live site)

A capture of https://tracker.investapps.in/ as it stood on **28 December 2026**, taken as a reference point for this
project. It is someone else's product; nothing here is a design decision for ours.

The site opens on a read-only **sample portfolio** with every tab unlocked, so everything below was captured without an
account. Statements are parsed in the browser and stored in IndexedDB; sign-in is free and only adds encryption and
imports; the planning tabs are paid once the data is your own.

## What is in this folder

| Path | What |
|---|---|
| `screens/01-…09-*.md` | One file per screen group: purpose, every card and column in order, the modals, and the **rules the copy reveals** (how XIRR, the health score, hybrid decomposition, SIP detection, lot tax and so on are worked out). The most useful part. |
| `screens/10-design-system.md` | Colour tokens for dark and light, type, spacing, breakpoints and component classes, read out of the live stylesheet. |
| `desktop/NN-tab.png` | Full-page screenshots of all 17 tabs at 1440 px, dark theme, nominal returns. `90-dashboard-real.png` is the dashboard with the Real (after-inflation) toggle on. |
| `mobile/NN-tab.png` | The same 17 tabs at 390 px. |
| `states/*.png` | Modals and sub-views: Nifty comparison built, net-worth trend, light theme, privacy mask, All apps menu, login, Holdings sub-tabs, Corporate actions, Duplicates, Manage buckets, Goal analysis, Map holdings, goal pop-out, New goal, Rebalance equity-vs-debt, Risk computed, Capital-gains lot mode, fund search and groups, FAQ expanded, Add policy and Add person (both gate on login), Transactions FY filter. |
| `text/*.txt` | `document.body.innerText` of every capture, for grepping exact copy and figures. `live-stylesheet.css` is the site's CSS. |

Captures were made with headless Chrome driven over the DevTools protocol (scripts are not kept here; the method is
noted at the end).

## The app in one page

**Shape.** A fixed left sidebar with three groups and a top bar. The sidebar is the whole navigation; URLs do not
change between tabs.

| Group | Tabs |
|---|---|
| Portfolio | Dashboard, Holdings, Import, Active SIPs, Transactions, Insurance |
| Planning | Buckets, Goals, Rebalance, Risk, Capital Gains, Family, Discover Funds |
| Support | Settings, FAQ, Feedback |

Top bar: page title, "Sample data" chip, a **Returns Nominal | Real** toggle on the seven tabs that show returns, an eye
that masks every rupee amount, a sun/moon theme switch, an "All apps" menu (Goal Planner, Investment Tracker,
Retirement Planner, Expense Tracker) and a purple Log in.

**Dashboard, top to bottom.** Six stat tiles (current value, 1-day change, total gain, portfolio XIRR, holdings count,
net worth after loans). A sync bar. A nudge ("₹84.91 L funds no goal, 56% not earmarked" with a Map it button). Your
portfolio vs Nifty 50 (built on demand from downloaded price history; same purchases and withdrawals put into the
index on the same days). Net worth over time (one point a month, recorded when the app is opened). Effective asset
allocation bar (hybrids decomposed). Where your money sits (donut plus a drillable category table) beside a
**Portfolio health** score out of 100 with five weighted measures. Three cards for mutual funds, demat and other
investments. Goals strip. Upcoming SIPs by category and by goal. Income received. Top eight holdings.

**Ideas worth noting.**

- Every explanatory paragraph says what a number is *not*: the demat XIRR shows "—" because a holdings export has no
  cashflows; property and EPF report an "estimated" return labelled *est.*; the Nifty yardstick is an index fund's
  NAV, net of expenses, not the index.
- Hybrid funds are decomposed into what they hold (a balanced-advantage fund counts as 55% equity, an arbitrage fund
  as debt) everywhere: allocation, SIP flow, goal mix, drift.
- A holding can fund several goals by percentage; the "elsewhere" chips show what other goals already claim.
- SIPs are detected from purchases in the last 100 days, and the next date is inferred from past debits.
- Rebalance prices the drift three ways: what a 5/10/20% move would cost against the glide path, the capital-gains
  tax of selling now, and the no-sale route of redirecting the SIP, with the months it takes to close the gap.
- Capital gains works per FIFO lot, shows the Section 112A ₹1.25 L exemption as a meter, lists lots crossing into
  long-term within 90 days with tax before and after, and tabulates the holding period, LTCG and STCG rate for every
  asset class as of a stated date.
- Real returns restate every rupee by CPI for the month it went in, and the toggle changes only the figures, not the
  layout.
- Risk is measured on the actual daily portfolio value (so holdings that fall on different days partly cancel), covers
  only the holdings with a daily price and says so, and reports rolling-window worst/best rather than one run.
- Insurance is tracked but never counted in net worth or returns. Family members are labels under one vault, not
  logins.

**Look.** Dark navy by default (`--bg #080d1a`, cards `#0e1626`, surface `#111c2e`), teal accent (`#0d9488` /
`#2dd4bf`), purple for the account action, green/red for gains, gold for alternates. DM Sans, 12 px upper-case
letter-spaced card headings, 24 px/800 stat values, 14 px card radius, a 236 px sidebar that becomes a drawer under
900 px. Light theme swaps the same tokens to `#f5f7fa` / white. Full detail in `screens/10-design-system.md`.

## How this compares with our brief

Our app is for a handful of people, mostly on a phone, with three places (Home, Add, Review) and a server that holds
the ledger. The reference is desktop-first, browser-local, sixteen tabs wide and text-heavy by design. The parts most
worth borrowing are the honesty rules in the copy, the health score decomposition, the effective (decomposed)
allocation, the three-way rebalance costing and the lot-level capital-gains views. The parts least relevant are the
sample-data funnel, the subscription gating and the sheer breadth of tabs.

## What was not captured

- Anything behind sign-in: the real import flows, add-holding and add-SIP forms, the add-policy and add-person forms,
  goal and bucket editing. In sample mode those buttons open the login modal.
- The Discover Funds analysis page for a single fund (the Analyse button did not navigate in headless mode) and the
  expanded content of the Buckets rows, the "What this SIP buys" disclosure and the NPS download help.
- The US-broker list on the Import tab and the Volatility-range chart mode in Goal analysis.

## Capture method

Headless Chrome (`--headless=new --remote-debugging-port`) driven from a small Node script over the DevTools
protocol: open the page, wait for "Opening your vault…" to disappear, click each sidebar item by its text, resize the
viewport to the document height and take a full-page PNG plus an innerText dump. Width 1440 for desktop and states,
390 for mobile. The per-screen notes were written by nine parallel agents from the text dumps and screenshots, a
tenth read the stylesheet, and an eleventh cross-checked every note against the dumps; its corrections are applied.
