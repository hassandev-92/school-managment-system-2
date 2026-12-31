from config.database import db

schools = db["schools"]
users = db["school_users"]       # admins and teachers
courses = db["school_courses"]
counters = db["school_counters"]  # roll number serials


attendance = db["school_attendance"]
notifications = db["notifications"]


def create_indexes():
    # One attendance record per student, per course, per day
    attendance.create_index([("course_id", 1), ("student_id", 1), ("date", 1)], unique=True)
    users.create_index("qr_token", unique=True, sparse=True)
    schools.create_index("name_key", unique=True)
    schools.create_index("code", unique=True)
    users.create_index("phone", unique=True)
    # Roll number is unique inside a school (only when it is filled)
    users.create_index([("school_id", 1), ("roll_number", 1)], unique=True,
                       partialFilterExpression={"roll_number": {"$gt": ""}})
    courses.create_index([("school_id", 1), ("course_code", 1)], unique=True)
