## Rebalance

**Purpose** – Per-goal rebalancing against a glide path. Shows how far each goal's effective equity has drifted from the equity the path prescribes today, what it would cost in tax to fix by selling, and how to fix it instead by redirecting the SIP into another asset class. Every suggestion names an asset class, never a scheme.

**Layout** (top to bottom, after the sample-data notice)

- **Status banner** (amber warning triangle, full width): "**2 of 3 goals** have drifted beyond their tolerance. Equity percentages are *effective* — hybrid funds are decomposed first."

- **Card: DRIFT AGAINST THE GLIDE PATH**
  - Subtitle: "A goal de-risks as its target date approaches. Drift is the gap between the equity you hold and the equity the path prescribes today, measured across the goal's equity and debt."
  - Table, one row per goal (3 goals in sample). Columns:
    - GOAL (bold name; the selected goal's row is highlighted — Child's Education)
    - XIRR (REALISED) (green; may carry a `*` suffix — see rules)
    - BLENDED RETURN
    - MONTHLY SIP (green, abbreviated: "₹12.8 K/mo")
    - EQUITY NOW
    - EQUITY TARGET
    - DRIFT (red when beyond tolerance, neutral when within)
    - ALTERNATES ("—" when the goal targets none; amber value e.g. "19%" when off target)
    - TOLERANCE ("±5%")
    - ACTION (coloured chip "Equity → Debt" or "Debt → Equity"; or plain text "Within tolerance — no action needed.")
    - AMOUNT (₹ to move, "—" when no action)
  - Sample rows: Child's Education 15.0% / 12.2% / ₹12.8 K/mo / 100.0% / 65% / 35.0% / — / ±5% / Equity → Debt / ₹1,53,537. Retirement 8.9% * / 9.5% / ₹17.2 K/mo / 42.9% / 70% / 27.1% / — / ±5% / Debt → Equity / ₹13,86,209. House Down Payment 11.0% * / 8.9% / ₹10.5 K/mo / 39.8% / 40% / 0.2% / 19% (amber) / ±5% / Within tolerance / —.
  - At 1440px the table is wider than the card: ACTION and AMOUNT are clipped and need horizontal scroll.
  - Three footnote paragraphs beneath the table:
    - "**XIRR (realised)** is the money-weighted return the goal has actually earned over its cashflows; **Blended return** is the forward estimate its current mix implies; **Monthly SIP** is the recurring instalment currently running into the goal, read from the funds' own transactions. A * means the realised figure covers only the holdings with a transaction history — the rest contribute value but no cashflows to solve from."
    - "**Alternates sit outside the equity/debt trade.** Gold, crypto and property are neither equity nor a fixed claim, so they're excluded from the drift calculation — which is why every suggested move is one you can actually execute out of the bucket it names. Their share is shown against the goal's own alternate target; a value in **amber** is off that target by more than the tolerance."
    - "Amounts are the value to move, before exit loads and capital-gains tax. The panel below prices the tax on selling now — and the SIP panel after it usually avoids that tax entirely."

- **Card: 🎓 CHILD'S EDUCATION — GLIDE PATH** (the goal's emoji + name; the card is for the currently selected goal)
  - Subtitle: "Target mix over the 8 years to 2034-12-28. The path holds the goal's starting mix until it is ten years out, then steps equity down into debt once a year, to nothing on the target date: a drawdown you can't wait out is the only risk left that matters."
  - Controls row: outlined button "🔬 Goal analysis" (opens modal, below); segmented toggle "All three assets" | "Equity vs debt" (All three assets default, teal fill when active).
  - Chart: stacked area/band chart. X axis "Years from now" 0–8 (ticks 0,2,4,6,8); Y axis 0%–100% (25% steps). A dashed red horizontal line at the top labelled "you: 100% equity" marks the goal's current effective equity. Legend below: "■ Equity — 65% today ■ Debt — 35% today ■ Alternate — this goal targets none" (teal / blue / amber). In the captures the band fills are not visible — only axes, gridlines and the "you" line rendered.
  - Caption (All three assets mode): "Bands are shares of the whole goal. Alternates — gold, property, crypto, REITs — hold **flat** across the whole path: they're a diversifier, not a de-risking lever, so the curve trades equity into debt inside whatever is left over. This goal targets **0% alternates**, so that band is empty. Give it an alternate allocation when you edit the goal and it appears here, holding its width from today to the target date."
  - Caption (Equity vs debt mode, state r1): legend becomes "Equity — 65% of the sleeve · Debt — 35% of the sleeve"; caption "Bands are shares of the equity+debt sleeve only, which is what the drift table compares against. Switch to all three assets to see where alternates sit."

- **Card: INSIDE "CHILD'S EDUCATION"**
  - Subtitle: "2 holdings · ₹4,38,678 mapped to this goal · **₹12,800/mo** flowing in via SIP. Holdings shared with another goal count only their assigned share."
  - Donut chart of holdings' share of the goal (left; the ring itself did not render in the captures) with a legend on the right: coloured dot + holding name + share (ICICI Prudential Nifty 50 Index Fund - Direct Growth 50.9%; Parag Parikh Flexi Cap Fund - Direct Plan - Growth 49.1%).
  - Tip line: "🪣 Split this goal into **buckets of its own** — an equity sleeve and a debt sleeve, say — to track each group's return against what you expect of it. These belong to this goal only; the Buckets tab's are portfolio-wide and separate."
  - Holdings table. Columns: HOLDING (bold name; a sub-line "40% of this holding" when only a share is mapped to the goal) · CATEGORY (e.g. Index/ETF, Flexi Cap) · BUCKET ("—" when none) · VALUE · MONTHLY SIP (green, "₹8,000/mo") · SHARE (%).

- **Card: IF THE MARKET MOVES WHILE YOU'RE REBALANCING**
  - Subtitle: "Redirecting your SIP costs no exit load and triggers no capital-gains tax. What it does cost is time: until the gap closes you are carrying **₹1,53,537** more equity than this goal's glide path asks for — about **12 months** at your current SIP."
  - Shock table. Columns: IF EQUITY… · THIS GOAL CHANGES BY · …HAD YOU REBALANCED TODAY · DIFFERENCE (red for falls, green for rises). Six rows: Equity falls 5% / 10% / 20%, Equity rises 5% / 10% / 20%. Sample: falls 20% → −₹87,736 / −₹57,028 / −₹30,707; rises 20% → +₹87,736 / +₹57,028 / +₹30,707.
  - Explanatory paragraphs:
    - "You hold more equity than the path wants, so a fall hurts more than it would have and a rise helps more than it would have. **The same ₹30,707 you'd lose in a 20% crash, you'd gain in a 20% rally.** That symmetry is the whole trade: you are being paid for the risk you haven't finished shedding, and the decision is whether that payment is worth more than the exit load and the capital-gains tax that selling today would cost."
    - "**None of these is a forecast.** They are three sizes of move, priced. Nobody knows the odds of any of them, and this app does not pretend to. Equity here is *effective* — a balanced advantage fund counts 55% equity, not 100% — so the shock is applied to the risk you actually hold rather than to the label on the fund. Today the goal holds ₹4,38,678 of effective equity against a target of ₹2,85,140 (65% of its equity + debt)."

- **Card: 🧾 TAX ON REBALANCING NOW**
  - Subtitle: "Moving ₹1,53,537 out of equity means **selling**, and a sale realises capital gains today. Here's the tax that would fall on it — so you can decide whether it's worth paying now, or better fixed by redirecting your SIP (below) with no sale at all."
  - Three stat tiles in a row: GAINS REALISED (₹19,689 — "on ₹1,53,537 sold, if you sell tax-efficiently") · ESTIMATED TAX (₹0 — "at the statutory rates") · EFFECTIVE COST (0.00% — "tax as a share of what you'd sell").
  - Term table. Columns: TERM (name + sub-caption) · GAIN REALISED · TAX. Rows: "Long-term — held past the threshold — the lower rate" ₹20,501 / ₹0 with sub-note "· ₹20,501 exemption used"; "Short-term — the higher rate — worth waiting out where you can" ₹-811 / —.
  - Green callout: "**You may not need to pay this.** Redirecting your ₹12,800/mo SIP into debt closes the same gap in about **12 months** with **no sale and no tax** — the panel below spells it out. Sell now only if the drift is urgent or the tax above is small enough not to matter."
  - Footnote: "**An estimate, and a floor.** It assumes you sell tax-efficiently — long-term and lowest-gain units first — and spends any unused ₹1.25L equity-LTCG exemption. It ignores exit loads, STT, brokerage and your marginal ("slab") rate, and it can't see holdings with no purchase dates. Not tax advice; the Capital Gains tab shows the full per-lot working."

- **Card: SIP ALLOCATION**
  - Subtitle: "Planned against the **₹12,800/mo** we can actually see flowing into this goal's holdings, read from the last three months of transactions — not the figure typed on the goal."
  - Amber warning callout (shown when recorded SIP ≠ detected SIP): "The goal records **₹20,000/mo**, but **₹12,800/mo** of SIPs actually land in holdings mapped to it. Either some SIPs aren't mapped to this goal, or the recorded figure is stale. The table below plans against the **₹12,800** that is really debiting."
  - Allocation table. Columns: ASSET CLASS (coloured dot + Equity / Debt / Alternate) · SIP NOW ("100% · ₹12,800") · SEND IT HERE ("0% · ₹0") · CHANGE (red "−₹12,800/mo", green "+₹12,800/mo", or "no change") · STEADY STATE (65% / 35% / 0%).
  - Boxed instruction list "**Change your ongoing SIP like this**": "**Stop** your **equity** SIP — currently **₹12,800/mo**." and "**Start** a **₹12,800/mo** SIP into **a debt fund** of your choosing." (Stop in red, Start in green). Footer: "Totals still add to ₹12,800/mo — this moves money between asset classes, it doesn't ask for more of it. Which fund inside each class is your call: we name categories, never schemes."
  - Paragraph: "**Why "send it here" isn't the glide path's mix.** The glide path describes the *portfolio*; a SIP is a *flow* into it. While this goal is under-weight, feeding each instalment at the target mix would leave it under-weight forever — so the gap is filled first, and only what's left over is split at the steady-state mix in the last column."
  - Green callout: "**Rebalance without selling.** Point your ₹12,800/mo entirely at **debt** and the ₹1,53,537 gap closes in about **12 months** — no exit load, no capital-gains event."
  - Collapsed disclosure "▸ What this SIP buys today, by category" (not captured open; state r3 is identical to the base page).

- **Closing note** (outside cards): "**Asset classes, not schemes.** Every *suggestion* on this tab names a category — equity, debt, alternate — and never a fund to buy or sell. Recommending a specific security is investment advice, which requires a SEBI registration this app does not hold and does not want. Which fund inside a class you use is yours to choose. The basket above is the other thing: a report of what you already own, read back from your own statements."

**Interactions**

- Drift table: clicking a goal row selects it; all cards below (glide path, inside, market moves, tax, SIP) are for the selected goal (highlighted row). Only one goal's detail is shown at a time.
- "All three assets" / "Equity vs debt" segmented toggle changes the glide-path chart's denominator (whole goal vs equity+debt sleeve), legend and caption.
- "What this SIP buys today, by category" is a collapsible disclosure.
- Privacy eye masks all ₹ amounts as "₹ ••••" (percentages, months and share figures remain visible).
- "🔬 Goal analysis" opens the **Goal analysis modal** ("🔬 Goal analysis — 🎓 Child's Education"; subtitle "Where this goal stands, the range of where its plan takes it, and the de-risking still ahead. Nothing here is saved."; × close top-right; footer buttons "Close" and primary "Stress it in Goal Planner →"). Sections:
  - **PROGRESS SINCE INCEPTION** – "Money first went into this goal on **28 Dec 2023** — 3 yrs ago." Stat tiles: INVESTED ₹3,64,800 · CURRENT VALUE ₹4,38,678 · GAIN +₹73,878 (+20.3%) · XIRR (REALISED) 15.0% · TARGET ₹1,19,55,376 (8 yrs left). Two progress bars: "Money — ₹4,38,678 of ₹1.20 Cr · 4%" and "Time — 27% of the way from 28 Dec 2023 to 28 Dec 2034". Note: "The calendar is further along than the money — normal for a goal still being paid into, since most of a SIP goal's corpus is contributed and compounded late. The projection below is the real test."
  - **PROJECTION TO 28 DEC 2034** – "Each month is priced on the glide path's mix for that point — its blended return, and its blended volatility for the range — so both step down as the goal de-risks." Four inputs: Monthly SIP (₹) [number, 12800] with chips "Running ₹12.8 K", "Planned ₹20.0 K", "50% odds ₹71.4 K", "75% odds ₹76.2 K"; Step-up (% a year) [5] "Raises the SIP once a year."; Return today (%) [placeholder "10.3 (glide path)"] "Blank follows the glide path's blended return. Type to override." with chip "Your funds' 10.4%"; Volatility today (%) [placeholder "12.0 (house)"] "Not measured — blank uses the house view."
    - RETURN NEEDED tile: "37.8% /yr" (red) with text "This goal needs about **37.8% a year** (XIRR) to turn today's value plus every future SIP instalment into the ₹1.20 Cr target — lower is more margin of safety. That is a **stretch**: few portfolios have averaged above 20% a year for long. A flat rate, unlike the glide path's stepped one: it is the *average* the whole remaining period must earn. Pre-tax."
    - Checkbox (ticked) "Include future SIPs — ₹12.8 K a month, rising 5% a year, until the target date" with help "Counting the money you'll keep adding, so the return needed is lower. Untick to see what today's value must earn on its own."
    - Three scenario chips: "● 36.5% → ₹1.13 Cr", "● 38.0% → ₹1.21 Cr", "● 39.5% → ₹1.30 Cr" (needed rate ±1.5 pts).
    - Chart toggle "Chart: Return scenarios | Volatility range". Line chart, X = years 2027…2034, Y = ₹0–₹1.60 Cr; series: Likely (median), Paid in (dashed), At 36.5%, At 38.0%, At 39.5%, plus dashed horizontal "Target ₹1.20 Cr" line; end labels on each scenario line.
    - Result tiles: LIKELY (MEDIAN) ₹28.47 L · WEAK MARKETS (1 IN 10) ₹24.07 L · STRONG MARKETS (1 IN 10) ₹33.54 L · CHANCE OF REACHING TARGET 0% · YOU'LL HAVE PAID IN ₹18.32 L ("₹14.67 L more from SIPs").
    - Red callout: "**Likely short by ₹91,08,740.** The median outcome is ₹28,46,636 against ₹1,19,55,376, reached in only **0%** of simulated markets. Even odds need about **₹71,400/mo**, and a three-in-four chance about **₹76,200/mo** at this step-up — click a chip above to try it."
    - Method note: "Return starts at **10.3%** and glides to **7.4%** in the final year; volatility from **12.0%** to **4.1%**. The odds and the weak/strong figures come from 1,000 simulated markets — switch the chart to "Volatility range" to see them drawn. SIPs land at each month's end. These are planning assumptions, not a forecast — and the realised XIRR above is the check on whether they have held so far."
    - Info box: "📈 **Price history isn't loaded.** It draws this goal's actual value since 28 Dec 2023 behind the projection, and measures the goal's own volatility instead of using the house view." with button "Load price history".
  - **REMAINING GLIDE PATH** – "The recommended de-risking schedule — switch to Custom on the goal to draw your own." Stacked step-area chart 2026–2034 (left axis 0–100% for Equity / Alternates / Debt bands; right axis 0–13% for two step lines: Expected return (white) and Volatility (red dashed)). Callout: "⚖️ Today this goal holds **100%** equity; the path asks for **65%**. The projection assumes you follow the path, so it is more cautious than what you actually hold — the Rebalance tab shows the trades that close the 35-point gap." Table columns: HOLDS FROM → UNTIL · YEARS LEFT · EQUITY · DEBT · ALTERNATES · EXPECTED RETURN · VOLATILITY. Rows step yearly: Today→28 Dec 2027 (8 yrs) 65/35/0 10.3% 12.0%; 57/43 9.8% 10.7%; 49/51 9.4% 9.3%; 41/59 9.1% 8.1%; 33/67 8.7% 6.9%; 24/76 8.2% 5.6%; 16/84 7.8% 4.7%; 8/92 7.4% 4.1%; final row "28 Dec 2034 — the money is spent / Target date / 0% / 100% / 0% / 7.0% / 4.0%".
  - **STRESS IT IN THE GOAL PLANNER** – "The Planner opens in a new tab, pre-filled with the figures below, for Monte Carlo, tax drag and rebalancing what-ifs." Key/value table: Starting corpus ₹4,38,678 ("Today's market value, not the ₹3,64,800 paid in — that is the money actually compounding from here."); Monthly SIP ₹12,800 ("The SIP actually running, detected from this goal's transactions."); Asset mix 100% / 0% / 0% ("Equity / gold / debt, as the Planner's three assets."); Blended return 12.2% ("The Planner scales its own equity/gold/debt returns so that, at the mix above, they blend to this."); Volatility — ("Not measured — needs daily price history. The Planner keeps its own house view."); Glide path 9 stops ("Your de-risking plan travels with it, so the Planner starts from your schedule rather than its own default."). Privacy note: "Sent: this goal's totals, its mix, its target and its glide path — not the what-ifs typed above. **No holdings** — no fund names, folio numbers or ISINs. It travels in the link's `#fragment`, which browsers never send to any server, and the Planner clears it from the address bar once read."

**Notable rules / domain logic**

- Drift = equity held (effective) − equity the glide path prescribes today, measured over the goal's equity+debt sleeve only; alternates (gold, crypto, property, REITs) are excluded from the drift and tracked separately against the goal's own alternate target. Tolerance ±5%; alternate share shown amber when off its target by more than the tolerance.
- Equity is *effective*: hybrid funds are decomposed first (a balanced advantage fund counts as 55% equity, not 100%).
- Glide path: holds the goal's starting mix until 10 years before the target date, then steps equity down into debt once a year, reaching 0% equity / 100% debt on the target date. Alternates hold a flat band across the whole path (diversifier, not a de-risking lever). Users can switch the goal to a "Custom" glide path.
- XIRR (realised) is money-weighted over the goal's cashflows; `*` means only holdings with transaction history are included. Blended return is the forward estimate implied by the current mix.
- Monthly SIP is detected from the funds' own transactions over the last three months, not from the figure typed on the goal; a warning flags a mismatch between recorded and detected SIP, and planning uses the detected figure.
- Holdings mapped to more than one goal count only their assigned share (e.g. "40% of this holding").
- Suggested action amounts are before exit loads and capital-gains tax.
- Market-move table: shocks of ±5/10/20% applied to effective equity, comparing current exposure vs the rebalanced exposure; the difference is symmetric for falls and rises. Explicitly "not a forecast".
- Tax estimate assumes tax-efficient selling (long-term and lowest-gain units first), uses any unused ₹1.25L equity-LTCG exemption, ignores exit loads/STT/brokerage/slab rate, and cannot see holdings without purchase dates; described as "an estimate, and a floor".
- SIP redirection: the gap is filled first by sending 100% of the SIP to the under-weight class; only once closed does the SIP split at the steady-state (glide path) mix. Time-to-close = gap ÷ monthly SIP (₹1,53,537 / ₹12,800 ≈ 12 months).
- Recommendations name asset classes only, never schemes (SEBI registration reasoning stated in copy).
- Goal analysis projection: each month priced on the glide path's mix for that point (blended return and blended volatility both step down); 1,000 simulated markets give median, 1-in-10 weak/strong and chance of reaching target; SIPs land at month end; step-up applied once a year; "Return needed" is a flat average XIRR, pre-tax, with a toggle to include/exclude future SIPs; chips offer the SIP for 50% and 75% odds. Loading price history replaces the house-view volatility with the goal's measured volatility and draws actual value history behind the projection.
- Handoff to Goal Planner: starting corpus is market value, not paid-in; data sent via URL #fragment only, no holdings.

**Mobile** (390px)

- Sidebar collapses to a hamburger; top bar wraps into two rows (Sample data chip, eye, theme, grid icon; then Log in and the Nominal/Real toggle). Cards stack full-width.
- Wide tables (drift, holdings, market-moves, SIP allocation) are clipped inside their card and scroll horizontally — only the first column or two are visible without scrolling. The glide-path chart shrinks to card width with the legend wrapping to two lines; the three tax stat tiles stack vertically; the tax TERM table breaks out past the card's right edge to the full viewport width. "Goal analysis" button and the asset toggle stack on separate lines.

## Risk

**Purpose** – "Your XIRR says what you earned. This says what that return cost you in risk" — time-weighted risk statistics computed locally from the user's transactions and each fund's daily NAV, measured on the actual daily portfolio value so that cross-fund diversification is captured.

**Layout**

- **Intro card "RISK"**: "Your XIRR says what you earned. This says what that return cost you in risk — and because it is measured on your *actual* daily portfolio value, it captures something no per-fund factsheet can: two funds that fall on different days partly cancel, so a real portfolio is calmer than the average of its parts."

- **Empty state (default, 10-risk)**: centred card with a 📉 icon, heading "Measure what your return cost you in risk", two paragraphs ("Volatility, Sharpe, Sortino, the worst fall you sat through, and how much of your movement is simply the market's. All of it is computed here, from your own transactions and each fund's daily NAV — nothing is sent anywhere." / "That history has to be downloaded once — a few megabytes, depending on how many funds you hold — and is then cached in your vault.") and a primary button "Calculate my risk".

- **Computed view (k1, after clicking Calculate)**. Verbatim yardstick note under the capture bars: "The yardstick is an index fund's NAV, not the index itself — already net of that fund's expenses and tracking error. Worth knowing before reading much into a gap of a few tenths of a point. And a book holding debt, gold or property is not failing by trailing an equity index: it is not trying to track one.":
  - **Controls card**: three selects — "Measure" (My whole portfolio · Each holding, side by side · Every bucket · Retirement · Child's Education · House Down Payment, i.e. portfolio / per-holding / per-bucket / each goal), "Over" (1, 3, 5, 7, 10, 15, 20 years; 3 years selected), "Against" (No benchmark · Nifty 50 · Nifty Next 50 · Nifty Midcap 150 · Nifty Smallcap 250 · Nifty 500; Nifty 50 selected). Right-aligned links "↻ Refresh history" and "Clear cache". Caption "Prices through 28 Dec 2026."
  - **Stat tiles card** (two rows): VOLATILITY 9.6% "A YEAR, ANNUALISED" · RETURN 10.3% "A YEAR, OVER THE WHOLE 3 YEARS" · SHARPE 0.50 (red) "PER UNIT OF RISK, OVER 5.5%" · SORTINO 0.68 (red) "COUNTING ONLY THE FALLS" · WORST FALL -9.5% (green) "16 DEC 2024 → 03 MAR 2025, BACK BY 05 JUN 2025" · BETA 0.67 "VS NIFTY 50" · ALPHA +4.4% "A YEAR, VS 0.67× NIFTY 50".
    - Coverage note: "Measured across **14 of 23** holdings — **26%** of the value (₹39.08 L of ₹1.52 Cr). The rest have no daily price to measure, so they are left out entirely rather than counted as flat — counting them as flat would make your portfolio look calmer than it is."
    - Collapsed disclosure "▸ What's left out (9)" (not captured open).
  - **Collapsed disclosure card**: "🧮 How Sharpe, Sortino, Beta and volatility are calculated — worked through on sample data" (not captured open).
  - **Beta explanation card**: "A beta of **0.67** means that when Nifty 50 moves 1%, your portfolio has tended to move 0.67%. It explains **82%** of your movement; the rest is your own selection. Beyond what that market exposure alone would have delivered, your own selection added **+4.4%** a year." / "The yardstick is an index *fund's* NAV, not the index itself — so it is already net of that fund's expenses and tracking error. Close enough for a beta, which measures day-to-day co-movement; worth knowing before reading too much into the alpha."
  - **Card: HOW YOUR PORTFOLIO COMPARED WITH NIFTY 50** – six bullet sentences (return +10.3%/yr vs Nifty's +6.1%, 4.2 pts ahead; volatility 9.6% vs 13.6% "steadier than the index"; moved 0.67% per 1%, Nifty accounts for 82% of day-to-day movement; +4.4%/yr not accounted for by that exposure; worst fall -9.5% vs -15.5%; up-capture 69% / down-capture 48%, "kept a larger share of the rises than of the falls"). Note "Capture is measured on **monthly** returns, the industry convention. Daily up-and-down days are mostly noise, and the same portfolio measured daily gives a materially different answer under a label everybody reads as the monthly one." Two capture bars: "When Nifty 50 rose · 20 months — 69% — 31% less of the rise" (red bar) and "When Nifty 50 fell · 16 months — 48% — 52% less of the fall" (green bar), each with a tick marking 100. Captions: "The line marks 100 — the index itself. Above it on the top row means it gained more than the index; above it on the bottom row means it lost more." and the index-fund-NAV yardstick note plus "a book holding debt, gold or property is not failing by trailing an equity index: it is not trying to track one."
  - **Card: IF YOU HAD STARTED ON ANY OTHER DAY** – rolling-returns table. Intro: "The **Return** above is a single run: your 3 years, start to finish, and the day it started was an accident. Each row below slides that holding period across *every* trading day in the 3 years and reports all of the answers at once … Under each row sits **Nifty 50**'s own runs over the same dates…" Columns: HOLDING PERIOD · WORST (red) · AVERAGE ROLLING RETURN (bold) · BEST (green) · MADE MONEY · BEAT RISK-FREE (5.5%) · START DATES TESTED. Rows: "1 year" -4.4% / 8.0% / 21.5% / 95% / 73% / 554 and indented "↳ Nifty 50" -11.9% / 3.0% / 14.1% / 65% / 41% / 491 (only the 1-year row exists for a 3-year window). Footnotes: Worst/Best are whole holding periods from the unluckiest/luckiest start date ("Read Worst first… Best is mostly reassurance"); Start dates tested = trading days with a full holding period ahead, overlapping windows, "not that many independent pieces of evidence"; Beat risk-free uses the same 5.5% as Sharpe/Sortino; "CPI inflation ran **4.4%** a year over this period; switch **Returns** to *Real* to measure against that instead. Periods longer than a year are shown *per year*". Link "How to read these →".
  - **Card: WHAT ₹100 IN THIS PORTFOLIO WOULD HAVE DONE** – line chart, X = dates 04 Mar 2024 … 28 Dec 2026, Y = ₹96–₹144; portfolio line (solid) vs Nifty 50 (dashed). Intro: "Rebased to 100 on 28 Dec 2023, with your contributions divided out — so the line is the performance of the holdings themselves, not the size of the pot. ₹100 → **₹134**, against **₹119** for Nifty 50 over the same days. Both start together, because a yardstick that began earlier would show its head start as your shortfall." Caption repeats the index-fund-NAV and time-weighted notes. (Chart plot area is blank in the capture; only axis labels present.)
  - **Card: HOW FAR BELOW ITS PEAK YOU WERE** – drawdown chart, same X dates, Y = -12%…0%. Intro: "**This line never rises above zero, by design** — … Zero means *at a new all-time high*, so the flat stretches along the top are the good days. Everything below shows how far under its own best-ever value the portfolio was sitting before it recovered, and the deepest trough is the *worst fall* above." (Plot area blank in capture.)
  - **Closing card**: "These are **time-weighted** figures: money you paid in is divided out, so the number describes how your *holdings* behaved, not when you happened to buy. That is what makes it comparable with a fund factsheet — and why it will not match the XIRR on your Goals tab, which is money-weighted on purpose."

**Interactions**

- "Calculate my risk" downloads each held fund's daily NAV history once (a few MB), caches it in the vault, and swaps the empty state for the computed view.
- Measure / Over / Against selects recompute all tiles, text and charts; "No benchmark" presumably hides beta/alpha/capture/comparison (not captured). "Refresh history" re-downloads prices; "Clear cache" discards them.
- Two disclosures: "What's left out (N)" (lists holdings without daily prices) and the worked-example "How Sharpe, Sortino, Beta and volatility are calculated".
- "How to read these →" link under the rolling-returns table.
- Returns Nominal/Real toggle in the top bar switches the risk-free/inflation yardstick (Real measures against CPI, 4.4%/yr over the period).
- Privacy eye masks ₹ amounts (only the coverage sentence shows ₹ on this tab).

**Notable rules / domain logic**

- All risk figures are time-weighted on the actual daily portfolio value (contributions divided out), so they capture diversification across funds and deliberately will not match the money-weighted XIRR on Goals.
- Holdings with no daily price are excluded entirely rather than treated as flat (coverage shown as N of M holdings and % of value).
- Risk-free rate 5.5% used for Sharpe, Sortino and "Beat risk-free"; Sortino counts only downside.
- Worst fall shown as peak date → trough date, with recovery date ("back by").
- Benchmark is an index fund's NAV, not the index, so it is net of expenses and tracking error; benchmark series is rebased to start on the same day as the portfolio.
- Beta from daily co-movement; R² reported as "explains N% of your movement"; alpha = return beyond beta × benchmark per year.
- Up/down capture measured on monthly returns (industry convention), with counts of up and down months.
- Rolling returns: holding period slid across every trading day in the window; reports worst, average, best, % of runs that made money, % that beat 5.5%, and number of start dates; periods > 1 year annualised; the benchmark's own rolling runs shown beneath.
- Explicit caveat that a debt/gold/property book is not failing by trailing an equity index.

**Mobile** – no mobile capture was provided for Risk.

### Open questions from the capture
- Glide-path chart (Rebalance): the stacked band fills did not render in any capture (desktop, r1, mobile) — only axes, gridlines and the dashed 'you: 100% equity' line. Band shapes/colours are inferred from the legend only.
- Inside-goal donut (Rebalance): the ring itself did not render in the captures; only the legend with shares is visible.
- State r3 (rebalance-sip-buys) is identical to the base page — the 'What this SIP buys today, by category' disclosure was not captured open, so its contents are unknown.
- Risk k1: the 'What's left out (9)' and 'How Sharpe, Sortino, Beta and volatility are calculated' disclosures were not captured open; the ₹100 and drawdown chart plot areas are blank in the screenshot (tick labels only).
- Risk: behaviour with 'No benchmark' or other Measure options (per holding, per bucket, per goal) was not captured.
- Rebalance drift table at 1440px clips the ACTION and AMOUNT columns; whether the table scrolls horizontally or the layout is simply overflowing is not verifiable from a static capture.
- Mobile 09-rebalance.png has ~5,500px of empty dark space below the footer (page height 11552px) — likely a capture artifact, not page content.
