from functools import wraps
from flask import Blueprint, g, request, session
from werkzeug.security import check_password_hash
from backend.models import Notification, User, db

auth_bp = Blueprint("auth", __name__)


def role_required(*allowed_roles):
    """Ensure the requester is logged in, not blacklisted, and has an allowed role."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user_id = session.get("user_id")
            if not user_id:
                return {"error": "Authentication required"}, 401

            user = db.session.get(User, user_id)
            if not user:
                session.clear()
                return {"error": "Authentication required"}, 401

            if user.is_blacklisted:
                session.clear()
                return {"error": "Account is deactivated or blacklisted"}, 403

            if allowed_roles and user.role not in allowed_roles:
                return {"error": "Access denied for your role"}, 403

            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


@auth_bp.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return {"error": "Email and password are required"}, 400

    email = email.strip().lower()
    if not email or not password:
        return {"error": "Email and password are required"}, 400

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return {"error": "Invalid email or password"}, 401

    if user.is_blacklisted:
        return {"error": "Account is deactivated or blacklisted"}, 403

    session.clear()
    session["user_id"] = user.id
    session["role"] = user.role
    return {"message": "Login successful", "user": user.to_dict()}, 200


@auth_bp.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return {"message": "Logged out"}, 200


@auth_bp.route("/api/me", methods=["GET"])
def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return {"error": "Not logged in"}, 401

    user = db.session.get(User, user_id)
    if not user or user.is_blacklisted:
        session.clear()
        return {"error": "Not logged in"}, 401

    return {"user": user.to_dict()}, 200


@auth_bp.route("/api/notifications", methods=["GET"])
@role_required("admin", "staff", "trekker")
def list_notifications():
    items = (
        Notification.query.filter_by(user_id=g.current_user.id, is_read=False)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return {"notifications": [n.to_dict() for n in items]}, 200


@auth_bp.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
@role_required("admin", "staff", "trekker")
def mark_notification_read(notif_id):
    notif = db.session.get(Notification, notif_id)
    if not notif or notif.user_id != g.current_user.id:
        return {"error": "Notification not found"}, 404
    notif.is_read = True
    db.session.commit()
    return {"message": "Notification dismissed"}, 200
