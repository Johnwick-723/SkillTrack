# SkillTrack

An individual skill learning tracker for JosTEL Squaddies. Plan the skills your role needs, schedule learning tasks, and track progress with charts and an activity timeline.

**Stack:** Python 3, Django 5.2 LTS, SQLite (through the Django ORM), Django templates, HTML5, CSS3, vanilla JavaScript, Chart.js 4 (vendored locally).

---

## 1. Requirements

- Python 3.10 or newer (tested with Python 3.12)
- pip
- No Node.js or npm is needed. Chart.js is already included in `static/vendor/`.

## 2. Installation

Run these commands from the project folder (the one containing `manage.py`).

```bash
# Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## 3. Database setup

```bash
python manage.py migrate
```

This creates `db.sqlite3` in the project root. All data is stored there, so it survives browser refreshes and server restarts.

## 4. Load demo data (optional but recommended)

```bash
python manage.py seed_demo
```

This creates a demo user with six skills, six learning tasks and a short activity history. Run it again at any time to reset the demo account to its original state. It does not touch other users.

**Demo login**

| Field    | Value          |
| -------- | -------------- |
| Username | `demo`         |
| Password | `DemoPass@123` |

## 5. Run the application

```bash
python manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser. You will be redirected to the login page.

To make the server reachable from other devices on your network, run `python manage.py runserver 0.0.0.0:8000`.

## 6. Run the tests

```bash
python manage.py check
python manage.py test tracker
```

The test suite covers authentication (registration, login, logout, protected routes), data isolation between users, skill and task CRUD, form validation, profile updates, the health endpoint and dashboard statistics.

## 7. Configuration

Development defaults work without any setup. For a real deployment, set these environment variables:

| Variable               | Purpose                                  | Default                                                  |
| ---------------------- | ---------------------------------------- | -------------------------------------------------------- |
| `DJANGO_SECRET_KEY`    | Cryptographic secret                     | An insecure development key                              |
| `DJANGO_DEBUG`         | Set to `0` in production                 | `1`                                                      |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated list of allowed hostnames | `localhost,127.0.0.1`                                    |

## 8. Project structure

```
skilltrack/
├── manage.py
├── requirements.txt
├── README.md
├── skilltrack/                 # Project configuration
│   ├── settings.py             # SQLite, templates, static files, auth redirects
│   ├── urls.py                 # Root URLs (admin + tracker app)
│   ├── wsgi.py / asgi.py
├── tracker/                    # The single Django app
│   ├── models.py               # Profile, Skill, LearningTask, ActivityLog
│   ├── forms.py                # Backend form validation
│   ├── views.py                # All page and action views
│   ├── services.py             # Shared logic: activity logging, task groups, dashboard stats
│   ├── urls.py                 # URL routes
│   ├── signals.py              # Creates a Profile when a user is created
│   ├── admin.py                # Django admin registrations
│   ├── tests.py                # Authentication, isolation, CRUD and health tests
│   ├── migrations/
│   └── management/commands/
│       └── seed_demo.py        # Demo data command
├── templates/
│   ├── base.html               # Layout: sidebar, topbar, messages
│   ├── accounts/               # login.html, register.html
│   ├── partials/               # messages.html, form_fields.html
│   └── tracker/                # dashboard, profile, progress, status, form_page, confirm_delete
│       ├── skills/list.html
│       └── planner/list.html
└── static/
    ├── css/style.css           # JosTEL blue and orange theme, responsive layout
    ├── js/app.js               # Sidebar toggle, dismissible messages
    ├── js/charts.js            # Chart.js rendering from JSON data
    ├── js/status.js            # Fetch API health check
    └── vendor/chart.umd.js     # Chart.js 4.6.2 (local copy)
```

## 9. Features

- **Authentication:** registration, login, logout (POST with CSRF protection), password hashing through Django's auth system, and login required on every private page.
- **Dashboard:** total skills, skills completed, pending tasks, overall progress percentage, a skill status chart, tasks needing attention, and recent activity.
- **My Profile:** name, email, JosTEL role, responsibilities and a short introduction. The email must be unique.
- **My Skills:** add, edit and delete skills with name, description, category, difficulty, status (Not Started, Learning, Completed), target date and progress. Search and status filter. Skill names must be unique per user.
- **Learning Planner:** create, edit and delete tasks, optionally link them to a skill, and set start date and deadline. Mark tasks complete or reopen them. Filter by All, Open, Upcoming (due within 7 days), Overdue or Completed.
- **Progress Reports:** overall progress, per-skill progress bar chart, task breakdown chart, completed task history and an activity timeline.
- **System Status:** calls `/api/health/` with the Fetch API and shows the HTTP status, response time, database status, the raw JSON response, the last five checks, and a plain-language explanation of the request flow.
- **Data protection:** every record is scoped to its owner. Another user's record ID returns 404, not someone else's data.
- **Feedback:** Django messages for success and error notices, plus inline field-level validation errors.

## 10. Known limitations

- **Single-user focus.** There are no teams, sharing or admin roles. Each user sees only their own data.
- **Skill progress is entered manually.** It is not calculated from linked task completion. Completed skills are forced to 100% and not-started skills to 0%.
- **SQLite and the development server.** Suitable for development and small use. For production, use PostgreSQL and a WSGI server such as Gunicorn behind a reverse proxy.
- **No pagination.** Lists show all matching records. This is fine for personal use but would need paging for very large datasets.
- **Email is not verified** and there is no password reset flow, because no email backend is configured.
- **Chart.js is served locally,** so charts work offline.
- **Health endpoint is public** and only reports whether the database responds. It exposes no user data.
- **No automated browser tests.** The JavaScript is syntax-checked and the HTTP flows are tested, but interactive behaviour was not tested in a real browser.

## 11. Files to read first

1. `tracker/models.py`: the data model and the relationships between users, skills, tasks and activity.
2. `tracker/views.py`: how each page works, including the login and owner checks.
3. `tracker/services.py`: the shared calculations behind the dashboard and reports.
4. `templates/base.html`: the page layout and navigation.
5. `static/js/status.js`: a short, clear example of the Fetch API.
6. `tracker/tests.py`: examples of what the app is expected to do.
