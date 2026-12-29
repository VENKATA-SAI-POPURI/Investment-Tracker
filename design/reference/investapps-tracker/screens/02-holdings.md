## Holdings

**Purpose** – The full list of everything you own, one row per holding, with invested vs current value, gain, XIRR and the goal/bucket each holding is mapped to. It is also where the housekeeping tools live: corporate-action/dividend review and duplicate detection across imported statements.

**Layout** (page content only, top to bottom; all inside one card)

- **Sub-tab row + tools** (single toolbar line)
  - Segmented sub-tabs (pill group, active = teal fill): `All investments` · `Mutual funds` · `Demat` · `Other investments`.
  - Search input, placeholder "Search fund, folio, ISIN...".
  - Static text "Prices as of **today**".
  - Button `🔀 Corporate actions` (grey).
  - Button `🧬 Duplicates` (grey).
  - Second line: teal button `🔐 Sign in to add` (sample mode; adding a holding is sign-in gated).
- **Five filter dropdowns** (labels above native `<select>`s; every option shows a count in parentheses, recomputed for the active sub-tab; options with `(0)` are still listed)
  - `Category` – All, Real Estate (3), Debt (6), Equity (7), International (2), Hybrid (2), Gold/Silver (2), Crypto (1).
  - `Sub-category` – All, Real estate, EPF, International equity, PPF, Balanced Advantage, Gold (2), Flexi Cap, Index/ETF (2), NPS, Stocks (2), Fixed deposits, Short Term, Crypto, Long Term, International, REITs / InvITs, Small Cap, InvIT, Arbitrage, ELSS (each (1) unless noted).
  - `Fund house` – All, Nippon India (3), HDFC, Parag Parikh (PPFAS), Kotak Mahindra, Motilal Oswal, ICICI Prudential, SBI, Axis, Mirae Asset. Covers MFs *and* ETFs (Nippon's 3 = Liquid fund + GOLDBEES + NIFTYBEES). This dropdown is **removed** on the Other investments sub-tab (4 filters only).
  - `Held at` – All, Not recorded (1), CAS — mutual funds (9), EPFO (1), Zerodha (7), Morgan Stanley (1), SBI (1), SBI Pension Funds (1), HDFC Bank (1), CoinDCX (1). "Held at" is the source/custodian: CAS import for MFs, broker for demat, institution for manual entries, "Not recorded" for the apartment.
  - `Goal` – All, Not mapped to any goal (11), Partly mapped (2), 🌏 Retirement (7), 🎓 Child's Education (2), 🏠 House Down Payment (4). Goals carry an emoji.
- **Summary line** (one line of text, amounts coloured)
  - "23 holdings · **₹1,52,01,329** current · ₹1,17,94,000 invested · +₹34,07,329 (+28.9%) · 1D +₹13,311 (+0.34%)".
  - Mutual funds tab: "9 holdings … (+18.5%) · 1D … (+0.18%)". Other investments tab: "8 holdings · ₹1,08,40,166 current · ₹82,50,000 invested · +₹25,90,166 (+31.4%)" — **the 1D segment is omitted** when no holding in the view has a daily price.
- **Holdings table**
  - Columns: `NAME ▾` · `CATEGORY ▾` · `GOALS` (not sortable) · `UNITS ▾` · `INVESTED ▾` · `CURRENT ▼` (default sort, descending) · `GAIN ▾` · `XIRR ▾` · unlabeled actions column.
  - No grouping, no pagination, no totals row (totals live in the summary line above). 23 rows on All.

**Row anatomy**

- **Name cell**
  - Line 1: holding name, bold, wraps to 2–3 lines (full scheme names such as "Parag Parikh Flexi Cap Fund - Direct Plan - Growth").
  - Line 2 (muted, small): source-specific sub-line.
    - Mutual fund: `Folio 55512345` (folio may contain a slash: `Folio 12345678/90`).
    - Demat: `Zerodha · SGBMAR28` (broker · ticker).
    - Manual/other: `EPF · EPFO`, `PPF · SBI`, `NPS · SBI Pension Funds`, `FD · HDFC Bank`, `Crypto · CoinDCX`, `REIT · Zerodha`, `International · Morgan Stanley` (type · institution); apartment shows just `RealEstate` (no institution).
    - Pledge annotation appended: `Zerodha · RELIANCE · 40.00 pledged` (pledged quantity on the sub-line, not a separate column).
- **Category cell**: small coloured dot + **sub-category** label (e.g. "Balanced …" truncated with ellipsis, "Flexi Cap", "Index/ETF", "Short Term", "Long Term", "Stocks"). Dot colour varies by sub-category (blue for Flexi Cap / Index/ETF / Arbitrage, purple for International / Balanced Advantage, orange for Gold, red for Long Term, pink for Small Cap, green for ELSS / InvIT / Short Term, grey for Debt / Real Estate / Hybrid / Crypto); the Stocks rows show no dot. Top-level category (Equity, Debt…) is only visible via the filter, not in the row.
- **Goals cell**: vertical stack of chips.
  - Goal chip(s): outlined teal pill, `🌏 Retirement 100%`, `🏠 House Down P…`, `🎓 Child's Educati…` (name truncated; percentage = share of this holding mapped to that goal). A holding can be split across goals: `🌏 Retirement 60%` + `🎓 Child's Education 40%`.
  - Free chip: grey pill `30% free` / `70% free` when goal percentages sum to <100% ("Partly mapped" filter).
  - Bucket chip: grey pill `🪣 Core` or `🪣 Growth`. Appears independently of goals (e.g. HDFC Bank Ltd is "unassigned" + 🪣 Core).
  - Muted text `unassigned` when no goal chip.
- **Units**: 2-decimal number (`1,480.36`, `48.00`, `1,200.00`); `—` for unit-less holdings (apartment, EPF, RSUs, PPF, NPS, FD, crypto, REIT).
- **Invested**: ₹ amount in Indian grouping.
- **Current**: bold ₹ amount; beneath it, for holdings with a daily price, a small line `1D +₹3,025 (+0.40%)` in green, or `1D −₹1,079 (−0.20%)` in red. Present on MFs, ETFs, stocks, InvIT; absent on SGB, EPF, PPF, NPS, FD, crypto, RSUs, REIT, apartment.
- **Gain**: absolute return % in green (all sample rows positive). Nippon Liquid Fund shows `+4.8%` with a muted sub-line `abs · 9 mo` — the only row annotated, marking the figure as an absolute (not annualised) return over a 9-month holding period.
- **XIRR**: annualised %, bold. `—` for apartment, RSUs, FD, crypto, REIT (no dated cash flows). EPF/PPF/NPS do have XIRR (8.2% / 7.1% / 10.8%).
- **Actions**: 3 or 4 small icon buttons right-aligned. Rows with XIRR show four: 🔒 · 🔒 · 🎯 (pink) · 🔒; rows without XIRR (apartment, RSUs, FD, crypto, REIT) show three: 🔒 · 🎯 · 🔒. The orange lock glyphs are the sample-mode "sign in to use" state of per-row actions; the pink target glyph is the goal-assignment action. The underlying action names are not exposed in the captures.

**Interactions**

- Sub-tabs filter the table and recompute every dropdown count and the summary line. Mutual funds = the 9 CAS funds (Held at shows only "CAS — mutual funds (9)"); Other investments = 8 manual entries (apartment, EPF, RSUs, PPF, NPS, FD, crypto, Embassy REIT). Note Embassy REIT is classed as Other despite "REIT · Zerodha" — it has no units and no daily price. Demat (not captured) is by elimination the 6 Zerodha instruments with units.
- Column headers sort; `CURRENT ▼` is the active default (descending). GOALS is not sortable.
- Privacy toggle (eye → 🙈 in the top bar) masks units as `••••` and all ₹ amounts as `₹ ••••` — in the summary line, Invested, Current and the 1D amount — while **percentages stay visible** (gain %, XIRR, 1D %, summary %).
- `🔀 Corporate actions` opens modal **"Corporate actions & dividends"**, subtitle "Nothing needs a decision."; body "Nothing outstanding. Everything the exchange records for your shares is already reflected in your book."; `×` and `Close`. (Empty state only; the non-empty form was not captured.)
- `🧬 Duplicates` opens modal **"Duplicate check"**, subtitle "Nothing to review"; explanatory paragraph: "Each pair below is the **same security, for the same person, brought in by two different statements** (for example your CAS and a broker's holdings file), where the units or the amount invested agree. Counted twice, it inflates your portfolio. A fund that is in both your CAS and a demat statement under the same ISIN is already kept once automatically — those never show here."; large ✅ with "No likely duplicates found."; `Close`.
- `🔐 Sign in to add` and the per-row lock buttons are gated in sample mode; no add/edit form was captured.
- Search box: free text over fund name, folio, ISIN (per placeholder).

**Notable rules / domain logic**

- Taxonomy is two-level: Category (Real Estate, Debt, Equity, International, Hybrid, Gold/Silver, Crypto) → Sub-category. Mappings visible in the sample: Arbitrage, Liquid (Short Term), Gilt (Long Term), EPF, PPF, FD → **Debt**; Balanced Advantage and NPS Tier-I (Aggressive) → **Hybrid**; Nasdaq 100 FoF and employer RSUs → **International**; SGB and Gold ETF → **Gold/Silver**; REIT, InvIT and the apartment → **Real Estate**; Flexi Cap, Index/ETF, Small Cap, ELSS, Stocks → **Equity**.
- Goal mapping is percentage-based per holding; a holding may be split across multiple goals; the unmapped remainder is shown as "N% free" and surfaced by the "Partly mapped" filter. Buckets (Core / Growth) are a separate, single-valued tag.
- 1D change is only computed where a daily price exists (MF NAV, listed ETF/stock/InvIT); SGBs, REIT and manual entries have none, and the summary's 1D figure is dropped entirely if no row in the view has one.
- XIRR is shown only where dated cash flows exist; lump-sum manual valuations (property, RSUs, FD, crypto, REIT) show only absolute gain. Gain for a short holding period is flagged "abs · N mo".
- Pledged quantity is tracked per demat holding and shown inline ("40.00 pledged").
- Duplicate rule (quoted above): same security + same person + two different statements + units or invested amount agree ⇒ candidate; CAS-vs-demat same-ISIN overlap is auto-deduplicated and never surfaced.
- Corporate actions/dividends are reconciled against "what the exchange records for your shares" versus "your book", with a decision queue when they differ.
- Prices are stamped "as of today" at the toolbar.

**Mobile** (390px)

- Top bar splits into two rows (hamburger, Sample data chip, eye, theme, grid icon / Log in, Nominal|Real). Sub-tabs wrap onto two lines; search goes full-width with "Prices as of today" beside it; Corporate actions and Duplicates sit side by side; Sign in to add below; the five filters stack full-width; the summary line wraps to two lines.
- The table keeps its desktop column set but only NAME and CATEGORY fit in the viewport — the card is clipped at the right edge (horizontal scroll is implied but not confirmable from the screenshot). Rows stay as name + sub-line + dot/sub-category.

### Open questions from the capture
- h1-holding-detail (.txt and .png) contains no detail modal or expanded row — it is byte-identical to the main Holdings dump, just scrolled. Whether clicking a row opens a detail view could not be verified from the sources.
- The per-row action buttons render as lock glyphs in sample mode; their real labels (edit / transactions / delete, etc.) are not exposed. Only the pink target glyph can be read as 'assign goal'. The 4th icon appears only on rows that have an XIRR.
- The Demat sub-tab was not captured; its membership (6 Zerodha instruments) is inferred by elimination.
- The exact rule that triggers the 'abs · N mo' annotation on Gain (only on the 9-month-old Liquid fund) is inferred, not stated in copy.
- Non-empty states of the Corporate actions and Duplicates modals were not captured, so their row/decision UI is unknown.
- The h2 privacy-masked text dump ends with a stray '₹0' line not visible in the screenshot — likely a hidden element.

### Filter counts on the sub-tabs (from the text dumps)

**Mutual funds sub-tab.** Category: All, Equity (4), Hybrid (1), Debt (3), International (1) — note the order differs from the All tab. Sub-category: Balanced Advantage, Flexi Cap, Short Term, Long Term, International, Index/ETF, Small Cap, Arbitrage, ELSS (each 1). Fund house: HDFC, Parag Parikh (PPFAS), Nippon India, Kotak Mahindra, Motilal Oswal, ICICI Prudential, SBI, Axis, Mirae Asset (each 1). Held at: CAS — mutual funds (9). Goal: Not mapped to any goal (4), Partly mapped (1), 🌏 Retirement (3), 🎓 Child's Education (2), 🏠 House Down Payment (1).

**Other investments sub-tab.** Category: Real Estate (2), Debt (3), International (1), Hybrid (1), Crypto (1). Sub-category: Real estate, EPF, International equity, PPF, NPS, Fixed deposits, Crypto, REITs / InvITs (each 1). Held at: Not recorded (1), EPFO (1), Morgan Stanley (1), SBI (1), SBI Pension Funds (1), HDFC Bank (1), CoinDCX (1), Zerodha (1). Goal: Not mapped to any goal (2), Partly mapped (0), 🌏 Retirement (4), 🎓 Child's Education (0), 🏠 House Down Payment (2).

**Demat sub-tab** was captured later as states/h6-holdings-demat.png (the 6 Zerodha instruments with units).

**Row click.** Clicking a holding name in sample mode did not open a detail view, so whether a detail drawer exists on real data is unverified.
