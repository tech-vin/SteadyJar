# Build prompt: SteadyJar

Use this document as a complete specification to build **SteadyJar** from an
empty repository. It describes the product, every feature, the data model,
API contracts, business logic, visual design system, and security/deployment
requirements in enough detail to implement the app faithfully without seeing
the original source.

---

## 1. Product brief

Build **SteadyJar**, a SaaS "sinking fund" planner for recurring household
expenses (rent, insurance, subscriptions, mobile plans, annual renewals,
etc.). Each user creates a private account and adds "funds" — one per
recurring expense — with a target amount, payment frequency, due date, and
optional safety buffer. The app tells the user how much to save per month to
be ready when each bill is due, tracks running savings per fund, and
surfaces upcoming renewals.

Tone: calm, organized, "plan ahead, stress less." Marketing copy should
emphasize routine, predictability, and privacy.

---

## 2. Tech stack

- **Backend**: Python 3, Flask 3, app-factory pattern.
- **ORM**: Flask-SQLAlchemy. SQLite for local dev (auto-created file under
  `instance/`), PostgreSQL in production via `DATABASE_URL`
  (`psycopg2-binary` driver).
- **Auth/sessions**: Flask-Login, cookie-based sessions, `remember=True`.
- **CSRF**: Flask-WTF `CSRFProtect`, applied globally including JSON API
  routes.
- **Rate limiting**: Flask-Limiter, in-memory by default, Redis-capable via
  `RATELIMIT_STORAGE_URI`.
- **Security headers**: flask-talisman (CSP, HSTS, secure cookies in prod).
- **Mail**: stdlib `smtplib`, with a console-log fallback when no SMTP server
  is configured.
- **Frontend**: server-rendered Jinja2 templates + plain CSS (one stylesheet,
  no preprocessor) + vanilla JS (no framework, no bundler, no build step).
- **WSGI server**: gunicorn (`gunicorn app:app`).
- **Env config**: `python-dotenv`, loaded in the entrypoint.

`requirements.txt`:

```
Flask==3.1.3
Flask-SQLAlchemy==3.1.1
psycopg2-binary==2.9.10
Flask-Login==0.6.3
Flask-WTF==1.3.0
Flask-Limiter==3.8.0
flask-talisman==1.1.0
python-dotenv==1.2.2
gunicorn==26.0.0
```

---

## 3. Project structure

```
app.py                 # entry point; loads .env, creates app, runs dev server (also gunicorn target)
planner/
  __init__.py          # app factory: extensions, security, blueprints, error handlers, db.create_all()
  config.py            # Config class from environment variables
  extensions.py        # shared db / login_manager / csrf / limiter instances
  mail.py              # send_email() — SMTP or console fallback
  models.py            # User, Fund models + CURRENCIES, FREQUENCIES constants
  routes/
    __init__.py
    pages.py           # HTML page routes
    auth.py            # /api/auth/* — signup, login, logout, password reset, me
    funds.py           # /api/funds/* — CRUD, deposits, export/import
    account.py         # /api/account/* — profile, password, delete account
templates/
  base.html            # shared <head>, csrf meta tag, scripts block
  _macros.html         # app_nav() and user_menu() macros
  landing.html
  login.html
  signup.html
  forgot-password.html
  reset-password.html
  dashboard.html
  account.html
  privacy.html
  terms.html
  404.html
static/
  css/styles.css       # single shared stylesheet / design system
  js/
    api.js             # fetch wrapper, injects CSRF header, normalizes errors
    app.js             # dashboard: rendering, calculations, dialogs
    auth.js            # login/signup/forgot/reset forms
    account.js         # account settings page
    nav.js             # shared nav chrome (user menu dropdown, mobile nav)
instance/              # local SQLite DB (gitignored, auto-created)
.env.example
.gitignore
requirements.txt
README.md
```

`.gitignore` should exclude: `__pycache__/`, `*.pyc`, `.venv/`, `venv/`,
`instance/`, `.env`, `*.db`, `*.sqlite`, `*.sqlite3`, `.DS_Store`.

---

## 4. Data model

### `users` table

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `name` | String(80), not null | |
| `email` | String(255), not null, unique, indexed | Stored lowercased |
| `password_hash` | String(255), not null | Werkzeug `generate_password_hash` (scrypt) |
| `currency` | String(3), not null, default `"INR"` | Must be a key of `CURRENCIES` |
| `created_at` | DateTime, not null, default `utcnow` | |

Relationship: `User.funds` — one-to-many to `Fund`, `cascade="all, delete-orphan"`,
`lazy="dynamic"`.

Methods:
- `set_password(password)` / `check_password(password)` via Werkzeug.
- `to_dict()` → `{id, name, email, currency, createdAt}` (`createdAt` is ISO
  8601 with a trailing `"Z"`).

`CURRENCIES` constant — dict keyed by currency code, each value has a
`locale` (for `Intl.NumberFormat`) and a display `symbol`:

```python
CURRENCIES = {
    "INR": {"locale": "en-IN", "symbol": "₹"},
    "USD": {"locale": "en-US", "symbol": "$"},
    "EUR": {"locale": "de-DE", "symbol": "€"},
    "GBP": {"locale": "en-GB", "symbol": "£"},
    "JPY": {"locale": "ja-JP", "symbol": "¥"},
    "AUD": {"locale": "en-AU", "symbol": "$"},
    "CAD": {"locale": "en-CA", "symbol": "$"},
}
```

### `funds` table

| Column | Type | Notes |
|---|---|---|
| `id` | String(36) PK | UUID4 generated server-side |
| `user_id` | Integer FK → `users.id`, not null, indexed | Owner |
| `name` | String(60), not null | |
| `category` | String(40), not null, default `"Other"` | Free-form |
| `frequency` | String(20), not null, default `"yearly"` | One of `FREQUENCIES` |
| `target` | Float, not null | Amount **per payment** (not annualized) |
| `saved` | Float, not null, default 0 | Running total saved |
| `due_date` | String(10), not null | `YYYY-MM-DD` |
| `buffer` | Float, not null, default 0 | Safety buffer, percent |
| `note` | String(160), not null, default `""` | |
| `created_at` | DateTime, not null, default `utcnow` | |
| `updated_at` | DateTime, not null, default `utcnow`, `onupdate=utcnow` | |

`FREQUENCIES = {"monthly", "half-yearly", "yearly", "one-time"}`.

`to_dict()` → camelCase wire format:
`{id, name, category, frequency, target, saved, dueDate, buffer, note}`.

---

## 5. App factory & configuration

### `planner/extensions.py`

```python
db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=["300 per minute"])
```

### `planner/config.py`

- `DEFAULT_SECRET_KEY = "dev-secret-change-me"`.
- `IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"`.
- `Config.SECRET_KEY` from `SECRET_KEY` env, default `DEFAULT_SECRET_KEY`.
- `SQLALCHEMY_DATABASE_URI`: from `DATABASE_URL` if set (normalize a
  `postgres://` prefix to `postgresql://`), else
  `sqlite:///<project_root>/instance/fundflow.db`.
- `SQLALCHEMY_TRACK_MODIFICATIONS = False`.
- `SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}`.
- `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`,
  `SESSION_COOKIE_SECURE = IS_PRODUCTION`, `PERMANENT_SESSION_LIFETIME =
  timedelta(days=30)`.
- `WTF_CSRF_TIME_LIMIT = None`.
- `MAX_CONTENT_LENGTH` from `MAX_CONTENT_LENGTH` env, default `512 * 1024`.
- `RATELIMIT_STORAGE_URI` from env, default `"memory://"`.
- Mail config: `MAIL_SERVER` (default `""`), `MAIL_PORT` (default `587`),
  `MAIL_USE_TLS` (default `true`), `MAIL_USERNAME`, `MAIL_PASSWORD`,
  `MAIL_DEFAULT_SENDER` (default `"no-reply@steadyjar.com"`).
- `PASSWORD_RESET_MAX_AGE` from env, default `3600` (seconds).

### `planner/__init__.py` — `create_app(config_class=Config)`

1. Construct `Flask(__name__, instance_relative_config=True, template_folder=<repo>/templates, static_folder=<repo>/static)`.
2. Load config from `config_class`.
3. **Fail closed**: if `IS_PRODUCTION` and `SECRET_KEY == DEFAULT_SECRET_KEY`,
   raise `RuntimeError` with instructions to generate a real secret key.
4. `os.makedirs(app.instance_path, exist_ok=True)`.
5. If production and `BEHIND_PROXY` env (default `"true"`) is truthy, wrap
   `app.wsgi_app` with `ProxyFix(x_for=1, x_proto=1, x_host=1)` so
   `X-Forwarded-*` headers from a reverse proxy are trusted (otherwise
   Talisman's HTTPS redirect loops behind a proxy).
6. Init `db`, `login_manager`, `csrf`, `limiter` on the app.
7. Configure `Talisman`:
   - `force_https=IS_PRODUCTION`
   - `strict_transport_security=IS_PRODUCTION`
   - `session_cookie_secure=IS_PRODUCTION`
   - `content_security_policy={"default-src": "'self'", "img-src": "'self' data:", "style-src": "'self'", "script-src": "'self'"}`
8. `login_manager.login_view = "pages.login"`.
9. `user_loader` loads `User` by integer PK.
10. `unauthorized_handler`: if `request.path` starts with `/api/`, return
    JSON `{"error": "Authentication required."}` with `401`; otherwise
    redirect to `pages.login`.
11. Register blueprints:
    - `pages_bp` at `/`
    - `auth_bp` at `/api/auth`
    - `funds_bp` at `/api/funds`
    - `account_bp` at `/api/account`
12. Context processor injects `current_year` (UTC year) into every template.
13. Error handlers:
    - `404`: JSON `{"error": "Not found."}` for `/api/*`, else render
      `404.html`.
    - `429`: JSON `{"error": "Too many requests. Please wait a moment and try again."}`
      for `/api/*`, else plain text with the same message.
14. `with app.app_context(): db.create_all()`.

### `app.py`

```python
import os
from dotenv import load_dotenv
load_dotenv()
from planner import create_app
app = create_app()
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV") != "production"
    app.run(host="0.0.0.0", port=port, debug=debug)
```

---

## 6. API contracts

All API routes consume/produce JSON. All state-changing routes require a
valid CSRF token in the `X-CSRFToken` header (the frontend reads it from a
`<meta name="csrf-token">` tag rendered by `base.html` via `csrf_token()`).
Routes marked "auth required" use `@login_required` and act on
`current_user`.

### `/api/auth` (blueprint `auth_api`)

| Method & path | Auth | Rate limit(s) | Behavior |
|---|---|---|---|
| `POST /signup` | none | 10/hour per IP | Body: `{name, email, password}`. Trim `name`/`email`, lowercase email. Validate: all three required; `name` ≤ 80 chars; email matches `^[^\s@]+@[^\s@]+\.[^\s@]+$`; password ≥ 8 chars. `409` if email already registered. Create user, hash password, commit, `login_user(remember=True)`, return `user.to_dict()` with `201`. |
| `POST /login` | none | 8/min per IP **and** 5/min per IP+email (combo key) | Body: `{email, password}`. `400` if either missing. `401` "Invalid email or password." if user not found or password check fails. Else `login_user(remember=True)`, return `user.to_dict()`. |
| `POST /forgot-password` | none | 10/hour per IP **and** 5/hour per IP+email | Body: `{email}`. If a user exists for that email, generate a signed reset token (see below) and send a reset email containing a link to `pages.reset_password` with `_external=True`. **Always** respond `{"ok": true, "message": "If an account exists for that email, we've sent a reset link."}` regardless of whether the email exists (prevents enumeration). |
| `POST /reset-password` | none | 10/hour per IP | Body: `{token, password}`. `400` if either missing or password < 8 chars. Decode token (see below); `400` "This reset link has expired. Request a new one." on `SignatureExpired`; `400` "This reset link is invalid." on `BadSignature`. Look up user by id; if not found or fingerprint mismatch, `400` "This reset link is invalid or has already been used." Else set new password, commit, return `{"ok": true}`. |
| `POST /logout` | required | — | `logout_user()`, return `{"ok": true}`. |
| `GET /me` | required | — | Return `current_user.to_dict()`. |

**Login rate-limit key** (`_login_attempt_key`): combine
`get_remote_address()` and the lowercased `email` from the request body as
`"{ip}:{email}"`, so brute-forcing one account is throttled without locking
out everyone behind a shared IP.

**Password reset token**:
- Serializer: `itsdangerous.URLSafeTimedSerializer(SECRET_KEY)`.
- Salt: `"password-reset"`.
- Payload: `[user_id, password_fingerprint]` where
  `password_fingerprint = sha256(user.password_hash.encode()).hexdigest()[:16]`.
  This ties the token to the password hash at issue time — once the password
  changes (via this reset or any other route), old tokens stop matching,
  giving single-use semantics with no extra DB table.
- Expiry: `max_age=PASSWORD_RESET_MAX_AGE` on decode.

### `/api/funds` (blueprint `funds_api`, all routes `@login_required`)

Shared validator `validate_fund(data) -> (payload | None, error | None)`:
- `name`: `str(data.get("name", "")).strip()[:60]`; error "Fund name is
  required." if empty.
- `category`: `str(...).strip()[:40]` or `"Other"` if blank.
- `frequency`: must be in `FREQUENCIES`, else coerced to `"yearly"`.
- `target`: `float(data.get("target"))`; error "Enter a valid amount per
  payment." if not parseable or `<= 0`.
- `saved`: `float(data.get("saved", 0) or 0)`; error "Enter a valid saved
  amount." if not parseable or `< 0`.
- `due_date`: must match `^\d{4}-\d{2}-\d{2}$`; else "Enter a valid due
  date."
- `buffer`: `float(data.get("buffer", 0) or 0)`, clamped to `>= 0` (defaults
  to 0 on parse failure, no error).
- `note`: `str(...).strip()[:160]`.

| Method & path | Behavior |
|---|---|
| `GET ""` | List current user's funds ordered by `due_date` ascending; `[fund.to_dict(), ...]`. |
| `POST ""` | Validate body; `400` with `{"error": ...}` on failure. Create `Fund(user_id=current_user.id, **payload)`, commit, return `fund.to_dict()` with `201`. |
| `PUT "/<fund_id>"` | `404` `{"error": "Fund not found."}` if no fund with that id owned by current user. Else validate and apply all fields, commit, return updated `fund.to_dict()`. |
| `DELETE "/<fund_id>"` | `404` if not found/owned. Else delete, commit, `{"ok": true}`. |
| `POST "/<fund_id>/deposit"` | `404` if not found/owned. Body `{amount}`; `400` "Enter a valid deposit amount." if not parseable or `<= 0`. Else `fund.saved += amount`, commit, return `fund.to_dict()`. |
| `GET "/export"` | Same shape as `GET ""` — full list of the user's funds for backup download. |
| `POST "/import"` | Body must be a JSON array; `400` "Expected a backup file containing a list of funds." if not. Each item must be an object and pass `validate_fund` — on first failure return that `400` error (whole import rejected). On success: **delete all of the current user's existing funds**, insert all validated items as new `Fund` rows, commit, and return the new full list (same shape as `GET ""`). This is a full destructive replace, not a merge. |

`get_owned_fund(fund_id)` = `Fund.query.filter_by(id=fund_id, user_id=current_user.id).first()`.

### `/api/account` (blueprint `account_api`, all routes `@login_required`)

| Method & path | Behavior |
|---|---|
| `GET ""` | Return `current_user.to_dict()`. |
| `PUT ""` | Body may include `name` and/or `currency`. If `name` present: trim; `400` "Name cannot be empty." if empty after trim; `400` "Name must be 80 characters or fewer." if > 80. If `currency` present: `400` "Unsupported currency." if not a key of `CURRENCIES`. Apply provided fields, commit, return updated `to_dict()`. |
| `PUT "/password"` | Body `{currentPassword, newPassword}`. `400` if either missing. `401` "Current password is incorrect." if `check_password` fails. `400` "New password must be at least 8 characters." if too short. Else set new password, commit, `{"ok": true}`. |
| `DELETE ""` | Body `{password}`. `401` "Enter your current password to delete your account." if missing or incorrect. Else log the user out, delete the `User` row (cascades to delete all their funds), commit, `{"ok": true}`. |

---

## 7. Pages (`routes/pages.py`, blueprint `pages`)

| Method & path | Auth behavior | Template |
|---|---|---|
| `GET /` | If authenticated, redirect to `/dashboard`. Else render. | `landing.html` |
| `GET /login` | If authenticated, redirect to `/dashboard`. Else render. | `login.html` |
| `GET /signup` | Same redirect rule. | `signup.html` |
| `GET /forgot-password` | Same redirect rule. | `forgot-password.html` |
| `GET /reset-password/<token>` | Same redirect rule; pass `token` to template. | `reset-password.html` |
| `GET /dashboard` | `@login_required`. | `dashboard.html` |
| `GET /account` | `@login_required`; pass `currencies=CURRENCIES`. | `account.html` |
| `GET /privacy` | none | `privacy.html` |
| `GET /terms` | none | `terms.html` |

---

## 8. Frontend design system (`static/css/styles.css`)

### Design tokens (CSS variables on `:root`)

```css
:root {
  color-scheme: light;
  --ink: #131a36;
  --muted: #6b7280;
  --line: #dde2f3;
  --paper: #fbfcff;
  --blue: #3454e4;
  --blue-dark: #1f33ad;
  --blue-bright: #6f8cff;
  --blue-soft: #e8ecfd;
  --teal-soft: #e1f5f6;
  --teal: #0e7c8b;
  --amber-soft: #f9f0d9;
  --purple-soft: #f0eafb;
  --red: #a73434;
  --shadow: 0 14px 40px rgba(19, 26, 54, 0.1);
}
```

### Global look & feel

- Font: `Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`,
  `15px` base, `1.5` line-height, antialiased.
- Page background: `radial-gradient(circle at 90% 0%, rgba(223,230,252,0.65), transparent 28rem), #f5f7fb`.
- `box-sizing: border-box` on everything.
- Links colored `var(--blue)`.

### Shared components

- **Topbar** (`.topbar`): sticky, `top: 0`, `z-index: 50`, flex row,
  space-between, translucent blurred background
  (`rgba(251,252,255,0.9)` + `backdrop-filter: blur(18px)`), bottom border
  `1px solid rgba(222,228,245,0.85)`, horizontal padding `clamp(18px, 4vw, 56px)`,
  min-height `64px`.
- **Brand** (`.brand`): logo lockup — a 30×30px rounded square
  (`border-radius: 10px 10px 10px 3px`, background `var(--blue)`, white text)
  containing "S", plus "SteadyJar" wordmark, bold, no underline.
- **Buttons** (`.button` + modifiers):
  - Base: inline-flex centered, min-height `38px`, padding `8px 15px`,
    `border-radius: 10px`, `font-weight: 700`, `font-size: 14px`, smooth
    transitions on background/border/color/shadow/transform.
  - `.primary`: `var(--blue)` background, white text, soft blue shadow;
    hover → `var(--blue-dark)`, slightly larger shadow, `translateY(-1px)`.
  - `.secondary`: white background, `var(--line)` border, `var(--ink)` text;
    hover → blue border + blue text.
  - `.danger`: very light red background (`#fff4f4`), `#f1d0d0` border,
    `var(--red)` text; hover → `#fde6e6` background.
  - `:disabled`: `opacity: 0.6`, `cursor: not-allowed`.
  - `.full-width`: stretches to container width.
  - `.file-button`: styled like a button but wraps a visually-hidden
    `<input type="file">` (used for "Import backup").
- **Eyebrow labels** (`.eyebrow`): small uppercase tracking label used above
  headings ("HOUSEHOLD SAVINGS PLAN", "GET STARTED", etc.).
- **Hero section** (`.hero`): two-column layout — heading/copy on the left,
  a `.month-card` highlight on the right.
- **Month card** (`.month-card`): a card summarizing "This month's target" —
  small label, large bold currency amount, small caption below.
- **Summary grid** (`.summary-grid` / `.summary-card`): 4-up grid of stat
  cards, each with a colored icon badge (`.summary-icon` with `.green`,
  `.blue`, `.amber`, `.purple` variants mapping to the soft color tokens),
  a label, and a bold value. Used for Total saved, Annual commitments,
  Overall progress, Next renewal.
- **Toolbar / section heading** (`.toolbar`, `.section-heading`): heading +
  description on the left, controls (search/filter or nothing) on the right.
- **Filters** (`.filters`): search input + category `<select>`, flex row
  with gap.
- **Fund grid & cards** (`.fund-grid` / `.fund-card`): responsive card grid.
  Each card has:
  - `.fund-top`: category badge (`.fund-badge`) + an "⋯" icon button
    (`.icon-button`) to edit.
  - Title (`<h3>`), a `.due-label` line ("Yearly · Due in 12 days"), and a
    `.note` line.
  - `.fund-numbers`: two-up — saved amount (bold) with "saved" caption, and
    progress percent (bold) with "of {target}" caption.
  - `.progress-track` / `.progress-bar`: a track with a filled bar whose
    `width` is the progress percent (capped at 100%).
  - `.fund-actions`: `.monthly-needed` (label + suggested monthly amount) and
    a primary "Add money" button.
  - Hover: subtle lift/shadow (`.fund-card:hover`).
- **Empty state** (`.empty-state`): centered icon (`.empty-icon`), heading,
  description, and a primary "+ Add your first fund" button. Hidden/shown
  based on whether any funds match current filters.
- **Upcoming renewals panel** (`.upcoming-panel` / `.renewal-list` /
  `.renewal-item`): each row shows fund name + category/frequency on the
  left (`.renewal-name`), due date + relative text in the middle
  (`.renewal-date`), and the buffered target amount on the right
  (`.renewal-amount`).
- **Dialogs** (native `<dialog>` elements, `.fund-dialog` / `.deposit-dialog`):
  - `.dialog-heading`: eyebrow + title on the left, a "×" `.icon-button` to
    close on the right.
  - `.form-grid`: 2-column responsive grid of labeled inputs; `.wide` labels
    span both columns.
  - `.dialog-actions`: right-aligned action row with a `.dialog-spacer` to
    push Cancel/Save to the right, and an optional Delete button
    (`.danger`) pinned to the left when editing.
  - `.quick-deposits`: row of small buttons with preset deposit amounts.
- **Toast** (`.toast`): fixed-position status message, slides in for ~2.6s
  (`showToast`), with an `.error` variant for failures.
- **Auth pages** (`.auth-page`, `.auth-shell`, `.auth-card`, `.auth-form`,
  `.auth-footer`, `.field-hint`, `.form-message`): centered card with brand
  mark above it, eyebrow + heading + subtitle, a form with labeled inputs
  stacked vertically, an inline alert area (`#form-message`,
  `role="alert"`, hidden by default) for server-side error messages, and
  footer links (e.g. "Don't have an account? Sign up free").
- **App pages** (`.app-page`, `.app-topbar`, `.app-nav`, `.user-menu`): the
  topbar contains the brand, an `.app-nav` with "Dashboard"/"Account" links
  (active link gets `.active`), and on the right a `.user-menu` — a trigger
  button showing a circular avatar (first letter of the user's name,
  uppercased), the user's name, and a chevron, which toggles a dropdown
  (`.user-menu-dropdown`) containing the user's name+email, an "Account
  settings" link, and a "Log out" button.
- **Account settings** (`.account-grid`, `.settings-card`,
  `.danger-zone`): a grid of cards — Profile (name/email[readonly]/currency),
  Password (current/new/confirm), Account details (member-since date, link
  to dashboard for backups), and a Danger Zone card with a "Delete my
  account" button that reveals a password-confirmation field before
  submitting.
- Use `.sr-only` for visually-hidden but accessible labels (e.g. search
  input label).
- Responsive: layouts collapse to single-column on narrow viewports (use
  media queries for `.hero`, `.summary-grid`, `.fund-grid`, `.account-grid`,
  topbar/nav).

---

## 9. Pages content spec

### Landing page (`/`)

- Topbar: brand + "Log in" (secondary) / "Get started free" (primary)
  buttons.
- Hero: eyebrow "HOUSEHOLD SAVINGS PLAN", `<h1>Make every renewal feel
  routine.</h1>`, supporting paragraph about SteadyJar, two CTAs ("Create
  your free account" primary, "I already have an account" secondary), and a
  `.month-card` showing a sample "This month's target" figure (e.g. "₹6,450 —
  Across 5 active funds") as illustrative marketing content.
- Summary grid: four illustrative stat cards (Total saved, Annual
  commitments, Overall progress, Next renewal) with sample values — purely
  decorative/marketing, not live data.
- Features section: eyebrow "WHY STEADYJAR", heading "Everything you need to
  plan ahead", subtitle, and a 6-card features grid covering: sinking funds
  for every bill, smart monthly suggestions, secure/private accounts,
  export & import, multi-currency support, and works on any device. Each
  card has a colored icon badge, a heading, and a short description.
- CTA section: eyebrow "GET STARTED", heading "Build your savings plan in
  minutes.", subtitle "no credit card required", primary "Create your free
  account" button.
- Footer: brand mark, links to Privacy Policy and Terms of Service, and a
  copyright line ("© {year} SteadyJar. Plan ahead, stress less.").

### Login (`/login`)

Auth card: eyebrow "WELCOME BACK", "Log in to your plan", subtitle "Pick up
right where you left off.", inline alert area, email + password fields,
"Forgot your password?" link, primary "Log in" submit, footer link to sign
up.

### Sign up (`/signup`)

Auth card: eyebrow "GET STARTED", "Create your free account", subtitle about
setting up a dashboard in under a minute, inline alert area, full name +
email + password + confirm-password fields (password `minlength=8`, hint
"Use at least 8 characters."), primary "Create account" submit, footer text
linking to Terms of Service and Privacy Policy, and a link to log in.

### Forgot password (`/forgot-password`) & Reset password (`/reset-password/<token>`)

Same auth-card shell. Forgot-password form takes an email and posts to
`/api/auth/forgot-password`, always showing the generic "if an account
exists…" success message. Reset-password form takes new password + confirm,
posts `{token, password}` to `/api/auth/reset-password`, and on success
redirects to login with a success message; surfaces "expired"/"invalid" API
errors inline.

### Dashboard (`/dashboard`, requires login)

- `<body data-currency="{{ current_user.currency }}">` so JS can format
  currency without an extra request.
- App topbar: brand + nav (Dashboard active) on the left; on the right,
  "Export backup" (secondary), "Import backup" (secondary file-button,
  accepts `application/json`), "+ Add fund" (primary), and the user menu.
- Hero: eyebrow "HOUSEHOLD SAVINGS PLAN", "Make every renewal feel
  routine.", short supporting copy, and a `.month-card` showing the live
  "This month's target" total and a caption like "Across N active funds".
- Summary grid (live data): Total saved, Annual commitments, Overall
  progress (%), Next renewal date.
- Toolbar: "Your funds" heading + description, search input
  (`#search-input`, placeholder "Search funds…") and category `<select>`
  (`#category-filter`, starts with "All categories").
- Fund grid (`#fund-grid`, hidden when empty) rendering one `.fund-card` per
  fund (see component spec above).
- Empty state (`#empty-state`, shown when no funds match filters): icon,
  "No funds found", description, "+ Add your first fund" button.
- Upcoming renewals panel: eyebrow "PLAN AHEAD", "Upcoming renewals",
  description, list of `.renewal-item` rows sorted by due date (or "No
  upcoming renewals yet." when empty).
- **Fund dialog** (`<dialog id="fund-dialog">`): eyebrow "SAVINGS TARGET",
  title "Add a new fund" / "Edit fund", close button. Fields: fund name
  (wide), category `<select>` (options: Insurance, Housing, Utilities,
  Mobile, Transport, Health, Subscriptions, Other), payment frequency
  `<select>` (Yearly / Every 6 months / Monthly / One-time, values `yearly`
  / `half-yearly` / `monthly` / `one-time`), amount per payment (number,
  min 1), already saved (number, min 0, default 0), next due date (date
  input), safety buffer `<select>` (No buffer / 5% / 10% / 15%, values 0/5/10/15),
  note (textarea, wide, maxlength 160). Actions: Delete (danger, hidden
  unless editing), spacer, Cancel, primary "Save fund".
- **Deposit dialog** (`<dialog id="deposit-dialog">`): eyebrow "ADD MONEY",
  title "Record a deposit" / "Add money to {fund name}", close button.
  Deposit amount (number, min 1), a row of quick-deposit buttons
  (suggested monthly amount rounded up, plus 1000 and 5000, de-duplicated),
  actions: spacer, Cancel, primary "Add deposit".
- A toast element (`#toast`, `role="status"`) for transient success/error
  messages.

### Account (`/account`, requires login)

- App topbar (Account active) + user menu.
- Hero: eyebrow "ACCOUNT SETTINGS", "Manage your profile", subtitle.
- Account grid of cards:
  1. **Profile**: name (editable), email (disabled/read-only), currency
     `<select>` populated from `CURRENCIES` keys, "Save changes" submit,
     inline message area.
  2. **Password**: current/new/confirm password fields (new+confirm
     `minlength=8`), "Update password" submit, inline message area.
  3. **Account details**: "Member since {date}" and a note pointing to the
     dashboard for backup/export.
  4. **Danger zone**: description of permanent deletion, a hidden
     password-confirmation field that appears when "Delete my account" is
     first clicked, inline message area.
- Toast element for status messages.

### Privacy / Terms / 404

Standard static content pages extending `base.html`; 404 page rendered for
unmatched non-API routes.

---

## 10. Business logic / calculations (implemented in `static/js/app.js`)

Given a fund record `{target, saved, frequency, dueDate, buffer}`:

- **Annualization factor**:
  - `monthly` → `12`
  - `half-yearly` → `2`
  - `yearly` / `one-time` → `1`
- **`targetWithBuffer(fund)`** = `fund.target * factor * (1 + (fund.buffer || 0) / 100)`.
- **`monthsUntil(dueDate)`**: whole calendar months between today and
  `dueDate` (computed from year/month difference, plus 1 if the due day-of-
  month hasn't passed yet this month), with a floor of `1` so a fund due
  imminently still yields a finite suggestion.
- **`monthlyNeeded(fund)`** = `max(0, targetWithBuffer(fund) - fund.saved) / monthsUntil(fund.dueDate)`.
- **`daysUntil(dueDate)`**: calendar days between today (midnight) and
  `dueDate`.
- **`dueText(dueDate)`**: `"{n} days overdue"` if negative,
  `"Due today"` if 0, `"Due tomorrow"` if 1, else `"Due in {n} days"`.
- **`dateText(dueDate)`**: locale-formatted date (day/short-month/year) using
  the user's currency locale.
- **Currency formatting**: `Intl.NumberFormat(locale, {style: "currency",
  currency: CODE, maximumFractionDigits: 0})`, where `CODE`/`locale` come
  from `document.body.dataset.currency` and a `CURRENCY_LOCALES` map mirroring
  `CURRENCIES` in the backend.

Dashboard aggregates (computed client-side over all of the user's funds):
- **Total saved** = sum of `fund.saved`.
- **Annual commitments** = sum of `targetWithBuffer(fund)`.
- **This month's target** = sum of `monthlyNeeded(fund)`.
- **Overall progress** = `round(totalSaved / totalTarget * 100)`, capped at
  100, or `0%` if `totalTarget` is 0.
- **Next renewal** = the fund with the earliest `dueDate` (date-formatted),
  or "None" if there are no funds.

This logic is intentionally client-side: the API returns raw fund records,
and the export/import JSON is exactly `Fund.to_dict()` records — derived
numbers are recomputed on load rather than stored.

---

## 11. Frontend JS module responsibilities

- **`api.js`**: the only module that calls `fetch`. Wraps requests with
  `Content-Type: application/json`, reads the CSRF token from
  `<meta name="csrf-token">` and sends it as `X-CSRFToken` on mutating
  requests, parses JSON responses, and throws an error object carrying
  `status` and `message` (from `{"error": ...}`) on non-2xx responses.
- **`app.js`** (dashboard): on load, fetch `/api/funds`, render summary/
  filters/fund grid/renewals (`render()`); wire up search/category filters,
  add/edit/delete fund dialog, deposit dialog (with quick-amount buttons),
  export (download JSON via `/api/funds/export`), import (read selected file,
  POST to `/api/funds/import`, re-render), and toast notifications.
  `handleApiError`: on `401`, redirect to `/login`; otherwise show an error
  toast.
- **`auth.js`**: wires the login/signup/forgot-password/reset-password forms
  to their respective `/api/auth/*` endpoints, shows inline
  `#form-message` errors, and redirects to `/dashboard` on success
  (or to `/login` after a successful password reset).
- **`account.js`**: wires the profile/password/delete forms on `/account` to
  `/api/account*` endpoints, including the reveal-password-field flow before
  account deletion, and redirects to `/` after successful deletion.
- **`nav.js`**: shared chrome behavior — toggling the user-menu dropdown
  (open/close on click outside), and any responsive nav toggling used across
  app pages.

---

## 12. Security requirements

- Hash passwords with Werkzeug's `generate_password_hash` /
  `check_password_hash` (scrypt).
- Apply CSRF protection (Flask-WTF) to **all** state-changing requests,
  including JSON API routes — frontend sends `X-CSRFToken`.
- Session cookies: `HttpOnly`, `SameSite=Lax`, `Secure` only when
  `FLASK_ENV=production`, 30-day lifetime.
- Security headers via Talisman: CSP (`default-src 'self'`, `img-src 'self'
  data:`, `style-src 'self'`, `script-src 'self'` — no inline scripts/styles
  anywhere in templates), `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy`, HSTS in production, HTTPS redirect in production.
- `ProxyFix` in production (toggle via `BEHIND_PROXY`) so HTTPS
  detection/HSTS work behind a reverse proxy/PaaS.
- Rate limits: global `300/minute` per IP; signup `10/hour/IP`; login
  `8/min/IP` **and** `5/min/IP+email`; forgot-password `10/hour/IP` **and**
  `5/hour/IP+email`; reset-password `10/hour/IP`.
- `MAX_CONTENT_LENGTH` request body cap (default 512 KB).
- Account deletion requires re-entering the current password; deleting a
  user cascades to delete all their funds in the same transaction.
- Refuse to start in production with the default `SECRET_KEY`.
- `/forgot-password` returns an identical response whether or not the email
  is registered (no enumeration).
- Password reset tokens are signed, time-limited
  (`PASSWORD_RESET_MAX_AGE`), and self-invalidate once the password changes
  (via the password-hash fingerprint), without needing a token table.

---

## 13. Mail (`planner/mail.py`)

`send_email(subject, recipient, body)`:
- If `MAIL_SERVER` is unset/empty, print the email (subject, recipient,
  body) to stdout/log instead of sending — for local dev.
- Otherwise build a plain-text `EmailMessage`, connect via
  `smtplib.SMTP(server, port)`, `starttls()` if `MAIL_USE_TLS`, login with
  `MAIL_USERNAME`/`MAIL_PASSWORD` if both are set, and `send_message`.

Used only for password-reset emails: subject "Reset your SteadyJar
password", body explains the link expires in 1 hour (or
`PASSWORD_RESET_MAX_AGE`), includes the reset URL, and a note to ignore if
not requested.

---

## 14. Environment variables (`.env.example`)

Document and support:

- `SECRET_KEY` — required, non-default, in production.
- `FLASK_ENV=production` — enables secure cookies, HTTPS redirect/HSTS,
  secret-key check.
- `DATABASE_URL` — Postgres connection string in production (accepts legacy
  `postgres://`, normalized to `postgresql://`); defaults to local SQLite.
- `PORT` — dev server / gunicorn port.
- `BEHIND_PROXY` (default `true`) — toggles `ProxyFix`.
- `RATELIMIT_STORAGE_URI` (default `memory://`) — use Redis for
  multi-worker deployments.
- `MAX_CONTENT_LENGTH` (default `524288`).
- `MAIL_SERVER`, `MAIL_PORT` (587), `MAIL_USE_TLS` (true), `MAIL_USERNAME`,
  `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` (`no-reply@steadyjar.com`).
- `PASSWORD_RESET_MAX_AGE` (default `3600`).

---

## 15. Deployment

- Run with `gunicorn app:app`.
- Production requires: `SECRET_KEY`, `FLASK_ENV=production`, `DATABASE_URL`
  pointing at managed PostgreSQL, and HTTPS (direct or via a TLS-terminating
  proxy consistent with `BEHIND_PROXY`).
- Schema is created via `db.create_all()` at startup — fine for a fresh
  database; any future schema change to `models.py` needs a migration tool
  (not in initial scope) to apply to an existing database.
- For multi-worker/multi-instance deployments, point `RATELIMIT_STORAGE_URI`
  at a shared Redis instance so rate limits are enforced consistently.

---

## 16. Acceptance checklist

A complete implementation should satisfy all of the following end-to-end:

- [ ] Visiting `/` while logged out shows the marketing landing page; while
      logged in, redirects to `/dashboard`.
- [ ] A new user can sign up (name, email, password ≥ 8 chars), is logged in
      immediately, and lands on the dashboard with zero funds (empty state
      shown).
- [ ] A logged-out user can log in and is redirected appropriately; invalid
      credentials show an inline error without revealing which field was
      wrong.
- [ ] Forgot-password always shows the same success message; if the email
      exists, a reset link (or console log in dev) is produced; the link
      works once, expires after `PASSWORD_RESET_MAX_AGE`, and stops working
      after the password changes again.
- [ ] On the dashboard, a user can create, edit, and delete funds; each fund
      shows category, due text, note, saved amount, progress %, progress
      bar, and suggested monthly amount.
- [ ] Recording a deposit increases `saved` and updates progress/summary
      figures immediately.
- [ ] Search and category filters narrow the fund grid and toggle the empty
      state correctly.
- [ ] Summary cards (total saved, annual commitments, overall progress,
      next renewal) and the "this month's target" hero figure match the
      formulas in §10.
- [ ] Export downloads a JSON array matching `Fund.to_dict()` for all of the
      user's funds; importing that same file restores them (replacing
      whatever was there).
- [ ] Account settings let the user rename themselves, change currency
      (reflected immediately in formatting), change their password (with
      current-password check), and delete their account (with
      current-password check), which also removes all their funds.
- [ ] A second user cannot view, edit, delete, or deposit into the first
      user's funds via direct API calls (`404` for cross-user fund IDs).
- [ ] All mutating requests without a valid CSRF token are rejected.
- [ ] Repeated failed logins/signups/reset-requests are rate-limited per the
      table in §12.
- [ ] In production mode with the default `SECRET_KEY`, the app refuses to
      start.
