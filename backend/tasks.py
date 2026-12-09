import csv
import json
import os
import smtplib
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.mime.text import MIMEText
from celery import Celery
from celery.schedules import crontab
from sqlalchemy import func

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.config import Config

celery_app = Celery(
    "trekking_tasks",
    broker=Config.CELERY_BROKER_URL,
    backend=Config.CELERY_RESULT_BACKEND,
)
celery_app.conf.timezone = "UTC"
celery_app.conf.beat_schedule = {
    "daily-trek-reminders": {
        "task": "backend.tasks.send_daily_reminders",
        "schedule": crontab(hour=8, minute=0),
    },
    "monthly-activity-report": {
        "task": "backend.tasks.send_monthly_report",
        "schedule": crontab(day_of_month=1, hour=9, minute=0),
    },
}


def _send_email(to_email, subject, body, html=False):
    if not Config.SMTP_HOST or not to_email:
        return False
    msg = MIMEText(body, "html" if html else "plain")
    msg["Subject"] = subject
    msg["From"] = Config.SMTP_FROM
    msg["To"] = to_email
    try:
        with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=10) as server:
            if Config.SMTP_USER and Config.SMTP_PASSWORD:
                server.starttls()
                server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception:
        return False


def _send_gchat(text):
    if not Config.GCHAT_WEBHOOK_URL:
        return False
    payload = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        Config.GCHAT_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception:
        return False


@celery_app.task(bind=True)
def export_bookings_csv(self, user_id):
    from backend.app import create_app
    from backend.models import Booking

    flask_app = create_app()
    with flask_app.app_context():
        export_dir = os.path.join(flask_app.instance_path, "exports")
        os.makedirs(export_dir, exist_ok=True)
        task_id = self.request.id or "manual"
        filename = f"bookings_{user_id}_{task_id}.csv"
        filepath = os.path.join(export_dir, filename)

        bookings = (
            Booking.query.filter_by(user_id=user_id)
            .order_by(Booking.booking_date.desc())
            .all()
        )
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["User ID", "Trek Name", "Location", "Booking Status", "Dates"])
            for b in bookings:
                dates = (
                    f"{b.trek.start_date.isoformat()} to {b.trek.end_date.isoformat()}"
                    if b.trek
                    else ""
                )
                writer.writerow([
                    b.user_id,
                    b.trek.name if b.trek else "",
                    b.trek.location if b.trek else "",
                    b.status,
                    dates,
                ])
        return filename


@celery_app.task
def send_daily_reminders():
    from backend.app import create_app
    from backend.models import Booking, Trek

    flask_app = create_app()
    with flask_app.app_context():
        today = date.today()
        horizon = today + timedelta(days=2)
        upcoming_treks = Trek.query.filter(
            Trek.status.in_(["Open", "Approved"]),
            Trek.start_date >= today,
            Trek.start_date <= horizon,
        ).all()

        os.makedirs(flask_app.instance_path, exist_ok=True)
        log_path = os.path.join(flask_app.instance_path, "notifications.log")
        matched = 0
        gchat_sent = 0
        email_sent = 0

        with open(log_path, "a", encoding="utf-8") as logf:
            for trek in upcoming_treks:
                bookings = Booking.query.filter_by(trek_id=trek.id, status="Booked").all()
                for b in bookings:
                    if not b.user or b.user.is_blacklisted:
                        continue
                    msg = (
                        f"Reminder for {b.user.name}: Trek '{trek.name}' at {trek.location} "
                        f"starts on {trek.start_date.isoformat()}. "
                        f"Instructions: {trek.instructions or 'Arrive 30 mins early.'}"
                    )
                    matched += 1
                    if _send_gchat(msg):
                        gchat_sent += 1
                    if _send_email(b.user.email, f"Upcoming Trek Reminder: {trek.name}", msg):
                        email_sent += 1
                    logf.write(f"[{datetime.now(timezone.utc).isoformat()}] {msg}\n")
        return {
            "reminders_matched": matched,
            "gchat_sent": gchat_sent,
            "email_sent": email_sent,
            "gchat_configured": bool(Config.GCHAT_WEBHOOK_URL),
            "smtp_configured": bool(Config.SMTP_HOST),
        }


@celery_app.task
def send_booking_notification(user_name, trek_name, location, start_date, end_date, action, user_email=None):
    from backend.app import create_app

    flask_app = create_app()
    label = "Booking Confirmed" if action == "booked" else "Booking Cancelled"
    verb = "booked" if action == "booked" else "cancelled"
    msg = f"{label}: {user_name} {verb} '{trek_name}' at {location} ({start_date} to {end_date})."

    gchat_sent = _send_gchat(msg)
    email_sent = _send_email(user_email, f"{label}: {trek_name}", msg) if user_email else False
    with flask_app.app_context():
        os.makedirs(flask_app.instance_path, exist_ok=True)
        log_path = os.path.join(flask_app.instance_path, "notifications.log")
        with open(log_path, "a", encoding="utf-8") as logf:
            logf.write(f"[{datetime.now(timezone.utc).isoformat()}] {msg}\n")

    return {"message": msg, "gchat_sent": gchat_sent, "email_sent": email_sent}


@celery_app.task
def send_monthly_report(year=None, month=None):
    from backend.app import create_app
    from backend.models import Booking, Trek, User, db

    flask_app = create_app()
    with flask_app.app_context():
        today = date.today()
        if year is None or month is None:
            # Default to previous calendar month when run on the 1st of a month
            first_of_this_month = today.replace(day=1)
            prev_month_end = first_of_this_month - timedelta(days=1)
            year = prev_month_end.year
            month = prev_month_end.month

        period_start = date(year, month, 1)
        if month == 12:
            period_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            period_end = date(year, month + 1, 1) - timedelta(days=1)

        period_start_dt = datetime(period_start.year, period_start.month, period_start.day, tzinfo=timezone.utc)
        period_end_dt = datetime(period_end.year, period_end.month, period_end.day, 23, 59, 59, tzinfo=timezone.utc)

        treks_conducted = Trek.query.filter(
            Trek.status == "Completed",
            Trek.end_date >= period_start,
            Trek.end_date <= period_end,
        ).count()
        users_participated = (
            db.session.query(func.count(func.distinct(Booking.user_id)))
            .filter(
                Booking.status.in_(["Booked", "Completed"]),
                Booking.booking_date >= period_start_dt,
                Booking.booking_date <= period_end_dt,
            )
            .scalar()
            or 0
        )
        popular = (
            db.session.query(Trek.name, Trek.location, func.count(Booking.id).label("cnt"))
            .outerjoin(
                Booking,
                (Booking.trek_id == Trek.id)
                & (Booking.booking_date >= period_start_dt)
                & (Booking.booking_date <= period_end_dt),
            )
            .group_by(Trek.id)
            .order_by(func.count(Booking.id).desc())
            .limit(5)
            .all()
        )

        rows_html = "".join(
            f"<tr><td>{name}</td><td>{loc}</td><td>{cnt}</td></tr>"
            for name, loc, cnt in popular
        )
        html_report = f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title>Monthly Trekking Activity Report ({year}-{month:02d})</title></head>
<body>
  <h2>Monthly Trekking Activity Report ({period_start.isoformat()} to {period_end.isoformat()})</h2>
  <p><strong>Generated:</strong> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</p>
  <ul>
    <li><strong>Number of treks conducted:</strong> {treks_conducted}</li>
    <li><strong>Number of users participated:</strong> {users_participated}</li>
  </ul>
  <h3>Popular Treks</h3>
  <table border="1" cellpadding="6" cellspacing="0">
    <thead><tr><th>Trek Name</th><th>Location</th><th>Bookings in Period</th></tr></thead>
    <tbody>{rows_html or '<tr><td colspan="3">No treks yet</td></tr>'}</tbody>
  </table>
</body>
</html>"""

        reports_dir = os.path.join(flask_app.instance_path, "reports")
        os.makedirs(reports_dir, exist_ok=True)
        filename = f"monthly_report_{year}_{month:02d}.html"
        filepath = os.path.join(reports_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html_report)

        admin = User.query.filter_by(role="admin").first()
        recipient = None
        if admin and admin.email != "admin@example.com":
            recipient = admin.email
        elif Config.ADMIN_EMAIL != "admin@example.com":
            recipient = Config.ADMIN_EMAIL
        elif Config.SMTP_USER:
            recipient = Config.SMTP_USER
        elif admin:
            recipient = admin.email

        email_sent = False
        if recipient:
            email_sent = _send_email(
                recipient,
                f"Monthly Trekking Activity Report ({year}-{month:02d})",
                html_report,
                html=True,
            )

        return {
            "report_file": filename,
            "period": f"{period_start.isoformat()} to {period_end.isoformat()}",
            "treks_conducted": treks_conducted,
            "users_participated": users_participated,
            "email_sent": email_sent,
        }
