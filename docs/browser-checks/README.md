# Browser checks

Headless Chromium scripts used to verify the running application. They drive the real pages with puppeteer-core and `@sparticuz/chromium`. They are not part of the Django test suite.

Setup: `npm install puppeteer-core @sparticuz/chromium` in a folder outside the project, and copy these files there. Start the development server on 127.0.0.1:8000 with the demo data loaded (see the README). Each script expects the demo accounts (Giri and George) and resets its own state where needed.

- `nav-accept.mjs`: motion and navigation acceptance. Clicks every sidebar item three times, checks for shell animations and full-opacity content after each switch, checks the dashboard on return, checks the named transitions, checks module animations still run, checks reduced motion, and checks the mobile drawer.
- `e2e56.mjs`: Phases 5–6 flows and the theme toggle, in light and dark.
- `e2e78.mjs`: Phases 7–8 flows for both roles, including reminders, the cooldown, notifications and phone widths.
