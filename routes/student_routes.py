from flask import Blueprint

from controllers import student_controller as s
from middleware.school_auth import role_required

student_bp = Blueprint("students", __name__, url_prefix="/api")

# Public
student_bp.add_url_rule("/auth/register-student", view_func=s.register_student, methods=["POST"])

# Admin only
for path, view, method in [
    ("/students", s.list_students, "GET"),
    ("/students", s.add_student, "POST"),
    ("/students/import", s.import_students, "POST"),
    ("/students/<student_id>", s.get_student, "GET"),
    ("/students/<student_id>", s.update_student, "PUT"),
    ("/students/<student_id>", s.delete_student, "DELETE"),
    ("/students/<student_id>/card", s.student_card, "GET"),
    ("/students/<student_id>/approve", s.approve_student, "PUT"),
    ("/students/<student_id>/reject", s.reject_student, "PUT"),
]:
    student_bp.add_url_rule(path, endpoint=view.__name__,
                            view_func=role_required("admin")(view), methods=[method])
