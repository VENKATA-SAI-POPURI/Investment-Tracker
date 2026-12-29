## Import

**Purpose** – The single entry point for getting a portfolio into the app: drop a CAS, NPS, EPF, broker-holdings or tradebook file, add a holding by hand, restore a backup, or load the sample portfolio. Signed out (as captured), every import action is replaced by a "Sign in to import" button; the page's framing is "Importing needs an account — and it's free. Not to charge you: to encrypt you."

**Layout** (top to bottom, after the shared chrome and the sample-data notice)

- **WHERE YOUR DATA LIVES** card — subtitle "Read this once."
  - One paragraph: "Statements are parsed inside this browser tab. No holding, folio number, PAN or transaction is ever uploaded — the only requests this app makes to a server are login and public market prices." Signed out, the portfolio sits in the browser's IndexedDB "as plain text, because you aren't signed in and there's no account key to derive one from. Sign in to encrypt it. Clearing your browser data deletes it. Export a backup if that would hurt."
- **Sign-in banner** (purple-tinted strip, lock icon, right-aligned primary button "Sign in to import")
  - Copy: "Importing needs an account — and it's free. Not to charge you: to encrypt you. A CAS, a broker file, a backup or a hand-typed holding is your real portfolio, and it only goes into the vault once there's a key to lock it with. That key is derived from your account and never leaves this browser. Signed out, all you get is the sample data below."
- **Two-column grid of import cards** (desktop: 2 × 2), each with an uppercase heading with an emoji icon, a one-line grey subtitle, body paragraphs, and a teal primary button with a lock icon reading "Sign in to import" (signed out).
  - **📄 CAS STATEMENT (CAMS / KFINTECH)** — subtitle "Every mutual fund you own, from one PDF. Free, with an account."
    - Accepts: detailed consolidated account statement PDF from CAMS or KFintech (both are inline links).
    - Copy: "Units, NAV, cost and the full transaction history are read out in this tab — nothing is uploaded — and per-folio XIRR is solved from the cashflows."
    - Rule copy: "Ask for the detailed statement, not the summary. The summary has no transactions, so it can give you a balance but never a return."
    - Rule copy: "Two more settings on the request form, and both change your XIRR. Set the period to Since inception — a CAS import replaces a fund's history rather than adding to it, so a one-year statement leaves you with one year of cashflows. And under Folio Listing, choose With zero balance folios: a fund you fully exited is otherwise left out of the PDF entirely, taking its redemption and the date it happened with it. Without that row nothing tells the app the fund was sold — it stays at its last known units, and both its own return and your portfolio return are solved as though you still held it."
    - Button: 🔐 Sign in to import.
  - **🏛️ NPS STATEMENT (NATIONAL PENSION SYSTEM)** — subtitle "Your Tier I / II pension pot — value, contributions and XIRR. Free, with an account."
    - Accepts: the Transaction Statement downloaded from the CRA.
    - Copy: "It lands in your other investments, next to EPF and PPF — with its contributions, its XIRR, and its equity/debt split across the E, C, G and A schemes folded into your allocation. The units it lists for each scheme are then valued at every day's published NAV on each price sync, so your NPS moves day to day like a fund, with a 1-day change. Read in this tab; nothing is uploaded."
    - Collapsible disclosure row (▸ caret): "How to download your NPS transaction statement".
    - Button: 🔐 Sign in to import.
  - **🏦 EPF PASSBOOK (PROVIDENT FUND)** — subtitle "Your EPF corpus — balance, contributions and return. Free, with an account."
    - Accepts: member passbook PDF from the EPFO member portal (inline link) or the UMANG app.
    - Copy: lands in other investments next to PPF and NPS, "with the balance and contributions the passbook reports, folded into your allocation as debt."
    - Rule copy: "Each passbook covers one financial year. Import more than one and the contributions accumulate; the value always reflects the most recent year. The pension (EPS) balance is shown separately — it's a defined-benefit pension, not a withdrawable lump sum, so it isn't counted in the value."
    - Button: 🔐 Sign in to import.
  - **🏛️ BROKER HOLDINGS** — subtitle "Stocks, ETFs, bonds and SGBs from a .csv, .xlsx or .pdf export — Indian or US. Bond holding statements from Wint Wealth and GoldenPi are read too, with their real cost basis and the interest paid. Free, with an account."
    - Segmented toggle: **🇮🇳 Indian broker** (selected) | **🇺🇸 US broker**.
    - Supported-broker strip (Indian tab): Zerodha · Groww · Upstox · Kotak · HDFC · Fyers · IIFL · Angel One · 5Paisa · Wint Wealth · GoldenPi. (US list not captured — toggle was not switched.)
    - Rule copy: "Export the holdings report — not the tradebook. Pledged and free quantities are reconstructed, and holdings are keyed by BROKER:ISIN so re-importing updates rather than duplicates. Mutual funds and ETFs (any ISIN starting INF) are left for your CAS, which carries their transactions. You'll see exactly what changes before anything is written."
    - Rule copy: "A holdings export carries no cashflows, so demat XIRR reads '—'. That's honest: nobody can compute a return from a snapshot."
    - Small-print note: "Importing a family member's demat account? Add them from a CAS import first, or on the Holdings tab — a statement filed under the wrong person will offer to delete their holdings next time."
    - Buttons: 🔐 Sign in to import · ⬇️ Excel template.
    - Small print under buttons: "Broker not recognised, or the file won't read? Download the template, paste your holdings into its Holdings sheet, and import that. It uses the plainest header the importer knows, so it always reads."
- **📒 TRADE BOOK (BUY/SELL HISTORY)** — full-width card; subtitle "Every trade from a broker's tradebook, turned into transactions — so XIRR is solved and capital gains are computed FIFO. Free, with an account."
  - Accepts directly: Zerodha, Kotak Neo, ICICI Direct tradebooks; Vested and INDmoney US order books ("import in dollars — each trade converted at the exchange rate on its own date"). "For any other broker, use the template below."
  - Partial support: "Angel One, HDFC Securities and Fyers are read too, but their tradebooks print the company name and no ISIN — and a name alone can't be matched to a security safely. Import the file anyway: the preview hands your trades back as a spreadsheet with only the ISIN column left to fill in."
  - Bonds: "Wint Wealth's Master Report imports here too — every purchase, sale, coupon and principal repayment. Most Wint bonds repay their face value in instalments rather than at maturity, so this is the file that closes out a bond that has fully repaid; the holdings export alone would leave it in your portfolio. Coupons land in the income ledger with their dates and TDS."
  - Rule copy: "A tradebook is a period export. If it doesn't reach back to your first purchase of a stock, its net quantity and XIRR for that stock will be partial — a holdings statement is the one that sets your true current quantity."
  - Buttons: 🔐 Sign in to import · ➕ Add a single trade · ⬇️ Excel template.
  - Small print: "Broker not recognised? Download the template, paste your trades into its Trades sheet, and import that."
- **✍️ ADD IT YOURSELF** — full-width; subtitle "EPF, PPF, a fixed deposit, the flat, physical gold, crypto, RSUs — and any fund or stock whose statement never arrived. Free, with an account."
  - Copy: "Add a holding by hand, then give it transactions and its XIRR is solved from the cashflows just like an imported one. No statement needed, and no subscription."
  - Button: Sign in to add a holding.
- **💾 BACKUP & EXPORT** — full-width; subtitle "Restore from the desktop app, carry an encrypted vault file between devices, or take your portfolio elsewhere."
  - Copy: "A backup — and a vault file — holds an entire real portfolio, so it only loads into the encrypted vault, and the key for that comes from your account. A vault file can't even be read without it. Free, but not anonymous."
  - Button: Sign in to import or export.
- **🧪 TRY IT WITH SAMPLE DATA** — full-width; subtitle "A made-up portfolio, so you can see every feature before importing anything real."
  - Copy: "Eighteen holdings across mutual funds, demat stocks, gold, a sovereign gold bond, EPF, PPF, NPS, an FD, RSUs, crypto and property — three goals, and real transaction histories, so the XIRR and SIP numbers you see are genuinely solved rather than made up. It lives in an unencrypted local store, because there's no key to encrypt it with and nothing here is yours to protect. Sign in and it is discarded, not carried over."
  - Buttons: Load sample portfolio (primary teal) · Clear everything (secondary outline).

**Interactions**
- Signed out, every card's primary action is a "Sign in to …" button (lock icon on the statement/broker cards); no drop zone or file picker is rendered. Signed in, the copy implies drag-and-drop ("drop the PDF here", "drop it here") and a pre-write preview ("You'll see exactly what changes before anything is written"; the tradebook preview can hand back a spreadsheet with an empty ISIN column).
- Broker Holdings card: segmented Indian/US broker toggle switches the supported-broker list (US list not captured).
- NPS card: "How to download your NPS transaction statement" is a collapsible disclosure. The captured "nps-help" state screenshot is visually identical to the base page (only the privacy-eye icon differs), so its expanded content was not captured.
- "Excel template" buttons on Broker Holdings and Trade Book download an .xlsx with a "Holdings" sheet / "Trades" sheet respectively.
- "Add a single trade" opens a manual trade entry (contents not captured; sign-in presumably required).
- "Load sample portfolio" / "Clear everything" act on the unencrypted local sample store.
- Inline links: CAMS, KFintech, EPFO member portal.

**Notable rules / domain logic**
- Everything is parsed client-side; the only server calls are login and public market prices. Signed-out storage is plain-text IndexedDB; signing in derives an encryption key from the account that never leaves the browser. Import of real data is gated on sign-in solely so the vault can be encrypted; it is free, but the planning tabs need a subscription on real data.
- CAS: must be the detailed (not summary) statement; period must be "Since inception" because a CAS import replaces a fund's history rather than merging; "With zero balance folios" must be selected or fully-exited funds vanish from the PDF and remain in the portfolio at last-known units, distorting both fund and portfolio XIRR. XIRR is solved per folio from cashflows.
- NPS: Tier I/II from the CRA transaction statement; filed under "other investments" alongside EPF/PPF; contributions and XIRR recorded; E/C/G/A scheme units are split into equity/debt for allocation; scheme units are revalued at each day's published NAV on price sync, giving a 1-day change like a fund.
- EPF: filed as debt in allocation; one passbook = one financial year; multiple passbooks accumulate contributions while value is taken from the latest year; EPS pension balance shown separately and excluded from value.
- Broker holdings: use the holdings report, not the tradebook; pledged and free quantities reconstructed; holdings keyed BROKER:ISIN so re-import upserts rather than duplicates; any ISIN starting "INF" (MF/ETF) is skipped in favour of the CAS; a change preview precedes any write; demat XIRR shows "—" because a snapshot has no cashflows; Wint Wealth and GoldenPi bond statements carry real cost basis and interest paid; family members must exist (via CAS import or Holdings tab) before importing their demat file, otherwise a mis-filed statement will later offer to delete their holdings.
- Tradebook: trades become transactions, enabling XIRR and FIFO capital gains; US order books (Vested, INDmoney) are converted from USD at the exchange rate on each trade's own date; name-only tradebooks (Angel One, HDFC Securities, Fyers) are not matched by name — the preview returns a spreadsheet for the user to fill the ISIN column; Wint Wealth Master Report imports purchases, sales, coupons and principal repayments, closes out instalment-repaid bonds, and posts coupons with dates and TDS to the income ledger; a tradebook is a period export, so quantity/XIRR are partial if it predates the first buy — the holdings statement is authoritative for current quantity.
- Manual holdings (EPF, PPF, FD, property, physical gold, crypto, RSUs, or any fund/stock) get XIRR solved from user-entered transactions; no subscription needed.
- Backup/vault files only load into the encrypted vault; a vault file is unreadable without the account key.
- Sample portfolio: 18 holdings (MF, demat stocks, gold, SGB, EPF, PPF, NPS, FD, RSUs, crypto, property), 3 goals, real transaction histories so XIRR/SIP figures are genuinely solved; stored unencrypted; discarded (not migrated) on sign-in.

**Mobile**
- At 390px the 2×2 grid collapses to a single stacked column in the same order (data-lives card, sign-in banner with its button below the text, CAS, NPS, EPF, Broker Holdings, Trade Book, Add it yourself, Backup & Export, Sample data). The Indian/US broker segmented toggle stays side by side.
- Button rows wrap: on Trade Book, "Sign in to import" sits on its own row with "Add a single trade" and "Excel template" beneath; on Broker Holdings, "Sign in to import" and "Excel template" remain on one row. Top bar becomes a hamburger plus the Sample data chip and icons, with "Log in" dropping to a second row.

### Open questions from the capture
- The states/p1-import-nps-help capture is visually identical to the base Import page (only the privacy-eye icon shows as 🙈, and the innerText dump ends with a stray '-12%'); the 'How to download your NPS transaction statement' disclosure was not expanded, so its contents are unknown.
- The 'US broker' tab of the Broker Holdings card was not captured, so the list of supported US brokers (beyond Vested/INDmoney mentioned under Trade Book) is unknown.
- All imports were captured signed out; the actual drop zones, file pickers, change-preview tables and the 'Add a single trade' form are not in the sources.
