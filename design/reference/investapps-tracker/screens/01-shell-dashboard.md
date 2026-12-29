## App shell (common chrome)

**Purpose** – The frame every tab shares: a local-first, "your data stays in this browser" portfolio app that opens on sample data with every tab unlocked, and asks you to sign in only to bring your own statements.

**Layout**
- **Left sidebar** (≈235 px, dark navy; white in light theme)
  - Brand block: round logo, "InvestApps" (bold) with "Investment Tracker" in teal beneath; a `«` collapse button at the right edge.
  - Group **PORTFOLIO**: Dashboard, Holdings, Import, Active SIPs, Transactions, Insurance.
  - Group **PLANNING**: Buckets, Goals, Rebalance, Risk, Capital Gains, Family, Discover Funds.
  - Group **SUPPORT**: Settings, FAQ, Feedback.
  - Each item has a thin line icon; the active item gets a teal-tinted pill background and teal text.
  - Pinned at the bottom: "🔒 Your data stays in this browser".
  - Lock icons: none are drawn on the sidebar items in any sample-mode capture. The sample notice says "The planning tabs need a subscription once it's your own data", so the per-tab locks presumably appear only on a signed-in, unsubscribed account (not captured). Locks that *are* visible in sample mode: "🔐 Sign in to sync" (dashboard), "🔒 Sign in to add a SIP" and a 🔒 per row (Active SIPs).
- **Top bar** (left → right)
  - Page title ("Dashboard", "Active SIPs", "FAQ" …).
  - "🔓 Sample data" pill chip.
  - "Returns | Nominal | Real" segmented control — present on seven tabs: Dashboard, Holdings, Buckets, Goals, Rebalance, Risk and Family. Absent on Import, Active SIPs, Transactions, Insurance, Capital Gains, Discover Funds, Settings, FAQ and Feedback. Selected segment is highlighted.
  - 👁 button (privacy mask; becomes 🙈 when on).
  - ☀️ button (theme; becomes 🌙 when light theme is on).
  - "⊞ All apps ▾" dropdown.
  - Purple "Log in" button.
- **Sample-data notice card** (first card in content): 🧪 icon; "This is sample data — every tab is open to try. Nothing here is yours. Goals, rebalancing, capital gains, risk, insurance and the rest work on this sample exactly as they would on your money. It's read-only: nothing you change here is saved. To import your own CAS or broker statement, add holdings, or create goals and buckets, sign in — that's free, and it keeps your portfolio encrypted in this browser. The planning tabs need a subscription once it's your own data." + outline "Sign in" button.
- **Footer**
  - "Educational aid, not investment advice. InvestApps.in is not registered with SEBI as an investment adviser or research analyst, and nothing here is a recommendation to buy, sell or hold any security." + link "Read the disclaimer, assumptions and privacy notes".
  - "Contact. Questions, bug reports and feature requests: the Feedback tab, or support@investapps.in if you need to attach a file. Redact your PAN, client ID and folio numbers before sending a statement."
  - "Your financial data never leaves this browser. · Goal Planner · Retirement Planner · All apps"
  - "Terms · Privacy · Refund · What's new"

**Interactions**
- **All apps menu** (n1): dropdown anchored under the button, header "INVESTAPPS SUITE", four rows of icon + name + one-line tagline + ↗ external-link mark:
  - 🎯 Goal Planner — "Plan a goal, free" ↗
  - 📈 Investment Tracker — "You are here" ● (highlighted row, teal dot instead of ↗)
  - 📊 Retirement Planner — "Model your retirement" ↗
  - 💸 Expense Tracker — "See where it goes" ↗
  - divider, then "🏠 InvestApps home".
- **Login modal** (l1): page dims; centred card "Welcome back"; subtitle "One InvestApps.in account works across every app. Your portfolio stays encrypted in your browser."; × close; fields **Email**, **Password**; right-aligned "Forgot password?" link; full-width purple **Log in** button; "New here? Create an account" link. No social/OAuth buttons.
- **Privacy mask** (d6/d7/n1/l1): toggling 👁→🙈 replaces every rupee amount with "₹ ••••" — KPI tiles, sub-captions ("After ₹ •••• still owed"), table cells, SIP amounts, income tiles, and even chart y-axis tick labels. Percentages, XIRR, counts, dates and holding names stay visible; red/green colouring of masked amounts is kept. The state persists across tabs (Active SIPs capture also masked).
- **Theme** (d6): ☀️→🌙. Light theme = light-grey page, white cards with soft shadow, dark-navy text, same teal accent and purple Log in; chart/band palettes shift to deeper tones (green / royal blue / ochre instead of mint / light blue / amber). Sidebar turns white with the same teal active pill.
- **Nominal/Real toggle** — see Dashboard section; only the returns figures change, layout does not.

**Notable rules / domain logic**
- Account is free; sign-in is what enables importing CAS/broker statements, adding holdings, creating goals and buckets. Planning tabs are subscription-gated on real data only.
- Data is encrypted and held in the browser; "sync" is an opt-in signed-in feature ("Sign in to sync").
- Sample mode is read-only: edits are not persisted.

**Mobile (390 px)**
- Sidebar collapses to a ☰ hamburger top-left; the page title disappears. Top bar wraps to two rows: row 1 = Sample data chip, 👁, ☀️, ⊞ (icon only); row 2 = Log in button + Nominal/Real segmented control (the "Returns" label is dropped).
- Footer paragraphs stack full-width and justify.

## Dashboard

**Purpose** – One page that says what everything is worth, how it has done against inflation and against the Nifty 50, what it is really made of once hybrids are decomposed, how healthy the mix is, and what is earmarked, due and owed.

**Layout** (top to bottom, after the sample notice)
- **KPI row** — six equal tiles:
  - CURRENT VALUE — ₹1.52 Cr; sub "Invested ₹1.18 Cr".
  - 1-DAY CHANGE — +₹13.3 K (green); sub "+0.34% · 14 of 23 holdings" (holdings that have a daily price).
  - TOTAL GAIN / LOSS — ₹34.07 L (green); sub "+28.9%".
  - PORTFOLIO XIRR — 10.6%; sub "Money-weighted · 18 of 23 holdings with cashflows".
  - HOLDINGS — 23; sub "9 funds · 6 demat · 8 other".
  - NET WORTH — ₹1.34 Cr; sub "After ₹18.50 L still owed".
- **Sync bar** — grey "🔐 Sign in to sync" button, "Last updated: 28 Dec 2026", "Next update: not scheduled".
- **Nudge banner** — 🎯 "₹84.91 L funds no goal" / "56% of the portfolio isn't earmarked." with a "Map it" button on the right.
- **YOUR PORTFOLIO VS NIFTY 50** card
  - Unbuilt state (00): subtitle "What your money became, against what the very same purchases and withdrawals would be worth today had each gone into a Nifty 50 index fund instead — with the amounts and the XIRR of each, over any period." + teal "Build the comparison" button. A later capture (90) shows a shorter subtitle plus the line "Needs each holding's daily price history — downloaded once, a few megabytes, then cached in your vault and shared with the Risk tab."
  - Loading state (d1): spinner "Fetching price history — 1 of 15…".
  - Built state (d6/n1/l1): subtitle "Every purchase in your book also buys Nifty 50 on the same day; every redemption and dividend paid out sells it. The dashed line is what that index money would be worth."
    - Control "Over" — select with options: Since the first purchase / Last 10 years / Last 7 years / Last 5 years / Last 3 years / Last 1 year. Right side: "Prices through 28 Dec 2026" + "↻ Refresh prices" link.
    - Stat tiles: NET INVESTED ₹49,31,256 ("money in − money out"); YOUR HOLDINGS ₹54,02,247 ("XIRR 6.5%"); SAME MONEY IN NIFTY 50 ₹52,54,201 ("XIRR 4.5%"); AHEAD OF NIFTY 50 +₹1,48,046 (green; "2.8% more than the index's value", "XIRR +2.0 pts a year").
    - Chart: line/area, x = dates 11 Sept 2023 → 28 Dec 2026 (10 ticks), y = ₹0–₹60 L. Series: "Your holdings" (teal solid, area fill), "Same money in Nifty 50" (purple dashed), "Net invested" (amber step line). Legend beneath.
    - Collapsible footnote "▸ Covers 14 of 23 holdings. The other 9 can't be priced day by day, so the totals here differ from the cards above — see which."
    - Methodology note: "Nifty 50 (UTI Nifty 50 Index Fund NAV, extended with Nifty BeES before 2013). An index fund's NAV is used rather than the index itself, so the comparison is with something you could actually have bought — already net of that fund's costs. Values are in rupees as they were. A book holding debt, gold or international funds is not doing anything wrong by trailing an Indian equity index."
- **NET WORTH OVER TIME** card
  - Collapsed (00): "15 monthly points recorded so far — everything you own, EPF, property and deposits included, minus loans." + teal "Show the trend" button.
  - Expanded (90/d1/d6): subtitle "One point a month, recorded the first time you open the app that month — everything you own, EPF, PPF, property and deposits included, minus what you owe on loans."
    - Stat tiles: NET WORTH NOW ₹1.32 Cr; OVER 12 MONTHS +₹18,96,000 +16.7% (green); SINCE OCT 25 +₹23,32,000 (green).
    - Chart: area/line, x = Oct 25 … Dec 26 (15 monthly ticks), y = ₹0 / ₹40.00 L / ₹80.00 L / ₹1.20 Cr / ₹1.60 Cr. Series: "Net worth" (teal solid with dot markers, area fill), "Assets" (blue dashed), "Invested" (amber solid). Legend beneath.
    - Footnote: "History begins 01 Oct 2025 — the app can't know what an EPF or a flat was worth before it first recorded them, so it doesn't guess. A month the app wasn't opened is simply missing. Each point is the book as it stood that day, at the prices it last had."
- **EFFECTIVE ASSET ALLOCATION** card — subtitle "Hybrid funds are decomposed into the equity and debt they really hold — a balanced-advantage fund counts as 55% equity, not 100%, and an arbitrage fund counts as debt. Click a band to see what makes it up." One full-width stacked bar with three bands; legend below: Equity 25.5% ₹38,82,207 (teal) · Debt 28.2% ₹42,80,575 (blue) · Alternate 46.3% ₹70,38,547 (amber).
- **Two-column row**
  - Left **WHERE YOUR MONEY SITS** — subtitle "By fund category, including EPF, PPF and FDs. Click a slice or a row to open it: Equity into mutual funds and demat, then into large / mid / small cap."
    - Breadcrumb line: "Portfolio" (teal, current level) … "₹1,52,01,329 · XIRR 10.6%".
    - Caption "FUND CATEGORY · CLICK A ROW TO OPEN IT".
    - Donut chart (7 slices, coloured) with legend: Real Estate, Debt, Equity, International, Hybrid, Gold/Silver, Crypto. (Donut renders in the light-theme capture; the canvas area is blank in the dark captures — a capture artefact, not a UI state.)
    - Table columns: FUND CATEGORY (dot + name + ›) · INVESTED · VALUE · GAIN (%) · XIRR (with a sub-line like "1 of 3" = holdings in that category with cashflows) · 1-DAY CHANGE (₹ and % stacked) · SHARE OF PORTFOLIO (present in the DOM; cut off at 1440 px, table scrolls). Rows: Real Estate 39.6%, Debt 25.2%, Equity 11.4%, International 9.0%, Hybrid 8.1%, Gold/Silver 4.9%, Crypto 1.8% (Crypto shows "—" for XIRR and 1-day change).
    - Footnote: "Categories are what a fund is called; the bar above is what it holds. An arbitrage fund shows up under Hybrid here and under Debt there."
  - Right **PORTFOLIO HEALTH** — subtitle "A 0–100 read on diversification, concentration and mix."
    - Ring gauge "43" (coral arc) + verdict label "Needs work".
    - Five component bars, each "name — score/100 · weight%" and a one-line reading: Diversification 44/100 · 30% ("5.8 effective holdings"); Concentration risk 0/100 · 20% ("Largest holding is 36.8% of the portfolio"); Asset mix 66/100 · 20% ("25.5% effective equity"); Goal coverage 44/100 · 15% ("44% of value is mapped to a goal"); Performance 65/100 · 15% ("10.6% money-weighted XIRR").
    - Box "Where the missing points are" — the two biggest shortfalls: "Concentration risk — up to 20 points available. Reads only the single largest position, currently 36.8%. Full marks at 5% or less, zero at 30% or more. It moves as that share falls, whether because the position shrinks or because everything else grows around it." and "Diversification — up to 17 points available. Counts holdings by weight, not by row: 23 holdings, but only 5.8 of them EFFECTIVELY, because value isn't spread evenly across them. It rises as that gap closes, and adding a position that stays tiny barely moves it."
    - Footer: "These describe what each measure reads, not what to buy or sell — this app doesn't recommend investments." + link "How the score is calculated".
- **Source cards** (three columns)
  - 📈 MUTUAL FUNDS — "Imported from your CAS statement (CAMS / KFintech)." Tiles VALUE ₹28,12,157 · INVESTED ₹23,74,000 · GAIN +18.5% · XIRR 12.4% · COUNT 9; line "1-day change +₹5,144 (+0.18%)"; expander "Equity / debt, fund category, fund house ⌄".
  - 🏛️ DEMAT HOLDINGS — "Stocks, ETFs, bonds, REITs and SGBs from your broker statement." VALUE ₹15,49,006 · INVESTED ₹11,70,000 · GAIN +32.4% · XIRR 16.0% · COUNT 6; "1-day change +₹8,167 (+0.75%) · 5 of 6 with a daily price"; expander "Equity / debt, category, broker ⌄".
  - 🏦 OTHER INVESTMENTS — "EPF, PPF, NPS, FDs, property, gold — what you entered by hand." VALUE ₹1,08,40,166 · INVESTED ₹82,50,000 · GROWTH +31.4% (labelled Growth, not Gain) · XIRR 8.2% · COUNT 8; "1-day change: no daily price — only an NPS imported from its statement has one."; expander "Equity / debt, category, where it's held ⌄".
- **GOALS** card — three goal cards (emoji, name, progress bar, "₹4.39 L of ₹1.20 Cr · 4% · 8 yrs to go"): 🎓 Child's Education, 🌏 Retirement (₹51.16 L of ₹5.00 Cr · 10% · 19 yrs), 🏠 House Down Payment (₹11.56 L of ₹98.01 L · 12% · 3 yrs). Initial subtitle "3 active goals, and what is mapped to each so far. A holding split across two goals gives each its own share, so these add up to what is earmarked — not to the whole portfolio." In later captures the card upgrades to a feasibility view: subtitle "2 of 3 won't get there on the current plan…", each card gets a badge "⚠️ Short" or "✅ On track", short goals get a red line "₹37,973/mo more closes it" / "₹1,72,220/mo more closes it", bars turn red, and short goals are ordered first.
- **UPCOMING SIPS** card — subtitle "₹51,000 a month across 6 SIPs — ₹6.12 L a year at today's instalment. Dates are expected, worked out from when past instalments actually debited — your statement doesn't carry the mandate itself. Wrong? Set the amount and date on the Active SIPs tab."
  - Date tile: "28 Dec 2026 / today / ₹51,000" (debits grouped by expected date).
  - Two columns: BY CATEGORY ("Nominal categories, before hybrids are decomposed."): Balanced Advantage 29% ₹15,000/mo, Flexi Cap 24% ₹12,000, Index/ETF 16% ₹8,000, Small Cap 12% ₹6,000, International 12% ₹6,000, ELSS 8% ₹4,000. BY GOAL ("A fund split across two goals gives each its own share."): 🌏 Retirement 34% ₹17,200/mo, 🎓 Child's Education 25% ₹12,800, 🏠 House Down Payment 21% ₹10,500, Not earmarked 21% ₹10,500.
  - Grey button "Every SIP, fund by fund".
- **INCOME RECEIVED** card — "Dividends and interest paid out to you in FY 2026-27 — cash that left the portfolio, so it appears in no holding's value or gain." Tiles: GROSS ₹15,500 · DIVIDENDS ₹3,500 · INTEREST ₹12,000 · TDS WITHHELD ₹1,550 · YIELD ON PORTFOLIO 0.10%.
- **TOP HOLDINGS** card — "Largest 8 positions by current value — funds, shares and other investments (EPF, PPF, NPS, FDs) together." Table: HOLDING (bold name + grey sub-line: type · institution, "Folio 55512345", or "Zerodha · SGBMAR28") · CATEGORY · CURRENT · INVESTED · GAIN (%) · XIRR. Rows: Rental apartment Whitefield (Real Estate, XIRR —), Employee Provident Fund (Debt), Employer RSUs NASDAQ (International, XIRR —), Public Provident Fund (Debt), HDFC Balanced Advantage (Balanced Advantage), Parag Parikh Flexi Cap (Flexi Cap), NPS Tier-I Aggressive (Hybrid), Sovereign Gold Bond 2.5% Mar 2028 (Gold).

**Interactions**
- "Build the comparison" → downloads per-holding daily price history (progress "Fetching price history — n of 15…"), then renders the vs-Nifty block; "Over" select changes the period; "↻ Refresh prices" refetches; "▸ Covers 14 of 23 holdings … see which" expands a list of excluded holdings.
- "Show the trend" → expands the net-worth chart in place (stays expanded in later captures).
- Allocation bar bands are clickable ("Click a band to see what makes it up"); donut slices and category rows (›) drill down, with the "Portfolio" breadcrumb tracking the level (Portfolio → Equity → mutual funds / demat → large / mid / small cap).
- "How the score is calculated" navigates to the FAQ tab (d5 capture shows the FAQ page, GENERAL group expanded, which includes "What is the Portfolio XIRR on the dashboard, exactly?"; a "🩺 PORTFOLIO HEALTH SCORE" group with 3 questions exists further down).
- "Every SIP, fund by fund" navigates to the Active SIPs tab (d4): KPI tiles Monthly SIP / A year / Buying equity / Manual buys / Not earmarked, an effective equity-debt bar for the instalment, and a sortable table (Fund, Category, Monthly ▼, Last instalment, Equity, Debt, Funds which goal, 🔒 per row).
- "Map it" on the nudge banner leads to goal mapping (target not captured for this group).
- Source-card expanders ("Equity / debt, fund category, fund house ⌄") open sub-breakdowns.
- **Nominal → Real toggle** (00 vs 90) changes only return figures and labels:
  - CURRENT VALUE sub becomes "Invested ₹1.18 Cr · ₹1.44 Cr in today's money".
  - TOTAL GAIN / LOSS → "REAL GAIN / LOSS ₹8.49 L · +5.9% · after inflation".
  - PORTFOLIO XIRR → "REAL XIRR 5.9% · Nominal 10.6% · inflation it faced 4.4%".
  - An explanatory paragraph appears under the sync bar: "Real = after inflation. Every rupee you put in is restated in today's money using the CPI for the month it went in, and the XIRR is solved again — so a 2016 SIP instalment and last month's are each adjusted for the prices they actually lived through, not by one average rate. The gain is measured against that restated cost. 5 holdings without a transaction history are adjusted from their purchase date as one lump sum. Source: India's CPI (MoSPI, All-India Combined, General index) through Sept 2026 (provisional); the weeks since are estimated at the last twelve months' rate."
  - Where-your-money-sits header reads "₹1,52,01,329 · Real XIRR 5.9%"; columns become GAIN (NOMINAL) and REAL XIRR (Real Estate 0.3%, Debt 3.5%, Equity 9.4%, International 14.0%, Hybrid 5.8%, Gold/Silver 14.9%).
  - Source cards: GAIN (NOMINAL) / REAL XIRR (MF 6.9%, Demat 11.0%, Other 4.0%; Other's label is GROWTH (NOMINAL)).
  - Top holdings columns become REAL GAIN and REAL XIRR; lump-sum-adjusted holdings (no transaction history) are prefixed "≈" (Rental apartment ≈-5.1% shown red, RSUs ≈+41.4%).
  - Unchanged in Real mode: 1-day change, holdings, net worth, allocation, health score (still "10.6% money-weighted XIRR"), goals, SIPs, income, net-worth trend.

**Notable rules / domain logic**
- Portfolio XIRR is money-weighted and computed only over holdings that have cashflows (18 of 23); 1-day change covers only holdings with a daily price (14 of 23); hand-entered "other" assets have no daily price except an NPS imported from its statement.
- Net worth = current value minus loans outstanding (₹1.52 Cr − ₹18.50 L ≈ ₹1.34 Cr).
- Health score is the weighted average of five 0–100 components (weights 30/20/20/15/15; 0.3×44 + 0.2×0 + 0.2×66 + 0.15×44 + 0.15×65 ≈ 43). Concentration: full marks at largest position ≤5%, zero at ≥30%. Diversification uses an "effective holdings" count (by weight, not row). "Up to N points available" = weight × (100 − score)/100.
- Effective allocation decomposes hybrids: balanced-advantage = 55% equity; arbitrage = debt. "Alternate" bucket holds real estate, gold/silver, crypto, international etc. (46.3% here).
- Category table uses the fund's nominal category; the allocation bar uses what it holds — the same arbitrage fund appears under Hybrid in one and Debt in the other.
- Nifty comparison mirrors every purchase/redemption/dividend-out into a Nifty 50 index fund on the same day; benchmark = UTI Nifty 50 Index Fund NAV, extended with Nifty BeES before 2013 (net of fund costs); covers only holdings with daily prices; price history is cached in the vault and shared with the Risk tab.
- Net-worth history: one snapshot per month, taken the first time the app is opened that month; no back-filling, missing months stay missing; each point is the book at the prices it last had.
- Real returns: each cashflow restated with the CPI of its own month (MoSPI All-India Combined General index), XIRR re-solved; holdings without transaction history treated as one lump sum from purchase date; recent weeks extrapolated at the trailing-12-month rate.
- Goals: a holding split across goals contributes its share to each; sums equal the earmarked amount, not the portfolio. Feasibility verdicts ("Short"/"On track") and "₹X/mo more closes it" appear once computed.
- SIP dates are inferred from past debit dates (statement has no mandate); "Nominal categories, before hybrids are decomposed" for SIP breakdown.
- Income received (dividends/interest) is treated as cash that left the portfolio and is excluded from holding value/gain; yield shown against portfolio value; TDS tracked.
- The app repeatedly disclaims recommendations ("this app doesn't recommend investments").

**Mobile (390 px)**
- KPI tiles become a 2-column grid (3 rows); the sync bar stacks (full-width button, then two text lines); the nudge banner stays one row with "Map it". Allocation legend wraps to two lines.
- Where-your-money-sits and Top-holdings tables overflow horizontally (only the first 2–3 columns visible, swipe to scroll); the health card puts the ring above the bars; source cards, goal cards, and SIP by-category / by-goal lists stack in a single column; income tiles wrap to two rows.

### Open questions from the capture
- Sidebar lock icons on subscription (PLANNING) tabs are not visible in any sample-mode capture; they presumably appear only when signed in without a subscription — unverified.
- The GOALS card shows plain progress in 00-dashboard but 'Short/On track' badges and '₹X/mo more closes it' in later captures (90, d6, l1, n1) regardless of Nominal/Real; unclear what triggers the upgrade (likely an async feasibility computation or the price-history download).
- The vs-Nifty unbuilt card has two subtitle variants (00 vs 90) — unknown whether this depends on Real mode, a prior build attempt, or copy rotation.
- NET WORTH NOW in the trend card is ₹1.32 Cr while the KPI tile says ₹1.34 Cr — presumably the last monthly snapshot vs live value, but not stated in copy.
- The 'Where your money sits' donut is blank in all dark-theme captures and rendered only in the light-theme capture; treated as a screenshot artefact.
- d5 ('How the score is calculated') landed on the FAQ page with the GENERAL group expanded, not the PORTFOLIO HEALTH SCORE group; the exact deep-link target is uncertain.
- The 'Map it' button target was not captured for this group (d8 file exists but was not in scope).

### Sample figures (from the text dumps, for cross-checking a rebuild)

**Where your money sits** — columns INVESTED · VALUE · GAIN · XIRR (coverage) · 1-DAY CHANGE · SHARE

| Category | Invested | Value | Gain | XIRR | 1-day | Share |
|---|---|---|---|---|---|---|
| Real Estate | ₹45,80,000 | ₹60,19,840 | +31.4% | 5.8% (1 of 3) | +₹2,704 · +1.40% | 39.6% |
| Debt | ₹32,80,000 | ₹38,31,115 | +16.8% | 7.8% (5 of 6) | +₹1,081 · +0.16% | 25.2% |
| Equity | ₹14,14,000 | ₹17,31,163 | +22.4% | 14.5% | +₹1,278 · +0.07% | 11.4% |
| International | ₹8,80,000 | ₹13,68,694 | +55.5% | 19.6% (1 of 2) | +₹3,158 · +1.40% | 9.0% |
| Hybrid | ₹9,90,000 | ₹12,31,810 | +24.4% | 10.7% | +₹3,025 · +0.40% | 8.1% |
| Gold/Silver | ₹5,00,000 | ₹7,50,707 | +50.1% | 19.9% | +₹2,065 · +0.70% | 4.9% |
| Crypto | ₹1,50,000 | ₹2,68,000 | +78.7% | — | — | 1.8% |

Only rows where some holdings lack cashflows carry the "n of m" coverage sub-line under XIRR.

**Top holdings** — CURRENT · INVESTED · GAIN · XIRR (nominal), and REAL GAIN · REAL XIRR when the Real toggle is on

| Holding | Current | Invested | Gain | XIRR | Real gain | Real XIRR |
|---|---|---|---|---|---|---|
| Rental apartment, Whitefield | ₹56,00,000 | ₹42,00,000 | +33.3% | — | ≈ −5.1% | — |
| Employee Provident Fund | ₹20,33,143 | ₹17,10,000 | +18.9% | 8.2% | +4.2% | 3.4% |
| Employer RSUs (NASDAQ) | ₹11,40,000 | ₹7,00,000 | +62.9% | — | ≈ +41.4% | — |
| Public Provident Fund | ₹7,79,989 | ₹6,30,000 | +23.8% | 7.1% | +2.5% | 1.9% |
| HDFC Balanced Advantage Fund | ₹7,59,276 | ₹6,30,000 | +20.5% | 10.7% | +11.0% | 5.8% |
| Parag Parikh Flexi Cap Fund | ₹5,38,287 | ₹4,32,000 | +24.6% | 14.8% | +15.7% | 9.5% |
| NPS Tier-I (Aggressive) | ₹4,72,534 | ₹3,60,000 | +31.3% | 10.8% | +16.7% | 5.9% |
| Sovereign Gold Bond 2.5% Mar 2028 | ₹4,53,600 | ₹3,00,000 | +51.2% | 18.0% | +37.1% | 13.4% |

The "≈" prefix in Real mode appears only on the two lump-sum rows without a transaction history (they are adjusted from the purchase date as one lump sum).

**Capture notes.** The states named d8 (Map it) and d9 (band open) did not reach their targets: the click fell through and both captured the FAQ page, so those two interactions have no evidence and the files were dropped. d5 (How the score is calculated) likewise lands on the FAQ tab, which is where that link goes.
