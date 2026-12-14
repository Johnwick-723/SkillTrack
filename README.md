# SkillTrack: Personal Skill Development and Faculty Monitoring

## Status

| Area | Status |
|---|---|
| Phase 1: Foundation | Complete |
| Phase 2: Authentication and permissions | Complete, corrected (see Changes below) |
| Phase 3: Courses and MCQ assessments | Complete |
| Phase 4: Interactive roadmap | Complete, with one flagged assumption (see docs/TECHNICAL.md) |
| Phase 5: Practical labs and uploads | Not started |
| Phase 6: Goals, skills, planner | Not started |
| Phase 7: Streaks, dashboards, monitoring | Not started |
| Phase 8: Reminders and notifications | Not started |
| Phase 9–10: Full testing, PostgreSQL, deployment | Not started |

## Changes in this version

- **No forced first-login password change.** The `must_change_password` field, its middleware and every restriction tied to it were removed. Successful login goes straight to the role's dashboard: squaddie to `/dashboard/`, faculty to `/monitor/`. A safe `next` URL is respected.
- **Forgot password.** Email is not configured in V1, so reset codes are issued by an administrator. See "Forgot password" below.

## Windows PowerShell setup

Run these from the project folder. Python 3.12 or newer is recommended.

    py -3.12 -m venv venv
    .\venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    Copy-Item .env.example .env

If PowerShell blocks the activation script, run this once and then try again:

    Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

Set the development flag for this terminal session, then prepare the database and content:

    $env:DJANGO_DEBUG = "1"
    python manage.py migrate
    python manage.py load_course_content
    python manage.py load_roadmaps

Create the two initial accounts. Choose your own passwords; they are read from the environment and never stored in source code:

    $env:INITIAL_SQUADDIE_PASSWORD = "choose-a-password-for-giri"
    $env:INITIAL_FACULTY_PASSWORD = "choose-a-password-for-george"
    python manage.py seed_initial_accounts

Run the server and open http://127.0.0.1:8000/ :

    python manage.py runserver

Run the test suite:

    $env:DJANGO_DEBUG = "1"
    python manage.py test

Check that the migrations match the models:

    python manage.py makemigrations --check --dry-run

## Production-style settings

With `DJANGO_DEBUG=0` the application refuses to start unless `DJANGO_SECRET_KEY` is set, and it turns on HTTPS redirects, secure cookies and HSTS. Set these in `.env` or the hosting platform, never in source:

- `DJANGO_DEBUG=0`
- `DJANGO_SECRET_KEY`: a long random string
- `DJANGO_ALLOWED_HOSTS`: for example `yourapp.onrender.com`
- `DJANGO_CSRF_TRUSTED_ORIGINS`: for example `https://yourapp.onrender.com`
- `DJANGO_TRUST_X_FORWARDED_FOR`: defaults on when DEBUG is off, for Render's proxy

PostgreSQL is configured at deployment (Phase 10). Local development uses SQLite.

## Sign-in, lockout and forgot password

- Login has a show/hide password toggle.
- Five failed attempts within 15 minutes lock an account for 15 minutes. Failed attempts from one IP are limited to 20 per 15 minutes. Unknown usernames follow the same rule, so the response never reveals whether an account exists.
- Passwords have no complexity rules. Protection comes from the rate limits and from choosing a strong password.

### Forgot password

Email reset is not part of V1, so the reset flow works without email:

1. The user asks an administrator for a reset.
2. The administrator runs:

       python manage.py issue_password_reset Giri

   The command prints a one-time code. It is shown once and only its hash is stored.
3. The administrator passes the code to the user through a trusted channel.
4. The user opens **Forgot password?** on the login page, enters the code, and chooses a new password. The page has no username field, so a username alone can never reset an account.

Codes expire after 30 minutes and work once. Issuing a new code invalidates earlier ones. Wrong-code attempts are limited to 10 per IP in 15 minutes. Issuing, completing and failing a reset are all written to the audit log. Changing the password also signs out existing sessions.

## Roles and access

| Area | Squaddie (Giri) | Faculty (George) |
|---|---|---|
| Dashboard, courses, assessments, roadmap | Full access to own records | 403 |
| Monitoring home `/monitor/` | 403 | Read-only |
| Catalogue (course list and course pages) | Yes | Yes, read-only, no attempt history |
| Write requests from Faculty | n/a | 403 (only the reminder endpoint, Phase 8, is exempt) |

## Courses and assessments (Phase 3)

- Five courses, each with Easy, Medium and Hard tiers, all multiple choice.
- The server grades every attempt from stored correct answers. Scores, pass flags and correctness sent by the browser are ignored.
- A submission is rejected unless every question in that course and tier is answered exactly once, and each choice belongs to its question.
- Each form carries a one-time attempt token. Double-clicks and replays cannot create a second attempt, and a database uniqueness constraint backs this up.
- Pass mark: 60%.
- Results show your answers, the correct answers, and history. Only the owner can view a result; anyone else gets 404.
- The bundled 60 questions are starter content for testing. Replace them with your own. The loader never deletes questions.

## Roadmap (Phase 4)

- Each course has five modules with subtopics, shown as an interactive SVG graph. Click a node with children to expand or collapse it. Select any node to view its details and change its status.
- Statuses are completed, ongoing and upcoming. Nothing changes a status automatically.
- A passed assessment can suggest completing a topic. The suggestion appears as an amber marker, and you accept or dismiss it.
- The suggestion link is an assumption that needs your confirmation; see docs/TECHNICAL.md.

## Commands

| Command | Purpose |
|---|---|
| `seed_initial_accounts` | Create the two initial accounts from environment variables. Never overwrites existing accounts. |
| `issue_password_reset <username>` | Print a one-time reset code. |
| `load_course_content` | Load the five courses and the starter question bank. Idempotent. |
| `load_roadmaps` | Load the roadmap topic trees. Idempotent. |

## UI and design

The interface follows the design system in `docs/DESIGN_SYSTEM.md`: a single token-based stylesheet, a
role-aware sidebar, split-layout sign-in, and selective motion that respects reduced-motion preferences.
Bootstrap is not used; the project has no Bootstrap dependency, and this was a deliberate choice to avoid
adding an unrequested framework. Screenshots of the running application are in `docs/screenshots/`.

## Test results

See docs/TECHNICAL.md for the complete test breakdown.

## Phases 5 and 6, and the theme system

Practical labs: upload any file (size limited, default 10 MB) with a checklist and an implementation explanation. Every resubmission is kept in an append-only history. Files are private, download only by their owner, and always sent as attachments. Labs are self-attested, never verified.

Skills: estimated proficiency from MCQ results and self-attested labs, calculated with the approved formula. Theory and practical are shown separately.

Learning goals: course, lab and skill targets with weighted, calculated progress. Incomplete goals never show 100%.

Planner: a weekly calendar with time blocks in your timezone. A block counts toward activity only when you complete it and mark it meaningful.

Theme: light by default, with a dark theme. Use the sun and moon control in the top bar. Your choice is saved to your profile when signed in and to a cookie otherwise.

### Setup additions

    python manage.py load_labs
    python manage.py load_skills

Lab files are stored in `private_uploads/` by default (git-ignored). Set `LAB_STORAGE_ROOT` to use a different private volume, and `LAB_UPLOAD_MAX_BYTES` to change the size limit.

See `docs/TECHNICAL.md` for design decisions, `docs/DESIGN_SYSTEM.md` for the theme tokens, and `docs/VERIFICATION_PHASE5_6.md` for the test and browser results.


## Phases 7 and 8: streaks, faculty monitoring, reminders

Streaks: overall and per-course streaks count consecutive local days with a qualifying activity: a completed assessment, a lab submission, or a meaningful planner block you have not reopened. Logging in never counts. The activity timeline lists your own activity, with filters for type and course.

Faculty monitoring: George sees only the learners assigned to him. The overview shows inactivity (no successful login for more than three days), streaks and counts. The learner page shows assessments, labs, goals, skills, the skill trend chart, the activity timeline and reminder history. Every write from faculty returns 403, except sending a reminder.

Reminders: one per learner per 24 hours, in-app only. The cooldown is claimed with `INSERT ... ON CONFLICT DO NOTHING`, locked with `SELECT FOR UPDATE`, and checked against the database clock, all in one transaction.

Notifications: a bell in the top bar shows the unread count. Only the recipient can read or mark their notifications.

### Setup additions

    python manage.py link_monitoring George Giri

This assigns George to monitor Giri. Faculty can only see and remind assigned learners.

### Known limits

The cooldown's concurrency guarantee has been designed to hold on PostgreSQL, but it has not been verified there. SQLite cannot demonstrate it. Verify on PostgreSQL before production (Phase 10). See `docs/SECURITY_REVIEW.md`, `docs/VERIFICATION_PHASE7_8.md`, and `docs/TECHNICAL.md`.


## Navigation and motion

Navigation between modules is instant. There are no page, route or sidebar transitions. Animations exist only inside a module where they give feedback: the Progress charts and bars, and roadmap node expansion and status changes. Everything respects `prefers-reduced-motion`. See `docs/ANIMATION.md` for the rule and how it is enforced, and `docs/VERIFICATION_NAVIGATION.md` for the results.
