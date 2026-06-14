from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..models import CURRENCIES

bp = Blueprint("pages", __name__)


@bp.get("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return render_template("landing.html")


@bp.get("/login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return render_template("login.html")


@bp.get("/signup")
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return render_template("signup.html")


@bp.get("/forgot-password")
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return render_template("forgot-password.html")


@bp.get("/reset-password/<token>")
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    return render_template("reset-password.html", token=token)


@bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@bp.get("/account")
@login_required
def account():
    return render_template("account.html", currencies=CURRENCIES)


@bp.get("/privacy")
def privacy():
    return render_template("privacy.html")


@bp.get("/terms")
def terms():
    return render_template("terms.html")
