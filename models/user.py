from werkzeug.security import generate_password_hash

from models.common import EMAIL_PATTERN, PHONE_PATTERN, clean_phone, text

GENDERS = ["Male", "Female", "Other"]


def validate_person(data, campuses=None, require_password=True, require_department=False):
    """Validate an admin or teacher. campuses=None means the user has no campus (admin)."""
    errors = {}
    fields = ["name", "email", "qualification", "gender", "address", "department", "campus"]
    clean = {f: text(data, f) for f in fields}
    clean["phone"] = clean_phone(data.get("phone"))
    clean["email"] = clean["email"].lower()

    if not clean["name"]:
        errors["name"] = "name is required"
    if not PHONE_PATTERN.match(clean["phone"]):
        errors["phone"] = "Phone must be 10 to 15 digits"
    if clean["email"] and not EMAIL_PATTERN.match(clean["email"]):
        errors["email"] = "Invalid email format"
    if clean["gender"] and clean["gender"] not in GENDERS:
        errors["gender"] = "Gender must be Male, Female or Other"

    if campuses is None:
        for f in ("campus", "department", "qualification"):
            clean.pop(f)
    else:
        if not clean["qualification"]:
            errors["qualification"] = "qualification is required"
        if clean["campus"] not in campuses:
            errors["campus"] = "Choose a campus of this school"
        if require_department and not clean["department"]:
            errors["department"] = "department is required"

    password = str(data.get("password") or "")
    if require_password or password:
        if len(password) < 6:
            errors["password"] = "Password must be at least 6 characters"
        else:
            clean["password_hash"] = generate_password_hash(password)
    return clean, errors
