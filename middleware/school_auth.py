import os
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import g, request

from models.common import fail, to_id
from models.school import schools, users


def secret():
    key = os.getenv("JWT_SECRET")
    if not key:
        raise RuntimeError("Set JWT_SECRET in your .env file")
    return key


def make_token(user):
    expires = datetime.now(timezone.utc) + timedelta(hours=12)
    return jwt.encode({"sub": str(user["_id"]), "exp": expires}, secret(), algorithm="HS256")


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return fail("Token is required", 401)
            try:
                payload = jwt.decode(header[7:], secret(), algorithms=["HS256"])
            except jwt.PyJWTError:
                return fail("Invalid or expired token", 401)
            user = users.find_one({"_id": to_id(payload.get("sub"))})
            if not user or user["status"] != "approved":
                return fail("Account not available", 401)
            if roles and user["role"] not in roles:
                return fail("You are not allowed to do this", 403)
            g.user = user
            g.school = schools.find_one({"_id": user["school_id"]})
            return view(*args, **kwargs)
        return wrapper
    return decorator
