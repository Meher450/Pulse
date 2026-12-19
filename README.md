# Pulse

Pulse is a Flask-based time tracking and project delivery platform. Teams log
time against projects and tasks, managers review and approve submitted hours,
and admins manage users, purchase orders, and support tickets synced from
Freshdesk — all from one dashboard.

## Features

- **Time entries** — daily/weekly time logging against projects and tasks, with
  submission and manager approval workflow.
- **Sync review** — managers review and approve/reject submitted time per team
  member, per day.
- **Time reporting / MIS export** — team-wide hours reporting with Excel export.
- **Projects** — project lifecycle (planning/active/on hold/closed), manager
  and member assignment.
- **Tasks** — status (not started/in progress/blocked/done), priority, type,
  and assignee tracking per project.
- **Responsibilities** — recurring and one-off ownership items with comments,
  pinning, and due-date/recurrence management.
- **Purchase orders** — budget tracking per project, consumed-amount
  calculation, and cancellation.
- **Tickets** — Freshdesk ticket sync, assignment/reassignment, co-developers,
  and comment threads.
- **Users & roles** — admin/manager/developer roles, manager hierarchy,
  invites, bulk upload, and password reset.
- **Notifications** — in-app notifications with read/unread state.

A dark-theme UI redesign prototype (`prototype.html`) is included as a
static, dummy-data mockup of all the above screens.

## Tech stack

- **Backend**: Flask 3, Flask-SQLAlchemy, Flask-Login, Gunicorn
- **Database**: PostgreSQL, raw SQL migrations in `migrations/`
- **Scheduling**: APScheduler (`scheduler.py`)
- **Integrations**: Freshdesk API (`database_operations/freshdesk_client.py`)
- **Frontend**: Jinja2 templates, Bootstrap 5, vanilla JS
- **Deployment**: Docker / docker-compose, Gunicorn

## Project structure

```
app_init.py              Flask app factory, extensions, scheduler bootstrap
main.py                  Entry point
routes.py                All HTTP routes
models/                  SQLAlchemy models (users, projects, tasks, POs, tickets, time entries)
database_operations/     Query/business logic layer per domain
migrations/              Versioned SQL migrations
templates/                Jinja2 templates (one per page/partial)
static/                  CSS, JS, images
utils/                   Shared helpers (week bounds, summaries)
scheduler.py             Background jobs (e.g. Freshdesk sync)
prototype.html           Standalone dark-theme UI redesign prototype
```

## Getting started

### Prerequisites

- Python 3.11+
- PostgreSQL
- (Optional) Docker + docker-compose

### Local setup

```bash
# 1. Clone and enter the repo
git clone https://github.com/Meher450/Pulse.git
cd Pulse

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.sample .env
# fill in FLASK_SECRET_KEY, ADMIN_SIGNUP_KEY, POSTGRES_* and DATABASE_URL

# 5. Run database migrations (set RUN_MIGRATIONS=true in .env, or run manually)
# 6. Start the app
python main.py
```

The app runs at `http://localhost:5000` by default.

### Docker

```bash
cp .env.sample .env   # fill in real values first
docker-compose up --build
```

## Viewing the UI prototype

Open `https://meher450.github.io/Pulse/prototype.html` directly in any browser — it's a self-contained,
client-side mockup with dummy data and no backend dependency.
