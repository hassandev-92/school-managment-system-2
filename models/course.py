import re

from models.common import text

CODE_PATTERN = re.compile(r"^[A-Z0-9\-]{2,15}$")


def validate_course(data, campuses):
    errors = {}
    fields = ["course_code", "name", "campus", "department", "class_name", "section", "description"]
    clean = {f: text(data, f) for f in fields}
    clean["course_code"] = clean["course_code"].upper()

    for f in ("course_code", "name", "department"):
        if not clean[f]:
            errors[f] = f"{f} is required"
    if clean["course_code"] and not CODE_PATTERN.match(clean["course_code"]):
        errors["course_code"] = "Use 2 to 15 letters, digits or dashes (e.g. SCI-101)"
    if clean["campus"] not in campuses:
        errors["campus"] = "Choose a campus of this school"

    raw = data.get("credit_hours")
    clean["credit_hours"] = None
    if raw not in (None, ""):
        if str(raw) in ("1", "2", "3", "4", "5", "6"):
            clean["credit_hours"] = int(raw)
        else:
            errors["credit_hours"] = "Credit hours must be 1 to 6"
    return clean, errors
