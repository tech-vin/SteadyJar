import re

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from ..extensions import db
from ..models import FREQUENCIES, Fund

bp = Blueprint("funds_api", __name__)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_fund(data):
    name = str(data.get("name", "")).strip()[:60]
    category = (str(data.get("category", "")).strip() or "Other")[:40]
    frequency = data.get("frequency")
    if frequency not in FREQUENCIES:
        frequency = "yearly"

    try:
        target = float(data.get("target"))
    except (TypeError, ValueError):
        return None, "Enter a valid amount per payment."
    if target <= 0:
        return None, "Enter a valid amount per payment."

    try:
        saved = float(data.get("saved", 0) or 0)
    except (TypeError, ValueError):
        return None, "Enter a valid saved amount."
    if saved < 0:
        return None, "Enter a valid saved amount."

    due_date = str(data.get("dueDate", ""))
    if not DATE_RE.match(due_date):
        return None, "Enter a valid due date."

    try:
        buffer_pct = float(data.get("buffer", 0) or 0)
    except (TypeError, ValueError):
        buffer_pct = 0
    buffer_pct = max(0, buffer_pct)

    note = str(data.get("note", "")).strip()[:160]

    if not name:
        return None, "Fund name is required."

    return {
        "name": name,
        "category": category,
        "frequency": frequency,
        "target": target,
        "saved": saved,
        "due_date": due_date,
        "buffer": buffer_pct,
        "note": note,
    }, None


def get_owned_fund(fund_id):
    return Fund.query.filter_by(id=fund_id, user_id=current_user.id).first()


@bp.get("")
@login_required
def list_funds():
    funds = Fund.query.filter_by(user_id=current_user.id).order_by(Fund.due_date.asc()).all()
    return jsonify([fund.to_dict() for fund in funds])


@bp.post("")
@login_required
def create_fund():
    payload, error = validate_fund(request.get_json(silent=True) or {})
    if error:
        return jsonify(error=error), 400

    fund = Fund(user_id=current_user.id, **payload)
    db.session.add(fund)
    db.session.commit()
    return jsonify(fund.to_dict()), 201


@bp.put("/<fund_id>")
@login_required
def update_fund(fund_id):
    fund = get_owned_fund(fund_id)
    if not fund:
        return jsonify(error="Fund not found."), 404

    payload, error = validate_fund(request.get_json(silent=True) or {})
    if error:
        return jsonify(error=error), 400

    for key, value in payload.items():
        setattr(fund, key, value)
    db.session.commit()
    return jsonify(fund.to_dict())


@bp.delete("/<fund_id>")
@login_required
def delete_fund(fund_id):
    fund = get_owned_fund(fund_id)
    if not fund:
        return jsonify(error="Fund not found."), 404

    db.session.delete(fund)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/<fund_id>/deposit")
@login_required
def deposit(fund_id):
    fund = get_owned_fund(fund_id)
    if not fund:
        return jsonify(error="Fund not found."), 404

    try:
        amount = float((request.get_json(silent=True) or {}).get("amount"))
    except (TypeError, ValueError):
        return jsonify(error="Enter a valid deposit amount."), 400
    if amount <= 0:
        return jsonify(error="Enter a valid deposit amount."), 400

    fund.saved += amount
    db.session.commit()
    return jsonify(fund.to_dict())


@bp.get("/export")
@login_required
def export_funds():
    funds = Fund.query.filter_by(user_id=current_user.id).order_by(Fund.due_date.asc()).all()
    return jsonify([fund.to_dict() for fund in funds])


@bp.post("/import")
@login_required
def import_funds():
    items = request.get_json(silent=True)
    if not isinstance(items, list):
        return jsonify(error="Expected a backup file containing a list of funds."), 400

    validated = []
    for item in items:
        if not isinstance(item, dict):
            return jsonify(error="Invalid backup file."), 400
        payload, error = validate_fund(item)
        if error:
            return jsonify(error=error), 400
        validated.append(payload)

    Fund.query.filter_by(user_id=current_user.id).delete()
    for payload in validated:
        db.session.add(Fund(user_id=current_user.id, **payload))
    db.session.commit()

    funds = Fund.query.filter_by(user_id=current_user.id).order_by(Fund.due_date.asc()).all()
    return jsonify([fund.to_dict() for fund in funds])
