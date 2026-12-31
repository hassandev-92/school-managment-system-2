from flask import Blueprint

from controllers import auth_controller as auth
from controllers.teacher_controller import register_teacher
from middleware.school_auth import role_required

auth_bp = Blueprint("auth", __name__, url_prefix="/api")

# Public
auth_bp.add_url_rule("/schools", view_func=auth.list_schools, methods=["GET"])
auth_bp.add_url_rule("/auth/register-admin", view_func=auth.register_admin, methods=["POST"])
auth_bp.add_url_rule("/auth/register", view_func=register_teacher, methods=["POST"])
auth_bp.add_url_rule("/auth/login", view_func=auth.login, methods=["POST"])

# Logged in
for path, view, method in [
    ("/auth/me", auth.me, "GET"),
    ("/auth/profile", auth.update_profile, "PUT"),
    ("/auth/change-password", auth.change_password, "PUT"),
]:
    auth_bp.add_url_rule(path, view_func=role_required()(view), methods=[method])
