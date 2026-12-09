from datetime import date
from flask import Blueprint, request
from sqlalchemy import func, or_
from werkzeug.security import generate_password_hash
from backend.routes.auth import role_required
from backend.cache import cache_invalidate_prefix
from backend.models import Booking, Notification, Trek, User, db

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

VALID_DIFFICULTIES = {"Easy", "Moderate", "Hard"}
VALID_TREK_STATUSES = {"Pending", "Approved", "Open", "Closed", "Completed"}


def _parse_int(value, field_name, min_val=0):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None, f"{field_name} must be an integer"
    if parsed < min_val:
        return None, f"{field_name} must be at least {min_val}"
    return parsed, None


def _parse_date(value, field_name):
    if not isinstance(value, str):
        return None, f"{field_name} must be YYYY-MM-DD"
    try:
        return date.fromisoformat(value.strip()), None
    except ValueError:
        return None, f"{field_name} must be a valid YYYY-MM-DD date"


def _staff_has_overlap(staff_id, start_date, end_date, exclude_trek_id=None):
    query = Trek.query.filter(
        Trek.staff_id == staff_id,
        Trek.start_date <= end_date,
        Trek.end_date >= start_date,
    )
    if exclude_trek_id is not None:
        query = query.filter(Trek.id != exclude_trek_id)
    return query.first() is not None


@admin_bp.route("/dashboard", methods=["GET"])
@role_required("admin")
def dashboard():
    total_treks = Trek.query.count()
    total_trekkers = User.query.filter_by(role="trekker").count()
    total_staff = User.query.filter_by(role="staff").count()
    total_bookings = Booking.query.count()
    active_bookings = Booking.query.filter_by(status="Booked").count()
    completed_bookings = Booking.query.filter_by(status="Completed").count()
    return {
        "total_treks": total_treks,
        "total_trekkers": total_trekkers,
        "total_staff": total_staff,
        "total_bookings": total_bookings,
        "active_bookings": active_bookings,
        "completed_bookings": completed_bookings,
    }, 200


@admin_bp.route("/treks", methods=["GET"])
@role_required("admin")
def list_treks():
    treks = Trek.query.order_by(Trek.start_date.asc(), Trek.id.desc()).all()
    return {"treks": [t.to_dict() for t in treks]}, 200


@admin_bp.route("/treks", methods=["POST"])
@role_required("admin")
def create_trek():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    name = (data.get("name") or "").strip() if isinstance(data.get("name"), str) else ""
    location = (data.get("location") or "").strip() if isinstance(data.get("location"), str) else ""
    difficulty = data.get("difficulty")
    status = data.get("status", "Pending")
    instructions = data.get("instructions", "")

    if not name or not location:
        return {"error": "Name and location are required"}, 400
    if difficulty not in VALID_DIFFICULTIES:
        return {"error": "Difficulty must be Easy, Moderate, or Hard"}, 400
    if status not in VALID_TREK_STATUSES:
        return {"error": "Invalid trek status"}, 400

    available_slots, err = _parse_int(data.get("available_slots"), "available_slots", min_val=0)
    if err:
        return {"error": err}, 400

    start_date, err = _parse_date(data.get("start_date"), "start_date")
    if err:
        return {"error": err}, 400

    end_date, err = _parse_date(data.get("end_date"), "end_date")
    if err:
        return {"error": err}, 400

    if end_date < start_date:
        return {"error": "end_date cannot be before start_date"}, 400

    duration = (end_date - start_date).days + 1

    staff_id = data.get("staff_id")
    if staff_id in ("", None):
        staff_id = None
    else:
        staff_id, err = _parse_int(staff_id, "staff_id", min_val=1)
        if err:
            return {"error": err}, 400
        staff = db.session.get(User, staff_id)
        if not staff or staff.role != "staff" or staff.is_blacklisted:
            return {"error": "Assigned staff member not found or inactive"}, 400
        if _staff_has_overlap(staff_id, start_date, end_date):
            return {"error": "Staff member is already assigned to another trek on overlapping dates"}, 409

    trek = Trek(
        name=name,
        location=location,
        difficulty=difficulty,
        duration=duration,
        available_slots=available_slots,
        staff_id=staff_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        instructions=instructions.strip() if isinstance(instructions, str) else "",
    )
    db.session.add(trek)
    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Trek created", "trek": trek.to_dict()}, 201


@admin_bp.route("/treks/<int:trek_id>", methods=["PUT"])
@role_required("admin")
def update_trek(trek_id):
    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return {"error": "Name cannot be empty"}, 400
        trek.name = data["name"].strip()

    if "location" in data:
        if not isinstance(data["location"], str) or not data["location"].strip():
            return {"error": "Location cannot be empty"}, 400
        trek.location = data["location"].strip()

    if "difficulty" in data:
        if data["difficulty"] not in VALID_DIFFICULTIES:
            return {"error": "Difficulty must be Easy, Moderate, or Hard"}, 400
        trek.difficulty = data["difficulty"]

    if "status" in data:
        if data["status"] not in VALID_TREK_STATUSES:
            return {"error": "Invalid trek status"}, 400
        trek.status = data["status"]

    if "available_slots" in data:
        slots, err = _parse_int(data["available_slots"], "available_slots", min_val=0)
        if err:
            return {"error": err}, 400
        trek.available_slots = slots

    start_date = trek.start_date
    end_date = trek.end_date
    if "start_date" in data:
        start_date, err = _parse_date(data["start_date"], "start_date")
        if err:
            return {"error": err}, 400
    if "end_date" in data:
        end_date, err = _parse_date(data["end_date"], "end_date")
        if err:
            return {"error": err}, 400
    if end_date < start_date:
        return {"error": "end_date cannot be before start_date"}, 400
    trek.start_date = start_date
    trek.end_date = end_date
    trek.duration = (end_date - start_date).days + 1

    if "instructions" in data and isinstance(data["instructions"], str):
        trek.instructions = data["instructions"].strip()

    if "staff_id" in data:
        if data["staff_id"] in ("", None):
            trek.staff_id = None
        else:
            staff_id, err = _parse_int(data["staff_id"], "staff_id", min_val=1)
            if err:
                return {"error": err}, 400
            staff = db.session.get(User, staff_id)
            if not staff or staff.role != "staff" or staff.is_blacklisted:
                return {"error": "Assigned staff member not found or inactive"}, 400
            if _staff_has_overlap(staff_id, start_date, end_date, exclude_trek_id=trek.id):
                return {"error": "Staff member is already assigned to another trek on overlapping dates"}, 409
            trek.staff_id = staff_id
    elif trek.staff_id and _staff_has_overlap(trek.staff_id, start_date, end_date, exclude_trek_id=trek.id):
        return {"error": "Assigned staff member has another trek on the updated dates"}, 409

    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Trek updated", "trek": trek.to_dict()}, 200


@admin_bp.route("/treks/<int:trek_id>", methods=["DELETE"])
@role_required("admin")
def delete_trek(trek_id):
    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404

    dates = f"{trek.start_date.isoformat()} to {trek.end_date.isoformat()}"
    active_bookings = Booking.query.filter_by(trek_id=trek.id, status="Booked").all()
    notified_users = set()

    for booking in active_bookings:
        if booking.user_id not in notified_users:
            db.session.add(
                Notification(
                    user_id=booking.user_id,
                    message=f"Trek '{trek.name}' ({trek.location}, {dates}) was deleted by Admin. Your booking has been cancelled.",
                )
            )
            notified_users.add(booking.user_id)

    if trek.staff_id:
        db.session.add(
            Notification(
                user_id=trek.staff_id,
                message=f"Assigned trek '{trek.name}' ({trek.location}, {dates}) was deleted by Admin.",
            )
        )

    db.session.delete(trek)
    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Trek deleted"}, 200


@admin_bp.route("/treks/<int:trek_id>/assign", methods=["POST"])
@role_required("admin")
def assign_staff(trek_id):
    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    staff_id, err = _parse_int(data.get("staff_id"), "staff_id", min_val=1)
    if err:
        return {"error": err}, 400

    staff = db.session.get(User, staff_id)
    if not staff or staff.role != "staff" or staff.is_blacklisted:
        return {"error": "Staff member not found or inactive"}, 404

    if _staff_has_overlap(staff.id, trek.start_date, trek.end_date, exclude_trek_id=trek.id):
        return {"error": "Staff member is already assigned to another trek on overlapping dates"}, 409

    trek.staff_id = staff.id
    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Staff assigned", "trek": trek.to_dict()}, 200


@admin_bp.route("/staff", methods=["GET"])
@role_required("admin")
def list_staff():
    staff_members = User.query.filter_by(role="staff").order_by(User.id.desc()).all()
    results = []
    for s in staff_members:
        item = s.to_dict()
        item["assigned_treks_count"] = len(s.assigned_treks)
        results.append(item)
    return {"staff": results}, 200


@admin_bp.route("/staff", methods=["POST"])
@role_required("admin")
def create_staff():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    phone = data.get("phone", "")

    if not all(isinstance(v, str) for v in (name, email, password)):
        return {"error": "Name, email, and password are required"}, 400

    name = name.strip()
    email = email.strip().lower()
    if not name or not email or len(password) < 8:
        return {"error": "Valid name, email, and password (min 8 chars) required"}, 400

    if User.query.filter_by(email=email).first():
        return {"error": "Email already exists"}, 409

    staff = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role="staff",
        phone=phone.strip() if isinstance(phone, str) else "",
    )
    db.session.add(staff)
    db.session.commit()
    return {"message": "Staff created", "staff": staff.to_dict()}, 201


@admin_bp.route("/users", methods=["GET"])
@role_required("admin")
def list_users():
    users = User.query.filter(User.role != "admin").order_by(User.id.desc()).all()
    return {"users": [u.to_dict() for u in users]}, 200


@admin_bp.route("/users/<int:user_id>/blacklist", methods=["PUT"])
@role_required("admin")
def toggle_blacklist(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return {"error": "User not found"}, 404
    if user.role == "admin":
        return {"error": "Cannot blacklist admin"}, 400

    data = request.get_json(silent=True) or {}
    if isinstance(data, dict) and "is_blacklisted" in data:
        user.is_blacklisted = bool(data["is_blacklisted"])
    else:
        user.is_blacklisted = not user.is_blacklisted

    db.session.commit()
    return {"message": "User status updated", "user": user.to_dict()}, 200


@admin_bp.route("/bookings", methods=["GET"])
@role_required("admin")
def list_bookings():
    bookings = Booking.query.order_by(Booking.booking_date.desc(), Booking.id.desc()).all()
    return {"bookings": [b.to_dict() for b in bookings]}, 200


@admin_bp.route("/search", methods=["GET"])
@role_required("admin")
def search_all():
    q = (request.args.get("q") or "").strip()
    if not q:
        return {"users": [], "staff": [], "treks": []}, 200

    pattern = f"%{q}%"
    trekkers = User.query.filter(
        User.role == "trekker",
        or_(User.name.ilike(pattern), User.email.ilike(pattern)),
    ).all()
    staff = User.query.filter(
        User.role == "staff",
        or_(User.name.ilike(pattern), User.email.ilike(pattern)),
    ).all()
    treks = Trek.query.filter(
        or_(
            Trek.name.ilike(pattern),
            Trek.location.ilike(pattern),
            Trek.difficulty.ilike(pattern),
        )
    ).all()
    return {
        "users": [u.to_dict() for u in trekkers],
        "staff": [s.to_dict() for s in staff],
        "treks": [t.to_dict() for t in treks],
    }, 200


@admin_bp.route("/reports", methods=["GET"])
@role_required("admin")
def trekking_reports():
    status_counts = (
        db.session.query(Trek.status, func.count(Trek.id)).group_by(Trek.status).all()
    )
    popular_treks = (
        db.session.query(Trek.name, Trek.location, func.count(Booking.id).label("bookings"))
        .outerjoin(Booking, Booking.trek_id == Trek.id)
        .group_by(Trek.id)
        .order_by(func.count(Booking.id).desc())
        .limit(10)
        .all()
    )
    return {
        "treks_by_status": {status: count for status, count in status_counts},
        "popular_treks": [
            {"name": name, "location": loc, "bookings": count}
            for name, loc, count in popular_treks
        ],
    }, 200
