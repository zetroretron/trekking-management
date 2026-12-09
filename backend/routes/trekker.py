import os
from celery.result import AsyncResult
from flask import Blueprint, current_app, g, request, send_file
from sqlalchemy import or_
from werkzeug.security import generate_password_hash
from backend.routes.auth import role_required
from backend.cache import cache_get, cache_invalidate_prefix, cache_set
from backend.models import Booking, Trek, db
from backend.tasks import celery_app, export_bookings_csv, send_booking_notification

trekker_bp = Blueprint("trekker", __name__, url_prefix="/api/trekker")


@trekker_bp.route("/treks", methods=["GET"])
@role_required("trekker")
def browse_treks():
    difficulty = (request.args.get("difficulty") or "").strip()
    location = (request.args.get("location") or "").strip()
    max_duration = (request.args.get("max_duration") or "").strip()
    q = (request.args.get("q") or "").strip()

    cache_key = f"treks:open:{difficulty}:{location.lower()}:{max_duration}:{q.lower()}"
    cached = cache_get(cache_key)
    if cached is not None:
        return {"treks": cached, "cached": True}, 200

    query = Trek.query.filter(Trek.status == "Open")
    if difficulty:
        query = query.filter(Trek.difficulty == difficulty)
    if location:
        query = query.filter(Trek.location.ilike(f"%{location}%"))
    if max_duration:
        try:
            dur = int(max_duration)
        except ValueError:
            return {"error": "max_duration must be an integer"}, 400
        query = query.filter(Trek.duration <= dur)
    if q:
        pattern = f"%{q}%"
        query = query.filter(or_(Trek.name.ilike(pattern), Trek.location.ilike(pattern)))

    treks = [t.to_dict() for t in query.order_by(Trek.start_date.asc()).all()]
    cache_set(cache_key, treks, ttl=120)
    return {"treks": treks, "cached": False}, 200


@trekker_bp.route("/bookings", methods=["GET"])
@role_required("trekker")
def my_bookings():
    bookings = (
        Booking.query.filter_by(user_id=g.current_user.id)
        .order_by(Booking.booking_date.desc(), Booking.id.desc())
        .all()
    )
    return {"bookings": [b.to_dict() for b in bookings]}, 200


@trekker_bp.route("/bookings", methods=["POST"])
@role_required("trekker")
def book_trek():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    try:
        trek_id = int(data.get("trek_id"))
    except (TypeError, ValueError):
        return {"error": "Valid trek_id is required"}, 400

    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404

    if trek.status != "Open":
        return {"error": "Trek is not open for booking"}, 400

    duplicate = Booking.query.filter_by(
        user_id=g.current_user.id, trek_id=trek.id, status="Booked"
    ).first()
    if duplicate:
        return {"error": "You have already booked this trek"}, 409

    updated_rows = Trek.query.filter(
        Trek.id == trek.id,
        Trek.status == "Open",
        Trek.available_slots > 0,
    ).update({Trek.available_slots: Trek.available_slots - 1}, synchronize_session=False)
    if updated_rows == 0:
        db.session.rollback()
        return {"error": "No available slots left for this trek"}, 400

    booking = Booking(user_id=g.current_user.id, trek_id=trek.id, status="Booked")
    db.session.add(booking)
    db.session.commit()
    cache_invalidate_prefix("treks:")
    if not current_app.config.get("TESTING"):
        send_booking_notification.delay(
            g.current_user.name,
            trek.name,
            trek.location,
            trek.start_date.isoformat(),
            trek.end_date.isoformat(),
            "booked",
            g.current_user.email,
        )
    return {"message": "Trek booked successfully", "booking": booking.to_dict()}, 201


@trekker_bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@role_required("trekker")
def cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.user_id != g.current_user.id:
        return {"error": "Booking not found"}, 404

    if booking.status != "Booked":
        return {"error": "Only active bookings can be cancelled"}, 400

    booking.status = "Cancelled"
    if booking.trek:
        booking.trek.available_slots += 1
    db.session.commit()
    cache_invalidate_prefix("treks:")
    if not current_app.config.get("TESTING") and booking.trek:
        send_booking_notification.delay(
            g.current_user.name,
            booking.trek.name,
            booking.trek.location,
            booking.trek.start_date.isoformat(),
            booking.trek.end_date.isoformat(),
            "cancelled",
            g.current_user.email,
        )
    return {"message": "Booking cancelled", "booking": booking.to_dict()}, 200


@trekker_bp.route("/profile", methods=["GET"])
@role_required("trekker")
def get_profile():
    return {"user": g.current_user.to_dict()}, 200


@trekker_bp.route("/profile", methods=["PUT"])
@role_required("trekker")
def update_profile():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            return {"error": "Name cannot be empty"}, 400
        g.current_user.name = data["name"].strip()

    if "phone" in data:
        if not isinstance(data["phone"], str):
            return {"error": "Phone must be a string"}, 400
        g.current_user.phone = data["phone"].strip()

    if "password" in data and data["password"]:
        if not isinstance(data["password"], str) or len(data["password"]) < 8:
            return {"error": "Password must be at least 8 characters"}, 400
        g.current_user.password_hash = generate_password_hash(data["password"])

    db.session.commit()
    return {"message": "Profile updated", "user": g.current_user.to_dict()}, 200


@trekker_bp.route("/exports", methods=["POST"])
@role_required("trekker")
def trigger_export():
    task = export_bookings_csv.delay(g.current_user.id)
    return {"task_id": task.id, "status": "PENDING"}, 202


@trekker_bp.route("/exports/<task_id>", methods=["GET"])
@role_required("trekker")
def check_export(task_id):
    result = AsyncResult(task_id, app=celery_app)
    response = {"task_id": task_id, "status": result.state}
    if result.successful():
        response["filename"] = result.result
    elif result.failed():
        response["error"] = str(result.result)
    return response, 200


@trekker_bp.route("/exports/<task_id>/download", methods=["GET"])
@role_required("trekker")
def download_export(task_id):
    result = AsyncResult(task_id, app=celery_app)
    if not result.successful():
        return {"error": "Export is not ready yet"}, 400

    filename = result.result
    expected_prefix = f"bookings_{g.current_user.id}_"
    if not isinstance(filename, str) or not filename.startswith(expected_prefix):
        return {"error": "Access denied for this export"}, 403

    export_path = os.path.join(current_app.instance_path, "exports", filename)
    if not os.path.exists(export_path):
        return {"error": "Export file not found"}, 404

    return send_file(export_path, as_attachment=True, download_name=filename)
