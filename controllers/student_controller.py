import csv
import io
from datetime import datetime, timezone

from flask import g, request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from controllers.attendance_controller import card_data
from models.common import body, clean_phone, fail, ok, page_args, public, search_filter, text, to_id
from models.school import counters, schools, users
from models.student import validate_student

CSV_REQUIRED = ["name", "phone", "password", "class_name", "section", "campus"]
CSV_MAX_ROWS = 500


def _find(student_id):
    return users.find_one({"_id": to_id(student_id), "role": "student", "school_id": g.school["_id"]})


def _next_roll(school_id, section, class_name):
    """year-SectionClass-serial, e.g. 2026-A9-001. A serial is never reused."""
    prefix = f"{datetime.now(timezone.utc).year}-{section}{class_name}".upper().replace(" ", "")
    while True:
        counter = counters.find_one_and_update(
            {"_id": f"{school_id}:{prefix}"}, {"$inc": {"last": 1}},
            upsert=True, return_document=ReturnDocument.AFTER)
        roll = f"{prefix}-{counter['last']:03d}"
        # Skip a number that was already given by hand
        if not users.find_one({"school_id": school_id, "roll_number": roll}):
            return roll


def _create(school, data, status):
    """Returns (student, error_message, status_code, errors)."""
    approved = status == "approved"
    clean, errors = validate_student(data, school["campuses"], require_section=approved)
    if errors:
        return None, "Validation failed", 400, errors
    if users.find_one({"phone": clean["phone"]}):
        return None, "This phone number is already registered", 409, None
    # A pending student gets the roll number on approval
    clean["roll_number"] = _next_roll(school["_id"], clean["section"], clean["class_name"]) if approved else ""
    clean.update(role="student", status=status, school_id=school["_id"],
                 created_at=datetime.now(timezone.utc).isoformat())
    try:
        users.insert_one(clean)
    except DuplicateKeyError:
        return None, "Phone number or roll number is already registered", 409, None
    return clean, "", 201, None


def _save_one(school, status):
    student, message, code, errors = _create(school, body(), status)
    if not student:
        return fail(message, code, errors)
    return ok(public(student), "Student saved", 201)


def register_student():
    """Public: a student sends a request to the school."""
    school = schools.find_one({"name_key": text(body(), "school_name").lower()})
    if not school:
        return fail("School not found. Its admin must register first", 404)
    return _save_one(school, "pending")


def add_student():
    return _save_one(g.school, "approved")


def import_students():
    """Admin uploads a CSV file (form-data key: file)."""
    file = request.files.get("file")
    if not file:
        return fail("Upload a CSV file with the key 'file'")
    try:
        content = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return fail("Save the file as CSV UTF-8")

    reader = csv.DictReader(io.StringIO(content))
    reader.fieldnames = [str(n).strip().lower() for n in (reader.fieldnames or [])]
    missing = [c for c in CSV_REQUIRED if c not in reader.fieldnames]
    if missing:
        return fail("Missing columns: " + ", ".join(missing))
    rows = list(reader)
    if len(rows) > CSV_MAX_ROWS:
        return fail(f"Upload at most {CSV_MAX_ROWS} students at a time")

    added, failed = 0, []
    for number, row in enumerate(rows, start=2):  # row 1 is the header
        phone = clean_phone(row.get("phone"))
        if len(phone) == 10 and phone.startswith("3"):
            phone = "0" + phone  # Excel removes the leading zero
        row["phone"] = phone
        student, message, _, errors = _create(g.school, row, "approved")
        if student:
            added += 1
        else:
            failed.append({"row": number, "message": message, "errors": errors or {}})
    return ok({"added": added, "failed": failed}, f"{added} students added")


def list_students():
    query = {"role": "student", "school_id": g.school["_id"],
             **search_filter(["name", "phone", "roll_number"])}
    for field in ("status", "campus", "class_name", "section"):
        if request.args.get(field):
            query[field] = request.args[field]
    page, limit = page_args()
    found = users.find(query).sort("name", 1).skip((page - 1) * limit).limit(limit)
    return ok([public(s) for s in found], total=users.count_documents(query), page=page, limit=limit)


def get_student(student_id):
    student = _find(student_id)
    return ok(public(student)) if student else fail("Student not found", 404)


def student_card(student_id):
    """All data for the student ID card."""
    student = _find(student_id)
    if not student:
        return fail("Student not found", 404)
    if student["status"] != "approved":
        return fail("Card is only available for an approved student", 409)
    return ok(card_data(student, g.school))


def update_student(student_id):
    student = _find(student_id)
    if not student:
        return fail("Student not found", 404)
    approved = student["status"] == "approved"
    clean, errors = validate_student({**student, **body()}, g.school["campuses"],
                                     require_password=False, require_section=approved)
    if errors:
        return fail("Validation failed", errors=errors)
    try:
        users.update_one({"_id": student["_id"]}, {"$set": clean})
    except DuplicateKeyError:
        return fail("Phone number or roll number is already registered", 409)
    return ok(public(_find(student_id)), "Student updated")


def approve_student(student_id):
    student = _find(student_id)
    if not student:
        return fail("Student not found", 404)
    if student["status"] == "approved":
        return fail("Student is already approved", 409)
    section = (text(body(), "section") or student.get("section", "")).upper()
    if not section:
        return fail("section is required")
    roll = _next_roll(g.school["_id"], section, student["class_name"])
    users.update_one({"_id": student["_id"]},
                     {"$set": {"status": "approved", "section": section, "roll_number": roll}})
    return ok(public(_find(student_id)), "Student approved")


def reject_student(student_id):
    student = _find(student_id)
    if not student:
        return fail("Student not found", 404)
    if student["status"] != "pending":
        return fail("Only a pending student can be rejected", 409)
    users.update_one({"_id": student["_id"]}, {"$set": {"status": "rejected"}})
    return ok(public(_find(student_id)), "Student rejected")


def delete_student(student_id):
    student = _find(student_id)
    if not student:
        return fail("Student not found", 404)
    users.delete_one({"_id": student["_id"]})
    return ok(message="Student deleted")
