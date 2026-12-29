## Active SIPs
**Purpose** – Shows the recurring monthly instalments the app has detected (or the user has set) across the portfolio, where that money really goes in equity/debt terms, and which goals it funds. Framed as "a record, not a recommendation".

**Layout** (top to bottom)
- **Stat tile row** (5 tiles)
  - MONTHLY SIP – ₹51,000; sub "6 active SIPs"
  - A YEAR – ₹6.12 L; sub "At today's instalment, no step-up" (= monthly × 12)
  - BUYING EQUITY – 87%; sub "₹44,250/mo effective" (effective equity share after hybrid decomposition)
  - MANUAL BUYS – "—"; sub "None in the last 3 months — every purchase was a SIP"
  - NOT EARMARKED – ₹10,500 (rendered in red/alert colour); sub "Per month, funding no goal"
- **WHERE THE MONTHLY INSTALMENT REALLY GOES** card
  - Subtitle: "Effective, not nominal: each fund's SIP is decomposed into the equity and debt it actually holds. A balanced-advantage SIP counts 55% equity, and an arbitrage SIP counts as debt."
  - Chart: single horizontal stacked bar (100% width), segments Equity (teal/green) / Debt (blue) / Alternate (yellow).
  - Legend below bar with dot + label + %, and ₹/mo under each: Equity 86.8% ₹44,250 · Debt 13.2% ₹6,750 · Alternate 0.0% ₹0.
- **Warning callout** (amber border, ⚠️): "₹10,500/mo of your SIPs isn't mapped to any goal. That money is compounding, but nothing is counting on it — map those holdings on the Goals tab and the rebalance and glide-path screens will start including them."
- **ACTIVE SIPS** card
  - Subtitle: "Detected from purchases in the last 100 days. **Monthly** is the instalment that *repeats* — the SIP you set up. A one-off buy you made because the market dipped is a decision, not a commitment, so it is counted separately rather than averaged into this column. Wrong amount or date, or a SIP that stopped? Use ✎ on its row — what you set is locked and the statement can't change it."
  - Button (top right, teal, lock icon): "🔒 Sign in to add a SIP" (sample mode; implies an "Add a SIP" action when signed in).
  - Table columns (all sortable, caret per header; MONTHLY shown active, sorted descending):
    - FUND – bold scheme name, second line "Folio NNNN"
    - CATEGORY – two lines: sub-category (Balanced Advantage, Flexi Cap, Index/ETF, Small Cap, International, ELSS) over asset class (Hybrid, Equity, International)
    - MONTHLY – bold amount, second line "on the 28th" (SIP day of month)
    - LAST INSTALMENT – date; "3 instalments" (count observed in detection window); "next 28 Dec 2026" (projected next date)
    - EQUITY – effective equity ₹ of the instalment
    - DEBT – effective debt ₹ or "—"
    - FUNDS WHICH GOAL – goal chips with emoji and %, e.g. "🏠 House Down Payment 70% · 30% unassigned", "🌏 Retirement 60% 🎓 Child's Education 40%", or plain text "Nothing"
    - Trailing per-row actions: 🔒 (locked in sample; stands in for ✎ edit) and a "…" overflow button (visible in the screenshot; it does not appear in the text dump)
  - Rows in sample: HDFC Balanced Advantage ₹15,000 (₹8,250 eq / ₹6,750 debt); Parag Parikh Flexi Cap ₹12,000; ICICI Nifty 50 Index ₹8,000; SBI Small Cap ₹6,000; Motilal Nasdaq 100 FoF ₹6,000 (goal: Nothing); Mirae ELSS ₹4,000.
  - Total row: ₹51,000 · equity ₹44,250 · debt ₹6,750.
  - Footnote: "These are the schemes your own statement shows are already running, and the ones you set yourself. Listing them is a record, not a recommendation — this app never suggests a fund to buy or sell."
- **Two-column bottom row**
  - **BY CATEGORY** card – subtitle "Nominal categories, before hybrids are decomposed." List rows "Category · NN%" left, "₹X/mo" right: Balanced Advantage 29% ₹15,000; Flexi Cap 24% ₹12,000; Index/ETF 16% ₹8,000; Small Cap 12% ₹6,000; International 12% ₹6,000; ELSS 8% ₹4,000.
  - **BY GOAL** card – subtitle "A fund split across two goals contributes each goal its own percentage." Rows: 🌏 Retirement 34% ₹17,200; 🎓 Child's Education 25% ₹12,800; 🏠 House Down Payment 21% ₹10,500; Not earmarked 21% ₹10,500.

**Interactions**
- Column headers sort (caret indicators; MONTHLY default descending).
- Per-row ✎ edit (copy says it lets you fix amount/date or mark a SIP stopped; user-set values are "locked" against statement re-imports). In sample mode the icon is a 🔒 and the "…" menu is present but not expandable from the dump.
- "Sign in to add a SIP" gate → sign-in; signed-in users get a manual "Add a SIP" flow (fields not visible in sources).
- Goal chips are display-only here; copy points to the Goals tab to map holdings.
- No date/other filters on this tab.

**Notable rules / domain logic**
- SIP detection: a scheme is an active SIP if it has repeating purchases in the last 100 days; "3 instalments" is the count in that window; next date = last date + 1 month on the same day.
- Monthly = the repeating instalment; one-off lump-sum buys are excluded from the monthly column and surfaced separately as "Manual buys" (window: last 3 months).
- User-edited SIP amount/date/stopped status is locked; subsequent statement imports cannot overwrite it.
- Effective allocation decomposes hybrids: balanced advantage = 55% equity / 45% debt (₹15,000 → ₹8,250 / ₹6,750); arbitrage = 100% debt; International counts as equity (Nasdaq FoF ₹6,000 fully in equity). "Alternate" is a third bucket (₹0 in sample).
- "Buying equity %" = effective equity ÷ total monthly SIP (44,250/51,000 = 86.8%, shown rounded as 87% in the tile, one decimal in the legend).
- "A year" = monthly × 12 with no step-up assumption.
- By-category uses nominal (pre-decomposition) categories; by-goal uses the per-fund goal split percentages (e.g. Parag Parikh 60/40 → ₹7,200 to Retirement, ₹4,800 to Child's Education). Portions with no goal ("30% unassigned", "Nothing") sum to "Not earmarked", which drives both the red tile and the warning callout.
- Explicit no-advice stance: lists running schemes only, never suggests a fund.

**Mobile** (390px)
- Stat tiles reflow to a 2-column grid (fifth tile "Not earmarked" alone on a third row); the allocation bar, warning and By Category / By Goal cards stack full-width.
- The Active SIPs table keeps its desktop columns and scrolls horizontally inside the card (only FUND and part of CATEGORY visible); the long subtitle wraps in a narrow column beside the "Sign in to add a SIP" button.

## Transactions
**Purpose** – A single ledger of "every purchase and redemption from your imports and hand entries, newest first", with totals for invested / redeemed / net, and the place to edit or delete individual rows so that holdings recompute.

**Layout** (top to bottom)
- **Stat tile row** (4 tiles)
  - TRANSACTIONS – 319; sub "all time"
  - INVESTED – ₹35,44,000; sub "Buys, SIPs & switch-ins"
  - REDEEMED – ₹0; sub "Sells & switch-outs"
  - NET INVESTED – ₹35,44,000 (green); sub "Invested − redeemed"
- **ALL TRANSACTIONS** card
  - Subtitle: "Every purchase and redemption from your imports and hand entries, newest first. Edit or delete a row and the holding's units, cost and XIRR are recomputed from what remains."
  - Filter bar (single row on desktop):
    - FROM – date input (dd-mm-yyyy, native date picker)
    - TO – date input (dd-mm-yyyy)
    - HOLDINGS – select: All holdings / Mutual Funds (SoA) / DEMAT / Other investments
    - DIRECTION – select: Buys & sells / Buys only / Sells only
    - Right-aligned quick-range chips: "FY 2026-27", "FY 2025-26" (Indian financial-year presets for the FROM/TO range)
  - Table columns (sortable carets; DATE active, descending):
    - DATE – e.g. "28 Nov 2026"
    - HOLDING – bold name, second line "Category · Source" where source ∈ {CAS, Zerodha, Manual} and category ∈ {Balanced Advantage, Index/ETF, ELSS, International, Flexi Cap, Small Cap, Short Term, Long Term, Arbitrage, Stocks, InvIT, Gold, Debt, Hybrid}
    - TYPE – pill badge: "SIP" (green outline), "Purchase", "Contribution" (grey outline), "Interest"
    - UNITS – e.g. 28.90; "—" for non-unitised entries
    - PRICE – ₹ per unit, rounded to whole rupees; "—" for non-unitised
    - VALUE – ₹ amount
  - Footer row: "319 shown" left; "Net ₹35,44,000" right.
  - Footnote: "Value is units × price for each trade. "Net invested" is what you put in less what you took out over the shown period — it is not a gain; your return is on the Holdings tab and the tax on Capital Gains."
- Sample ledger covers Apr 2020 – Dec 2026: monthly SIPs on the 28th (6 MF schemes via CAS), NPS Tier-I contributions on the 28th and EPF on the 15th (Manual, no units/price), PPF ₹90,000 contribution every 10 Apr plus a PPF "Interest" row every 31 Mar, and lump-sum "Purchase" rows for stocks/ETF/SGB/InvIT (Zerodha) and debt/arbitrage/liquid funds (CAS).

**Interactions**
- Date range via FROM/TO pickers; FY chips set the range to a financial year; HOLDINGS and DIRECTION selects filter the list; the "N shown" footer and the Net figure follow the filtered set ("over the shown period").
- Column sort on every header (DATE default newest first).
- Per-row edit/delete (described in the subtitle; the row controls themselves are not visible in the sample dump – likely hidden in sample/read-only mode). Editing or deleting triggers recomputation of units, cost and XIRR for that holding.
- No add-transaction button on this tab in the sample; hand entries come from Holdings/Import.

**Notable rules / domain logic**
- Direction semantics: Invested = buys + SIPs + switch-ins; Redeemed = sells + switch-outs; Net invested = invested − redeemed, explicitly "not a gain".
- Value = units × price per trade; price shown rounded to the rupee while units keep 2 decimals.
- Transaction types observed: SIP, Purchase (lump sum), Contribution (manual retirement/provident entries with no units or price), Interest (PPF annual credit). Sells/switches exist as types per the copy but none in the sample.
- Source provenance is carried per row (CAS for MF statement imports, broker name e.g. Zerodha for demat, Manual for hand entries) and feeds the HOLDINGS filter buckets (MF (SoA) / DEMAT / Other).
- Totals arithmetic in the sample: SIP rows sum to ₹17,34,000 and Purchase rows to ₹18,10,000, i.e. exactly the ₹35,44,000 "Invested"; the 112 Contribution rows (₹18,00,000) and 6 Interest rows (₹1,49,989) are counted in the 319 transaction count but not in Invested/Net. So "Invested" appears to mean market trades only, excluding manual EPF/NPS/PPF contributions and interest credits (inferred from the numbers, not stated in copy).
- The ledger is the source of truth: holdings' units, cost and XIRR are derived from remaining rows, not stored independently.

**Mobile** (390px)
- Stat tiles become a 2×2 grid; filters stack vertically (FROM/TO side by side, then HOLDINGS, DIRECTION, then the FY chips in a row).
- The table keeps desktop columns and scrolls horizontally inside the card; only DATE and a clipped HOLDING column are visible without scrolling.

### Open questions from the capture
- Transactions desktop and mobile screenshots show only ~30 rows (down to Aug/Jul 2026) before the footnote, while the text dump lists all 319 and the footer says '319 shown' — the table is most likely a fixed-height scrollable container, but it could instead be a capture truncation; could not confirm from the sources.
- Active SIPs row actions: the ✎ edit control the copy refers to appears as a 🔒 in sample mode and there is an unlabeled '…' menu per row; its menu items (e.g. mark stopped, change date, delete) are not visible in the sources.
- Transactions per-row edit/delete controls mentioned in the subtitle are not visible in the sample dump (no action column); they presumably appear on hover or only when signed in.
- 'Invested' excluding Contribution and Interest rows is inferred from the arithmetic (SIP + Purchase = ₹35,44,000 exactly), not stated anywhere in the page copy.
- The 'Add a SIP' form fields (behind 'Sign in to add a SIP') and any SIP-row edit modal were not captured.
- Whether the 'Alternate' bucket in the allocation bar maps to gold/REIT/InvIT categories is not stated on this tab (₹0 in sample).

### The nine Purchase rows (from the text dump)

| Date | Holding | Units | Price | Value |
|---|---|---|---|---|
| 28 Mar 2026 | Nippon India Liquid Fund | 46.22 | ₹5,842 | ₹2,70,000 |
| 28 Oct 2025 | Axis Arbitrage Fund | 8,686.21 | ₹18 | ₹1,60,000 |
| 28 Sept 2025 | HDFC Bank Ltd | 100.33 | ₹1,495 | ₹1,50,000 |
| 28 Jun 2025 | India Grid Trust | 1,200.00 | ₹150 | ₹1,80,000 |
| 28 Jun 2025 | Reliance Industries Ltd | 118.64 | ₹1,180 | ₹1,40,000 |
| 28 Apr 2025 | Kotak Gilt Fund | 2,278.89 | ₹92 | ₹2,10,000 |
| 28 Feb 2025 | Nippon India ETF Gold BeES | 3,616.64 | ₹55 | ₹2,00,000 |
| 28 Oct 2024 | Nippon India ETF Nifty 50 BeES | 915.75 | ₹218 | ₹2,00,000 |
| 28 Jun 2024 | Sovereign Gold Bond 2.5% Mar 2028 | 48.00 | ₹6,250 | ₹3,00,000 |

Contribution rows: EPF ₹18,000 on the 15th of each month, NPS ₹6,000 on the 28th. The FY 2025-26 quick-filter state is captured as states/t1-transactions-fy-2025-26.png.
