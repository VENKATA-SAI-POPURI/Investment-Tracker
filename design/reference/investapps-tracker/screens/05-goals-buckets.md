## Buckets

**Purpose** – "Group whatever you own — Core / Growth / Experimental, or Equity / Debt / Real estate — and read each group's own return against what you expected of it. A holding can sit in more than one bucket; they're lenses, not a filing cabinet." Portfolio-wide groupings, each judged by its realised XIRR against a user-entered expected return.

**Layout** (top to bottom, after the sample-data notice)
- **YOUR BUCKETS** card
  - Heading `YOUR BUCKETS`, subtitle = the quote above.
  - Primary button `🪣 Manage buckets` (teal).
  - Three inline stat tiles: `BUCKETS` (count, 2) · `GROUPED` (value sitting in any bucket, ₹71.45 L) · `NOT IN A BUCKET` (unassigned value, ₹80.57 L, rendered in amber as a nudge).
- **Bucket table** card
  - Columns: `BUCKET` · `VALUE` · `GAIN` · `RETURN` · `EXPECTED` · `VS EXPECTED` · `MIX` · (unlabelled action column).
  - One row per bucket plus a trailing synthetic row `Not in a bucket`.
    - BUCKET cell: `▸` expand chevron, 🪣 icon, bucket name (teal link style), subline `8 holdings · 34% of the portfolio · <user description>` (e.g. Core: "The part that must work. Boring on purpose."; Growth: "Higher risk for a higher expected return."). The `Not in a bucket` row has no icon and no description.
    - VALUE: current value (₹52,39,948) with a second line `1D +₹5,828 (+0.30%)` (1-day change, coloured green/red).
    - GAIN: absolute gain % since cost (+21.7%, green).
    - RETURN: bucket XIRR (9.3%, green).
    - EXPECTED: expected return entered in Manage buckets (11.0%); `—` for Not in a bucket.
    - VS EXPECTED: return minus expected, signed (`-1.7%` red, `+2.9%` green); `—` for Not in a bucket.
    - MIX: stacked horizontal bar, teal = equity, blue = debt, yellow = alternates (same colour code as the Goals mix bar). Core: mostly teal with a sliver of blue; Growth: all teal; Not in a bucket: teal / blue / yellow.
    - Action: `Edit holdings` link on real buckets only.
  - Sample rows: Core ₹52,39,948 · +21.7% · 9.3% · 11.0% · -1.7%; Growth ₹19,04,851 · +44.3% · 16.9% · 14.0% · +2.9%; Not in a bucket (10 holdings · 53%) ₹80,56,530 · +30.6% · 14.3% · — · —.
  - Footnote under the table: "A bucket's return is its XIRR, solved from its holdings' own cashflows. Property, EPF and imported snapshots have no cashflow ledger, so they report an **estimated** return from cost and purchase date instead — always labelled *est.*, never pooled into the XIRR. Where there is no purchase date, or it is less than a year ago, the figure is the **total gain since purchase**, not a yearly rate — labelled so, and not judged against the expected return."
- No chart on this page beyond the MIX bars.

**Interactions**
- `▸` on a row expands it to list the bucket's holdings (the "expanded" capture is pixel-identical to the collapsed page, so the expanded contents could not be read — see open questions).
- `Edit holdings` → goes to the Holdings tab; assignment is done there ("Assign holdings from **Holdings → tick rows → 🪣 Set bucket**").
- `🪣 Manage buckets` opens the **Buckets** modal:
  - Title `🪣 Buckets`, subtitle "Group holdings — Core / Growth, or Equity / Real estate — so each part can be read against its own expectation.", `×` close.
  - Editable table: `NAME` (text input) · `EXPECTED RETURN` (numeric input, e.g. 11, 14) · `HOLDINGS` (read-only count) · `VALUE` (read-only ₹) · per-row `↑` `↓` reorder and `🗑` delete.
  - `New bucket` text input (placeholder "Growth, Core, Real estate...") + `Expected return (%/yr)` input (placeholder "optional") + `＋ Add` button.
  - `Common ones:` preset chips `Experimental · 18.0%`, `Equity · 12.0%`, `Debt · 7.0%`, `Real estate · 8.0%` (click to prefill name + expected return).
  - Help copy: "The expected return is what you signed up for when you put money in this bucket — it's what each bucket's realised XIRR gets measured against. Leave it blank and the XIRR still shows; there's just no verdict beside it."
  - Footer: `Cancel` · `Save buckets` (teal). No description field is exposed in the modal even though rows on the page carry a description.
- Top-bar `Returns Nominal | Real` toggle is present on this tab.

**Notable rules / domain logic**
- Bucket return = XIRR solved from the member holdings' cashflows (not a weighted average of holding XIRRs).
- Holdings without a cashflow ledger (property, EPF, imported snapshots) get an estimated return from cost + purchase date, labelled `est.`, never pooled into the bucket XIRR.
- No purchase date, or held < 1 year → show total gain since purchase, labelled as such, and excluded from the vs-expected verdict.
- Expected return is optional; blank → XIRR shown with no verdict column value.
- A holding may belong to several buckets (buckets are "lenses"); bucket values therefore need not sum to the portfolio; GROUPED + NOT IN A BUCKET here happen to equal the portfolio.
- `Not in a bucket` is computed, not user-managed, and carries no expected return.
- Buckets here are portfolio-wide; the Goals tab has its own goal-scoped buckets (see Goals).

**Mobile** – no mobile capture supplied for this tab.

## Goals

**Purpose** – "Map any holding to one or more goals. A fund split 60/40 counts 60% toward one and 40% toward the other." Each goal tracks progress to an (optionally inflation-adjusted) target, the return it needs, the SIP running into it, and a deterministic on-track/shortfall verdict.

**Layout**
- **YOUR GOALS** card
  - Heading `YOUR GOALS`, subtitle = quote above; `＋ New goal` button (teal) at right.
  - 💡 callout: "₹84,90,505 of your portfolio isn't mapped to any goal yet — it's growing, but not earmarked for anything."
- Right-aligned checkbox `Sort by return needed` (off by default).
- **Goal cards** in a two-column grid (Retirement, Child's Education, House Down Payment). Each card:
  - Header: goal emoji icon (🌏 / 🎓 / 🏠) + name.
  - Action row: `⤢ Pop-out` · `Map holdings` · `🔬 Goal analysis` · icon buttons `📓`, `✎` (edit), `⇢`, `🗑` (delete).
  - Target line `₹5,00,00,000 · 19 yrs left`; for inflating goals a second line `₹60,00,000 in today's money, inflated at 9.0% a year` (the headline figure is then the inflated cost, ₹1,19,55,376).
  - Progress bar (teal), caption `₹51,15,691 of ₹5.00 Cr` left and `10%` right.
  - Stat tiles (wrap in rows of 4): `INVESTED` (₹39.59 L) · `GAIN` (+29.2%, green) · `1-DAY CHANGE` (−₹3.7 K · −0.53%, red/green) · `XIRR (REALISED)` (8.9%) · `AFTER TAX ⓘ` (8.8%) · `BLENDED RETURN` (9.5%) · `RETURN NEEDED` (9.4%/yr; rendered red when high — 37.8%/yr, 95.3%/yr) · `HOLDINGS` (7) · `MONTHLY SIP` (₹17.2 K/mo, green).
  - Mix bar (teal equity / blue debt / yellow alt) with caption `Of the whole goal: equity 43% · debt 57% · alt 0%`; where hybrids are present it appends `(hybrid split applied)` (House: equity 32% · debt 49% · alt 19%).
  - Either collapsible `▸ BUCKETS IN THIS GOAL (2)` with chips `🪣 Equity sleeve 12.8%` · `🪣 Debt sleeve 7.8%` (goal-scoped buckets, each showing its return), or a nudge: "🪣 Split this goal into **buckets of its own** — an equity sleeve and a debt sleeve, say — to track each group's return against what you expect of it. These belong to this goal only; the Buckets tab's are portfolio-wide and separate. **Group this goal →**".
  - Verdict box: green "**On track.** Today's holdings plus your ₹45,000/mo SIP, stepping up 10% a year, project to **₹8,82,34,921** at a 9.5% blended return — a surplus of ₹3,82,34,921." or red "**Shortfall of ₹71,06,889.** At 12.2% you'd reach ₹48,48,487 against the ₹1,19,55,376 the goal will cost by then. Close it with **₹37,973/mo** extra (₹57,973/mo total), or by giving it **at least 13 more years** — longer, in truth, since the cost keeps rising while you wait."
  - Link `⤢ Recommended SIP and glide-path notes — Pop-out`.
- **Planning a goal properly?** cross-sell card: "The recommended SIP above is a single deterministic projection. The free Goal Planner runs the same goal through a Monte Carlo simulation, shows the range of outcomes rather than one line, switches between today's money and nominal, and lets you shape the glide path and the rebalancing corridor. Use it to *decide* the target; use this tab to *track* it." → `Open Goal Planner →`.
- **Planning for retirement?** card: Retirement Planner "corpus, a multi-bucket withdrawal strategy, a safe-withdrawal rate and a Monte Carlo sequence-of-returns stress test. One account and one subscription cover both apps." → `Open Retirement Planner →`.

**Interactions**

- `Sort by return needed` checkbox reorders cards by the RETURN NEEDED tile.
- **Pop-out** (`⤢`): full-screen overlay of the same card, stats laid out in one wide row, plus extra content:
  - Note under stats: "Realised XIRR covers 6 of 7 holdings — those with a cashflow history (funds, shares, and EPF, PPF or NPS with their statements or passbook)."
  - `RECOMMENDED SIP` panel: headline `₹14,821/mo`; "Start at **₹14,821/mo** and raise it **10%** every year. A flat SIP would need ₹30,340/mo from day one."; green line "You're committing ₹45,000/mo, which is **₹30,179/mo** more than this goal needs."; small print "Assumes the glide path you defined, so the expected return **falls** from 10.5% today to 7.0% at the target date — averaging 10.0%. House assumptions, not forecasts."
  - The On-track box, then: "The line above holds *today's* fund mix constant for the whole horizon; the recommended SIP follows the glide path down instead. Where the two disagree, the glide path is the plan and the line above is the sanity check."
  - Phase label: "**Growth phase.** Stay aggressive in equity for maximum compounding."
  - `Close`.
- **Map holdings** modal (`🌏 Map holdings to "Retirement"`): subtitle "A holding can fund several goals. The cap on each row is whatever the other goals haven't already claimed."
  - Search input `Search holdings...`; segmented toggle `Available` (default) | `All holdings`.
  - Notice "3 holdings are fully committed to other goals and hidden. **Show all**".
  - One row per holding: name; subline `<type> · <broker/folio> · ₹value` (e.g. `Folio 55512345 · ₹…`, `Zerodha · NIFTYBEES · ₹…`, `EPF · EPFO · ₹…`); category chip with colour dot (Real Estate, Debt, International, Balanced Advantage, Flexi Cap, Hybrid, Gold, Short Term, Crypto, Index/ETF, Long Term, Small Cap, InvIT, Arbitrage, Stocks, ELSS); optional pill `70% elsewhere` / `40% elsewhere` / `30% elsewhere` showing how much other goals already claim; slider; numeric `%` input; `Rest` button (fills whatever is unclaimed); right-hand mapped ₹ value (`—` when 0).
  - Slider range is capped at 100 − elsewhere (Parag Parikh at 60% with "40% elsewhere" shows the slider at its full extent).
  - Footer: `Mapped to this goal: ₹…` · `Cancel` · `Apply`.
  - In this capture the privacy mask was on (eye icon shows 🙈, amounts shown as ₹ ••••).
- **Goal analysis** modal (`🔬 Goal analysis — 🌏 Retirement`; subtitle "Where this goal stands, the range of where its plan takes it, and the de-risking still ahead. Nothing here is saved."):
  - `PROGRESS SINCE INCEPTION` — "Money first went into this goal on **10 Apr 2020** — 6 yrs 9 mo ago." Tiles: `INVESTED` ₹39,59,200 · `CURRENT VALUE` ₹51,15,691 · `GAIN` +₹11,56,491 / +29.2% · `XIRR (REALISED)` 8.9% "6 of 7 holdings" · `TARGET` ₹5,00,00,000 "19 yrs left". Two progress bars: `Money` (₹51,15,691 of ₹5.00 Cr · 10%) and `Time` (26% of the way from 10 Apr 2020 to 28 Dec 2045). Copy: "The calendar is further along than the money — normal for a goal still being paid into, since most of a SIP goal's corpus is contributed and compounded late. The projection below is the real test."
  - `PROJECTION TO 28 DEC 2045` — "Each month is priced on the glide path's mix for that point — its blended return, and its blended volatility for the range — so both step down as the goal de-risks."
    - Inputs (4 across): `Monthly SIP (₹)` (17200) with chips `Running ₹17.2 K` · `Planned ₹45.0 K` · `50% odds ₹19.5 K` · `75% odds ₹28.3 K` (click to set); `Step-up (% a year)` (10) "Raises the SIP once a year."; `Return today (%)` placeholder `10.5 (glide path)` "Blank follows the glide path's blended return. Type to override." with chip `Your funds' 10.9%`; `Volatility today (%)` placeholder `12.8 (house)` "Not measured — blank uses the house view."
    - `RETURN NEEDED` 9.4% /yr: "This goal needs about **9.4% a year** (XIRR) to turn today's value plus every future SIP instalment into the ₹5.00 Cr target — lower is more margin of safety. A flat rate, unlike the glide path's stepped one: it is the *average* the whole remaining period must earn. Pre-tax."
    - Checkbox (on) `Include future SIPs — ₹17.2 K a month, rising 10% a year, until the target date` — "Counting the money you'll keep adding, so the return needed is lower. Untick to see what today's value must earn on its own."
    - Scenario chips: `● 8.0% → ₹4.13 Cr` (red) · `● 9.5% → ₹5.05 Cr` (blue) · `● 11.0% → ₹6.20 Cr` (green).
    - Chart selector: label `Chart` then segments `Return scenarios` (selected) | `Volatility range`.
    - Return-scenarios chart: line chart, x = years 2027…2045, y = ₹0–₹8.00 Cr. Series: `Likely (median)` dashed teal, `Paid in` dashed yellow (cumulative contributions), `At 8.0%` red, `At 9.5%` blue, `At 11.0%` green, horizontal dashed purple `Target ₹5.00 Cr`; end labels `11.0% → ₹6.20 Cr` etc. Legend below.
    - Monte Carlo tiles: `LIKELY (MEDIAN)` ₹4.72 Cr (red when below target) · `WEAK MARKETS (1 IN 10)` ₹3.19 Cr · `STRONG MARKETS (1 IN 10)` ₹7.19 Cr · `CHANCE OF REACHING TARGET` 43% · `YOU'LL HAVE PAID IN` ₹1.45 Cr "₹1.06 Cr more from SIPs".
    - Verdict box (red): "**Likely short by ₹28,19,634.** The median outcome is ₹4,71,80,366 against ₹5,00,00,000, reached in only **43%** of simulated markets. Even odds need about **₹19,500/mo**, and a three-in-four chance about **₹28,300/mo** at this step-up — click a chip above to try it."
    - Small print: "Return starts at **10.5%** and glides to **7.3%** in the final year; volatility from **12.8%** to **4.1%**. The odds and the weak/strong figures come from 1,000 simulated markets — switch the chart to "Volatility range" to see them drawn. SIPs land at each month's end. These are planning assumptions, not a forecast — and the realised XIRR above is the check on whether they have held so far."
    - 📈 panel: "**Price history isn't loaded.** It draws this goal's actual value since 10 Apr 2020 behind the projection, and measures the goal's own volatility instead of using the house view." + `Load price history` button.
  - `REMAINING GLIDE PATH` — "The recommended de-risking schedule — switch to Custom on the goal to draw your own."
    - Chart: stacked step-area, x = 2026, 2037…2045; left axis 0–100% (Equity teal, Alternates yellow, Debt blue); right axis 0–14% with `Expected return` solid white step line and `Volatility` red dashed step line.
    - ⚖️ note: "Today this goal holds **43%** equity; the path asks for **70%**. The projection assumes you follow the path, so it is more aggressive than what you actually hold — the Rebalance tab shows the trades that close the 27-point gap."
    - Table `HOLDS FROM → UNTIL` · `YEARS LEFT` · `EQUITY` · `DEBT` · `ALTERNATES` · `EXPECTED RETURN` · `VOLATILITY`:
      - Today → 28 Dec 2036 · 19.0 · 70% · 30% · 0% · 10.5% · 12.8%
      - 28 Dec 2036 → 2037 · 9 · 63/37/0 · 10.2% · 11.7%
      - → 2038 · 8 · 56/44/0 · 9.8% · 10.5%
      - → 2039 · 7 · 49/51/0 · 9.4% · 9.3%
      - → 2040 · 6 · 42/58/0 · 9.1% · 8.2%
      - → 2041 · 5 · 35/65/0 · 8.8% · 7.2%
      - → 2042 · 4 · 28/72/0 · 8.4% · 6.2%
      - → 2043 · 3 · 21/79/0 · 8.1% · 5.3%
      - → 2044 · 2 · 14/86/0 · 7.7% · 4.6%
      - → 2045 · 1 · 7/93/0 · 7.3% · 4.1%
      - 28 Dec 2045 — the money is spent · Target date · 0/100/0 · 7.0% · 4.0%
  - `STRESS IT IN THE GOAL PLANNER` — "The Planner opens in a new tab, pre-filled with the figures below, for Monte Carlo, tax drag and rebalancing what-ifs." Handoff table: `Starting corpus` ₹51,15,691 ("Today's market value, not the ₹39,59,200 paid in — that is the money actually compounding from here.") · `Monthly SIP` ₹17,200 ("The SIP actually running, detected from this goal's transactions.") · `Asset mix` 43% / 0% / 57% ("Equity / gold / debt, as the Planner's three assets.") · `Blended return` 9.5% ("The Planner scales its own equity/gold/debt returns so that, at the mix above, they blend to this.") · `Volatility` — ("Not measured — needs daily price history. The Planner keeps its own house view.") · `Glide path` 12 stops ("Your de-risking plan travels with it, so the Planner starts from your schedule rather than its own default."). Privacy line: "Sent: this goal's totals, its mix, its target and its glide path — not the what-ifs typed above. No holdings — no fund names, folio numbers or ISINs. It travels in the link's #fragment, which browsers never send to any server, and the Planner clears it from the address bar once read."
  - Footer: `Close` · `Stress it in Goal Planner →` (teal).
- **New goal** modal (subtitle "Targets, glide path and allocations here are planning inputs — nothing is invested for you."), two-column form:
  - `Goal name` (placeholder "e.g. Child's college fund") · `Icon` emoji dropdown (default 🎯).
  - `Type` select: Retirement / Child's education / Home purchase / Travel / Emergency fund / Custom (default Custom) · `Status` select: Active / Paused / Achieved.
  - `Target amount (₹)` (default 1000000, words helper "Ten lakh rupees") · `Target date` date picker (default 28-12-2036, i.e. 10 years out).
  - Segmented toggle `That's the cost in today's money` (default) | `That's the amount I'll need on the date`.
  - `Goal inflation` presets: General / lifestyle — 6%, Children's education — 9%, Marriage — 7.5%, International vacation — 7%, House / real estate — 7%, Vehicle — 5.5%, Medical / healthcare — 11%, Custom · `Rate (% a year)` (6). Helper: "Roughly headline CPI. Inflating **₹10,00,000** at **6%** for 10.0 years means you'll actually need **₹17,90,991** on 2036-12-28. Progress and the shortfall are measured against that."
  - `Monthly SIP already committed (₹)` (0, "Zero rupees", "Counted toward the goal's projection.") · `Annual SIP step-up (%)` (0, "Raise the instalment every 12 months. 10% roughly tracks a salary increment.").
  - `Rebalance when drift exceeds` (5) "Percentage points of equity drift."
  - `STARTING ALLOCATION` — "Where the goal begins, before the glide path starts de-risking it." Sliders `Equity 70%` and `Alternate (gold, property…) 0%`; "Debt takes the remainder: **30%**."
  - `GLIDE PATH` — "How the mix de-risks as the target date approaches. Alternates hold flat — they're a diversifier, not a de-risking lever — while equity and debt trade places inside the rest." Segmented `Recommended` | `Custom`. Copy: "Derived from the goal's 10-year horizon and its 70% starting equity. The path **holds that mix** until the goal is ten years away, then reduces equity a step each year to **nothing** on the target date — the money is meant to be spent, and a drawdown you can't wait out is the only risk left. This is a convention, not a standard — switch to Custom if you disagree with it." Table `YEARS OUT` · `EQUITY %` (input) · `ALTERNATE %` (input) · `DEBT %` (computed): 10+ 70/0/30, 9+ 63/0/37, 8+ 56/0/44, 7+ 49/0/51, 6+ 42/0/58, 5+ 35/0/65, 4+ 28/0/72, 3+ 21/0/79, 2+ 14/0/86, 1+ 7/0/93, At the goal 0/0/100. Footnote: "At the goal date this path lands on **0% equity**, 100% debt, 0% alternates (equity is 0% of the equity+debt sleeve)."
  - `WHAT THIS GOAL NEEDS` — `RECOMMENDED SIP` ₹9,650/mo; "A flat **₹9,650/mo** for 10.0 years. Adding a 10% annual step-up would cut the opening instalment."; "Assumes the glide path you defined, so the expected return **falls** from 10.5% today to 7.0% at the target date — averaging 9.1%. House assumptions, not forecasts."; "Recomputed as you change the target, the date, the starting mix or the glide path — every one of them moves this number. For a full plan, with a range of outcomes rather than a single line, use the free Goal Planner."
  - Footer `Cancel` · `Create goal`.
- `AFTER TAX ⓘ` tile has a tooltip (content not captured).

**Notable rules / domain logic**
- Fractional mapping: a holding can be split across goals by %; each goal's cap = 100% − what other goals already claim; fully-committed holdings are hidden by default in the mapper.
- Target can be entered in today's money and inflated to the target date at a per-goal rate (presets by goal type); progress % and shortfall are measured against the inflated figure.
- Two SIP figures coexist: `MONTHLY SIP` tile = running SIP detected from the goal's transactions (₹17.2 K); the committed/planned SIP from goal settings (₹45,000) drives the on-track verdict and appears as the `Planned` chip.
- On-track line = deterministic projection of today's value + planned SIP with step-up at the goal's blended return, holding today's mix constant; the Recommended SIP instead follows the glide path's declining return. "The glide path is the plan and the line above is the sanity check."
- Shortfall remedy is expressed both as extra ₹/mo and as extra years, with the caveat that more years also inflate the cost.
- Return needed = pre-tax flat XIRR that turns today's value plus all future (stepped-up) SIPs into the target; toggle to exclude future SIPs.
- Blended return = mix-weighted house expected return; hybrids are decomposed ("hybrid split applied") when computing the equity/debt/alt mix.
- Realised XIRR only covers holdings with a cashflow history (funds, shares, EPF/PPF/NPS with statements); the count covered is shown ("6 of 7 holdings").
- Recommended glide path: hold the starting mix until 10 years out, then step equity down linearly each year to 0% on the target date; alternates stay flat; debt takes the remainder. Equity drift tolerance default 5 points; rebalancing trades appear in the Rebalance tab.
- House assumptions implied by the table: 70/30 → 10.5% return / 12.8% vol; 100% debt → 7.0% / 4.0% (consistent with roughly equity 12% return, debt 7%; vol combining non-linearly).
- Monte Carlo: 1,000 simulated paths, monthly steps, each month priced on that point's glide-path mix (return and volatility both step down), SIPs at month-end; reports median, 1-in-10 weak/strong, probability of hitting target, and the SIP needed for 50% and 75% odds.
- Volatility defaults to the house view until daily price history is loaded, which then draws the goal's actual history and measures its own volatility.
- Goal-scoped buckets (e.g. Equity sleeve / Debt sleeve) are separate from the portfolio-wide Buckets tab.
- Goal Planner handoff carries only aggregates (corpus, SIP, mix, blended return, glide path), never holdings, via URL fragment.
- Phase label on the pop-out ("Growth phase. Stay aggressive in equity for maximum compounding.") implies phase classification by years left.

**Mobile (390px)**
- Sidebar collapses to a hamburger; top bar wraps to two rows (Sample data chip, eye, theme, apps icon; then Log in and the Nominal | Real toggle). Goal cards stack in a single column; the action row wraps onto three lines (Pop-out / Map holdings; Goal analysis + icon buttons); stat tiles reflow two per row; verdict boxes and cross-sell cards go full width. Nothing is hidden, only reflowed.

### Open questions from the capture
- b2-bucket-expanded.png/.txt are identical to the collapsed Buckets page, so the content of an expanded bucket row (per-holding list and its columns, incl. the 'est.' labelling) was not captured.
- The chart selector in Goal analysis reads 'Chart | Return scenarios | Volatility range' — 'Chart' appears to be a label, giving two modes, not three; the 'Volatility range' view itself was not captured.
- Meaning of the 📓 and ⇢ icon buttons on each goal card (notes? move/transfer?) is not shown in any capture; neither is the Edit-goal form, the AFTER TAX tooltip, or what 'Group this goal →' opens.
- In Goal analysis the chip 'Your funds' 10.9%' differs from the card's 9.5% blended return; what 10.9% is derived from is not explained in the capture.
- The Manage buckets modal has no description field, yet rows on the page show descriptions ('Boring on purpose.') — unclear where that is edited (possibly sample-only).
- The glide-path table in g1.png is cut off after the 4-years-left row; the remaining rows and the 'Stress it in the Goal Planner' section are taken from the innerText dump only.
- The implied house assumptions (equity ~12%/18% vol, debt 7%/4% vol) are inferred from the table, not stated in the copy.
