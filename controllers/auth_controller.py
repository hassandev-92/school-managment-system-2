from datetime import datetime, timezone

from flask import g
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

from middleware.school_auth import make_token
from models.common import EMAIL_PATTERN, body, clean_phone, fail, ok, public, text, PHONE_PATTERN
from models.school import schools, users
from models.user import validate_person


def profile(user):
    school = schools.find_one({"_id": user["school_id"]})
    return {**public(user), "school_name": school["name"], "school_code": school["code"]}


def list_schools():
    """Public: used by the school and campus dropdowns on the register screen."""
    data = [{"id": str(s["_id"]), "name": s["name"], "campuses": s["campuses"]}
            for s in schools.find().sort("name", 1)]
    return ok(data)


def make_code(name):
    """A free school code made from the school name, e.g. "Hermain Acme" -> HERMAI."""
    base = "".join(c for c in name.upper() if c.isascii() and c.isalnum())[:6]
    if len(base) < 2:
        base = "SCH"
    code, number = base, 2
    while schools.find_one({"code": code}):
        code, number = f"{base}{number}", number + 1
    return code


def register_admin():
    data = body()
    name = text(data, "school_name")
    code = text(data, "school_code").upper() or make_code(name)
    raw = data.get("campuses")
    campuses = list(dict.fromkeys(str(c).strip() for c in raw if str(c).strip())) if isinstance(raw, list) else []

    admin, errors = validate_person(data)
    if not name:
        errors["school_name"] = "school_name is required"
    if not (2 <= len(code) <= 10 and code.isalnum()):
        errors["school_code"] = "Use 2 to 10 letters or digits (e.g. TMMS)"
    if not campuses:
        errors["campuses"] = "Give at least one campus as a list"
    if errors:
        return fail("Validation failed", errors=errors)
    if users.find_one({"phone": admin["phone"]}):
        return fail("This phone number is already registered", 409)

    now = datetime.now(timezone.utc).isoformat()
    try:
        school_id = schools.insert_one({"name": name, "name_key": name.lower(), "code": code,
                                        "campuses": campuses, "created_at": now}).inserted_id
    except DuplicateKeyError:
        return fail("School name or code already exists", 409)

    admin.update(role="admin", status="approved", school_id=school_id, created_at=now)
    try:
        users.insert_one(admin)
    except DuplicateKeyError:
        schools.delete_one({"_id": school_id})
        return fail("This phone number is already registered", 409)
    return ok(profile(admin), "School and admin created", 201)


def login():
    data = body()
    user = users.find_one({"phone": clean_phone(data.get("phone"))})
    if not user or not check_password_hash(user["password_hash"], str(data.get("password") or "")):
        return fail("Wrong phone number or password", 401)
    if user["status"] != "approved":
        return fail(f"Your account is {user['status']}", 403)
    return ok(profile(user), "Login successful", token=make_token(user))


def me():
    return ok(profile(g.user))


def update_profile():
    data = body()
    changes = {}
    if "name" in data:
        changes["name"] = text(data, "name")
        if not changes["name"]:
            return fail("name is required")
    if "email" in data:
        changes["email"] = text(data, "email").lower()
        if changes["email"] and not EMAIL_PATTERN.match(changes["email"]):
            return fail("Invalid email format")
    if "address" in data:
        changes["address"] = text(data, "address")
    if "phone" in data:
        changes["phone"] = clean_phone(data["phone"])
        if not PHONE_PATTERN.match(changes["phone"]):
            return fail("Phone must be 10 to 15 digits")
    if not changes:
        return fail("Nothing to update")
    try:
        users.update_one({"_id": g.user["_id"]}, {"$set": changes})
    except DuplicateKeyError:
        return fail("This phone number is already registered", 409)
    return ok(profile(users.find_one({"_id": g.user["_id"]})), "Profile updated")


def change_password():
    data = body()
    if not check_password_hash(g.user["password_hash"], str(data.get("current_password") or "")):
        return fail("Current password is wrong")
    new = str(data.get("new_password") or "")
    if len(new) < 6:
        return fail("New password must be at least 6 characters")
    users.update_one({"_id": g.user["_id"]}, {"$set": {"password_hash": generate_password_hash(new)}})
    return ok(message="Password changed")
