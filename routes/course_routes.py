from flask import Blueprint

from controllers import course_controller as c
from middleware.school_auth import role_required

course_bp = Blueprint("courses", __name__, url_prefix="/api/courses")

for path, view, method, roles in [
    ("", c.list_courses, "GET", ("admin", "teacher")),
    ("", c.add_course, "POST", ("admin",)),
    ("/<course_id>", c.get_course, "GET", ("admin", "teacher")),
    ("/<course_id>", c.update_course, "PUT", ("admin",)),
    ("/<course_id>", c.delete_course, "DELETE", ("admin",)),
    ("/<course_id>/assign", c.assign_teacher, "PUT", ("admin",)),
    ("/<course_id>/unassign", c.unassign_teacher, "PUT", ("admin",)),
]:
    course_bp.add_url_rule(path, endpoint=view.__name__,
                           view_func=role_required(*roles)(view), methods=[method])
