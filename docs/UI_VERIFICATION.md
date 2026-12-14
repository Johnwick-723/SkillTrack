# UI Redesign: Verification Record

## How it was verified

- The application was run with the Django development server and driven by headless Chromium
  (puppeteer-core with @sparticuz/chromium), not only by inspecting files.
- Browser suite: 39 of 39 flows pass across learner and faculty roles, 14 learner pages, the assessment
  submission, roadmap interaction and persistence, logout, faculty access control and the mobile drawer.
- No page errors. Console entries are the five deliberate 403 responses from the faculty access tests.
- Automated tests: 167 pass. Migrations: no changes. System check: clean.

## Markers that identify the redesigned files

These can be checked with `grep` against the ZIP to confirm which version a copy contains.

| File | Redesign marker |
|---|---|
| `templates/base.html` | includes `partials/_sidebar.html` and `partials/_topbar.html` |
| `templates/partials/_sidebar.html` | role-aware `nav_items` and brand mark |
| `templates/base_auth.html` | `auth__hero` split layout |
| `templates/registration/login.html` | extends `base_auth.html`; password toggle |
| `templates/core/dashboard.html` | `stat-row` summary; faculty branch uses `Open monitoring home` |
| `templates/core/progress.html` | `progress-floats`, `data-draw`, `data-animate-to` |
| `static/css/app.css` | `.sidebar`, `.auth__hero`, `.score-ring`, `.float-subtle` |
| `static/js/app.js` | navigation drawer and entrance animations |
| `static/js/roadmap.js` | `seenNodes` entrance tracking; mousedown focus guard |

## Screenshots (docs/screenshots/)

| File | Shows |
|---|---|
| `ui-01-login.png` | Split-layout sign-in page |
| `ui-02-squaddie-dashboard.png` | Learner dashboard with real counts |
| `ui-03-faculty-dashboard.png` | Faculty read-only monitoring dashboard |
| `ui-04-courses.png` | Course catalogue |
| `ui-05-roadmap.png` | Roadmap graph and status panel |
| `ui-06-progress.png` | Progress analytics (full page) |
| `ui-07-faculty-courses.png` | Faculty view of the catalogue |

Earlier captures (`01`–`23`) document the same flows at other states, including assessment, result and mobile.

## Known limits

- Bootstrap is not used. The stylesheet is hand-written, as recorded in the design system document.
- Verified in Chromium only, at 1440 px and 1366 px desktop widths and 390 px mobile width.
- The full-page Progress capture shows the sidebar ending early. That is a capture artefact of a sticky,
  viewport-height sidebar, not a layout fault in a live browser.
- Practical Labs, Learning Goals and Planner are layouts only, with no backend behaviour, as agreed.
