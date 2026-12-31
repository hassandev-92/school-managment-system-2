from flask import g, request
from pymongo.errors import DuplicateKeyError

from models.common import body, fail, ok, page_args, public, search_filter, to_id
from models.course import validate_course
from models.school import courses, users


def _find(course_id):
    return courses.find_one({"_id": to_id(course_id), "school_id": g.school["_id"]})


def _view(course):
    teacher = users.find_one({"_id": course.get("teacher_id")}) if course.get("teacher_id") else None
    return {**public(course), "teacher_name": teacher["name"] if teacher else ""}


def add_course():
    clean, errors = validate_course(body(), g.school["campuses"])
    if errors:
        return fail("Validation failed", errors=errors)
    clean.update(school_id=g.school["_id"], teacher_id=None)
    try:
        courses.insert_one(clean)
    except DuplicateKeyError:
        return fail("Course code already exists", 409)
    return ok(_view(clean), "Course added", 201)


def list_courses():
    query = {"school_id": g.school["_id"], **search_filter(["course_code", "name", "department"])}
    if g.user["role"] == "teacher":
        query["teacher_id"] = g.user["_id"]
    if request.args.get("campus"):
        query["campus"] = request.args["campus"]
    page, limit = page_args()
    found = courses.find(query).sort("course_code", 1).skip((page - 1) * limit).limit(limit)
    return ok([_view(c) for c in found], total=courses.count_documents(query), page=page, limit=limit)


def get_course(course_id):
    course = _find(course_id)
    if not course or (g.user["role"] == "teacher" and course.get("teacher_id") != g.user["_id"]):
        return fail("Course not found", 404)
    return ok(_view(course))


def update_course(course_id):
    course = _find(course_id)
    if not course:
        return fail("Course not found", 404)
    clean, errors = validate_course({**course, **body()}, g.school["campuses"])
    if errors:
        return fail("Validation failed", errors=errors)
    if course.get("teacher_id") and clean["campus"] != course["campus"]:
        return fail("Unassign the teacher before changing campus", 409)
    try:
        courses.update_one({"_id": course["_id"]}, {"$set": clean})
    except DuplicateKeyError:
        return fail("Course code already exists", 409)
    return ok(_view(_find(course_id)), "Course updated")


def delete_course(course_id):
    course = _find(course_id)
    if not course:
        return fail("Course not found", 404)
    courses.delete_one({"_id": course["_id"]})
    return ok(message="Course deleted")


def assign_teacher(course_id):
    course = _find(course_id)
    teacher = users.find_one({"_id": to_id(body().get("teacher_id")), "role": "teacher",
                              "school_id": g.school["_id"], "status": "approved"})
    if not course or not teacher:
        return fail("Course or approved teacher not found", 404)
    if teacher["campus"] != course["campus"]:
        return fail("Teacher and course must be in the same campus", 409)
    courses.update_one({"_id": course["_id"]}, {"$set": {"teacher_id": teacher["_id"]}})
    return ok(_view(_find(course_id)), "Teacher assigned")


def unassign_teacher(course_id):
    course = _find(course_id)
    if not course:
        return fail("Course not found", 404)
    courses.update_one({"_id": course["_id"]}, {"$set": {"teacher_id": None}})
    return ok(_view(_find(course_id)), "Teacher unassigned")
