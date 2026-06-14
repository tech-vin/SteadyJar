# SteadyJar

SteadyJar is a SaaS sinking-fund planner for recurring household expenses (rent,
insurance, subscriptions, mobile plans, and more). It started as a local-first,
single-user static site and is now a full Flask application with secure user
accounts, per-user data storage, and an account settings page.

## Features

- **Marketing landing page** describing the product, with sign up / log in calls to action.
- **Secure authentication** — signup, login, logout (hashed passwords via Werkzeug, session
  cookies, CSRF protection on all state-changing requests).
- **Private dashboard** — each user has their own funds, stored in a database and reachable
  only when logged in.
- **Fund management** — create, edit, delete sinking funds; record deposits; see suggested
  monthly savings, upcoming renewals, and overall progress.
- **Backup & restore** — export your funds as JSON and re-import them later.
- **Account settings** — update your name, choose a display currency, change your password,
  or permanently delete your account and data.
- **Password reset** — forgot your password? Request a reset link by email.
- **Responsive design** — works on phones, tablets, and desktops.

## Tech stack

- **Backend:** Python / Flask, Flask-SQLAlchemy (SQLite for local development,
  PostgreSQL in production via `DATABASE_URL`), Flask-Login (sessions), Flask-WTF
  (CSRF protection).
- **Frontend:** Server-rendered HTML templates (Jinja2) + plain CSS/JavaScript, calling a
  small JSON API for all data operations.

## Project layout

```
app.py                 # entry point (also used by gunicorn: `gunicorn app:app`)
planner/
  __init__.py          # app factory, extensions, error handlers
  config.py            # configuration from environment variables
  extensions.py        # db, login_manager, csrf instances
  models.py            # User and Fund models
  routes/
    pages.py           # HTML page routes (landing, login, signup, dashboard, account)
    auth.py            # /api/auth/* — signup, login, logout, current user
    funds.py           # /api/funds/* — CRUD, deposits, export/import
    account.py         # /api/account/* — profile, password, delete account
templates/             # Jinja templates for every page
static/
  css/styles.css       # shared design system
  js/                  # api helper, nav, auth, dashboard, account scripts
instance/              # local SQLite database (created automatically, gitignored)
```

## Running locally

1. Create a virtual environment and install dependencies:

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Copy the example environment file and set a real secret key:

   ```sh
   cp .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"  # paste into SECRET_KEY
   ```

3. Run the development server:

   ```sh
   python app.py
   ```

4. Visit `http://localhost:5000`, create an account, and start adding funds.

For local development, a SQLite database is created automatically at
`instance/fundflow.db` on first run. In production, set `DATABASE_URL` to a
PostgreSQL connection string instead (see Deployment below) — most PaaS hosts
wipe local files on every deploy, so SQLite isn't durable there.

## Calculations

- Yearly and one-time funds use one payment as the target.
- Half-yearly funds use two payments as the annual target.
- Monthly funds use twelve payments as the annual target.
- The safety buffer percentage is added on top of that target.
- Suggested monthly savings is the amount remaining divided by the number of months
  until the due date.

## Security

- Passwords are hashed with Werkzeug's scrypt-based hasher.
- All state-changing requests require a CSRF token (Flask-WTF).
- Session cookies are `HttpOnly`, `SameSite=Lax`, and marked `Secure` automatically
  when `FLASK_ENV=production`.
- Security headers (CSP, `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy`, and HSTS in production) are set via Flask-Talisman.
- Login is rate-limited (5 attempts/minute per IP+email, 8/minute per IP) and signup
  is limited to 10/hour per IP, via Flask-Limiter. All other routes share a
  300/minute-per-IP backstop.
- Request bodies are capped at `MAX_CONTENT_LENGTH` (512 KB by default).
- Deleting an account requires re-entering the current password.
- Password reset links are signed, single-use-by-design tokens that expire after
  `PASSWORD_RESET_MAX_AGE` (1 hour by default). The forgot-password endpoint always
  returns the same response whether or not the email is registered, so it can't be
  used to discover which emails have accounts. Requests are rate-limited (10/hour
  per IP, 5/hour per IP+email).
- **`SECRET_KEY` is required in production** — the app refuses to start with
  `FLASK_ENV=production` if `SECRET_KEY` is unset or left at its default value.

## Deployment

The app is ready to run behind a production WSGI server such as gunicorn:

```sh
gunicorn app:app
```

Required environment variables for production (see `.env.example`):

- `SECRET_KEY` — long random string used to sign session/CSRF cookies. The app will
  refuse to start in production without this set to a non-default value.
- `FLASK_ENV=production` — enables secure (HTTPS-only) session cookies, HTTPS
  redirects/HSTS, and the `SECRET_KEY` check above.
- `DATABASE_URL` — **strongly recommended in production.** Defaults to a local SQLite
  file, which most PaaS hosts erase on every redeploy/restart. Point this at a managed
  PostgreSQL database instead, e.g. `postgresql://user:pass@host:5432/steadyjar`
  (the `psycopg2` driver is included in `requirements.txt`). URLs starting with the
  legacy `postgres://` scheme are accepted and normalized automatically.
- `PORT` — port for the app to listen on (used by `app.py`; most PaaS providers set this
  automatically).
- `RATELIMIT_STORAGE_URI` — only needed if you run multiple gunicorn workers/instances;
  point at a shared store (e.g. Redis) so login rate limits are enforced consistently.
- `MAX_CONTENT_LENGTH` — optional override for the request body size cap (bytes).
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`,
  `MAIL_DEFAULT_SENDER` — SMTP settings for password reset emails. If `MAIL_SERVER`
  is unset, reset links are printed to the log instead of emailed — set these in
  production so users can actually receive reset emails.

Any platform that can run a Python web app (Render, Railway, Fly.io, Heroku, a VPS with
gunicorn + nginx, etc.) works well. Because `FLASK_ENV=production` enables Talisman's
HTTPS redirect/HSTS, make sure the app is actually served over HTTPS (either directly or
via a TLS-terminating reverse proxy/load balancer) — otherwise requests will be
redirected to `https://` and fail if no TLS is configured.
