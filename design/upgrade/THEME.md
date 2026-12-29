# Theme: liquid glass

Decided 28 Dec 2026. The upgraded app keeps the InvestApps page structure (see `../reference/investapps-tracker/`) but
not its flat palette. Panels are translucent glass over a deep gradient; depth comes from blur, a hairline highlight
and a soft shadow, never from heavy borders. Dark is the default; light is a real second theme, not an inversion.

## Rules that do not change with the theme

- Text 14 px or larger; anything tappable 44 px or taller; no capitals-only labels except the 12 px card eyebrow,
  which carries `aria-label` text in sentence case.
- Numbers in tables and tick labels use `font-variant-numeric: tabular-nums`; hero and tile values use proportional.
- Motion is short (120 to 200 ms) and off under `prefers-reduced-motion`. Blur is dropped under
  `prefers-reduced-transparency` and on devices that do not support `backdrop-filter`, where panels fall back to the
  opaque `--card-solid`.
- Status (good, warning, serious, critical) always pairs colour with an icon and a word.

## Tokens

Defined on `:root` (dark) and `:root[data-theme="light"]`. The stored choice lives in `localStorage['theme']`; with no
choice the OS preference applies.

| Token | Dark | Light | Used for |
|---|---|---|---|
| `--bg-0` | `#070b16` | `#eef2f8` | page base |
| `--bg-glow-1` | `rgba(45, 212, 191, .18)` | `rgba(13, 148, 136, .14)` | top-left radial glow |
| `--bg-glow-2` | `rgba(124, 58, 237, .16)` | `rgba(99, 102, 241, .12)` | bottom-right radial glow |
| `--glass` | `rgba(17, 25, 44, .62)` | `rgba(255, 255, 255, .62)` | panel fill (with 18 px blur, 140% saturate) |
| `--glass-2` | `rgba(24, 34, 58, .55)` | `rgba(255, 255, 255, .45)` | inset blocks, table head, inputs |
| `--glass-hi` | `rgba(255, 255, 255, .10)` | `rgba(255, 255, 255, .85)` | 1 px top highlight line |
| `--card-solid` | `#111a2e` | `#ffffff` | fallback when blur is unavailable; also the chart surface for validation |
| `--line` | `rgba(255, 255, 255, .09)` | `rgba(15, 23, 42, .10)` | hairlines |
| `--line-2` | `rgba(255, 255, 255, .16)` | `rgba(15, 23, 42, .18)` | input and chip borders |
| `--text` | `#eef2f7` | `#0f172a` | primary ink |
| `--text-2` | `#b6c0d0` | `#3b4a63` | secondary ink |
| `--muted` | `#8391a7` | `#64748b` | eyebrows, captions, ticks |
| `--accent` | `#2dd4bf` | `#0d9488` | the one action colour: active nav, primary buttons, links |
| `--accent-ink` | `#06201c` | `#ffffff` | text on an accent fill |
| `--accent-soft` | `rgba(45, 212, 191, .14)` | `rgba(13, 148, 136, .12)` | active pill, selected row |
| `--good` | `#53c556` | `#006c10` | gains, on-track (text) |
| `--bad` | `#f87171` | `#dc2626` | losses, short (text) |
| `--warn` | `#fbb315` | `#b45309` | amber notices |
| `--shadow` | `0 18px 50px rgba(0, 0, 0, .45)` | `0 14px 40px rgba(15, 23, 42, .10)` | panels and modals |
| `--radius` | `18px` | same | panels |
| `--radius-sm` | `12px` | same | inputs, chips, buttons |
| `--sidebar` | `248px` | same | expanded sidebar width; `72px` collapsed |
| `--topbar` | `60px` | same | |

Glass recipe for a panel:

```css
.panel { background: var(--glass); backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%);
  border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow), inset 0 1px 0 var(--glass-hi); }
@supports not (backdrop-filter: blur(1px)) { .panel { background: var(--card-solid); } }
@media (prefers-reduced-transparency: reduce) { .panel { background: var(--card-solid); backdrop-filter: none; } }
```

The page background is `--bg-0` with two fixed radial glows (`--bg-glow-1` at 10% 0%, `--bg-glow-2` at 90% 100%) so the
blur has something to diffuse. Glows are `position: fixed` and never scroll.

## Type

- Family: `'Geist Variable', system-ui, -apple-system, 'Segoe UI', sans-serif` (already bundled).
- Page title 22/600. Panel eyebrow 12/700, letter-spacing .08em, `--muted`, upper-case via CSS only.
- Stat tile: label 12.5/600 `--muted`; value 26/700 (22 on phones); sub-line 13.5 `--text-2`.
- Body 15/400, table cells 14, captions 13.5. Line-height 1.45.

## Charts

Chart surface for validation is `--card-solid` (`#111a2e` dark, `#ffffff` light). Categorical slots, fixed order and
never cycled (validated 28 Dec 2026 with the dataviz validator on both surfaces; light mode slots 2 to 5 need direct
labels or a table view, which every chart offers):

| Slot | Dark | Light | Assigned to |
|---|---|---|---|
| 1 blue | `#338ced` | `#257de0` | Indian equity |
| 2 orange | `#e76624` | `#f47230` | Mutual funds |
| 3 aqua | `#00a888` | `#00b894` | Global equity |
| 4 yellow | `#d28e05` | `#f2a600` | Gold, silver, commodities |
| 5 magenta | `#e24d8b` | `#ee7fac` | P2P lending |
| 6 green | `#0aac23` | `#008a17` | EPF, PPF, NPS |
| 7 violet | `#9887ef` | `#6a4ce2` | Others (FD, bonds, cash) |
| 8 red | `#eb6263` | `#ec4647` | reserved: loans and what is owed |

Effective allocation uses slots 1 (equity), 7 (debt) and 4 (alternate). Sequential ramps are one hue (blue);
diverging is blue to red with a neutral grey midpoint. "You" versus "the market" is always slot 1 solid against a
dashed `--muted` line, so the comparison never depends on hue.

Mark rules: 2 px lines, 4 px rounded bar ends, a 2 px surface gap between stacked segments, crosshair and tooltip on
every line chart, a per-segment tooltip on donuts and bars, a "view as table" toggle on every chart, legend for two or
more series, labels in text ink never in the series colour.
