from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

from backend.models.user import User
from backend.models.trek import Trek
from backend.models.booking import Booking
from backend.models.notification import Notification

__all__ = ["db", "User", "Trek", "Booking", "Notification"]
