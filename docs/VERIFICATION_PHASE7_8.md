# Verification record: Phases 7 and 8

## Automated tests

Full suite: **396 tests, all passing** (`python manage.py test`). Run from the working project and from a clean extraction of the ZIP.

| App | Tests | Coverage |
|---|---|---|
| accounts | 89 | Authentication, theme, contrast, both themes on every page |
| activity | 32 | Streak rules, timezone boundaries, planner reopen, recalculation, timeline, uniqueness, immutability |
| monitoring | 53 | Faculty read-only enforcement, cross-user access, enumeration, reminders and cooldown, rollback on failure, notifications, inactivity, CSRF |
| labs | 41 | Uploads, storage safety, owner-only downloads, history, events (Phase 5) |
| courses | 49 | Scoring, integrity, attempts (earlier phases) |
| skills | 29 | Engine, boundaries, link constraints, snapshots (Phases 5–7) |
| goals | 32 | Target types, weighting, display rule, access (Phase 6) |
| planner | 19 | Time rules, completion, meaningful events (Phase 6) |
| roadmap | 33 | Statuses, suggestions (Phase 4) |
| core | 10 | Navigation |

Migrations: `makemigrations --check` reports no changes. Deploy-mode check: only the two HSTS warnings, both intentional.

## Browser verification

Run against the development server in headless Chromium.

- **Phase 5–6 regression suite:** 30 of 30 checks pass.
- **Phase 7–8 suite:** 24 of 24 checks pass. The run covers a meaningful planner completion and a lab upload by the learner, streak and activity filtering, the faculty overview with inactivity status, the learner detail page, the Chart.js trend, a faculty reminder, the cooldown message, a faculty POST returning 403, a read-only lab download, the bell count, the notification list, marking read, and no horizontal overflow on a 390 px phone for the notification, activity and faculty pages.
- **Console and page errors:** none for either suite, other than the deliberate 403 responses the access tests trigger.

Screenshots: `docs/screenshots/phase7-8/`, covering the learner's progress, activity, notifications before and after reading, the faculty overview, the learner detail (top and skills and chart), the faculty reminders page, and the phone views.

## Defects found and fixed during this milestone

1. The monitoring service imported a module that does not exist, and contained an unnecessary dynamic import. Both were caught before the first run and corrected.
2. Streak tests tied events to a fixed calendar date and so depended on when they ran. They now anchor to the learner's real local today.
3. Immutability tests expected Python's `PermissionError`, but the models raise Django's `PermissionDenied`. The tests were corrected to match.
4. A theme test expected HTTP 200 for a form post. The correct response is a redirect to the safe next URL. The test was corrected.
5. The browser run was blocked by a reminder cooldown left from an earlier run. The cooldown was correct, so the test now resets its state before each run.
6. Two browser checks used the wrong selectors: a hard-coded learner ID, and a filter check that matched dropdown text. Both were corrected.
7. The "Mark as read" control was a navy primary button. It is now a secondary button.

## Not verified

- **PostgreSQL concurrency.** The cooldown was not tested against PostgreSQL under concurrent requests. The SQLite tests show sequential behaviour only. This is reserved for Phase 10.
- **Real mobile devices.** Mobile checks used a 390 px emulated viewport in Chromium.
- **Other browsers.** Chromium only.

## Known limitations

- Skill snapshots capture one value per skill per day, taken at the first qualifying activity that day.
- Overlapping planner blocks overlap visually, with no column packing.
- The skill chart is sparse until more than one day of history exists.
- Reminders are in-app only, and the faculty cannot see whether a learner has read them. The approved design did not require read receipts.
- The monitoring overview shows the bell and theme controls to faculty. Faculty receive no notifications of their own, but the controls are present.
