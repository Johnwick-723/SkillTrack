# Phases 5 and 6, and the theme system: verification record

## Automated tests

Full suite: **300 tests, all passing** (`python manage.py test`).

| App | Tests | What they cover |
|---|---|---|
| accounts | 89 | Authentication, theme persistence, both themes on every page, colour contrast |
| courses | 49 | Scoring, integrity, attempts, permissions (from earlier phases) |
| roadmap | 33 | Statuses, suggestions, permissions (from earlier phases) |
| labs | 41 | Upload validation, filename sanitising, storage keys and path safety, owner-only downloads, response headers, append-only resubmissions, unique credit, activity events |
| skills | 22 | Approved configuration, theory and practical points, labs-only cases, exact level boundaries, link constraints |
| goals | 32 | Every target type, weighting, the 100% display rule, rounding cap, constraints, ownership, faculty denial |
| planner | 19 | Time validation, timezone handling, meaningful-completion rules, no duplicate events, deletion protection, ownership |
| activity | 5 | Uniqueness, immutability, timezone dates, assessment events including failed attempts |
| core | 10 | Navigation and sections |

Migrations: `makemigrations --check` reports no changes. Deploy-mode check: only the two HSTS warnings, both intentional.

## Browser verification

Run against the Django development server in headless Chromium (light and dark). **30 of 30 checks pass, with no console or page errors.** Checks include:

- Labs: upload through the real form; download headers (attachment, octet-stream, nosniff, no-store) read from the browser; file content matches the upload; a resubmission adds exactly one version; the labels say self-attested.
- Goals: goal creation; course target added; the incomplete goal never shows 100%.
- Planner: block created; meaningful completion acknowledged.
- Theme: first-time default is light; toggle applies at once; the choice survives reload and navigation; every learner page renders in dark mode.

Screenshots (`docs/screenshots/phase5-6/`): 17 captures of labs, lab detail, goals, planner, progress, skills, roadmap, assessment, dashboard, courses and sign-in, in light and dark.

## Defects found and fixed during this milestone

These were found by the tests or by inspecting screenshots, and fixed before packaging:

1. **Corrupted colour tokens.** A global replacement of `#fff` also matched the start of `#ffffff` in the token definitions, producing invalid values such as `var(--surface-card)fff`. The browser would have discarded them. The contrast test caught it.
2. **Lab detail template** called a filter that does not exist. Found in review before the first render.
3. **Completed planner blocks** were struck through, which reads as cancelled.
4. **Link-style buttons** (logout, theme toggle, Remove, Reopen) rendered as navy primary buttons, because the global submit-button rule overrode them.
5. **Primary buttons** in dark mode used a light indigo, giving low contrast for white text.
6. **Number, date and time inputs** were unstyled.
7. **Test-helper errors**, which I corrected: a boundary test asked for a score above 100%, a lab link was created twice, and one goal test expected the wrong partial value (the correct value is 0 when there is no practical evidence, per the approved rule).
8. **Browser-test state.** Early browser runs failed because a previous run left the test learner's theme set to dark. The test now resets its state at the start of each run. This was a test-state issue, not an application fault.

## Known limitations

- Faculty cannot yet view lab submissions or goals. This is Phase 7 monitoring work.
- Streak calculation is not implemented. Events are recorded. Phase 7 must count only currently completed and meaningful blocks.
- `SkillSnapshot` is not populated until Phase 7.
- Overlapping planner blocks display overlapping, with no column packing.
- Uploads are not malware-scanned. Downloads are attachments with a sandboxed policy, but scanning is recommended before production.
- Cloudflare R2 is not wired. The storage module is the single seam to replace.
- The skill map, lab definitions and checklists are starter content, and the skill map is my assumption.
- Browser testing is Chromium only. Contrast was checked for the token pairs and for the rendered pages I captured, not for every pixel.
- There are no modals in the application. Dropdowns are native selects, styled to match.
