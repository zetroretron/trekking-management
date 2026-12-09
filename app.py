from flask import Flask, request, session
from config import Config
from models import db, User, Trek, Booking
from werkzeug.security import generate_password_hash, check_password_hash
from auth import auth_bp, role_required

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
app.register_blueprint(auth_bp)

with app.app_context():
    db.create_all()
    admin = User.query.filter_by(role="admin").first()
    if not admin:
        admin = User(
            name="Admin",
            email="admin@example.com",
            password_hash=generate_password_hash("admin123"),
            role="admin"
        )
        db.session.add(admin)
        db.session.commit()

@app.route("/")
def home():
    return "Hello World"
    
@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON"}, 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not all(isinstance(value, str) for value in (name, email, password)):
        return {"error": "Required fields missing or invalid"}, 400

    name = name.strip()
    email = email.strip().lower()

    if not name or not email or not password:
        return {"error": "Required fields missing"}, 400
    if len(password) < 8:
        return {"error": "Password too short"}, 400


    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        return {"error": "Email already exists"}, 409

    user = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role="trekker"
    )

    db.session.add(user)
    db.session.commit()

    return {"message": "User registered successfully"}, 201

@app.route("/api/admin-test")
@role_required("admin")
def admin_test():
    return {"message": "Admin access granted"}, 200

if __name__ == "__main__":
    app.run(debug=True)
