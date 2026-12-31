import hmac
import os

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, request
from flask_cors import CORS

from controllers.student_controller import register_student
from models.school import create_indexes, users
from routes.attendance_link_routes import attendance_link_bp
from routes.attendance_routes import attendance_bp
from routes.attendance_scan_routes import (
    attendance_scan_bp,
    ensure_indexes,
    mark_absent_due,
)
from routes.auth_routes import auth_bp
from routes.course_routes import course_bp
from routes.student_routes import student_bp
from routes.teacher_routes import teacher_bp

app = Flask(__name__)

origins = os.getenv("CORS_ORIGINS", "http://localhost:5000,http://localhost:5173")
CORS(app, origins=[o.strip().rstrip("/") for o in origins.split(",") if o.strip()])

ADMIN_CODE = os.getenv("ADMIN_SETUP_KEY", "").strip()


@app.before_request
def check_admin_code():
    if request.method != "POST":
        return None
    data = request.get_json(silent=True) or {}
    path = request.path.rstrip("/")

    if path == "/api/auth/login":
        user = users.find_one({"phone": str(data.get("phone", "")).strip()})
        if not user or user.get("role") != "admin":
            return None
    elif path != "/api/auth/register-admin":
        return None

    given = str(data.get("admin_code", "")).strip()
    if not ADMIN_CODE or not hmac.compare_digest(given.encode(), ADMIN_CODE.encode()):
        return {"success": False, "message": "Invalid admin code"}, 403
    return None


create_indexes()
ensure_indexes()

app.register_blueprint(auth_bp)
app.register_blueprint(teacher_bp)
app.register_blueprint(course_bp)
app.register_blueprint(student_bp)
app.register_blueprint(attendance_scan_bp)
app.register_blueprint(attendance_bp)
app.register_blueprint(attendance_link_bp)

# Public: a student sends a registration request (no token)
app.add_url_rule(
    "/api/students/register",
    endpoint="public_student_register",
    view_func=register_student,
    methods=["POST"],
)


@app.get("/")
def home():
    return {"success": True, "message": "Backend is running", "admin_check": True}


app.cli.command("mark-absent")(mark_absent_due)

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=5000)
