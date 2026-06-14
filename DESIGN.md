# SteadyJar — Design Document

## 1. Overview

SteadyJar is a sinking-fund planner for recurring household expenses (rent,
insurance, subscriptions, mobile plans, annual renewals, etc.). A user defines
a set of "funds" — each with a target amount, a payment frequency, a due date,
and an optional safety buffer — and SteadyJar tells them how much to set aside
each month so they're never caught short when a bill comes due.

The app is a server-rendered Flask application with a thin JSON API consumed
by vanilla JS on the dashboard. Each user has an account and their funds are
private to that account.

### Goals

- Let a user track multiple recurring expenses with different cadences
  (monthly, half-yearly, yearly, one-time) in one place.
- Compute, per fund and in aggregate, how much to save per month to stay on
  track for upcoming due dates.
- Keep user data private, durable, and exportable (JSON backup/restore).
- Be safe to expose on the public internet as a small multi-tenant SaaS:
  authenticated, rate-limited, CSRF-protected, with sane security headers.

### Non-goals (current scope)

- No bank/account integrations (Plaid, etc.) — saving progress is recorded
  manually via "deposit" actions.
- No multi-currency funds within a single account — currency is a per-user
  display setting, not per-fund.
- No team/shared accounts — one user owns one set of funds.
- No mobile app — responsive web only.

## 2. High-level architecture

```
┌──────────────┐      HTML pages       ┌─────────────────────────┐
│   Browser    │ ───────────────────▶ │  Flask app (planner/)    │
│ (Jinja pages │                       │                           │
│  + vanilla   │ ◀──── JSON API ─────  │  Blueprints:              │
│  JS)         │  /api/auth/*          │   - pages   (HTML views)  │
│              │  /api/funds/*         │   - auth_api              │
│              │  /api/account/*       │   - funds_api             │
└──────────────┘                       │   - account_api           │
                                        │                           │
                                        │  Flask-Login (session)    │
                                        │  Flask-WTF (CSRF)         │
                                        │  Flask-Limiter (rate lim) │
                                        │  Flask-Talisman (headers) │
                                        └────────────┬──────────────┘
                                                      │ SQLAlchemy
                                                      ▼
                                        ┌─────────────────────────┐
                                        │ SQLite (dev) /           │
                                        │ PostgreSQL (prod)        │
                                        │  - users                 │
                                        │  - funds                 │
                                        └─────────────────────────┘
```

The app factory (`planner/__init__.py`) wires up extensions, security
middleware, blueprints, and error handlers, then calls `db.create_all()` so a
fresh SQLite instance bootstraps itself with no migration step.

## 3. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Web framework | Flask 3 | App factory pattern (`create_app`) |
| ORM | Flask-SQLAlchemy | SQLite locally, PostgreSQL in prod via `DATABASE_URL` |
| Auth/session | Flask-Login | Cookie session, `remember=True` on login/signup |
| CSRF | Flask-WTF (`CSRFProtect`) | Applies to all state-changing requests, incl. JSON API |
| Rate limiting | Flask-Limiter | In-memory by default; Redis via `RATELIMIT_STORAGE_URI` for multi-worker |
| Security headers | Flask-Talisman | CSP, HSTS, secure cookies in production |
| Mail | `smtplib` (stdlib) via `planner/mail.py` | Falls back to console logging if `MAIL_SERVER` unset |
| Frontend | Jinja2 templates + vanilla JS + CSS | No build step, no framework |
| WSGI server | gunicorn | `gunicorn app:app` |

## 4. Project layout

```
app.py                 # entry point; loads .env, creates app, runs dev server
planner/
  __init__.py          # app factory: extensions, security, blueprints, error handlers
  config.py            # Config class, sourced from environment variables
  extensions.py        # shared db / login_manager / csrf / limiter instances
  mail.py              # send_email() — SMTP or console fallback
  models.py            # User, Fund models + CURRENCIES, FREQUENCIES constants
  routes/
    pages.py           # HTML page routes (landing, auth pages, dashboard, account)
    auth.py            # /api/auth/* — signup, login, logout, password reset, me
    funds.py           # /api/funds/* — CRUD, deposits, export/import
    account.py         # /api/account/* — profile, password change, delete account
templates/             # Jinja templates, one per page + _macros.html + base.html
static/
  css/styles.css       # shared design system (1 file, no preprocessor)
  js/
    api.js             # fetch wrapper: JSON + CSRF header injection
    app.js             # dashboard logic: rendering, calculations, dialogs
    auth.js            # login/signup/forgot/reset forms
    account.js         # account settings page
    nav.js             # shared nav behaviors (mobile menu, active link, etc.)
instance/              # local SQLite DB file (gitignored, created at runtime)
```

## 5. Data model

Two tables, defined in `planner/models.py`.

### `users`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `name` | String(80) | Display name |
| `email` | String(255), unique, indexed | Lowercased before storage |
| `password_hash` | String(255) | Werkzeug scrypt hash via `generate_password_hash` |
| `currency` | String(3), default `"INR"` | Must be a key in `CURRENCIES` |
| `created_at` | DateTime, default `utcnow` | |

Relationship: `User.funds` — one-to-many to `Fund`, `cascade="all, delete-orphan"`
so deleting a user removes all their funds in one transaction.

`CURRENCIES` is a fixed dict of supported currencies (`INR`, `USD`, `EUR`,
`GBP`, `JPY`, `AUD`, `CAD`), each with a locale (for `Intl.NumberFormat` on the
frontend) and a display symbol.

### `funds`

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | UUID4, generated server-side |
| `user_id` | Integer FK → `users.id`, indexed | Owner |
| `name` | String(60) | |
| `category` | String(40), default `"Other"` | Free-form, user-chosen |
| `frequency` | String(20), default `"yearly"` | One of `FREQUENCIES` |
| `target` | Float | Amount per payment (not annualized) |
| `saved` | Float, default 0 | Running total saved toward this fund |
| `due_date` | String(10) | `YYYY-MM-DD`, validated by regex |
| `buffer` | Float, default 0 | Safety buffer, percent on top of target |
| `note` | String(160), default `""` | |
| `created_at` / `updated_at` | DateTime | `updated_at` auto-set via `onupdate` |

`FREQUENCIES = {"monthly", "half-yearly", "yearly", "one-time"}`. Any
unrecognized value submitted by a client is coerced to `"yearly"` during
validation (`validate_fund` in `routes/funds.py`).

Both models expose `to_dict()` for JSON serialization; `Fund.to_dict()` uses
camelCase keys (`dueDate`) to match the JS frontend's conventions, while
internal/storage fields stay snake_case.

## 6. Calculations (business logic)

The savings math lives in two places that must stay in sync: `planner/routes/funds.py`
validates input shapes, but the *target/progress* arithmetic is computed
client-side in `static/js/app.js` from the raw fund record. There is currently
no server-side computed "suggested monthly savings" field — the API returns
raw fund data and the dashboard derives everything else.

Given a fund:

- **Annualization factor** (`targetWithBuffer`):
  - `monthly` → `target * 12`
  - `half-yearly` → `target * 2`
  - `yearly` / `one-time` → `target * 1`
  - Then multiply by `(1 + buffer% / 100)` to get the buffered target.
- **Months until due** (`monthsUntil`): whole calendar months between now and
  `dueDate`, minimum 1 (so a fund due this month/imminently still produces a
  finite suggestion rather than dividing by zero).
- **Suggested monthly savings** (`monthlyNeeded`):
  `max(0, bufferedTarget - saved) / monthsUntil`.
- **Days until due** (`daysUntil`) and human-readable due text (`dueText`):
  used for renewal badges ("Due in 5 days", "3 days overdue", etc.).

Dashboard-level aggregates (total monthly target, total saved, overall
progress, next renewal) are computed by summing/reducing over the funds array
client-side after each fetch/mutation.

> Design note: because these calculations run client-side, the export/import
> JSON (raw `Fund.to_dict()` records) is the source of truth — recomputing
> derived numbers is intentional and keeps the API payload small and the
> server stateless with respect to "today's date".

## 7. API surface

All API routes return JSON and require the `X-CSRFToken` header (injected by
`static/js/api.js`) on state-changing requests, plus an authenticated session
except where noted.

### `/api/auth` (`routes/auth.py`)

| Method & path | Auth | Rate limit | Purpose |
|---|---|---|---|
| `POST /signup` | none | 10/hour/IP | Create account, auto-login |
| `POST /login` | none | 8/min/IP **and** 5/min/IP+email | Authenticate, sets session cookie |
| `POST /forgot-password` | none | 10/hour/IP **and** 5/hour/IP+email | Always returns `ok:true`; emails reset link if account exists |
| `POST /reset-password` | none | 10/hour/IP | Consumes signed token, sets new password |
| `POST /logout` | required | — | Clears session |
| `GET /me` | required | — | Current user as JSON |

Password reset tokens are `itsdangerous.URLSafeTimedSerializer` payloads of
`[user_id, password_fingerprint]`, signed with `SECRET_KEY`, salted with
`"password-reset"`, and expire after `PASSWORD_RESET_MAX_AGE` (default 1
hour). The fingerprint is `sha256(password_hash)[:16]` — once the password
changes, any outstanding token is invalidated, giving single-use semantics
without a token table.

### `/api/funds` (`routes/funds.py`)

| Method & path | Purpose |
|---|---|
| `GET ""` | List the current user's funds, ordered by `due_date` |
| `POST ""` | Create a fund |
| `PUT "/<fund_id>"` | Update a fund (must be owned by current user) |
| `DELETE "/<fund_id>"` | Delete a fund |
| `POST "/<fund_id>/deposit"` | Add `amount` to `fund.saved` |
| `GET "/export"` | Same shape as list — used for backup download |
| `POST "/import"` | Replace **all** of the user's funds with the uploaded list |

All mutating endpoints validate via `validate_fund`, which clamps string
lengths, coerces/defaults `frequency`, requires positive `target`, non-negative
`saved`/`buffer`, a `YYYY-MM-DD` `due_date`, and a non-empty `name`.

`import` is destructive-by-design (delete-then-recreate) and is documented to
the user as a full restore, not a merge.

### `/api/account` (`routes/account.py`)

| Method & path | Purpose |
|---|---|
| `GET ""` | Current user profile |
| `PUT ""` | Update `name` and/or `currency` |
| `PUT "/password"` | Change password (requires current password) |
| `DELETE ""` | Delete account (requires current password); cascades to funds |

### Pages (`routes/pages.py`)

Server-rendered HTML: `/`, `/login`, `/signup`, `/forgot-password`,
`/reset-password/<token>`, `/dashboard`, `/account`, `/privacy`, `/terms`.
Authenticated users are redirected away from auth pages to `/dashboard`;
`/dashboard` and `/account` require login.

## 8. Frontend architecture

No build tooling — templates are rendered server-side and reference static JS
modules directly via `<script>` tags.

- `api.js` — thin `fetch` wrapper that sets `Content-Type: application/json`,
  attaches the CSRF token (read from a meta tag/cookie), and normalizes error
  responses.
- `app.js` — dashboard: fetches funds, renders the fund grid, computes
  aggregates and per-fund suggestions (§6), and drives the create/edit fund
  dialog, deposit dialog, search/category filtering, and export/import.
- `auth.js` — login, signup, forgot-password, reset-password forms; posts to
  `/api/auth/*` and redirects on success.
- `account.js` — account settings page: profile update, password change,
  account deletion confirmation.
- `nav.js` — shared chrome behavior (mobile nav toggle, active-link
  highlighting) used across pages via `base.html`.

`CURRENCY_CODE` is injected into the page via `document.body.dataset.currency`
(set server-side from `current_user.currency`), so currency formatting is
correct without an extra API round trip.

## 9. Security design

- **Passwords**: hashed with Werkzeug's scrypt-based `generate_password_hash`.
- **CSRF**: Flask-WTF `CSRFProtect` applied globally, including JSON API
  routes — the frontend must send `X-CSRFToken` on every mutating request.
- **Session cookies**: `HttpOnly`, `SameSite=Lax`, `Secure` automatically when
  `FLASK_ENV=production`; 30-day lifetime (`PERMANENT_SESSION_LIFETIME`).
- **Headers**: Flask-Talisman sets a restrictive CSP
  (`default-src 'self'`, no inline scripts/styles), `X-Frame-Options`,
  `X-Content-Type-Options`, `Referrer-Policy`, and HSTS in production. HTTPS
  is force-redirected in production (`force_https=IS_PRODUCTION`).
- **Reverse proxy awareness**: `ProxyFix` is applied in production when
  `BEHIND_PROXY` (default `true`), so `X-Forwarded-*` headers from the PaaS/LB
  are trusted for scheme/host — otherwise Talisman's HTTPS redirect would loop.
- **Rate limiting**: global 300/min/IP backstop; tighter limits on
  signup (10/hour/IP), login (8/min/IP + 5/min/IP+email), forgot-password
  (10/hour/IP + 5/hour/IP+email), reset-password (10/hour/IP). Multi-worker
  deployments should point `RATELIMIT_STORAGE_URI` at Redis so counters are
  shared.
- **Body size cap**: `MAX_CONTENT_LENGTH` (default 512 KB) bounds request
  size — generous enough for large fund-backup imports, small enough to limit
  abuse.
- **Account deletion**: requires re-entering the current password;
  `cascade="all, delete-orphan"` ensures funds are removed in the same
  transaction as the user row.
- **Secret key enforcement**: `create_app` raises at startup if
  `FLASK_ENV=production` and `SECRET_KEY` is unset or still the dev default —
  fails closed rather than silently signing cookies/tokens with a known key.
- **Email enumeration resistance**: `/forgot-password` returns an identical
  response regardless of whether the email is registered.

## 10. Configuration

All configuration is environment-driven (`planner/config.py`), loaded from
`.env` via `python-dotenv` in `app.py`. Key variables:

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | `dev-secret-change-me` | Session/CSRF/reset-token signing; **required** in production |
| `FLASK_ENV` | unset | `production` enables HTTPS-only cookies, HSTS, secret-key check |
| `DATABASE_URL` | local SQLite | PostgreSQL connection string in prod; `postgres://` normalized to `postgresql://` |
| `PORT` | `5000` | Dev server port |
| `BEHIND_PROXY` | `true` | Enables `ProxyFix` in production |
| `RATELIMIT_STORAGE_URI` | `memory://` | Use Redis for multi-worker rate limiting |
| `MAX_CONTENT_LENGTH` | `524288` (512 KB) | Request body size cap |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` | — / `587` / `true` / — / — / `no-reply@steadyjar.com` | SMTP for password reset emails; unset `MAIL_SERVER` → console logging |
| `PASSWORD_RESET_MAX_AGE` | `3600` | Reset token TTL, seconds |

`SQLALCHEMY_ENGINE_OPTIONS` sets `pool_pre_ping=True` and `pool_recycle=280`
to tolerate managed Postgres providers that drop idle connections.

## 11. Deployment

Designed to run on any PaaS or VM that can run gunicorn + Postgres:

```
gunicorn app:app
```

Required for a real deployment: `SECRET_KEY`, `FLASK_ENV=production`,
`DATABASE_URL` (Postgres — SQLite is not durable across redeploys on most
PaaS platforms), and HTTPS termination (direct or via reverse proxy, matching
`BEHIND_PROXY`). SMTP variables should be set so password-reset emails are
actually delivered rather than only logged.

Schema management currently relies on `db.create_all()` at app startup
(`planner/__init__.py`), which creates missing tables but does not alter
existing ones — any future column/table changes need an explicit migration
story (e.g. introducing Flask-Migrate/Alembic) before they'll apply to an
existing production database.

## 12. Error handling

- `404`: JSON `{"error": "Not found."}` for `/api/*`, rendered `404.html` for
  page routes.
- `429` (rate limited): JSON `{"error": ...}` for `/api/*`, plain text for
  page routes.
- `401` (unauthenticated): `login_manager.unauthorized_handler` returns JSON
  `401` for `/api/*`, redirects to `/login` for page routes.
- Validation errors from `validate_fund` and the auth/account endpoints return
  `400` with a human-readable `error` message intended for direct display in
  the UI.

## 13. Known gaps / future considerations

- **No database migrations** — `db.create_all()` only handles fresh databases;
  evolving `User`/`Fund` schemas in production needs Alembic.
- **No automated tests** observed in the repo — adding coverage for
  `validate_fund`, auth flows (especially password-reset token
  expiry/fingerprinting), and account-deletion cascade would harden the most
  security-sensitive paths.
- **Derived calculations live only in the frontend** (§6) — if a future
  feature needs server-side reporting (e.g. email digests of upcoming
  renewals), the monthly-needed/months-until logic in `app.js` would need a
  Python equivalent, ideally shared via a single module to avoid drift.
- **Import is destructive** (full replace) — a future "merge" import mode
  would need conflict-resolution rules (by `id`? by `name`+`dueDate`?).
- **Single currency per account** — funds inherit the account's display
  currency; multi-currency funds would require a currency field on `Fund` and
  a conversion strategy.
