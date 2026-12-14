# SkillTrack Design System

Calm, precise and editorial. White is dominant. Deep navy carries type and navigation. Indigo is the
single accent. Surfaces use very light blue-lavender tints. Amber and red are status colours only.

## Colour

| Token | Value | Use |
|---|---|---|
| `--navy` | `#0c1d3d` | Headings, primary buttons, completed topics, navigation emphasis |
| `--text` | `#17213a` | Body text |
| `--muted` | `#5b6680` | Secondary text |
| `--subtle` | `#8a93a8` | Labels, captions, placeholders |
| `--indigo` | `#4f46e5` | Primary accent: links, active states, progress, focus |
| `--indigo-50` / `-100` | `#eef0fd` / `#dfe2fb` | Accent tints, active backgrounds |
| `--surface-tint` | `#f6f7fc` | Lavender-blue surface for empty states and rails |
| `--line` / `--line-strong` | `#e4e8f2` / `#cfd6e6` | Borders and dividers |
| `--amber` | `#a15c07` on `#fdf6ea` | Roadmap suggestion banners only |
| `--red` / `--green` | `#b42318` / `#17653a` | Errors and pass/fail status only |

Rules: no rainbow charts, no decorative blobs, one gradient (the sign-in hero), no glassmorphism.
The topbar uses a single light blur for legibility; nothing else is translucent.

## Typography

System UI stack (no web-font download, so no extra external request). Scale: 12, 14, 16, 18, 22, 28,
36 px. Headings use weight 650 with `-0.02em` tracking. Eyebrows are uppercase, 12 px, weight 600,
tracked `0.08em`, in indigo. Numbers use tabular figures in tables, scores and metrics.

## Spacing, radius, elevation

- Spacing scale: 4, 8, 12, 16, 24, 32, 48, 64 px (`--s-1` to `--s-8`).
- Radius: 6 px controls, 10 px option tiles, 14 px cards. No larger rounding anywhere.
- Elevation: one small shadow for cards and a second for the sticky answer counter. Nothing else.

## Layout

- Desktop: 248 px sidebar, compact 60 px topbar, content up to 1120 px wide.
- Under 900 px: the sidebar becomes a drawer opened from the topbar. It closes with Escape or the scrim.
- Sign-in and password reset use a split layout: navy hero on the left, form on the right. Under 900 px
  the hero collapses above the form.
- Navigation is role-specific. Learners see Dashboard, Courses, Roadmap, Practical Labs, Learning Goals,
  Planner, Progress and Skills. Faculty see Monitoring and Courses only.

## Components

Buttons: `.btn--primary` (indigo), default (navy), `.btn--secondary` (outlined), `.btn--ghost`, `.btn--sm`.
Cards: `.card`, `.card--flat`, with `.card__header`. Badges: `.badge` with `--indigo`, `--navy`, `--green`,
`--red`, `--amber`, `--outline`. Progress: `.progress` with `--value`. Metrics: `.metric`, grouped in `.stat-row`.
Tables: `.table` inside `.table-wrap`. Empty states: `partials/_empty.html`. Page headers:
`partials/_page_header.html`. Alerts: `.alert--error`, `--success`, `--info`.

Assessments: `.tier-tabs` for Easy/Medium/Hard, `.question-card` with `.option` tiles (the radio is visually
hidden but stays keyboard operable), `.answer-counter` sticky with live progress. Results: `.score-ring`
with a stroke-dash animation, `.review` list with verdict icons.

Roadmap: SVG nodes with three states (completed filled navy, ongoing indigo outline, upcoming dashed).
The amber dot marks a suggestion. Connectors draw in on first appearance.

Workspaces (labs, goals, planner, skills): `.workspace`, `.upload-zone`, `.goal-preview`, `.week`,
`.time-block`. These show structure with skeleton placeholders and phase labels. They never display
invented figures.

## Icons

One inline SVG sprite (`partials/_icons.html`), 24-unit grid, 1.75 stroke, round caps and joins. Referenced
with `<use href="#i-name">`. No icon font and no external icon request.

## Motion

Selective and purposeful:

| Where | Motion | Trigger |
|---|---|---|
| Roadmap nodes | Fade in, staggered | First appearance only (tracked in JavaScript) |
| Roadmap connectors | Draw in | First appearance only |
| Roadmap nodes | Gentle 2 px float | Continuous, roadmap only, disabled under reduced motion |
| Progress bars | Grow from zero | Page entry |
| Score trend | Line draws, then area fades in | Page entry |
| Score ring | Arc fills | Result page entry |
| Buttons and links | 1 px press, colour transition | Hover and press |

Everything else is static. No animated page transitions. `prefers-reduced-motion` removes all animation and
shows final values immediately.

## Accessibility

- Visible focus ring on every interactive element (`:focus-visible`), using the accent tint.
- Icons are decorative (`aria-hidden`) and paired with text labels.
- The password toggle announces its state through `aria-pressed` and a changing label.
- Roadmap nodes are keyboard operable (Enter and Space) and labelled with their status.
- Navigation marks the current page with `aria-current`.
- Mouse-down on a roadmap node does not move focus, so the graph does not jump when a node is clicked.

## Maintainability

Templates use shared partials for shell, icons, page headers, flash messages and empty states. Styling is in
one token-based stylesheet (`static/css/app.css`) in fixed sections. JavaScript has one job per file:
`app.js` (navigation drawer and entrance animations), `login.js` (password toggle), `assessment.js` (answer
counter), `roadmap.js` (graph). No framework and no build step.

## Themes (light and dark)

Light is the default. The dark theme is charcoal and deep navy, never pure black. Tokens are defined once per theme in `static/css/app.css`.

| Role | Light | Dark |
|---|---|---|
| Page surface | `#ffffff` | `#12151d` |
| Card surface | `#ffffff` | `#1a1f2c` |
| Heading text | `#0c1d3d` | `#eef1fa` |
| Body text | `#17213a` | `#d9deeb` |
| Accent text | `#4338ca` | `#a5b4fc` |
| Primary button | `#0c1d3d` (hover indigo) | `#4f46e5` (hover `#6366f1`) |

Contrast is tested, not assumed. `accounts/test_theme.py` computes the WCAG ratio for every text and surface pair in both themes and requires at least 4.5:1. Brand colours on the sign-in panel are fixed in both themes.

Switching is immediate, and a short colour transition is applied. Reduced-motion users get no transition. The toggle is a button with a state-aware label and `aria-pressed`, and it works without JavaScript.
