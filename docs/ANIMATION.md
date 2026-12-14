# Motion and navigation rules

## The rule

Navigation is instant. Moving between modules shows the destination page at once, with no fade, slide, zoom, route transition, page wrapper animation, sidebar effect, or full-page loading animation.

Animation exists only inside a module, and only where it gives feedback about that module's data.

## What is animated, and where

| Location | Motion | Trigger |
|---|---|---|
| Dashboard | None | — |
| Courses, assessments, labs, goals, planner, skills, activity | Restrained hover and press feedback on buttons and tiles only | Pointer or keyboard |
| Progress | Course and goal bars grow to their values; the score trend draws in; summary cards float subtly | Visiting the Progress page only |
| Roadmap | Revealed nodes fade in and their connectors draw in when a node expands; the node whose status changed gets a brief ring; nodes float gently | Expansion and status changes; a plain visit does not replay the entrance |
| Shell (sidebar, top bar, page wrappers, mobile drawer) | None. The drawer appears instantly | — |
| Theme switch | A short colour transition while the switch happens only | Clicking the theme toggle |
| Reduced motion | All module animations stop and show final values | `prefers-reduced-motion: reduce` |

## How it is enforced

- **Shell templates carry no animation hooks.** `base.html`, the sidebar, the top bar and the page header are checked by a test.
- **Only the Progress template carries animation hooks.** Its animations run only inside `[data-chart-scope]`, a scope that exists only on that page. Other pages never run that code.
- **The stylesheet has no transitions on the sidebar, top bar, page wrappers or navigation links.** A test checks these blocks with comments removed.
- **The theme transition is opt-in.** The `theme-switching` class is added for 300 ms during a toggle and removed afterwards.
- **Roadmap entrance is expansion-only.** The first render marks every visible node as seen without animating it. Later renders animate only nodes that are newly revealed.
- **There are no route-change listeners.** No script uses `pushState`, `popstate` or `hashchange`. A test checks this.

## Verification

Run `docs/browser-checks/nav-accept.mjs` against the running application. Its results on the packaged build are recorded in `docs/VERIFICATION_NAVIGATION.md`.
