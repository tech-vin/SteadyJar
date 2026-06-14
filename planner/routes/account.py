from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required, logout_user

from ..extensions import db
from ..models import CURRENCIES, User

bp = Blueprint("account_api", __name__)

MIN_PASSWORD_LENGTH = 8


@bp.get("")
@login_required
def get_account():
    return jsonify(current_user.to_dict())


@bp.put("")
@login_required
def update_account():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    currency = data.get("currency")

    if name is not None:
        name = str(name).strip()
        if not name:
            return jsonify(error="Name cannot be empty."), 400
        if len(name) > 80:
            return jsonify(error="Name must be 80 characters or fewer."), 400
        current_user.name = name

    if currency is not None:
        if currency not in CURRENCIES:
            return jsonify(error="Unsupported currency."), 400
        current_user.currency = currency

    db.session.commit()
    return jsonify(current_user.to_dict())


@bp.put("/password")
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current_password = str(data.get("currentPassword", ""))
    new_password = str(data.get("newPassword", ""))

    if not current_password or not new_password:
        return jsonify(error="Current and new password are required."), 400
    if not current_user.check_password(current_password):
        return jsonify(error="Current password is incorrect."), 401
    if len(new_password) < MIN_PASSWORD_LENGTH:
        return jsonify(error=f"New password must be at least {MIN_PASSWORD_LENGTH} characters."), 400

    current_user.set_password(new_password)
    db.session.commit()
    return jsonify(ok=True)


@bp.delete("")
@login_required
def delete_account():
    data = request.get_json(silent=True) or {}
    password = str(data.get("password", ""))

    if not password or not current_user.check_password(password):
        return jsonify(error="Enter your current password to delete your account."), 401

    user = User.query.get(current_user.id)
    logout_user()
    db.session.delete(user)
    db.session.commit()
    return jsonify(ok=True)
