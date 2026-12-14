# Security review: Phases 7 and 8

Scope: the monitoring, reminder, notification and streak code added in this delivery. This is a structured review performed by the author with automated tests. It is **not** an independent penetration test, and the application is **not** production-ready.

## Permission matrix

| Route | Squaddie (learner) | Faculty | Anonymous |
|---|---|---|---|
| `GET /monitor/` | 403 | Assigned learners only | Redirect to login |
| `GET /monitor/learners/<id>/` | 403 | Assigned learner only; other IDs 404 | Redirect |
| `POST /monitor/learners/<id>/` and all other writes | 403 | 403 | Redirect |
| `GET /monitor/learners/<id>/labs/<sub>/download/` | 403 | Assigned learner's files only, read-only | Redirect |
| `POST /monitor/learners/<id>/reminders/` | 403 | Assigned learner only, with cooldown | Redirect |
| `GET /activity/` | Own events | 403 | Redirect |
| `GET /notifications/`, read and mark-all | Own only | Own only (empty) | Redirect |
| `POST /notifications/<id>/read/` | Recipient only (others: no change) | Same | Redirect |
| Learner write routes (goals, labs, planner, roadmap, assessments) | Own records | 403 | Redirect |

## Controls checked

- **Authentication:** every page requires login except the sign-in and reset pages.
- **CSRF:** all POST routes sit behind Django's CSRF middleware. Tests confirm 403 without a token for the reminder, theme, notification-read and mark-all-read endpoints.
- **Authorisation on every object:** learner records are filtered by owner at query time, and faculty access is checked against the assignment table. Other records return 404.
- **Enumeration:** unassigned and nonexistent learner IDs return identical responses.
- **Method restriction:** faculty may only read monitoring pages. Tests try POST, PUT, PATCH and DELETE.
- **Immutability:** reminders, notifications (apart from `read_at`), skill snapshots, lab submissions and activity events refuse edits and deletes in the application layer.
- **Input validation:** reminder text is trimmed, must be 1–500 characters, and is stored as plain text. Templates auto-escape it, and no `|safe` or raw HTML is used.
- **Downloads:** faculty downloads use the same headers as learner downloads: attachment, `application/octet-stream`, `nosniff`, `no-store`, and a sandboxed CSP.
- **Logging and audit:** faculty viewing a learner, faculty downloading a file, and each reminder are written to the audit log.

## Known gaps and limitations

- **No PostgreSQL concurrency test.** The cooldown's race-safety depends on `SELECT FOR UPDATE` and `ON CONFLICT`, which are not exercised under real concurrency here. This must be verified on PostgreSQL in Phase 10 before any claim about the guarantee.
- **Audit log is application-enforced only.** A database administrator could still alter it. Database-level restrictions are planned for deployment.
- **No rate limit on reminders beyond the 24-hour cooldown.** This is intentional, as approved.
- **Lab files are not malware-scanned.** Downloads are sandboxed, but scanning is recommended before production.
- **Faculty can download learner lab files.** This was not specified as forbidden. Please confirm that reading submissions is part of monitoring.
- **Session and password policy** are unchanged from earlier phases: no complexity rules, with rate limiting and lockout.
- **Dependency review.** Chart.js is vendored at a pinned version with a recorded checksum. No other dependencies were added in this delivery.
