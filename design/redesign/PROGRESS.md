# Progress and decisions (read this first when resuming)

## What the owner asked for

- Personal and family use, under five people, mostly on a phone. Simple, few taps, all the needed information, no walls
  of text, no flashy colours, no plain white, no heavy effects, everything aligned.
- Calculations must be right in every case, and future changes should be rare.
- Finished work is committed and pushed to `claude/epic-euler-9h92ln`. No pull request unless asked; never push to `main`.

## The design: Layers

The whole portfolio is one picture. Each group is a layer over the years, as thick as it is worth, leading to its name on
the right; opening a layer turns the page that colour. Colours, type and spacing are in `frontend/src/styles.scss`, group
colours in `data/words.ts`. Text is 14px or larger, anything tappable is 44px or taller, no capitals-only labels.

Three places: **Home, Add, Review**. History, reports, family and Settings are behind the name at the top.

## Done

1. Calculation audit and missing entries: demerger, merger, rights (an ordinary buy), buyback, family transfer
2. Missing assets: PPF, gold bonds, physical gold, bank, property, insurance, loans
3. Tax: loss carry-forward, holding periods by date, surcharge, 31 January 2018 prices; one dated rates table
4. Daily backups with restore; tests on every push
5. Any-statement import, entries that were due, typed entries
6. New screens; old screens and the server code only they used removed (332 responses compared, no figure changed)
7. Accessibility scan (axe, WCAG 2.2 AA) clean on 20 screen states; checked at 320px, 390px and desktop

8. Security review: attack tests, strict browser rules, shorter sessions, sign out on every device, current packages

## Worth knowing

- Tax is an estimate. It leaves out brokerage and STT, the old regime's rebates and US estate or dividend tax credits.
- EPF (by year) and PPF (by quarter) rates in `rates.py` were checked against published histories in December 2026.
- Add the new year's EPF rate, a changed PPF rate (or move `PPF_KNOWN_TO` on), and any Budget change, to `rates.py` when announced.
- Google sign-in, phone notifications and live prices cannot be tried in the build sandbox.
