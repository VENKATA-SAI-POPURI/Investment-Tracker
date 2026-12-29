## Discover Funds

**Purpose** – Research any mutual fund in AMFI's list "and see what one actually did — returns, rolling returns, volatility, worst fall, and how it compares with its index", or combine several funds into a weighted *group* and see what the mix would have done. The page stresses repeatedly that "Nothing here is a recommendation, and no fund is ranked or suggested."

**Layout** (below the shared chrome and sample-data notice)

- **Segmented two-tab switch** (full-width pill, teal fill on the active segment): `Research a fund` | `Fund groups`. Default is Research a fund.

- **Tab 1 – card "DISCOVER MUTUAL FUNDS"**
  - Subtitle: "Search 3,140 Direct Plan, Growth option funds, and see what one actually did — returns, rolling returns, volatility, worst fall, and how it compares with its index. Nothing here is a recommendation, and no fund is ranked or suggested." followed by an inline link **"How these numbers are worked out"** (underlined, teal).
  - **Search box** (full width): placeholder "Search a fund — e.g. parag parikh flexi".
  - **Three filter selects in one row**:
    - *Fund house* – default "Every fund house"; options are every AMC with a count in brackets, e.g. "360 ONE Mutual Fund (12)", "Aditya Birla Sun Life Mutual Fund (95)", "Axis Mutual Fund (81)", "HDFC Mutual Fund (135)", "ICICI Prudential Mutual Fund (551)", "Kotak Mahindra Mutual Fund (244)", "Nippon India Mutual Fund (435)", "SBI Mutual Fund (104)", "UTI Mutual Fund (304)", "PPFAS Mutual Fund (7)", "Zerodha CASE Mutual Fund (25)" … (56 AMCs in all, alphabetical, case-insensitive so "quant Mutual Fund" sorts under Q).
    - *Category* – default "Every category"; options are `<Group> · <SEBI category> (count)` grouped as Equity, Hybrid, Debt, Solution, Other. Full list: Equity · Contra Fund (7), ELSS (Tax Saver) (57), Flexi Cap Fund (46), Focused Fund (28), Growth (close-ended) (52), Large & Mid Cap Fund (37), Large Cap Fund (35), Mid Cap Fund (34), Multi Cap Fund (33), Sectoral / Thematic (258), Small Cap Fund (38), Value Fund (24); Hybrid · Aggressive Hybrid Fund (31), Arbitrage Fund (41), Balanced Advantage Fund (39), Balanced Hybrid Fund (6), Conservative Hybrid Fund (19), Equity Savings Fund (25), Multi Asset Allocation Fund (37); Debt · 10-year Constant Maturity Gilt Fund (5), Banking and PSU Fund (21), Corporate Bond Fund (21), Credit Risk Fund (13), Dynamic Bond (24), Fixed Term Plan (11), Floating Interest Rates Fund (12), Gilt Fund (28), Income (close-ended) (1160), Liquid Fund (51), Long Term Fund (11), Low Duration Fund (1), Medium Duration Fund (14), Medium to Long Duration Fund (1), Medium to Long Term Fund (13), Money Market Fund (28), Other Debt Scheme (1), Overnight Fund (40), Sectoral / Thematic (4), Short Duration Fund (26), Ultra Short Duration Fund (54); Solution · Children's Fund (12), Life Cycle Fund with Maturity of 10 Years (2), …15 Years (2), …30 Years (1), …5 Years (2), Retirement Fund (22); Other · Childrens' Fund (2), Debt ETF (7), Equity ETF (25), Fund of Funds (Domestic) (168), Fund of Funds (Overseas) (53), Gold ETF (8), Index Fund (414), Other ETF (1), Other ETFs (22), Retirement Fund (7), Silver ETF (6). (Category names are AMFI's raw labels, hence duplicates like "Other ETF"/"Other ETFs" and two "Retirement Fund" entries.)
    - *Plan* – default "Direct · Growth"; other options "All Growth plans", "Every plan".
  - **Hidden-rows note** (small text under the filters): "11,174 further rows AMFI lists are hidden: Regular plans, IDCW and other payout options of these same funds, plus defaulted-bond side-pockets and unclaimed-money plans, which are not open to invest in. Switch the plan filter to **Every plan** to search all 14,314."
  - **Results table** – appears only once there is a query (empty state shows nothing below the note). Columns: `FUND` | `CATEGORY` | `FUND HOUSE` | `NAV` | (unlabelled action column). Example row for query "parag parikh flexi": "Parag Parikh Flexi Cap Fund - Direct Plan - Growth" | "Flexi Cap Fund" (teal) | "PPFAS Mutual Fund" (teal) | "₹95.64" | **Analyse** button (outlined).
  - **Section disclaimer** (muted, below the card): "Educational research, not advice. InvestApps.in is not a SEBI-registered investment adviser and does not recommend any scheme. Past performance says nothing certain about the future. NAV data is AMFI's, republished by mfapi.in."

- **Tab 2 – card "FUND GROUPS"**
  - Subtitle: "Put several funds together with a weight each and see what the *mix* would have done — its return, how much it swung, its worst fall, and how alike the funds inside it have behaved. Four fund cards side by side cannot answer that: returns weight-average, volatility does not. Nothing here is a recommendation, and no group is suggested or ranked."
  - **Info callout** (bordered box with ⓘ): "Groups are saved in your encrypted vault, so building one needs an account — the same rule as every other thing you type into this app, and nothing to do with the price." then a **Sign in** link "to make one. Researching individual funds needs no account at all."
  - **Empty state**: "No groups yet. There are none saved on this browser."
  - Same "Educational research, not advice…" disclaimer beneath.

**Interactions**
- Typing in the search box filters the table live (a 3-word fragment, "parag parikh flexi", narrows 3,140 funds to one row); the three selects narrow the same list by AMC, category and plan.
- `Analyse` on a row opens the fund's analysis (returns, rolling returns, volatility, worst fall, index comparison per the subtitle). The captured "fund detail" state is byte-identical to the search state, so the analysis view itself was not captured and is not described here.
- "How these numbers are worked out" is a link to the methodology (target not captured).
- Fund groups tab, signed out: no create control is shown, only the Sign in link; group building is a signed-in-only feature.
- The screenshot of this tab also shows the privacy-mask toggle engaged (eye icon swapped to a see-no-evil face); the page has no amounts to mask except NAV, which stayed unmasked.

**Notable rules / domain logic**
- Fund universe is AMFI's full list (14,314 rows) republished via mfapi.in; default view is restricted to Direct Plan + Growth option (3,140 funds). Regular plans, IDCW/payout options, defaulted-bond side-pockets and unclaimed-money plans are hidden by default because they "are not open to invest in"; three plan tiers: Direct·Growth / All Growth plans / Every plan.
- Per-fund metrics offered: returns, rolling returns, volatility, worst fall (drawdown), comparison against the fund's index. Explicitly no ranking, scoring or suggestion anywhere.
- Fund groups rationale: group metrics are computed on the weighted mix's NAV series, not by averaging fund cards — "returns weight-average, volatility does not"; a group also reports how correlated ("how alike") its constituents have behaved.
- Researching individual funds needs no account; groups are persisted in the user's encrypted vault and therefore require sign-in (framed as a data-storage rule, "nothing to do with the price").
- Category dropdown exposes AMFI's category taxonomy verbatim, grouped Equity/Hybrid/Debt/Solution/Other with per-category counts.
- Every number is framed as "Educational research, not advice"; the page carries its own disclaimer in addition to the global footer.

**Mobile** – no mobile screenshot was supplied for this screen.

## Settings

**Purpose** – Shows where the portfolio is stored and who can read it, offers the vault-file and market-value features (sign-in gated), exposes every return and risk assumption the app's projections start from, and provides the browser-data wipe. In sample mode the assumption tables are read-only: "These are the figures in use. Sign in to change them."

**Layout** (top-to-bottom, each a bordered card with an icon + small-caps heading and a muted one-line subtitle)

- **🗄️ STORAGE** – "Where your portfolio is kept, and who can read it."
  - Body: "Your portfolio lives in **this browser's IndexedDB** as **plain text** — you aren't signed in, so there's no account key to derive one from. Sign in and it is encrypted. It is never uploaded. Clearing your browser data deletes it, so keep a backup (**Import → Backup & export**) if that would hurt."
  - Button (teal, primary): **Sign in to encrypt your vault**.
- **📁 VAULT FILE** – "An encrypted copy of your portfolio, in a folder of your choosing — the way to carry it between computers."
  - Body: "A vault file holds your real portfolio, so it is encrypted — and the key comes from your account. Sign in and you can keep it in any folder you like." No controls while signed out.
- **🔄 MARKET VALUE** – single line: "Sign in and import a statement, and today's NAV and share prices can be fetched for every holding." No controls while signed out.
- **📐 RETURN & RISK ASSUMPTIONS** – "The figures every projection in the app starts from. Change any of them and your goals, Buckets and Goal analysis are worked out on your figures instead of ours."
  - Line: "These are the figures in use. **Sign in** to change them." (Sign in is a link.)
  - **Sub-section "Fund categories"** – "Each fund is projected at its category's return. Used for a goal's blended return on its card, whether the goal is on track and the extra SIP it would take to close a gap, each bucket's expected return, the "Your funds" return in Goal analysis, and the return a goal hands to the Goal Planner."
    - Table columns `CATEGORY` | `DEFAULT` (muted) | `USED` (bold). Category cell renders as `<Asset class> › <sub-category>` with the asset class muted.

      | Category | Default | Used |
      |---|---|---|
      | Equity › Large Cap | 11.5% | 11.5% |
      | Equity › Mid Cap | 14% | 14% |
      | Equity › Small Cap | 15% | 15% |
      | Equity › Flexi Cap | 12.5% | 12.5% |
      | Equity › Index/ETF | 12% | 12% |
      | Equity › ELSS | 12.5% | 12.5% |
      | Equity › Sectoral/Thematic | 12% | 12% |
      | Equity › Stocks | 12% | 12% |
      | Equity › Any other Equity | 12% | 12% |
      | Debt › Short Term | 6.5% | 6.5% |
      | Debt › Medium Term | 7% | 7% |
      | Debt › Long Term | 7.5% | 7.5% |
      | Debt › Arbitrage | 6.5% | 6.5% |
      | Debt › Bonds | 8% | 8% |
      | Debt › Any other Debt | 7% | 7% |
      | Hybrid › Balanced Advantage | 10.5% | 10.5% |
      | Hybrid › Aggressive Hybrid | 11.5% | 11.5% |
      | Hybrid › Conservative Hybrid | 8% | 8% |
      | Hybrid › Equity Savings | 8.5% | 8.5% |
      | Hybrid › Multi Asset | 10% | 10% |
      | Hybrid › Fund of Funds | 10.5% | 10.5% |
      | Hybrid › Any other Hybrid | 9.5% | 9.5% |
      | Gold/Silver › Gold | 10% | 10% |
      | Gold/Silver › Silver | 9% | 9% |
      | Gold/Silver › Any other Gold/Silver | 9.5% | 9.5% |
      | International › International | 11% | 11% |
      | Real Estate › REIT | 9% | 9% |
      | Real Estate › InvIT | 9.5% | 9.5% |
      | Real Estate › Any other Real Estate | 9% | 9% |

  - **Sub-section "Other investments"** – "Used for the same places, for EPF, PPF, NPS and your other non-fund investments. FDs, bonds, RDs, crypto, real estate, REITs and international holdings use the rate typed on the holding when there is one; the figure here applies only when it is blank."
    - Table columns `TYPE` | `DEFAULT` | `USED`. Rows that are only fallbacks carry a muted suffix "· when no rate is typed".

      | Type | Default | Used |
      |---|---|---|
      | EPF — Employee Provident Fund | 8.25% | 8.25% |
      | PPF — Public Provident Fund | 7.1% | 7.1% |
      | NPS — National Pension System | 10% | 10% |
      | Bond (corporate / govt) · when no rate is typed | 8% | 8% |
      | Fixed deposit · when no rate is typed | 7% | 7% |
      | Recurring deposit · when no rate is typed | 6.5% | 6.5% |
      | NSC — National Savings Certificate | 7.7% | 7.7% |
      | SSY — Sukanya Samriddhi Yojana | 8.2% | 8.2% |
      | Unlisted / pre-IPO shares | 12% | 12% |
      | International equity (direct / RSU) · when no rate is typed | 11% | 11% |
      | Crypto · when no rate is typed | 12% | 12% |
      | Real estate · when no rate is typed | 8% | 8% |
      | REIT / InvIT · when no rate is typed | 9% | 9% |
      | Physical gold / jewellery | 10% | 10% |
      | SGB — Sovereign Gold Bond | 10% | 10% |
      | Other | 8% | 8% |

  - **Sub-section "Goal planning — house view"** – "Used for the recommended SIP on every goal (worked out along its glide path), the return of a goal with no holdings mapped to it, every year of the glide path in Goal analysis, and the range Goal analysis draws. Volatility and correlations draw only that range; once your funds' own volatility has been measured, the range is scaled to it and these set only its shape."
    - Table columns `TYPE` | `DEFAULT` | `USED`.

      | Type | Default | Used |
      |---|---|---|
      | Equity return | 12% | 12% |
      | Alternate (gold, REITs) return | 10% | 10% |
      | Debt return | 7% | 7% |
      | Equity volatility (σ) | 18% | 18% |
      | Alternate volatility (σ) | 15% | 15% |
      | Debt volatility (σ) | 4% | 4% |
      | Correlation, equity–alternate | 0.05 | 0.05 |
      | Correlation, equity–debt | 0.15 | 0.15 |
      | Correlation, alternate–debt | 0 | 0 |

- **🗑 DANGER ZONE** – "Deletes this browser's copy of your portfolio. Other devices, and anything you've exported, are untouched. There is no undo and we hold no copy to restore from."
  - Button (outlined): **Clear everything**.

**Interactions**
- Signed out / sample mode: all assumption tables are display-only (Default and Used columns identical); the "Sign in" link in the assumptions card and the "Sign in to encrypt your vault" button both lead to login. No inline editing, no reset buttons are shown in this state.
- Vault file and Market value cards have no buttons while signed out; copy implies file-picker and NAV-fetch controls appear after sign-in.
- "Clear everything" wipes the browser's IndexedDB copy (confirmation flow not captured).
- No Returns Nominal|Real toggle in the top bar on this tab.

**Notable rules / domain logic**
- Storage model: data lives in browser IndexedDB, never uploaded; encrypted only once signed in because the encryption key is derived from the account; a "vault file" is an encrypted portable export whose key also comes from the account; backups via Import → Backup & export.
- Market-value refresh (daily NAV and share prices for every holding) requires sign-in plus an imported statement.
- Three tiers of return assumptions, each with a Default and a user-overridable Used value:
  1. *Fund categories* – every fund is projected at its category's rate; drives a goal's blended return, on-track status, extra-SIP-to-close-gap, bucket expected return, the "Your funds" line in Goal analysis, and the return handed to the separate Goal Planner app.
  2. *Other investments* – per-instrument fallback rates (EPF 8.25, PPF 7.1, NPS 10, NSC 7.7, SSY 8.2, …); for FDs, bonds, RDs, crypto, real estate, REIT/InvIT and international holdings the rate typed on the holding wins and the table value is used only when blank.
  3. *Goal planning house view* – asset-class returns (Equity 12 / Alternate 10 / Debt 7), volatilities (18 / 15 / 4) and pairwise correlations (eq–alt 0.05, eq–debt 0.15, alt–debt 0); used for the recommended SIP along each goal's glide path, the return of goals with no mapped holdings, each glide-path year, and the probability range drawn in Goal analysis.
- Range rule: volatility/correlation inputs only shape the Goal-analysis range; once the user's funds' own measured volatility is available the range is rescaled to it and the house-view σ/ρ set only the shape.
- "Alternate" asset class is defined as gold and REITs.
- Danger-zone wipe is local-only: other devices and exports untouched, no server copy, no undo.

**Mobile (390px)**
- Cards stack full-width; sidebar collapses to a hamburger, top bar wraps to two rows (Sample data / eye / theme / grid on row one, Log in on row two). All body copy wraps without truncation.
- The three assumption tables are clipped to their first column only — CATEGORY / TYPE rows are visible but the DEFAULT and USED columns fall outside the 390px viewport (e.g. "International equity (direct / RSU) · when no rate is ty…" is cut at the right edge), with no visible horizontal-scroll affordance in the screenshot.

### Open questions from the capture
- states/f3-fund-detail.png and .txt are byte-identical (same md5) to f2-fund-search, so the post-'Analyse' fund analysis view (returns, rolling returns, volatility, worst fall, index comparison) was never captured and is not documented.
- The target of the 'How these numbers are worked out' link (methodology page) was not captured.
- No Discover Funds mobile screenshot was supplied, so no mobile notes for that screen.
- On mobile Settings the Default/Used columns are off-screen; whether the table scrolls horizontally or is simply clipped cannot be determined from a static screenshot.
- Signed-in Settings state (editable assumption inputs, vault-file folder picker, market-value refresh controls, Clear-everything confirmation) was not captured; only the signed-out/sample view is described.
