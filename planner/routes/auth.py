import hashlib
import re

from flask import Blueprint, current_app, jsonify, request, url_for
from flask_limiter.util import get_remote_address
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..extensions import db, limiter
from ..mail import send_email
from ..models import User

bp = Blueprint("auth_api", __name__)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MIN_PASSWORD_LENGTH = 8
PASSWORD_RESET_SALT = "password-reset"


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def _password_fingerprint(user):
    """A short hash of the user's current password hash.

    Embedding this in the reset token ties the token to the password at the
    time it was issued: once the password changes (via this reset or any
    other route), the fingerprint no longer matches and the token is
    rejected — making each link effectively single-use without needing a
    database column to track used tokens.
    """
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def _login_attempt_key():
    """Rate-limit key combining the client IP and the attempted email,
    so brute-forcing a single account is throttled without a shared IP
    (offices, NAT) locking out unrelated users entirely."""
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    return f"{get_remote_address()}:{email}"


@bp.post("/signup")
@limiter.limit("10 per hour")
def signup():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not name or not email or not password:
        return jsonify(error="Name, email, and password are required."), 400
    if len(name) > 80:
        return jsonify(error="Name must be 80 characters or fewer."), 400
    if not EMAIL_RE.match(email):
        return jsonify(error="Enter a valid email address."), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(error=f"Password must be at least {MIN_PASSWORD_LENGTH} characters."), 400

    if User.query.filter_by(email=email).first():
        return jsonify(error="An account with that email already exists."), 409

    user = User(name=name, email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    login_user(user, remember=True)
    return jsonify(user.to_dict()), 201


@bp.post("/login")
@limiter.limit("8 per minute")
@limiter.limit("5 per minute", key_func=_login_attempt_key)
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify(error="Email and password are required."), 400

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify(error="Invalid email or password."), 401

    login_user(user, remember=True)
    return jsonify(user.to_dict())


@bp.post("/forgot-password")
@limiter.limit("10 per hour")
@limiter.limit("5 per hour", key_func=_login_attempt_key)
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()

    if email:
        user = User.query.filter_by(email=email).first()
        if user:
            token = _reset_serializer().dumps(
                [user.id, _password_fingerprint(user)], salt=PASSWORD_RESET_SALT
            )
            reset_url = url_for("pages.reset_password", token=token, _external=True)
            send_email(
                "Reset your SteadyJar password",
                user.email,
                "We received a request to reset your SteadyJar password.\n\n"
                "Click the link below to choose a new password. This link expires in 1 hour.\n\n"
                f"{reset_url}\n\n"
                "If you didn't request this, you can safely ignore this email.",
            )

    # Always return the same response, whether or not the email is registered,
    # so this endpoint can't be used to check which emails have accounts.
    return jsonify(ok=True, message="If an account exists for that email, we've sent a reset link.")


@bp.post("/reset-password")
@limiter.limit("10 per hour")
def reset_password():
    data = request.get_json(silent=True) or {}
    token = str(data.get("token", ""))
    password = str(data.get("password", ""))

    if not token or not password:
        return jsonify(error="Token and new password are required."), 400
    if len(password) < MIN_PASSWORD_LENGTH:
        return jsonify(error=f"Password must be at least {MIN_PASSWORD_LENGTH} characters."), 400

    try:
        user_id, fingerprint = _reset_serializer().loads(
            token, salt=PASSWORD_RESET_SALT, max_age=current_app.config["PASSWORD_RESET_MAX_AGE"]
        )
    except SignatureExpired:
        return jsonify(error="This reset link has expired. Request a new one."), 400
    except BadSignature:
        return jsonify(error="This reset link is invalid."), 400

    user = db.session.get(User, user_id)
    if not user or _password_fingerprint(user) != fingerprint:
        return jsonify(error="This reset link is invalid or has already been used."), 400

    user.set_password(password)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return jsonify(ok=True)


@bp.get("/me")
@login_required
def me():
    return jsonify(current_user.to_dict())
