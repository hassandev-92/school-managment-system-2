from datetime import datetime, timezone

from flask import g, request
from pymongo.errors import DuplicateKeyError

from models.common import body, fail, ok, page_args, public, search_filter, text, to_id
from models.school import courses, schools, users
from models.user import validate_person


def _find(teacher_id):
    return users.find_one({"_id": to_id(teacher_id), "role": "teacher", "school_id": g.school["_id"]})


def _insert(school, status, require_department):
    clean, errors = validate_person(body(), school["campuses"], require_department=require_department)
    if errors:
        return fail("Validation failed", errors=errors)
    if status == "pending":
        clean["department"] = ""  # the admin decides it on approval
    clean.update(role="teacher", status=status, school_id=school["_id"],
                 created_at=datetime.now(timezone.utc).isoformat())
    try:
        users.insert_one(clean)
    except DuplicateKeyError:
        return fail("This phone number is already registered", 409)
    return ok(public(clean), "Teacher saved", 201)


def register_teacher():
    school = schools.find_one({"name_key": text(body(), "school_name").lower()})
    if not school:
        return fail("School not found. Its admin must register first", 404)
    return _insert(school, "pending", False)


def add_teacher():
    return _insert(g.school, "approved", True)


def list_teachers():
    query = {"role": "teacher", "school_id": g.school["_id"],
             **search_filter(["name", "phone", "email", "department"])}
    for field in ("status", "campus"):
        if request.args.get(field):
            query[field] = request.args[field]
    page, limit = page_args()
    found = users.find(query).sort("name", 1).skip((page - 1) * limit).limit(limit)
    return ok([public(t) for t in found], total=users.count_documents(query), page=page, limit=limit)


def get_teacher(teacher_id):
    teacher = _find(teacher_id)
    return ok(public(teacher)) if teacher else fail("Teacher not found", 404)


def update_teacher(teacher_id):
    teacher = _find(teacher_id)
    if not teacher:
        return fail("Teacher not found", 404)
    merged = {**teacher, **body()}
    if "password" not in body():
        merged.pop("password", None)
    clean, errors = validate_person(merged, g.school["campuses"], require_password=False,
                                    require_department=teacher["status"] == "approved")
    if errors:
        return fail("Validation failed", errors=errors)
    if clean["campus"] != teacher["campus"] and courses.count_documents({"teacher_id": teacher["_id"]}):
        return fail("Unassign this teacher's courses before changing campus", 409)
    try:
        users.update_one({"_id": teacher["_id"]}, {"$set": clean})
    except DuplicateKeyError:
        return fail("This phone number is already registered", 409)
    return ok(public(_find(teacher_id)), "Teacher updated")


def approve_teacher(teacher_id):
    teacher = _find(teacher_id)
    if not teacher:
        return fail("Teacher not found", 404)
    department = text(body(), "department")
    if not department:
        return fail("department is required")
    users.update_one({"_id": teacher["_id"]}, {"$set": {"status": "approved", "department": department}})
    return ok(public(_find(teacher_id)), "Teacher approved")


def reject_teacher(teacher_id):
    teacher = _find(teacher_id)
    if not teacher:
        return fail("Teacher not found", 404)
    if teacher["status"] != "pending":
        return fail("Only a pending teacher can be rejected", 409)
    users.update_one({"_id": teacher["_id"]}, {"$set": {"status": "rejected"}})
    return ok(public(_find(teacher_id)), "Teacher rejected")


def delete_teacher(teacher_id):
    teacher = _find(teacher_id)
    if not teacher:
        return fail("Teacher not found", 404)
    courses.update_many({"teacher_id": teacher["_id"]}, {"$set": {"teacher_id": None}})
    users.delete_one({"_id": teacher["_id"]})
    return ok(message="Teacher deleted")


def dashboard():
    school_id = g.school["_id"]
    if g.user["role"] == "teacher":
        mine = courses.find({"teacher_id": g.user["_id"]})
        return ok({"courses": [public(c) for c in mine]})
    teachers = {"role": "teacher", "school_id": school_id}
    return ok({
        "teachers": users.count_documents({**teachers, "status": "approved"}),
        "pending_requests": users.count_documents({**teachers, "status": "pending"}),
        "courses": courses.count_documents({"school_id": school_id}),
        "students": users.count_documents({"role": "student", "school_id": school_id, "status": "approved"}),
        "pending_students": users.count_documents({"role": "student", "school_id": school_id, "status": "pending"}),
        "campuses": len(g.school["campuses"]),
    })
