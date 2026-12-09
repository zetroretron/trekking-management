from backend.models import db


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="trekker")
    is_blacklisted = db.Column(db.Boolean, nullable=False, default=False)
    phone = db.Column(db.String(20), nullable=True)

    assigned_treks = db.relationship("Trek", backref="staff", lazy=True)
    bookings = db.relationship("Booking", backref="user", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "is_blacklisted": self.is_blacklisted,
            "phone": self.phone or "",
        }
