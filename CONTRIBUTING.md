# Contributing to SteadyJar

Thanks for your interest in improving SteadyJar. This guide covers how to get
set up, the conventions the codebase follows, and a roadmap of scoped
improvements that are good starting points for contributions.

For a tour of the architecture, data model, and API surface, read
[DESIGN.md](DESIGN.md) first — this document assumes that context.

## Getting started

1. Follow the **Running locally** section in [README.md](README.md) to get a
   working dev environment (`venv`, `pip install -r requirements.txt`, `.env`
   from `.env.example`, `python app.py`).
2. The app uses SQLite locally (`instance/fundflow.db`, created
   automatically). Delete that file to reset your local database — schema
   changes via `db.create_all()` won't alter existing tables (see
   "Database migrations" below).
3. There is currently no JS build step — edit files in `static/js/` and
   `templates/` directly and refresh the browser.

## Conventions

- **Blueprints**: page routes live in `planner/routes/pages.py`; JSON API
  routes are grouped by resource (`auth.py`, `funds.py`, `account.py`) and
  registered under `/api/<resource>`. New API resources should follow the
  same pattern: a blueprint registered in `planner/__init__.py` with its own
  `url_prefix`.
- **Validation**: API input validation is hand-written per route (see
  `validate_fund` in `routes/funds.py`) and returns `400` with a
  human-readable `error` string the frontend displays directly. Match this
  style rather than introducing a new validation library unless discussed
  first.
- **Models**: `to_dict()` methods on models define the JSON wire format and
  use camelCase keys (matching the JS frontend) even though columns are
  snake_case. Keep that split.
- **Frontend**: vanilla JS, no framework, no bundler. `api.js` is the only
  place that should construct `fetch` calls (it injects the CSRF header).
- **Security defaults**: don't weaken CSRF, rate limits, CSP, or cookie flags
  to make a feature easier to build — if a new feature genuinely needs a CSP
  exception (e.g. an OAuth redirect or a third-party script), scope it as
  narrowly as possible and call it out explicitly in the PR description.
- **Config**: new settings go through environment variables in
  `planner/config.py` with a sensible local-dev default, documented in
  `.env.example`.

## Workflow

- Open an issue (or comment on an existing roadmap item below) before
  starting on anything non-trivial, so the approach can be discussed first —
  especially for anything touching auth, the data model, or security headers.
- Keep PRs focused: one feature or fix per PR. Avoid bundling refactors with
  behavioral changes.
- Write commit messages that explain *why*, not just *what*.
- If you touch `models.py`, note in the PR description whether existing local
  databases need a manual schema change (see "Database migrations").

## Testing

There is no automated test suite yet (see roadmap). Until one exists:

- Manually exercise the flow you changed end-to-end (signup/login/reset,
  fund CRUD, export/import, account settings) in the browser.
- For new server-side logic — especially validation and auth — consider
  adding the first `pytest` tests as part of your change rather than waiting
  for a separate test-infrastructure PR. A minimal setup would be
  `pytest` + Flask's test client + an in-memory SQLite DB
  (`SQLALCHEMY_DATABASE_URI = "sqlite://"`).

---

## Roadmap: scoped improvements

These are concrete, scoped opportunities. Each entry lists the rough shape of
the change so a contributor can judge size and start without needing to
reverse-engineer the design from scratch. None of this is committed —
discuss in an issue before investing significant time, especially for the
auth-related items where data-model changes affect everyone.

### Authentication & identity

#### 1. Google sign-in (OAuth)

**Goal**: let users sign up/log in with a Google account, without breaking
existing email/password accounts.

Scope:
- Add `Authlib` to `requirements.txt` (handles OAuth2/OIDC flows, PKCE, token
  verification).
- New env vars in `config.py` / `.env.example`: `GOOGLE_CLIENT_ID`,
  `GOOGLE_CLIENT_SECRET`, and an `OAUTH_REDIRECT_URL` or derive it from
  `url_for(..., _external=True)`.
- **Model changes** (`planner/models.py`):
  - `User.password_hash` must become nullable — OAuth-only users have no
    password.
  - Add an `oauth_accounts` table (`id`, `user_id` FK, `provider`,
    `provider_subject`, unique on `(provider, provider_subject)`) rather than
    columns on `User`, so additional providers (Apple, GitHub) can be added
    later without another migration.
  - Add `email_verified` (see item 2) — Google-verified emails should set
    this `True` on first login.
- **Routes** (new `planner/routes/oauth.py` blueprint under
  `/api/auth/oauth`):
  - `GET /google/start` — redirect to Google's consent screen with a signed
    `state` parameter (CSRF protection for the OAuth flow).
  - `GET /google/callback` — verify `state`, exchange the code, fetch the
    user's verified email/name, then:
    - If an `oauth_accounts` row exists for this `(provider, subject)`, log
      that user in.
    - Else if a `users` row exists with this email, **link** the new OAuth
      account to it (decide: auto-link vs. require the user to confirm via a
      logged-in "connect account" flow — auto-linking on email match is
      simpler but assumes Google's email verification is sufficient proof).
    - Else create a new `User` with `password_hash=NULL`,
      `email_verified=True`.
- **Account settings** (`templates/account.html`, `routes/account.py`):
  - Show connected providers; allow disconnecting — but block disconnecting
    the last auth method if `password_hash IS NULL` (the user would be locked
    out). Offer "set a password" as a prerequisite.
  - `change_password` and `delete_account` currently require the *current
    password* — OAuth-only users have none, so these need a parallel
    "confirm via re-auth with Google" path or a "set password first" nudge.
- **UI**: "Continue with Google" button on `login.html` and `signup.html`
  (above or below the existing form), following Google's branding
  guidelines.
- **CSP**: Talisman's `content-security-policy` (`planner/__init__.py`) is
  currently `default-src 'self'` with no exceptions — the OAuth redirect
  itself doesn't need CSP changes (it's a server-side redirect), but confirm
  no client-side Google script/iframe is introduced that would require a
  `script-src`/`frame-src` exception.

#### 2. Email verification

**Goal**: confirm the user controls the email address they signed up with.

Scope:
- **Model**: add `email_verified` (Boolean, default `False`) and
  `email_verified_at` (DateTime, nullable) to `User`. Existing rows need a
  one-time backfill to `True` (otherwise every current user gets flagged
  unverified on deploy) — see "Database migrations" for how schema changes
  are currently applied.
- **Token**: reuse the pattern already in `routes/auth.py` for password
  resets — `URLSafeTimedSerializer` with a distinct salt (e.g.
  `"email-verify"`), payload `[user_id]`, expiry via a new
  `EMAIL_VERIFY_MAX_AGE` config (default e.g. 24 hours, longer than the
  1-hour password reset window since users don't always check email
  immediately).
- **Routes** (`routes/auth.py`):
  - On `signup`, send a verification email via `planner/mail.py` (same
    console-fallback behavior as password reset) immediately after
    `db.session.commit()`.
  - `POST /api/auth/verify-email` — accepts `{"token": ...}`, marks
    `email_verified=True`, sets `email_verified_at`.
  - `POST /api/auth/resend-verification` — rate-limited (e.g. 5/hour/IP+user,
    matching the existing pattern in `_login_attempt_key`), no-ops if already
    verified.
- **Page route**: `GET /verify-email/<token>` in `routes/pages.py`, rendering
  a simple confirmation template that calls the API route on load (mirrors
  `reset-password.html`'s token-in-URL pattern).
- **Enforcement** (needs a product decision — recommend starting
  non-blocking):
  - Non-blocking: show a persistent dismissible-but-recurring banner on
    `dashboard.html`/`base.html` for unverified accounts with a "resend"
    link. Doesn't block any existing functionality.
  - Blocking (larger change, discuss first): gate `/api/funds/*` or
    `/dashboard` behind `email_verified`, which changes the new-user
    experience significantly and interacts with item 1 (OAuth users are
    pre-verified, so this mainly affects email/password signups).

#### 3. Smaller auth/account items

- **"Remember me" checkbox**: `login_user(user, remember=True)` is currently
  hardcoded in `routes/auth.py`. Add a checkbox to `login.html`, pass
  `remember` through to the API, and use `remember=bool(data.get("remember"))`.
  Small, low-risk, good first issue.
- **Two-factor authentication (TOTP)**: add `pyotp` + a `totp_secret`
  (nullable) and `totp_enabled` column on `User`; enrollment flow in account
  settings (show QR code via `pyotp.totp.TOTP(secret).provisioning_uri(...)`,
  rendered client-side or as a data URI); login flow gains a second step when
  `totp_enabled` is true. Sizeable — touches login, account settings, and
  needs careful UX for recovery codes.
- **Session/device management**: Flask-Login's default cookie session is
  stateless, so "view and revoke active sessions" requires moving to
  server-tracked sessions (a `sessions` table or server-side session
  interface). Worth scoping as its own design discussion before starting.

### Data layer & infrastructure

#### 4. Database migrations

**Goal**: allow schema changes (like items 1 and 2 above) to apply to
existing production databases, not just fresh ones.

Scope:
- Add `Flask-Migrate` (Alembic wrapper) to `requirements.txt`.
- Initialize a `migrations/` directory via `flask db init` against the
  current schema as the baseline.
- Replace (or supplement) the `db.create_all()` call in
  `planner/__init__.py` — typically `create_all()` stays for fresh
  dev databases, while `flask db upgrade` is run as a deploy step for
  existing databases. Document the deploy step in README's Deployment
  section.
- This is a prerequisite for items 1 and 2 to be safely deployable.

#### 5. Automated test suite

**Goal**: cover the security-sensitive paths so future changes (especially
items 1–3) don't regress them.

Scope:
- Add `pytest` (and optionally `pytest-flask`) as a dev dependency.
- `conftest.py` fixture: app with `SQLALCHEMY_DATABASE_URI = "sqlite://"`
  (in-memory), `WTF_CSRF_ENABLED = False` for simplicity or a helper that
  fetches a CSRF token first.
- Priority coverage:
  - `validate_fund` edge cases (negative amounts, bad dates, frequency
    coercion).
  - Signup/login/logout happy paths and failure modes (wrong password,
    duplicate email).
  - Password reset token lifecycle: valid, expired (`SignatureExpired`),
    tampered (`BadSignature`), and the "used" case (fingerprint mismatch
    after password change).
  - Account deletion cascade (funds removed with user).
  - Per-user data isolation: user A cannot read/update/delete user B's funds
    via `/api/funds/<id>`.

#### 6. Shared calculation logic for server-side use

**Goal**: unblock features like renewal-reminder emails (item 8) that need
the same "months until due" / "monthly amount needed" math that currently
only exists in `static/js/app.js`.

Scope:
- Port `targetWithBuffer`, `monthsUntil`, `monthlyNeeded`, and `daysUntil`
  from `app.js` into a small Python module (e.g. `planner/calculations.py`),
  used by both a future scheduled job and, optionally, returned as computed
  fields from `GET /api/funds` so the frontend doesn't need to duplicate the
  logic either.
- Frontend can then call the API field if present and fall back to local
  computation, or be updated in the same PR to consume the new field —
  decide scope before starting since this touches both layers.

### Product features

#### 7. CSV export

Add a `GET /api/funds/export.csv` (or `?format=csv` on the existing export
route) alongside the existing JSON export, for users who want to open their
funds in a spreadsheet. Pure addition, no schema changes.

#### 8. Renewal reminder emails

**Goal**: proactively email users before a fund's due date.

Scope:
- Depends on item 6 (shared calculation logic) for "days until due".
- Needs a scheduled job — outside the request/response cycle. Options range
  from a simple cron-triggered script (`flask` CLI command run by the host's
  scheduler) to a task queue (Celery/RQ + Redis, which is a much bigger
  infrastructure addition). Recommend starting with a CLI command +
  host-level cron for v1.
- Add an account-settings toggle (`User.reminders_enabled`, default `True`)
  so users can opt out.

#### 9. Import merge mode

Currently `/api/funds/import` deletes all existing funds and replaces them
(`routes/funds.py`). Add an opt-in merge mode (e.g. `?mode=merge` or a field
in the request body) that upserts by `id` when present, and appends new
records otherwise. Needs UI to let the user choose replace-vs-merge before
uploading.

#### 10. Multi-currency funds

Currently currency is a per-user setting (`User.currency`) applied to all
funds. Adding a per-fund currency would mean: a `currency` column on `Fund`,
updates to `validate_fund`, and either (a) display each fund in its own
currency with no cross-fund totals, or (b) a conversion step (requires an
exchange-rate source) to keep the dashboard's aggregate totals meaningful.
Significant scope — discuss the UX direction before implementing.

### Security hardening

#### 11. Bot protection on signup

Signup is currently rate-limited (10/hour/IP) but not bot-protected. Adding
hCaptcha/Turnstile would require a new env var pair (site key/secret key), a
widget in `signup.html`, and a server-side verification call in
`routes/auth.py` before account creation. Turnstile (Cloudflare) is a
reasonable default — no CSP `frame-src`/`script-src` exception needed beyond
its domain.

#### 12. Login notification emails

Send an email via `planner/mail.py` on login from a new device/IP (requires
tracking "known" IPs or device fingerprints per user — a new small table).
Pairs naturally with item 3's session management if that lands first, since
"device" becomes a first-class concept then.

---

## Proposing something not listed here

Open an issue describing the problem (not just the solution) — what user
need it addresses — and roughly which parts of `planner/` and `static/` it
would touch. For anything that changes `models.py`, `extensions.py`, or the
Talisman/CSRF/rate-limit configuration in `planner/__init__.py`, please get
agreement on the approach before opening a PR, since those affect every
request.
