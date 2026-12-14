# Verification: navigation and motion

## Browser acceptance (`docs/browser-checks/nav-accept.mjs`)

**16 of 16 checks pass**, with no console or page errors.

- **Sidebar switches are instant.** Every sidebar item was clicked three times, in order (27 navigations). After each switch the shell had no running animation, and the content was at full opacity with no transform. Zero failures.
- **Named transitions.** Dashboard → Courses, Dashboard → Planner, Courses → Progress and Planner → Roadmap each show no transition.
- **No replay on return.** After visiting Progress, returning to the Dashboard starts no animation.
- **Module animations still work.** Progress draws its chart, its summary cards float, and its bars are driven to their calculated values. Roadmap nodes float, and expanding a node animates the children it reveals. A plain visit to the roadmap does not replay its entrance.
- **Reduced motion.** The roadmap float stops, and Progress shows final values with nothing animating.
- **Mobile drawer.** Opens with no slide transition (duration 0 s).

Animations observed per module on a full sweep of the sidebar: Progress runs `floatSubtle`. All other modules run none on load. Roadmap motion is generated when the graph renders and when nodes expand.

## Regression suites

- Phase 5–6 flows and theme toggle: 30 of 30 pass.
- Phase 7–8 flows for both roles, including reminders and notifications: 24 of 24 pass.
- Automated test suite: all pass, including six new motion-rule tests.

## Test-state notes

Two browser checks needed correcting during the work. The sidebar count included the Profile link, which the test had omitted. The Progress chart checks needed real learner data, because a fresh account correctly shows an empty state. Neither was an application fault.

## Limits

Chromium only. Motion was checked by reading the browser's running animations and computed styles, not by watching frame-by-frame video.
