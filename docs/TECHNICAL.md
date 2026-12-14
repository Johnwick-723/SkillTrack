# SkillTrack: Technical Notes

## Architecture

    Browser -> HTTPS (TLS terminated by the host) -> Gunicorn -> Django -> PostgreSQL (production)
                                                               -> SQLite (local development)

Apps:

- `accounts`: custom user, profile and timezone, login and lockout, password change, forgot password, audit log, role decorators.
- `courses`: courses, questions, choices, assessments, grading, assessment views.
- `roadmap`: topic trees, per-user status, suggestions, SVG roadmap views.
- `core`: navigation, dashboard, faculty monitoring home, remaining placeholders.

## Permissions

Enforced on the server with decorators (`accounts/permissions.py`):

- `role_required(...)`: returns a redirect to login for anonymous users and 403 for the wrong role.
- `faculty_read_only(allow_writes=False)`: rejects non-read methods from Faculty. Only the reminder endpoint (Phase 8) may set `allow_writes=True`, and it enforces its own cooldown.

Templates hide links for convenience only. Every view checks the role itself.

## Schema summary

Phase 1–2 (accounts): `User` (custom), `Profile` (role, display name, timezone), `TimezoneChange`, `LoginAttempt`, `AccountLockout` (includes `window_started_at`, added to the approved schema for the 15-minute counter), `LoginEvent`, `AuditLog` (application-enforced append-only), `PasswordResetToken` (stores a SHA-256 hash, never the code).

Phase 3 (courses): `Course`; `Question` (unique per course, tier and text); `Choice` (unique text per question, and at most one correct choice per question, enforced by a partial unique index); `Assessment` (check constraints: counts valid, score 0–100, `passed` matches score ≥ 60, `attempt_token` unique); `AssessmentAnswer` (unique per assessment and question).

Phase 4 (roadmap): `Topic` (parent self-reference, same-course check in `clean()`, cycle check, optional `checkpoint_difficulty`); `TopicStatus` (unique per user and topic, status and suggestion values checked by the database).

## Schema additions beyond the approved design

| Addition | Reason |
|---|---|
| `AccountLockout.window_started_at` | Needed to measure the 15-minute failure window. |
| `PasswordResetToken` | Supports the admin-issued reset code flow. |
| `Assessment.attempt_token` (unique) | Blocks double submission at the database level, including simultaneous requests. |
| `Topic.checkpoint_difficulty` | Links a topic to an assessment tier so suggestions can be made. See the open decision below. |

## Assessment integrity

Grading happens in `courses/services.py`:

1. Parse `question_<id>=<choice_id>` fields. Ignore everything else. Reject repeated or malformed fields.
2. Reject any question outside this course and tier, any missing question, and any choice that belongs to a different question.
3. Compute correctness from `Choice.is_correct`, then the score rounded half-up to two places.
4. Create the assessment and its answers in one transaction, with the attempt token. A duplicate token raises an `IntegrityError`, which becomes a clear "already submitted" message.
5. Send `assessment_passed` after commit, only for a pass.

## Roadmap suggestions: assumption to confirm

The approved schema does not say which assessment or lab a topic is linked to. The implementation assumes a topic is linked to one course tier (`checkpoint_difficulty`). A passed assessment at that tier suggests completion, and the learner accepts or dismisses it.

Questions to confirm:

1. Is a per-tier link the right rule, or should a topic link to a specific question set or to a lab?
2. Which topics should carry a checkpoint? None are assigned by default, so no suggestions appear until you choose them in the admin.
3. Should a dismissed suggestion stay dismissed, or come back the next time the same tier is passed? Currently it comes back.
4. Lab-based suggestions cannot work until Phase 5.

## Known limitations

- Concurrency in the rate limiter is tested on SQLite only. SQLite serialises writes, so simultaneous requests cannot be exercised here. The account counter uses row locks, and the IP count is approximate under heavy concurrency. A PostgreSQL concurrency test is planned for Phase 10.
- Lockout can be triggered by anyone who knows a username. Giri waits 15 minutes. There is no unlock tool.
- The reset-code flow relies on an administrator passing the code securely.
- The roadmap UI has been syntax-checked and its layout logic reviewed, but it has not been exercised in a real browser.
- The composite "choice belongs to question" rule is enforced in the service layer and in `AssessmentAnswer.clean()`, not by a database constraint.
- Assessment-completed activity events for streaks are created in Phase 7.
- Faculty do not yet see learners' attempts or roadmap progress; that is the Phase 7 monitoring work.
- The starter question bank is placeholder content.

## Test coverage

Run with `DJANGO_DEBUG=1 python manage.py test`. Results are recorded in the test results section of the delivery notes.

---

## Phase 5: Practical labs (added in this delivery)

Models (`labs`): `Lab` (course, title, description, order, checklist). `LabSubmission` is append-only: `save()` refuses updates, `delete()` refuses, and each resubmission links to the previous one through `supersedes`. `status` is always `self_attested` (database check and model choice).

Storage (`labs/storage.py`): files live under `LAB_STORAGE_ROOT`, outside the static and media roots. Each file gets a random 32-hex key; the original filename is metadata only. Keys are validated against a strict pattern and resolved paths must stay inside the root. Writes use exclusive creation (`xb`), so an existing file is never overwritten. If the database write fails, the stored file is removed.

Validation (`labs/validation.py`): sizes are enforced from `LAB_UPLOAD_MAX_BYTES` (default 10 MB, configurable). Empty files are refused. Filenames are reduced to a safe basename, with control characters removed and unsafe characters replaced, and bounded in length. Any file type is accepted, as approved. The declared content type is normalised and is not trusted for anything security-relevant.

Download (`lab_download`): owner-only. Anyone else, including faculty, gets 404 (or 403 for faculty). Responses are `Content-Disposition: attachment`, `application/octet-stream`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`, and `Content-Security-Policy: default-src 'none'; sandbox`. Files are never rendered inline.

Credit: `skills.engine.practical_points_for` counts distinct linked labs with at least one submission, so resubmission never adds credit.

**Not yet implemented:** malware scanning, Cloudflare R2 (the storage module is the single seam to replace; see README), and faculty access to submissions (Phase 7 monitoring).

## Skill calculation engine (added in this delivery)

The approved formula is in `skills/config.py` and `skills/engine.py`. The engine was described in the approved design but was not in the codebase before this delivery, and goal skill targets depend on it. It uses `fractions.Fraction` throughout, so threshold comparisons are exact. Level boundaries are exact fractions: 3/10, 3/5, 17/20.

Starter skill map (`load_skills`): one skill per course (Core Python, Computer Networks, AWS, Cloud Computing, Django), linked to all three tiers of that course and to that course's labs. **This mapping is my assumption, not a recorded decision; please confirm it.**

`SkillSnapshot` is created for trend history but is not populated until Phase 7.

## Learning goals (added in this delivery)

`LearningGoal` and `GoalLink` implement the approved rules. Progress is calculated on read and never stored:

- Course target: passed tiers / 3, complete when all three are passed.
- Lab target: 0 or 1, complete when at least one submission exists.
- Skill target: min(theory progress, practical progress) for the chosen level, using exact fractions. Complete only when both required values are met.
- Goal: weight-averaged progress; complete only when every target is complete.
- Display: complete goals show `100.0`. Incomplete goals show `min(round(progress, 1), 99.9)`.

Interpretation: the approved schema listed `completed` as a goal status. The application never writes it. Completion is derived on read, so a stored status cannot drift from the records.

## Planner (added in this delivery)

`PlannerBlock` enforces `end_at > start_at` and a consistent `completed` / `completed_at` pair in the database. Times are entered in the user's timezone and stored in UTC. Blocks are limited to 12 hours.

Completion rules (`planner/services.py`):
- Only a meaningful completion creates an `ActivityEvent`.
- Re-completing a block reuses its event, so one block never produces two events.
- Completed blocks cannot be deleted, so the activity record stays intact.

Interpretation for Phase 7: events are history. A reopened block keeps its event. Streak calculation must therefore count only blocks that are **currently** completed and meaningful. This is not yet implemented.

## Activity events (added in this delivery)

`ActivityEvent` (`activity` app) has a unique constraint on `(event_type, source_type, source_id)`, so each source produces at most one event. Events are immutable once written. `occurred_on` is the calendar date in the user's timezone at creation, so timezone changes never rewrite history. Events are created for:
- every completed assessment, including failed attempts (inside the grading transaction)
- every lab submission
- every meaningful planner completion

Logins and page views never create events.

## Theme system (added in this delivery)

- Stored on `Profile.theme` for signed-in users and in a cookie (`skilltrack_theme`) for everyone. Profile takes priority over the cookie.
- The server renders `data-theme` on `<html>`, so the saved theme is painted on the first frame. There is no white flash.
- Tokens: `static/css/app.css` defines colour tokens for `:root` (light, default) and `:root[data-theme="dark"]`. Nothing else in the stylesheet hard-codes a surface colour.
- `POST /theme/` validates the value and only redirects to same-host URLs. Fetch requests receive JSON.

## Decisions and deviations to review

| Item | What was approved | What was built | Why |
|---|---|---|---|
| Lab checklist | Completion checklist | Stored as a `checklist` JSON field on `Lab` | Needed per lab; schema addition |
| Skill engine | Described in design | Implemented exactly, now | Goal skill targets require it |
| Goal `completed` status | In approved schema | Choice exists, never written | Avoids drift; completion is derived |
| Planner deletion | Not specified | Completed blocks are protected | Protects the activity record |
| Skill map | Not specified | One skill per course | Starter assumption; needs confirmation |
| Storage | Object storage (R2) | Private filesystem volume, behind one module | No R2 in this environment; swap is a single module |

---

## Phases 7 and 8: streaks, monitoring, reminders and notifications

### Schema changes in this delivery

| Table | Change | Notes |
|---|---|---|
| `activity_streakrecord` | New | Overall and per-course rows. Partial unique indexes: one overall per user, one per (user, course). Check: `current_streak <= longest_streak`. |
| `skills_skillsnapshot` | `snapshot_date` added; unique `(user, skill, snapshot_date)` | One snapshot per skill per learner per local date. Immutable in the application (save and delete refused). |
| `monitoring_monitoringassignment` | New | The only faculty-to-learner relationship. Unique pair; check that faculty and learner differ. |
| `monitoring_remindercooldown` | New | One row per recipient. Unique `recipient_id`. |
| `monitoring_reminder` | New | Immutable history. Status `delivered_in_app`. |
| `monitoring_notification` | New | Recipient, sender, message, created, read. Only `read_at` may change, and only through `mark_read` / `mark_all_read`. |

No existing table was dropped or rewritten. Existing Phase 1–6 rows are preserved by the migrations.

### Activity events and streaks

Qualifying events: completed assessments (including failed attempts, since the approved rule is "completed"), lab submissions, and meaningful planner completions. Each source produces at most one event, enforced by a unique constraint on `(event_type, source_type, source_id)`.

Streaks are not incremented. `activity.streaks.recalculate(user)` rebuilds the stored streak records from eligible events, and it runs after every new event, every planner completion, and every reopen, inside the same transaction as the triggering action. Eligibility is re-checked against the current source: a planner event counts only while its block is still completed and meaningful. Reopening a block therefore stops it counting while its historical event row is kept.

Rules, all implemented and tested:

- A streak is a run of consecutive local calendar dates, each with at least one eligible event. Several events on one day count once.
- The current streak is alive if the last eligible date is today or yesterday in the learner's current timezone.
- Overall streaks use all eligible events. Course streaks use only events for that course. A planner block with no course contributes only to the overall streak.
- `occurred_on` is fixed when the event is written. Timezone changes apply to future dates only.

### Skill snapshots

`skills.snapshots.record_snapshots(user, date)` writes one row per skill for the local date of each qualifying event, but only if no row exists for that skill and date. Existing snapshots are never overwritten. The values come from the approved engine. Theory ratio is stored to four decimal places, so a snapshot holds a rounded record of the exact calculation.

Interpretation to confirm: a day has one snapshot, taken at the first qualifying activity that day. A later improvement on the same day is not captured until the next day's activity. This follows the approved "never overwrite" rule.

### Faculty monitoring

Access is granted only through a `MonitoringAssignment`. Anything outside it returns 404, and the response is identical whether the learner is unassigned or does not exist, so IDs cannot be enumerated.

Backend enforcement, not templates:

- All monitoring views use `role_required(FACULTY)` and `faculty_read_only()`. Any non-read method returns 403.
- The only exemption, `allow_writes=True`, is on the reminder endpoint, which then checks assignment and the cooldown itself.
- Learner and faculty views of the same learner's activity use the same `timeline()` function, which is filtered to one user.
- Faculty viewing a learner is audited. Faculty downloading a learner's lab file is audited.

Inactivity: no successful login (`LoginEvent`) in more than three days. Failed attempts and page views are not used.

### Reminders: race-safe cooldown

`monitoring.services.send_reminder` follows the approved create-first design, in one transaction:

1. `INSERT ... ON CONFLICT DO NOTHING` through `bulk_create(ignore_conflicts=True)`. PostgreSQL emits `ON CONFLICT DO NOTHING`. SQLite emits `INSERT OR IGNORE`, which is Django's translation for that backend.
2. `SELECT ... FOR UPDATE`, to lock the row so concurrent senders queue behind the first.
3. Read the database clock with `Now()` inside the same transaction.
4. Refuse if `last_sent_at` is within 24 hours of the database time.
5. Create the reminder and the notification, then set `last_sent_at` to the database time.
6. Commit, or roll back all of it on any error. A test forces the notification insert to fail and confirms that no reminder and no cooldown advance were saved.

**SQLite limitation.** SQLite ignores `SELECT FOR UPDATE` and serialises writers at the database level, so it cannot demonstrate the concurrency guarantee. The behaviour tested on SQLite is sequential: duplicate claims are ignored, the second send within 24 hours is refused, and a failed send rolls back. The concurrent behaviour (two simultaneous first-time requests) is **not verified**, and is reserved for PostgreSQL in Phase 10.

### Notifications

In-app only, as approved. A bell in the top bar shows the unread count. The list shows sender, message and time. Only the recipient can read or mark their notifications. Marking read is a conditional update (`read_at IS NULL`), so the first timestamp is kept. Notifications cannot be edited or deleted through the model.

### Dependencies added

- Chart.js 4.4.1 (MIT), vendored at `static/vendor/chart.umd.4.4.1.js`, from the npm registry. Not loaded from a CDN.
