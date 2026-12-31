import re

from bson import ObjectId
from bson.errors import InvalidId
from flask import jsonify, request

PHONE_PATTERN = re.compile(r"^\+?[0-9]{10,15}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def ok(data=None, message="", status=200, **extra):
    return jsonify({"success": True, "message": message, "data": data, **extra}), status


def fail(message, status=400, errors=None):
    return jsonify({"success": False, "message": message, "errors": errors or {}}), status


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(data, field):
    value = data.get(field)
    return "" if value is None else str(value).strip()


def clean_phone(value):
    return str(value or "").replace(" ", "").replace("-", "")


def to_id(value):
    try:
        return ObjectId(str(value))
    except InvalidId:
        return None


def public(doc):
    """Return a JSON safe copy without the password hash."""
    out = {k: v for k, v in doc.items() if k not in ("_id", "password_hash")}
    out["id"] = str(doc["_id"])
    for key in ("school_id", "teacher_id"):
        if out.get(key):
            out[key] = str(out[key])
    return out


def page_args():
    page = max(request.args.get("page", 1, type=int), 1)
    limit = min(max(request.args.get("limit", 10, type=int), 1), 100)
    return page, limit


def search_filter(fields):
    term = request.args.get("search", "").strip()
    if not term:
        return {}
    pattern = {"$regex": re.escape(term), "$options": "i"}
    return {"$or": [{f: pattern} for f in fields]}
