## Insurance

**Purpose** – "Every policy in the household in one place — what it covers, what it costs a year, and which premiums are coming due." The app frames policies as "protection, not investments: none of this is counted in your net worth or your returns."

**Layout** (top to bottom, after the shared chrome)
- **Header card "🛡️ INSURANCE"**
  - Subtitle: the purpose sentence above.
  - Primary button: **"＋ Add a policy"** (teal, filled).
  - Four stat tiles in a row:
    - **LIFE COVER** – summed life cover of active policies (sample: ₹1.50 Cr).
    - **HEALTH COVER** – summed health cover of active policies (sample: ₹10.00 L).
    - **PREMIUMS A YEAR** – annualised premium total across active policies (sample: ₹64.7 K = 32,000 + 14,200 + 18,500).
    - **ACTIVE POLICIES** – "3 of 3" (active count of total count).
  - Amount tiles render as "₹ ••••" under the privacy mask; the "3 of 3" count is not masked.
- **Card "PREMIUMS DUE IN THE NEXT 60 DAYS"**
  - One row per policy with a due date inside 60 days. Row content: policy name (bold, "Insurer · Plan"), second line "Type · policy number"; premium amount; "Due 21 Jan 2027 · 24 days" (date plus days-to-go, relative to today 28 Dec 2026); a **"Mark paid"** button on the right.
  - Sample shows one row: "Sample Health Insurance · Family Floater / Health — family floater · HF-778899 / ₹32,000 / Due 21 Jan 2027 · 24 days".
- **Card "ALL POLICIES"** – table with columns **POLICY | COVER | PREMIUM | A YEAR | NEXT DUE | STATUS | (Edit)**
  - POLICY cell: bold "Insurer · Plan name"; grey second line "Type · policy no. · covers <lives/asset>[ · nominee <name>]".
  - COVER: sum assured, Indian-format abbreviation (₹10.00 L, ₹6.50 L, ₹1.50 Cr).
  - PREMIUM: amount with the frequency on a second line ("Annual").
  - A YEAR: annualised premium (equals PREMIUM when frequency is Annual).
  - NEXT DUE: date (21 Jan 2027, 13 Mar 2027, 17 May 2027).
  - STATUS: "Active" in green; for the term plan a second grey line "to 28 Dec 2052" (policy end / cover-until date).
  - Last column: **"Edit"** link per row.
  - Sample rows: Health family floater (HF-778899, covers "You, spouse, 1 child"); Vehicle comprehensive car (MV-445566, covers "KA-01-AB-1234"); Term life (TL-000123, covers "You", nominee "Spouse").
  - Footnote under the table: "Totals count **active** policies only — a lapsed policy's cover is not cover you have. 'Mark paid' moves a policy's next due date on by one premium period, from the due date rather than today, so paying a few days late doesn't move its anniversary."
- No chart on this tab. The top bar has no Returns Nominal|Real toggle here.

**Interactions**
- "＋ Add a policy": in the sample/logged-out state the captured click opened the **login modal** (seen in the screenshot i1-add-policy.png; the text dump does not include modal text) ("Welcome back" — "One InvestApps.in account works across every app. Your portfolio stays encrypted in your browser." — Email, Password, "Forgot password?", purple **Log in** button, "New here? Create an account", × close) rather than a policy form. The add-policy form's fields were therefore not captured.
- "Mark paid" on a due row: advances next-due by one premium period from the due date (rule above).
- "Edit" per row: opens the policy editor (not captured).
- Privacy eye masks every ₹ figure on the page (tiles, due row, table), leaving dates, counts and status visible.
- No sorting controls or filters visible on the table.

**Notable rules / domain logic**
- Insurance is kept out of net worth and returns entirely.
- Totals (cover, premiums a year, active count) count active policies only; lapsed policies' cover is excluded.
- "Premiums a year" annualises the premium (frequency shown under the premium; only "Annual" appears in the sample, so other periods are implied but not seen).
- Due-soon window is 60 days; each due row shows days remaining.
- "Mark paid" rolls the due date forward by one premium period anchored on the old due date, not on today, to preserve the policy anniversary.
- Policy types seen: Health (family floater), Vehicle, Term life. Term life carries a cover-until date and a nominee; health lists covered lives; vehicle lists the registration number.
- Policy record fields implied by the table: insurer, plan name, type/sub-type, policy number, covered lives/asset, nominee, sum assured, premium, premium frequency, next due date, status, end date.

**Mobile (390px)**
- Stat tiles reflow to a 2×2 grid (Life/Health on row one, Premiums a year/Active policies on row two); "Add a policy" sits above them full-width-ish.
- The "Premiums due" card collapses to just the policy name and subtitle (amount, due date and "Mark paid" are not visible in the capture). The "All policies" table is clipped to the POLICY column only (horizontal overflow; other columns cut off), with the footnote intact below.

## Family

**Purpose** – Show "who owns what" across a household and where its equity risk sits. "A person here is a label, not a login."

**Layout**
- **Header card "👨‍👩‍👧 FAMILY — 1 PERSON"** (count of people in the heading)
  - Summary line: "₹1,52,01,329 across the household, ₹38,82,207 of it in equity risk. 1-day change: +₹13,311 (+0.34%)." (change in green).
  - Inset notice box: "**A person here is a label, not a login.** One account, one encryption key, one vault. Adding your spouse lets you file their statements separately and see whose money is whose — it does not give them an account, and it does not hide anything from you. Nothing here is shared with them, and nothing of theirs is protected from you." / "Their PAN is never stored. It opens their CAS and is discarded when the tab closes."
- **Card "WHO OWNS WHAT"** — subtitle "Share of the household, by current value."
  - Button **"+ Add a person"** (teal, top-right of the card).
  - Table columns **PERSON | HOLDINGS | INVESTED | VALUE | 1D CHANGE | GAIN | XIRR | SHARE | (Edit)**
    - PERSON: name bold, grey sub-label ("Me" / "account holder").
    - HOLDINGS: count (23).
    - INVESTED ₹1,17,94,000; VALUE ₹1,52,01,329; 1D CHANGE "+₹13,311" with "+0.34%" beneath (green); GAIN ₹34,07,329 (green); XIRR 10.6%; SHARE 100.0%.
    - "Edit" link on person rows.
    - Bold footer row **"Household"** totalling every column (same figures with one person).
- **Card "WHERE THE RISK SITS"** — subtitle "Effective equity / debt / alternate, after hybrid funds are decomposed. A household that looks balanced can still be one person holding all the equity."
  - One horizontal stacked bar per person: name on the left, value on the right (₹1,52,01,329), three segments coloured teal (equity), grey (debt), orange (alternate); caption below "25.5% equity · 28.2% debt · 46.3% alternate".
- **Footer notice card**: "**Goals are not yet per-person.** A goal is funded by whichever holdings you map to it, whoever owns them — so a household goal and a personal one look identical today. Say so on the Feedback tab if you want them separated."
- Top bar on this tab includes the **Returns Nominal | Real** toggle.

**Interactions**
- **"+ Add a person"** expands an inline form inside the "Who owns what" card (above the table), not a modal:
  - **Name** text input (placeholder "e.g. Priya").
  - **Relation** select with options Self, Spouse, Child, Parent, Other (default shown: Spouse).
  - Helper text: "A name, and nothing else. Don't type a PAN here — it is a government ID and a vault is not where one belongs."
  - Buttons **Add** (teal) and **Cancel**.
- "Edit" on a person row (editor not captured).
- Privacy eye masks the summary ₹ figures, Invested/Value/1D ₹/Gain, and the bar's value; percentages (+0.34%, XIRR 10.6%, share 100.0%, equity/debt/alt split) stay visible.
- Returns toggle switches XIRR/gain figures between nominal and real (inflation-adjusted) — effect not captured.

**Notable rules / domain logic**
- People are ownership labels under a single account/encryption key/vault; no per-person login or data isolation.
- Each person can have their own statements (CAS) imported; the person's PAN is used only to open the CAS and is never stored.
- Household row = sum of persons; Share = person value / household value.
- Per-person XIRR follows the same pooled-cashflow rule as the Portfolio XIRR (see FAQ: "The same rule applies to every goal, bucket and person XIRR").
- Risk split is "effective" exposure — hybrid funds decomposed into equity/debt/alternate before aggregation; "equity risk" rupee figure in the summary is the effective-equity amount (₹38,82,207 = 25.5% of ₹1,52,01,329).
- Goals are not per-person; a goal is funded by mapped holdings regardless of owner (acknowledged as a gap).

**Mobile (390px)**
- Top bar wraps to two rows: hamburger + Sample data/eye/theme/apps on row one; Log in and the Nominal|Real toggle on row two.
- Cards stack full-width; "Add a person" sits above the table; the table is clipped after INVESTED (horizontal overflow). The risk bar and both notice cards render fully.

## FAQ

**Purpose** – "How the imports work, what's free, and where your data lives. If the answer isn't here, the Feedback tab reaches a human."

**Layout**
- **Header card "❓ FREQUENTLY ASKED QUESTIONS"** with the subtitle above ("Feedback tab" is a link) and a full-width **search input** (placeholder: `Search the FAQ — try "password", "Zerodha", "XIRR"...`).
- **Accordion of section cards**, each a header row with emoji, upper-case title, question count, and a chevron (▾ open / ▸ closed). Only GENERAL is open by default. Sections and counts (18 sections, 117 questions):
  1. 🧭 GENERAL — 9
  2. 🛒 REAL RETURNS — AFTER INFLATION — 9
  3. 📄 MUTUAL FUNDS — THE CAS STATEMENT — 7
  4. 🏛️ SHARES AND ETFS — BROKER STATEMENTS — 7
  5. 🏛️ NPS — THE NATIONAL PENSION SYSTEM — 5
  6. 🏦 EPF — THE PROVIDENT FUND PASSBOOK — 3
  7. ✍️ EPF, PPF, FDS AND EVERYTHING ELSE — 4
  8. 🔄 PRICES AND SYNCING — 5
  9. 🩺 PORTFOLIO HEALTH SCORE — 3
  10. 🔁 ACTIVE SIPS — 5
  11. 🪣 BUCKETS — 9
  12. 📉 RISK — 17
  13. 🔍 DISCOVER FUNDS — 13
  14. 🎯 GOALS, GLIDE PATH AND REBALANCING — 5
  15. 🧾 CAPITAL GAINS — 8
  16. 👨‍👩‍👧 FAMILY — 4
  17. 🛡️ INSURANCE AND NET-WORTH HISTORY — 2
  18. 💾 BACKUP, EXPORT AND MOVING ON — 2
- **GENERAL (open) questions**, each its own collapsible row with a ▸ chevron:
  1. What is Investment Tracker?
  2. What is the Portfolio XIRR on the dashboard, exactly?
  3. Where is my data stored? Does it go to a server?
  4. Why do I need an account just to import my own statement?
  5. What's free and what's paid?
  6. Is this investment advice?
  7. Can I try it before signing up?
  8. How do I hide my amounts for a screenshot?
  9. Can I make more room for the tables?
- **Expanded answer captured** — "What is the Portfolio XIRR on the dashboard, exactly?":
  - "One **money-weighted** return, solved from every cashflow in your book at once — every purchase and redemption as it happened, closed off with what the holdings are worth today. It is not an average of the XIRRs in the Holdings table."
  - "That distinction matters more than it sounds. XIRR is an *annual* rate, so a fund bought six weeks ago and up 25% solves to nearly 500% a year — true as arithmetic, and meaningless in an average beside a holding that has compounded for a decade. Pooling the cashflows instead lets each holding count for the rupees it put in and the years it held them, which is the question the tile is asking."
  - "The note under the tile says how many holdings it covers. A holding you imported as a snapshot has no cashflows to contribute, and a demat position whose trades don't reconcile to your holdings statement is deliberately left out — importing the missing history is what closes the gap. Everything excluded still counts in your value and gain; only the return leaves it out."
  - "**EPF, PPF and NPS are in it too**, through their own records: an NPS account's contributions against its value at today's NAV, a PPF's passbook deposits against its balance on the last 31-March interest credit, and an EPF passbook to its last credited balance — the same figures each account's own XIRR is solved from. Interest credits are not counted as money you paid in; they are inside the balance. An account entered as a balance alone, or an NPS statement that doesn't reach back to account opening, has nothing to solve from and stays out. The same rule applies to every goal, bucket and person XIRR."
- **Card "STILL STUCK?"** — "Two things fix nearly everything." Buttons: **"Go to Import"** (teal, primary) and **"Report a bug"** (outline).
- Page-level small print: "Nothing on this page is investment advice. InvestApps.in is not a SEBI-registered investment adviser or research analyst. Developed by InvestApps.in."

**Interactions**
- Section header click toggles the section (chevron ▸/▾); question click toggles its answer (chevron ▸ → ▾ on the open question).
- Search box filters FAQ entries (behaviour not captured).
- "Go to Import" routes to the Import tab; "Report a bug" routes to the Feedback tab (presumably with the Bug report type).

**Notable rules / domain logic (from the one expanded answer)**
- Portfolio XIRR is a single pooled money-weighted IRR across all cashflows, closed with today's value — explicitly not an average of per-holding XIRRs.
- Snapshot-imported holdings (no cashflows) and demat positions whose trades don't reconcile to the holdings statement are excluded from the XIRR but still included in value and gain; a note under the tile states how many holdings the XIRR covers.
- EPF/PPF/NPS cashflows: NPS contributions vs value at today's NAV; PPF passbook deposits vs balance at the last 31-March interest credit; EPF passbook to last credited balance. Interest credits are not inflows. Balance-only accounts, and NPS statements not reaching back to account opening, are excluded.
- The same XIRR rule applies to goal, bucket and person XIRRs.
- Other section titles reveal product scope: real (inflation-adjusted) returns, CAS import, broker statements, NPS, EPF passbook, manual PPF/FD entries, price syncing, a Portfolio Health Score, SIP detection, buckets, risk (largest section, 17 Qs), fund discovery, goals with glide path and rebalancing, capital gains, family, insurance plus net-worth history, backup/export.

**Mobile** – no mobile capture supplied for FAQ.

## Feedback

**Purpose** – "Bugs, ideas, questions — they all land in the same inbox, and they all get read." A privacy-first in-app form that deliberately carries no portfolio data.

**Layout**
- **Header card "💬 SEND FEEDBACK"** with the subtitle above and an inset 🔒 notice: "**Nothing from your portfolio is attached.** This form sends your message, the page you're on and your browser's version string. No holding, folio number, balance or PAN leaves this tab — so if a number looks wrong, describe it rather than pasting it."
- **Form card**
  - "What is this?" — a 4-way segmented control: **🐞 Bug report** (selected, teal) | 💡 Feature request | ❓ Question | 💬 General feedback.
  - Contextual hint under the control, for Bug report: "Something is wrong. What did you do, and what happened instead?" (hint presumably changes per type; other variants not captured).
  - **Your message** — large textarea, placeholder "e.g. I imported a Zerodha holdings file and my Fyers holdings disappeared from the Holdings tab."; helper "At least 5 characters."
  - **Your email (optional)** — input, placeholder "you@example.com"; helper "Only so a reply can reach you. Leave it blank to send anonymously."
  - Inset 📎 notice: "Need to attach a file — a broker statement that wouldn't import, a screenshot? Email support@investapps.in instead; this form can't carry one. A statement we haven't seen is the most useful thing you can send. **Redact your PAN, client ID and folio numbers first** — the column headings are what we need, not your money."
  - **📨 Send** button (teal; appears dimmed/disabled while the message is empty).
- **Card "📬 CONTACT"** — "support@investapps.in — for anything with an attachment, or if this form won't send." (mailto link).
- Page small print: "Developed by InvestApps.in. A bug report that names the broker, the file you imported and the number that looked wrong is worth ten that say 'the total is off' — the parsers are where nearly every bug lives, and they're all shaped by whichever statement found them."
- No Returns toggle in the top bar on this tab.

**Interactions**
- Selecting a type in the segmented control changes the hint line beneath it.
- Send submits message + type + current page + browser UA string (+ optional email); minimum 5-character message validation.
- Attachments are not supported; users are redirected to email.

**Notable rules / domain logic**
- Payload is strictly message, page name and browser version string — no portfolio data, folio numbers, balances or PAN.
- Anonymous submission allowed (email optional).
- Statement parsers are positioned as the main bug surface; users are asked to redact PAN/client ID/folio numbers and send statements by email.

**Mobile** – no mobile capture supplied for Feedback.

### Open questions from the capture
- The `i1-add-policy` capture shows the 'Welcome back' login modal, not an add-policy form — in sample/logged-out mode 'Add a policy' appears to gate on sign-in. The actual policy form fields (type, insurer, cover, premium frequency options, nominee, end date, etc.) are therefore unknown.
- Only the 'Annual' premium frequency appears in the sample; other frequencies (monthly/quarterly/half-yearly) are implied by 'one premium period' but not confirmed.
- Mobile Insurance capture clips the 'Premiums due' row (amount/due/Mark paid not visible) and the All-policies table to the POLICY column — unclear whether the live page horizontally scrolls or genuinely hides those columns.
- Only the Portfolio XIRR FAQ answer was captured; the remaining 116 question texts and all answers in the other 18 sections are unknown.
- FAQ search behaviour (filtering vs. highlighting) and the per-type hint text for Feature request / Question / General feedback were not captured.
- Effect of the Returns Nominal|Real toggle on the Family table (which columns change) was not captured.
