from flask import Blueprint, request, session
from models import db, User
from werkzeug.security import check_password_hash
from functools import wraps
from flask import g

auth_bp = Blueprint("auth", __name__)

@auth_bp.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    email = data.get("email")
    password = data.get("password")

    if not all(isinstance(value, str) for value in (email, password)):
        return {"error": "Required fields missing or invalid"}, 400

    email = email.strip().lower()

    if not email or not password:
        return {"error": "Required fields missing"}, 400

    user = User.query.filter_by(email=email).first()

    if not user or not check_password_hash(user.password_hash, password):
        return {"error": "Invalid email or password"}, 401

    if user.is_blacklisted:
        return {"error": "Account is blacklisted"}, 403
        
    session.clear()
    session["user_id"] = user.id

    return {
        "message": "Login successful",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role
        }
    }, 200



@auth_bp.route("/api/logout", methods=["POST"])

def logout():
    session.clear()
    return {"message": "Logout successful"}, 200


@auth_bp.route("/api/me", methods=["GET"])
def me():
    user_id = session.get("user_id")
    if not user_id:
        session.clear()
        return {"error": "Not authenticated"}, 401

    user = db.session.get(User, user_id)

    if not user:
        session.clear()
        return {"error": "Not authenticated"}, 401

    if user.is_blacklisted:
        session.clear()
        return {"error": "Account is blacklisted"}, 403

    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role
        }
    }, 200


def role_required(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):

            user_id = session.get("user_id")

            if user_id is None:
                return {"error": "Login required"}, 401

            user = db.session.get(User, user_id)

            if not user:
                session.clear()
                return {"error": "User not found"}, 401

            if user.is_blacklisted:
                session.clear()
                return {"error": "Account blacklisted"}, 403

            if user.role not in allowed_roles:
                return {"error": "Permission denied"}, 403

            g.current_user = user

            return fn(*args, **kwargs)

        return wrapper
    return decorator
