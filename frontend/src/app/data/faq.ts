/** The Help page's questions and answers, in the app's own words. Every answer describes what this app does: the
 *  engines in backend/tracker (portfolio, overview, history, tax, goals, buckets, importers, prices, backups,
 *  security). Plain text only: each answer is a list of paragraphs. No figure here is anyone's own. */
export interface FaqItem { q: string; a: string[]; }
export interface FaqSection { key: string; title: string; icon: string; items: FaqItem[]; }

export const FAQ: FaqSection[] = [
  { key: 'general', title: 'General', icon: 'help', items: [
    { q: 'What is this app?', a: [
      "A ledger of what the family has put into investments and what came back: every purchase, sale, dividend, interest payout, EPF contribution and loan repayment, imported from statements or typed in. Everything else on screen is worked out from those entries and today's prices: value, gain, return a year, tax, goals, risk.",
      "The entries live on the family's own server, not in the browser, so the same book opens on a phone and a laptop and is backed up every day.",
    ] },
    { q: 'Who can see what?', a: [
      "Three roles. An admin sees everyone's holdings, can add entries for anyone and manages who is in the family. A user sees and edits only their own. A guest sees everyone but can change nothing.",
      "Admins and guests get a switcher at the top: Family shows everything pooled; a name shows that person alone. A user has no switcher because there is nothing else to switch to.",
    ] },
    { q: 'Is any of this investment advice?', a: [
      "No. The app records what you did and measures it. It never names a fund or a share to buy, and the forward-looking figures (goal projections, expected returns, the rebalance plan, shocks) are arithmetic on long-run assumptions, not predictions.",
      "Where a number is an estimate the page says so. Where a rule of thumb is used, such as the age taper in the suggested mix, the page explains it rather than hiding it.",
    ] },
    { q: 'How do I hide the amounts for a screenshot?', a: [
      "Tap the eye at the top. Every rupee amount becomes dots, on every page, until you tap it again. Percentages, dates and names stay, so a chart still reads.",
      "The choice is kept on this device only and is never sent to the server.",
    ] },
    { q: 'Light or dark, and the sidebar', a: [
      "The sun or moon at the top switches the theme; on a phone it is in the menu, above Sign out. Until you choose, the app follows the device's own setting. The menu keeps related pages in three groups, Portfolio, Planning and Tax & risk; tap one to open or close it, and the app remembers which you left open. On a wide screen the chevron at the top of the sidebar narrows it to icons; on a phone the four most used places sit in the bottom bar and the rest are behind the menu.",
      "Theme, sidebar width, open menu groups, hidden amounts and the Nominal or Real switch are all remembered on the device, not on the server.",
    ] },
  ] },

  { key: 'xirr', title: 'Returns and XIRR', icon: 'risk', items: [
    { q: 'What is the return a year on the dashboard?', a: [
      "One money-weighted return, called XIRR, solved from every cash flow in the book at once: each rupee that went in on its day, each rupee that came back on its day, closed off with what everything is worth today. It is not an average of the holdings' own returns.",
      "That matters because XIRR is a yearly rate. A fund bought six weeks ago and up a little solves to a huge yearly figure that means nothing beside a holding that has compounded for years. Pooling the cash flows lets each holding count for the rupees it had and the time it had them.",
      "When the flows allow more than one answer, as P2P lending and SIPs with redemptions can, the app takes the one nearest 10%, which is what Excel's XIRR does.",
      "The gain beside it is value today less the money put in, which is the same as unrealised gain plus realised gain plus income. A group's rows add up to the group's figure, and the groups add up to the total.",
    ] },
    { q: 'What is left out of the return?', a: [
      "Bank balances, property, insurance and loans: they count in net worth but never in returns, targets or the market comparison. A holding with no price is carried at cost, so it adds nothing to the gain until a price arrives.",
      "Inside a US broker account only the rupees sent to and from it cross the edge: buys, sales and dividends within the account stay internal, and the USD wallet is part of the same account. A P2P loan is funded from the P2P wallet, so only its repayments count as money back. EPF interest credits are not money you paid in; they are inside the balance.",
      "A move inside the family (a transfer, a merger, a demerger) is neither a sale nor a gain.",
    ] },
    { q: 'Nominal or real?', a: [
      "The Nominal or Real switch on the dashboard, Buckets and Family turns every yearly return into what it earned after inflation, taken as a flat 6% a year: (1 + return) divided by 1.06, less 1. It is a fixed planning rate, not the published CPI, and it is the same inflation the goals use unless a goal sets its own.",
    ] },
    { q: 'Why does the Risk page show a different return from the dashboard?', a: [
      "The Risk page is time-weighted: each day's return is measured on everything at work that day, and money paid in or taken out is divided out. That describes how the holdings behaved, which is what makes it comparable with an index.",
      "The dashboard is money-weighted: XIRR weights every rupee by how long it was invested, so a large SIP just before a rise or a fall moves it. Both are right; they answer different questions.",
    ] },
    { q: 'What does \u201cvs market\u201d compare with?', a: [
      "Each rupee you put into a holding is put, on the same day, into that holding's own market, and taken out on the days money came back. Indian shares and equity funds go into the Nifty 500, US shares into the S&P 500 in rupees, gold and silver into gold, debt funds and P2P into a 7% fixed deposit, PPF at its declared rate, and NPS half into the Nifty 500 and half into the deposit. EPF has no market to compare with, so it counts as it is. The market's return on those same flows is then set beside yours.",
      "Price indices leave dividends out, so an estimated yield is added back (1.2% a year for the Nifty 500, 1.4% for the S&P 500) and the figure is labelled an estimate. Within a tenth of a point the verdict is in line with the market.",
    ] },
    { q: 'How are EPF, PPF, fixed deposits and P2P loans valued?', a: [
      "EPF: contributions less withdrawals, plus the interest your passbook lists. Interest is never estimated, so the balance matches EPFO's; the current year's interest appears once EPFO credits it and you upload that passbook.",
      "PPF: deposits plus the interest credited, plus the interest earned since the last credit, worked out month by month the way the PPF rules do it (a deposit by the 5th earns that month), at the declared rate.",
      "A fixed deposit compounds quarterly from each deposit up to its maturity date, and a payout clears the interest earned so far. A P2P loan is worth the principal still outstanding; a defaulted loan is written down to the share you expect back, set in Settings. When a repayment's platform fee is more than its interest, the cash you get is a little below the principal, and the app records that as a small loss.",
    ] },
  ] },

  { key: 'imports', title: 'Importing statements', icon: 'import', items: [
    { q: 'Which statements can I drop on the Import page?', a: [
      "A mutual fund CAS from CAMS or KFintech (PDF, with its password), an NSDL or CDSL CAS, a Zerodha tradebook (xlsx or csv), EPFO member passbook PDFs, LenDenClub order and investment reports, and the app's own spreadsheet template. Drop the file and the app works out which it is.",
      "Before anything is saved you see what will be added, what is already there, and the questions only you can answer.",
      "No statement? Type a sentence such as \u201cbought 10 infosys at 1500 yesterday\u201d and confirm what the app read from it, or fill the form. A fund purchase without units gets them from that day's NAV, less stamp duty.",
    ] },
    { q: 'What does a CAS give, and what does it not?', a: [
      "A detailed CAS carries every purchase and redemption per folio, with dates and prices, so holdings imported from one are complete and their lots can be taxed. Stamp duty lines are added to the cost of that day's purchase. The folio is kept in the holding's notes.",
      "A summary CAS gives only the closing units, so each scheme becomes one opening purchase at cost dated the statement, marked Opening balance. An NSDL or CDSL CAS is used to check demat units and to bring in NPS schemes; it is never written as share trades.",
    ] },
    { q: 'What does a broker tradebook give?', a: [
      "Every fill, so for the period it covers it is the authority. Amounts are quantity times price without charges, which is how trades are recorded here. F&O, currency and commodity-futures rows are skipped.",
      "The app matches the tradebook against what it already holds, splits a combined row when the totals agree exactly, and leaves anything it cannot explain for you to decide. It cannot see what the tradebook does not list: dividends, bonuses and splits are asked about separately.",
    ] },
    { q: 'How does the EPF passbook import work?', a: [
      "Upload one passbook PDF per member ID and financial year. Contributions become contributions, withdrawals withdrawals, and the 31 March interest a credit; employee and employer shares are kept, the pension share is a separate scheme and left out. The app keeps one EPF holding per UAN. You can upload the years together or one at a time, in any order: each passbook's opening balance is checked against what the app already has, so it is not added twice, and interest posted late is filled in.",
      "Transfers between member IDs you uploaded cancel out. A year you did not upload shows up as its opening balance counted as one contribution on the first day of the statement, and the import says so.",
    ] },
    { q: 'How does NPS come in?', a: [
      "From an NSDL CAS, at market value as an opening balance. That gives the right value today but no purchase history, so the return starts from the import date. Replace the opening balance with your actual contributions when you have them. NPS units are priced at the NAV you update.",
    ] },
    { q: 'What goes in the spreadsheet template?', a: [
      "Download it from Import. One row per entry: date, type (BUY, SELL or DIVIDEND), asset_class (equity, mutual_fund or commodity), name, an optional symbol for prices (INFY.NS, AAPL, AMFI:120503 for a fund), quantity, amount in rupees, and for US shares the dollar amount. Rows with the same name and class go to one holding. The sheet's second tab explains every column.",
    ] },
    { q: 'What happens to duplicates?', a: [
      "The preview marks a row already in the book (same holding, date, type, units and amount) as a duplicate and leaves it unticked. You can tick it if it really happened twice. A LenDen loan already in the app is reported and skipped.",
      "Entries you confirmed from the expected list are replaced by the statement that later covers them, so confirming a SIP and importing the CAS afterwards does not double it.",
    ] },
    { q: 'What are expected entries?', a: [
      "What should have happened by now and is not recorded: SIP instalments from your plans, the buying habit the ledger sees, EPF contributions, loan EMIs, FD interest and maturities, plus splits, bonuses and dividends the price source knows about. Confirm them in one tap or say it did not happen. Nothing is saved without a yes.",
    ] },
    { q: 'Why does an opening balance have no term and no tax?', a: [
      "An opening balance carries units and an average cost but no real purchase date, so the app cannot tell whether a sale would be long-term or short-term. The Capital gains page lists such lots as unclassified, shows the gain and no tax, and anything sold before the opening balance is invisible to it. A detailed CAS or a tradebook that reaches back to the first purchase fixes this.",
    ] },
  ] },

  { key: 'prices', title: 'Prices and refreshing', icon: 'transactions', items: [
    { q: 'Where do prices come from?', a: [
      "Shares, ETFs, US stocks, the USD/INR rate and the indices come from Yahoo Finance. Indian mutual fund NAVs come from AMFI through mfapi.in, under a symbol of the form AMFI:scheme code. EPF, PPF, FDs and P2P loans have no market price; they are worked out from their rates.",
      "Only the symbol is sent out. Nothing about how much you hold leaves the server.",
      "A US stock's value is dollars times today's USD/INR rate; its cost is the rupees that actually left your account, at the rate your deposits averaged, so the gain splits into the stock's own move and the currency's.",
    ] },
    { q: 'How often do prices refresh?', a: [
      "When the app opens, if the last refresh is more than 15 minutes old; Settings shows when that was and has a Refresh now. A scheduled job also refreshes during Indian market hours on weekdays, and the same job looks for new splits, bonuses and dividends.",
      "Daily price history for the charts is kept in the database; what is older than twelve hours is refreshed in the background so a page never waits on it.",
    ] },
    { q: 'What happens when a holding has no price?', a: [
      "It is carried at cost: no gain, no day change, and the holding says \u201cno price yet\u201d. Open it and add a ticker, or type a price. The health score takes off points for each unpriced holding, and the Risk page leaves it out and says how much of the value it covers.",
    ] },
  ] },

  { key: 'holdings', title: 'Holdings, transactions and SIPs', icon: 'holdings', items: [
    { q: 'What are the seven groups?', a: [
      "India stocks, Global stocks (US shares and the USD wallet of the same account), Mutual funds, P2P, Gold & silver, EPF (with PPF) and FDs & NPS. Each group has one colour everywhere. Targets and the market comparison work on groups.",
    ] },
    { q: 'How are lots matched when I sell?', a: [
      "First in, first out, which is also the tax rule. A sale on the same day as a purchase is matched against that purchase first and treated as intraday; the rest goes against the oldest open lot. Bonus shares are a new lot at zero cost held from the allotment date; a split multiplies the units in every lot and keeps its cost and date; a demerger moves part of each lot's cost to the new company's shares.",
      "A holding moved to another family member goes across as a transfer with its cost and purchase dates, so the term for tax is unchanged and the move is neither a sale nor a gain for either person.",
    ] },
    { q: 'Splits, bonuses and dividends I never entered', a: [
      "Until a split is entered, a share seems to have fallen on the ex-date because the price is in new shares and the units are still in old ones. The app sees the event in the price source and asks \u201cDid these happen?\u201d. The source cannot tell a bonus from a split, so for an Indian share you say which; the tax differs. A dividend is asked about once the money would normally have arrived.",
    ] },
    { q: 'What is the difference between a detected SIP and a plan?', a: [
      "The ledger notices a repeating purchase when the last three months each have one similar buy. A plan is one you set: amount, day, frequency and the goal it feeds. Only a plan can be reminded about and counted towards a goal, so SIPs offers to make a detected one into a plan with one tap.",
    ] },
    { q: 'What does \u201ceffective equity\u201d mean?', a: [
      "How much of a rupee in a holding is really equity. Shares and equity funds count fully, a hybrid fund 55% unless you set the fund's own share on the holding, a debt fund none, NPS half, EPF and deposits none, and gold is called alternate rather than equity or debt. The mix on Buckets, Goals and Rebalance, the shocks and the health score all use this.",
    ] },
  ] },

  { key: 'goals', title: 'Goals, buckets and rebalancing', icon: 'goals', items: [
    { q: 'What does \u201cin today\u2019s money\u201d do to a goal?', a: [
      "The target you type is grown at inflation to the goal's date, and every figure (progress, shortfall, the SIP needed, the chance of getting there) is measured against that grown target. The rate is 6% a year unless the goal sets its own, and the projection says which it used.",
    ] },
    { q: 'How is a goal projected?', a: [
      "From the Assumption Book: each part of the goal's mix has a long-run return and volatility, combined with how the parts move together. The expected path uses that return; the chance of reaching the target comes from many simulated futures with monthly random returns. On track means 75 or more of 100 futures get there, at risk 40 or more. The SIP needed is the one that gets there in 75 of 100.",
      "These are house assumptions you can change in Settings, not a forecast. The typical outcome, which half of the futures beat, is shown beside the average because the average is pulled up by the best cases.",
    ] },
    { q: 'What is a step-up?', a: [
      "The SIP rising by a percentage every twelve months. It is applied in the expected path, the simulated futures and the SIP needed, so a goal with a step-up needs a smaller starting SIP.",
    ] },
    { q: 'How does mapping holdings to a goal work, and why is there a cap?', a: [
      "A goal owns a share of each holding you map to it, and a holding can fund several goals. The cap on each row is 100% less what other goals already claim of that holding, so no rupee is promised twice. A holding chosen as the emergency cushion is taken out first and counts for no goal.",
      "A goal with no mapping is assumed to be invested like the whole portfolio, and the page says so.",
    ] },
    { q: 'What is a bucket\u2019s expected return, and what is it compared with?', a: [
      "A bucket is any group of holdings you name, with an expected return you type for it. The bucket's own return is the pooled XIRR of its members' cash flows; the difference from your expectation is shown in points. When no member has cash flows yet, a gain-based yearly estimate stands in and is marked as one.",
    ] },
    { q: 'What are the three ways to rebalance?', a: [
      "New money only: the rupees you give are spread over the groups under target, nothing is sold. Allow sells: the groups over target are trimmed, and each sale is chosen lowest tax first with the year's exemption used once. Both: new money first, sells for the rest. EPF is never sold and never topped up; P2P and deposits are left to mature. The tax on each sell is shown beside it.",
      "The SIP plan on the same page says where each month's instalment should go to close the gaps without selling, and how many months that takes.",
      "The shocks below show what today's value would be if the equity part fell or rose by 5, 10 or 20%, for your mix now and after rebalancing; only the effective equity share moves. Symmetric arithmetic, not a forecast.",
    ] },
    { q: 'Where do the expected returns come from, and can I change them?', a: [
      "From the Assumption Book: one long-run return and volatility per segment, with inflation at 6%. Settings shows every row with its default and lets you override it; the override feeds every projection. For fixed deposits, EPF and P2P the rates typed on the holdings are used when there are any, and the Book's figure applies only when there are none.",
    ] },
  ] },

  { key: 'risk', title: 'Risk', icon: 'rebalance', items: [
    { q: 'What is volatility here?', a: [
      "The standard deviation of the portfolio's daily time-weighted returns on trading days, scaled to a year by the square root of 252. It is measured on the whole portfolio's daily value, so two holdings that fall on different days partly cancel, which a fund factsheet cannot show. It needs more than ten trading days of history.",
    ] },
    { q: 'Sharpe and Sortino', a: [
      "Sharpe is the yearly return less a 6.5% risk-free rate, divided by volatility: return per unit of risk. Sortino divides by the downside deviation instead, counting only the days that fell, so a portfolio that swings mostly upwards is not punished for it. Higher is better in both; the Risk page shows the formulas with the figures filled in.",
    ] },
    { q: 'What is the worst fall?', a: [
      "The deepest drop from a peak to the trough that followed, on the time-weighted index over the chosen window, with the dates of the peak and the trough and the date the index climbed back to that peak, if it has. The drawdown chart shows every fall along the way.",
    ] },
    { q: 'Beta and alpha', a: [
      "Beta is how much the portfolio moved for each 1% the benchmark moved, fitted on daily returns; over a market holiday your days are chained so a 0% benchmark day never pairs with a real move. Alpha is the yearly return above what beta alone would have earned at the benchmark's return, after the risk-free rate. R squared says how much of your movement the benchmark explains.",
    ] },
    { q: 'What are up and down capture?', a: [
      "Over the months the benchmark rose, your gains as a share of its gains; over the months it fell, your losses as a share of its losses. Above 100 up and below 100 down is the shape most people want. Months are measured from close to close.",
    ] },
    { q: 'What are rolling returns?', a: [
      "Every one-, three- and five-year holding period that fits in the window, starting from each trading day: the worst, average and best, how often money was made, and how often the risk-free rate was beaten. It answers \u201cwhat if I had started on a different day\u201d.",
    ] },
    { q: 'What does the coverage note mean?', a: [
      "The Risk page needs a daily price history, so holdings without one (unpriced shares, physical gold without a price, deposits and loans) are left out of these figures. The note says how many holdings and what share of the value are covered, so you know how much of the book the numbers describe.",
      "Against picks the benchmark: the Nifty 50, the Nifty 500, the S&P 500 in rupees (so the currency move is in it) or gold. Over picks the window: one, three or five years, or since the start.",
    ] },
  ] },

  { key: 'tax', title: 'Capital gains and tax', icon: 'tax', items: [
    { q: 'Which year does a sale fall in?', a: [
      "The Indian financial year, 1 April to 31 March, by the date of the sale. Holding periods are counted in calendar months and the rule is \u201cmore than\u201d: a sale on the anniversary of the purchase is still short-term.",
    ] },
    { q: 'How are shares and equity funds taxed?', a: [
      "Held more than twelve months, the gain is long-term: 12.5% above an exemption of \u20b91.25 lakh a year, one pool shared across listed shares, equity funds and REIT or InvIT units (section 112A). Shorter is short-term at 20%. Sales before 23 July 2024 use the older 10% and 15%.",
      "Shares bought by 31 January 2018 count at least at that day's price; set it on the holding. A same-day round trip is intraday, treated as speculative income at your slab and kept apart from capital gains.",
    ] },
    { q: 'Why is a debt fund \u201cdeemed short\u201d?', a: [
      "Debt fund units bought on or after 1 April 2023 are taxed at your slab however long they are held. Older units are long-term after 24 months at 12.5% (before 23 July 2024: 36 months at 20%); indexation is not modelled. Gold and silver ETFs are long-term after twelve months, physical gold after 24, foreign shares and overseas funds after 24.",
    ] },
    { q: 'How do TDS and foreign withholding work?', a: [
      "A dividend or interest entry records what you received; the TDS field holds what was cut before it reached you. The estimate taxes the gross at your slab and credits the TDS, exactly as your return will. On a US dividend the 25% withheld there is set off against the Indian tax on it.",
    ] },
    { q: 'How are losses used?', a: [
      "A short-term loss reduces any capital gain; a long-term loss reduces only long-term gains. What is left is carried forward for eight years, assuming the returns were filed on time, and the app carries it from your own history. A speculative loss reduces only speculative gains.",
    ] },
    { q: 'What is the after-tax return?', a: [
      "Each holding's own cash flows again, with every tax taken out on the day it arose: tax on each sold lot at that sale's rate, tax at your slab on each dividend or interest payment, and the tax a sale today would cost on what is still open, with the year's exemption shared across holdings. EPF, PPF and NPS are exempt. The drag is the pre-tax return less this one, in points.",
      "Pick the slab and the surcharge band on the page; they are saved with your settings. The pre-tax XIRR stays the figure every projection uses.",
    ] },
    { q: 'What is the ITR-ready panel?', a: [
      "Once a sale is in the book, the year's gains laid out the way the return asks: Schedule 112A with the 2018 grandfathering, Schedule CG by class and term, and the losses carried forward. It is a worksheet to check against the broker's and the RTA's statements, not a filing.",
    ] },
    { q: 'What does the tax estimate ignore?', a: [
      "Brokerage, STT, stamp duty and exit loads; marginal relief at the surcharge edges; indexation; your salary and any income outside this book. The slab and surcharge are the ones you picked, and the 4% cess rides on the lot. It is a planning estimate for these investments only, never a return or advice. The advance tax reminder uses the same estimate, less tax already cut.",
    ] },
  ] },

  { key: 'family', title: 'Family and insurance', icon: 'family', items: [
    { q: 'Labels or logins: what is a person here?', a: [
      "A person is a label on holdings: whoever imports or types an entry owns it. Someone who can sign in sees only their own, and an admin sees everyone. A person can also be a label only, with a name and no sign-in, for a child or a parent whose holdings you keep but who never opens the app. The admin adds either kind under Settings and can give a login a name and a relation.",
      "This is where the app differs from a browser-only tracker on purpose: a member here is a real sign-in with their own view, not a tag.",
      "A new entry goes into the book of the person chosen in the switcher at the top; an admin on Family adds to their own, and a user always adds to their own. The import preview names the owner before anything is saved.",
    ] },
    { q: 'How does the family view add up?', a: [
      "The Family page shows each person's value, money put in, gain, return a year and mix, and the household's. A person's return is the pooled XIRR of their own holdings; the household's is the pooled XIRR of everyone's, not an average of the people. Shares are of the household's value.",
    ] },
    { q: 'Why is insurance outside the returns?', a: [
      "A policy is a record of cover and premiums, not an investment the app can price. Its surrender value, when it has one (an endowment or a ULIP), counts in net worth; term, health and vehicle cover have none and count nothing. No policy enters the returns, the targets or the market comparison. Totals count active policies only: a lapsed policy's cover is not cover you have.",
    ] },
    { q: 'What does Mark paid do?', a: [
      "It moves the next due date on by one premium period from the due date, not from today, so paying a few days late does not shift the anniversary. Premium reminders start 30 days before the date, again three days before, and stay until marked paid.",
    ] },
    { q: 'Can a person be removed?', a: [
      "Only once no holdings, assets or SIP plans carry their name: move the holdings to someone else as a transfer, or delete them, and then remove the person. Removing a login ends their access at once.",
    ] },
  ] },

  { key: 'data', title: 'Backups, privacy and your data', icon: 'lock', items: [
    { q: 'Where does my data live?', a: [
      "On the family's own server, in one database. The browser keeps a copy of the last figures it saw so a page opens at once, and that copy is cleared when you sign out. Nothing is sent to a third party except the symbols looked up for prices, the Google sign-in check and the text of a notification you turned on.",
    ] },
    { q: 'How are backups made?', a: [
      "A compressed copy of everything the family typed or imported is kept inside the database once a day: the last fourteen days, then one a month for a year. Settings lists them; going back to one puts today's state in as the newest backup first, so a restore can be undone. Download one now and then and keep it somewhere else; market prices are left out because they can be fetched again.",
    ] },
    { q: 'How long does a sign-in last?', a: [
      "A session renews itself once a day while in use, for up to six months; a device unused for thirty days signs in again. Lost a phone? Settings has Sign out on every device, which ends every session of yours at once, this one too.",
      "Signing out clears the session, who you are, the chosen member and every cached figure from the device. Theme, hidden amounts, the sidebar width and the Nominal or Real switch are device preferences and stay.",
    ] },
    { q: 'What do the alerts send?', a: [
      "Two kinds, each off until you turn it on in Settings: a notification when a holding moves sharply in a day, and a morning reminder naming what newly needs doing, taken from the same to-do list the app shows, at most three things and each thing once. On a phone the app has to be on the Home Screen to receive them. The notification text is all the push service sees.",
    ] },
    { q: 'What does feedback send?', a: [
      "Your message, the page you were on and your browser's version, stored with your sign-in so the admin knows who to answer. No holding, folio, balance or PAN is attached, so describe a number rather than pasting it. The admins are told by notification and read it in Settings.",
    ] },
  ] },
];
