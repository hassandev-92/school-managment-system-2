import secrets
from datetime import datetime, timedelta, timezone

from flask import g, request

from models.common import body, fail, ok, public, text
from models.notification import build_notification, notification_to_json
from models.school import attendance, notifications, users
from models.user import validate_person

PKT = timezone(timedelta(hours=5))  # Pakistan time, so the date changes at local midnight
CARD_TYPE = "id_card"
QR_LINK = "https://school-managment-system-2.vercel.app/api/attendance/link/"


def today():
    return datetime.now(PKT).date().isoformat()


def card_data(student, school):
    card = {"school_name": school["name"]}
    for field in ("campus", "name", "roll_number", "class_name", "section"):
        card[field] = student.get(field, "")
    token = student.get("qr_token")
    if not token:
        # The admin opened the card before the student generated it
        users.update_one({"_id": student["_id"], "qr_token": {"$exists": False}},
                         {"$set": {"qr_token": secrets.token_urlsafe(16)}})
        token = users.find_one({"_id": student["_id"]})["qr_token"]
    card["qr"] = QR_LINK + token
    return card


def my_notifications():
    """A student without a card gets one 'generate your ID card' notification."""
    me = str(g.user["_id"])
    if not g.user.get("qr_token") and not notifications.find_one({"recipient_id": me, "type": CARD_TYPE}):
        notifications.insert_one(build_notification(
            me, "Student ID Card", "Generate your ID card", CARD_TYPE))
    found = notifications.find({"recipient_id": me}).sort("created_at", -1).limit(20)
    return ok([notification_to_json(n) for n in found])


def generate_card():
    if not g.user.get("qr_token"):
        # Random value: nobody can guess another student's QR code
        users.update_one({"_id": g.user["_id"], "qr_token": {"$exists": False}},
                         {"$set": {"qr_token": secrets.token_urlsafe(16)}})
    notifications.update_many({"recipient_id": str(g.user["_id"]), "type": CARD_TYPE},
                              {"$set": {"is_read": True}})
    student = users.find_one({"_id": g.user["_id"]})
    return ok(card_data(student, g.school), "ID card generated")


def my_card():
    if not g.user.get("qr_token"):
        return fail("Generate your ID card first", 404)
    return ok(card_data(g.user, g.school))


def regenerate_card():
    """New QR code; the old one stops working (e.g. the card was lost)."""
    if not g.user.get("qr_token"):
        return fail("Generate your ID card first", 404)
    users.update_one({"_id": g.user["_id"]}, {"$set": {"qr_token": secrets.token_urlsafe(16)}})
    return ok(card_data(users.find_one({"_id": g.user["_id"]}), g.school), "QR code regenerated")


def _view(record):
    fields = ("name", "roll_number", "date", "status", "marked_at")
    return {k: record.get(k, "") for k in fields}


def day_attendance():
    query = {"school_id": g.school["_id"], "date": request.args.get("date") or today()}
    if g.user["role"] == "receptionist":
        # Receptionist sees only students of their own campus
        ids = users.distinct("_id", {"school_id": g.school["_id"], "role": "student",
                                     "campus": g.user.get("campus")})
        query["student_id"] = {"$in": ids}
    return ok([_view(r) for r in attendance.find(query).sort("roll_number", 1)])


def my_attendance():
    records = [_view(r) for r in attendance.find({"student_id": g.user["_id"]}).sort("date", -1)]
    total = len(records)
    present = sum(r["status"] in ("present", "late") for r in records)
    absent = sum(r["status"] == "absent" for r in records)
    stats = {"total": total, "present": present, "absent": absent,
             "percentage": round(present * 100 / total) if total else 0}
    return ok(records[:30], stats=stats)


def add_receptionist():
    """Admin creates the account that scans QR codes."""
    data = body()
    clean, errors = validate_person(data)
    campus = text(data, "campus")
    if campus not in g.school.get("campuses", []):
        errors["campus"] = "Choose a valid campus"
    if errors:
        return fail("Validation failed", errors=errors)
    if users.find_one({"phone": clean["phone"]}):
        return fail("This phone number is already registered", 409)
    clean.update(role="receptionist", status="approved", school_id=g.school["_id"],
                 campus=campus, created_at=datetime.now(PKT).isoformat())
    users.insert_one(clean)
    return ok(public(clean), "Receptionist added", 201)