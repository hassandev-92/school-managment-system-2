from models.common import text
from models.user import validate_person


def validate_student(data, campuses, require_password=True, require_section=False):
    """Validate a student. Returns (clean_data, errors)."""
    # Common fields: name, phone, email (optional), gender, address, password
    clean, errors = validate_person(data, None, require_password=require_password)

    for field in ("campus", "class_name", "section"):
        clean[field] = text(data, field)
    clean["section"] = clean["section"].upper()

    if clean["campus"] not in campuses:
        errors["campus"] = "Choose a campus of this school"
    if not clean["class_name"]:
        errors["class_name"] = "class_name is required"
    if require_section and not clean["section"]:
        errors["section"] = "section is required"  # needed for the roll number
    return clean, errors
