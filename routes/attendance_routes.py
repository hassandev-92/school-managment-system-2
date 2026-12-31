from flask import Blueprint, current_app

from controllers import attendance_controller as a
from middleware.school_auth import role_required

attendance_bp = Blueprint("attendance", __name__)

STAFF = ("admin", "receptionist")
for path, view, method, roles in [
    ("/api/students/me/notifications", a.my_notifications, "GET", ("student",)),
    ("/api/students/me/card", a.generate_card, "POST", ("student",)),
    ("/api/students/me/card", a.my_card, "GET", ("student",)),
    ("/api/students/me/card/regenerate", a.regenerate_card, "POST", ("student",)),
    ("/api/students/me/attendance", a.my_attendance, "GET", ("student",)),
    ("/api/attendance", a.day_attendance, "GET", STAFF),
    ("/api/receptionists", a.add_receptionist, "POST", ("admin",)),
]:
    attendance_bp.add_url_rule(path, endpoint=view.__name__,
                               view_func=role_required(*roles)(view), methods=[method])


@attendance_bp.get("/portal")
def portal():
    return current_app.send_static_file("portal.html")