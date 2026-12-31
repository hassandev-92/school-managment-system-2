from flask import Blueprint

from controllers import teacher_controller as t
from middleware.school_auth import role_required

teacher_bp = Blueprint("teachers", __name__, url_prefix="/api")

for path, view, method in [
    ("/teachers", t.list_teachers, "GET"),
    ("/teachers", t.add_teacher, "POST"),
    ("/teachers/<teacher_id>", t.get_teacher, "GET"),
    ("/teachers/<teacher_id>", t.update_teacher, "PUT"),
    ("/teachers/<teacher_id>", t.delete_teacher, "DELETE"),
    ("/teachers/<teacher_id>/approve", t.approve_teacher, "PUT"),
    ("/teachers/<teacher_id>/reject", t.reject_teacher, "PUT"),
]:
    teacher_bp.add_url_rule(path, endpoint=view.__name__,
                            view_func=role_required("admin")(view), methods=[method])

teacher_bp.add_url_rule("/dashboard", view_func=role_required("admin", "teacher")(t.dashboard))
