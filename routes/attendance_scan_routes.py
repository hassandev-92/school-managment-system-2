"""Attendance rules. Apne project ke hisaab se imports aur field names check karein."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from bson import ObjectId
from flask import Blueprint, g, request
from pymongo.errors import DuplicateKeyError

from middleware.school_auth import role_required
from models.common import ok, fail          # assume: ok(data), fail(message, status)
from models.school import db                # assume: pymongo database

attendance_scan_bp = Blueprint("attendance_scan", __name__, url_prefix="/api/attendance")
PKT = ZoneInfo("Asia/Karachi")
STAFF = ("admin", "receptionist")


def ensure_indexes():
    db.school_attendance.create_index([("school_id", 1), ("student_id", 1), ("date", 1)], unique=True)
    db.school_attendance_settings.create_index([("school_id", 1), ("campus", 1)], unique=True)
    db.school_holidays.create_index([("school_id", 1), ("campus", 1), ("date", 1)], unique=True)


def status_for(t):
    minutes = t.hour * 60 + t.minute
    if minutes <= 9 * 60:
        return "present"
    return "late" if minutes <= 9 * 60 + 30 else "absent"


def campus_of(value=None):
    # receptionist sirf apna campus; admin campus chun sakta hai
    return g.user.get("campus") if g.user["role"] == "receptionist" else value


def closed_reason(school_id, campus, day):
    s = db.school_attendance_settings.find_one({"school_id": school_id, "campus": campus})
    if not s:
        return "Pehle weekly off set karein"
    if day.weekday() in s["weekly_off"]:
        return "Aaj chhutti hai"
    if db.school_holidays.find_one({"school_id": school_id, "campus": campus, "date": day.isoformat()}):
        return "Aaj holiday hai"
    return None


def mark_absent_due():
    """9:31 ke baad baaqi approved students ko absent. Baar baar chalana safe hai."""
    now = datetime.now(PKT)
    if status_for(now) != "absent":
        return
    for s in db.school_attendance_settings.find():
        key = {"school_id": s["school_id"], "campus": s["campus"]}
        if closed_reason(s["school_id"], s["campus"], now.date()):
            continue
        for st in db.school_users.find({**key, "role": "student", "status": "approved"}, {"_id": 1}):
            try:
                db.school_attendance.update_one(
                    {"school_id": s["school_id"], "student_id": st["_id"], "date": now.date().isoformat()},
                    {"$setOnInsert": {"campus": s["campus"], "status": "absent", "method": "auto"}},
                    upsert=True)
            except DuplicateKeyError:
                pass


@attendance_scan_bp.post("/scan")
@role_required(*STAFF)
def scan():
    body = request.get_json(silent=True) or {}
    code = str(body.get("qr", ""))
    if not code.startswith("ATT:"):
        return fail("Invalid card", 400)
    now = datetime.now(PKT)
    try:
        at = datetime.fromisoformat(body["scanned_at"].replace("Z", "+00:00")).astimezone(PKT)
    except (KeyError, ValueError, AttributeError):
        at = now
    if at > now + timedelta(minutes=5) or at < now - timedelta(days=7):
        return fail("Scan ka date/time ghalat hai", 400)

    school_id = g.school["_id"]
    # assume: student doc mein qr_token "ATT:" ke baghair save hai
    st = db.school_users.find_one({"qr_token": code[4:], "role": "student"})
    if not st:
        return fail("Invalid card", 404)
    if st["school_id"] != school_id or (g.user["role"] == "receptionist" and st.get("campus") != g.user.get("campus")):
        return fail("Yeh student yahan ka nahi", 403)
    if st.get("status") != "approved":
        return fail("Student approved nahi", 403)
    reason = closed_reason(school_id, st.get("campus"), at.date())
    if reason:
        return fail(reason, 409)

    key = {"school_id": school_id, "student_id": st["_id"], "date": at.date().isoformat()}
    status = status_for(at)
    data = {"campus": st.get("campus"), "status": status, "method": "scan",
            "check_in_time": at.strftime("%H:%M:%S"), "marked_by": g.user["_id"]}
    try:
        db.school_attendance.insert_one({**key, **data})
    except DuplicateKeyError:
        # sirf khud wala absent ya leave badal sakta hai
        res = db.school_attendance.update_one(
            {**key, "$or": [{"method": "auto"}, {"status": "leave"}]}, {"$set": data})
        if not res.modified_count:
            return fail("Attendance pehle se lagi hui hai", 409)
    return ok({"name": st.get("name"), "status": status, "time": data["check_in_time"]})


@attendance_scan_bp.post("/manual")
@role_required(*STAFF)
def manual():
    body = request.get_json(silent=True) or {}
    status, sid = body.get("status"), body.get("student_id", "")
    if status not in ("present", "late", "absent", "leave") or not ObjectId.is_valid(sid):
        return fail("student_id ya status ghalat hai", 400)
    query = {"_id": ObjectId(sid), "school_id": g.school["_id"], "role": "student"}
    if g.user["role"] == "receptionist":
        query["campus"] = g.user.get("campus")
    st = db.school_users.find_one(query)
    if not st:
        return fail("Student record nahi mila", 404)
    today = datetime.now(PKT).date().isoformat()
    day = str(body.get("date") or today)
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return fail("date YYYY-MM-DD honi chahiye", 400)
    if day > today:
        return fail("Aage ki date nahi lag sakti", 400)
    db.school_attendance.update_one(
        {"school_id": g.school["_id"], "student_id": st["_id"], "date": day},
        {"$set": {"campus": st.get("campus"), "status": status, "method": "manual",
                  "marked_by": g.user["_id"], "updated_at": datetime.now(PKT)}},
        upsert=True)
    return ok({"status": status})


@attendance_scan_bp.put("/weekly-off")
@role_required(*STAFF)
def weekly_off():
    body = request.get_json(silent=True) or {}
    campus, days = campus_of(body.get("campus")), body.get("weekly_off")
    if not campus or days not in ([6], [5, 6]):   # 5 = Saturday, 6 = Sunday
        return fail("Campus aur weekly off zaroori hain", 400)
    change = {"weekly_off": days, "by": g.user["_id"], "at": datetime.now(PKT)}
    db.school_attendance_settings.update_one(
        {"school_id": g.school["_id"], "campus": campus},
        {"$set": {"weekly_off": days}, "$push": {"history": change}}, upsert=True)
    return ok({"weekly_off": days})


@attendance_scan_bp.post("/holidays")
@role_required(*STAFF)
def holiday():
    body = request.get_json(silent=True) or {}
    campus, day = campus_of(body.get("campus")), str(body.get("date", ""))
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        return fail("date YYYY-MM-DD honi chahiye", 400)
    if not campus:
        return fail("Campus zaroori hai", 400)
    key = {"school_id": g.school["_id"], "campus": campus, "date": day}
    db.school_holidays.update_one(key, {"$set": {"name": body.get("name", ""), "by": g.user["_id"]}}, upsert=True)
    # us din ke khud wale absent hata do
    db.school_attendance.delete_many({**key, "method": "auto"})
    return ok({"date": day})


@attendance_scan_bp.get("/summary")
@role_required(*STAFF)
def summary():
    mark_absent_due()
    q = {"school_id": g.school["_id"]}
    campus = campus_of(request.args.get("campus"))
    if campus:
        q["campus"] = campus
    day = request.args.get("date") or datetime.now(PKT).date().isoformat()
    counts = {s: db.school_attendance.count_documents({**q, "date": day, "status": s})
              for s in ("present", "late", "absent", "leave")}
    counts["total"] = db.school_users.count_documents({**q, "role": "student", "status": "approved"})
    return ok(counts)


@attendance_scan_bp.get("/report")
@role_required(*STAFF)
def report():
    month = request.args.get("month", "")
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        return fail("month YYYY-MM honi chahiye", 400)
    match = {"school_id": g.school["_id"], "date": {"$regex": f"^{month}-"}}
    campus = campus_of(request.args.get("campus"))
    if campus:
        match["campus"] = campus
    rows = db.school_attendance.aggregate([
        {"$match": match},
        {"$group": {"_id": {"student": "$student_id", "status": "$status"}, "n": {"$sum": 1}}}])
    result = {}
    for r in rows:
        result.setdefault(str(r["_id"]["student"]), {})[r["_id"]["status"]] = r["n"]
    return ok(result)
