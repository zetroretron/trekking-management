from flask import Blueprint, g, request
from backend.routes.auth import role_required
from backend.cache import cache_invalidate_prefix
from backend.models import Booking, Trek, db

staff_bp = Blueprint("staff", __name__, url_prefix="/api/staff")

STAFF_ALLOWED_TREK_STATUSES = {"Open", "Closed", "Completed"}
STAFF_ALLOWED_BOOKING_STATUSES = {"Booked", "Completed", "Cancelled"}


@staff_bp.route("/treks", methods=["GET"])
@role_required("staff")
def assigned_treks():
    treks = (
        Trek.query.filter_by(staff_id=g.current_user.id)
        .order_by(Trek.start_date.asc())
        .all()
    )
    results = []
    for trek in treks:
        item = trek.to_dict()
        item["registered_count"] = Booking.query.filter_by(
            trek_id=trek.id, status="Booked"
        ).count()
        item["completed_count"] = Booking.query.filter_by(
            trek_id=trek.id, status="Completed"
        ).count()
        results.append(item)
    return {"treks": results}, 200


@staff_bp.route("/treks/<int:trek_id>", methods=["PUT"])
@role_required("staff")
def update_assigned_trek(trek_id):
    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404
    if trek.staff_id != g.current_user.id:
        return {"error": "You are not assigned to this trek"}, 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    if "available_slots" in data:
        try:
            slots = int(data["available_slots"])
        except (TypeError, ValueError):
            return {"error": "available_slots must be an integer"}, 400
        if slots < 0:
            return {"error": "available_slots cannot be negative"}, 400
        trek.available_slots = slots

    if "status" in data:
        new_status = data["status"]
        if new_status not in STAFF_ALLOWED_TREK_STATUSES:
            return {"error": "Staff can set status only to Open, Closed, or Completed"}, 400
        trek.status = new_status
        if new_status == "Completed":
            active_bookings = Booking.query.filter_by(trek_id=trek.id, status="Booked").all()
            for booking in active_bookings:
                booking.status = "Completed"

    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Trek updated", "trek": trek.to_dict()}, 200


@staff_bp.route("/treks/<int:trek_id>/participants", methods=["GET"])
@role_required("staff")
def trek_participants(trek_id):
    trek = db.session.get(Trek, trek_id)
    if not trek:
        return {"error": "Trek not found"}, 404
    if trek.staff_id != g.current_user.id:
        return {"error": "You are not assigned to this trek"}, 403

    bookings = (
        Booking.query.filter_by(trek_id=trek.id)
        .order_by(Booking.booking_date.desc())
        .all()
    )
    return {"trek": trek.to_dict(), "participants": [b.to_dict() for b in bookings]}, 200


@staff_bp.route("/bookings/<int:booking_id>", methods=["PUT"])
@role_required("staff")
def update_participant_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking:
        return {"error": "Booking not found"}, 404
    if not booking.trek or booking.trek.staff_id != g.current_user.id:
        return {"error": "You are not assigned to this trek"}, 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("status") not in STAFF_ALLOWED_BOOKING_STATUSES:
        return {"error": "Status must be Booked, Completed, or Cancelled"}, 400

    new_status = data["status"]
    old_status = booking.status
    if old_status in ("Booked", "Completed") and new_status == "Cancelled":
        booking.trek.available_slots += 1
    elif old_status == "Cancelled" and new_status in ("Booked", "Completed"):
        if booking.trek.available_slots <= 0:
            return {"error": "No available slots to re-book"}, 400
        booking.trek.available_slots -= 1

    booking.status = new_status
    db.session.commit()
    cache_invalidate_prefix("treks:")
    return {"message": "Booking updated", "booking": booking.to_dict()}, 200
