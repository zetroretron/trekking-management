import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from flask import Flask, render_template, request
from werkzeug.security import generate_password_hash
from backend.config import Config
from backend.models import User, db
from backend.routes import admin_bp, auth_bp, staff_bp, trekker_bp


def create_app(config_class=Config):
    dist_dir = os.path.join(ROOT_DIR, "frontend", "dist")
    app = Flask(
        __name__,
        template_folder=dist_dir,
        static_folder=os.path.join(dist_dir, "assets"),
        static_url_path="/assets",
    )
    app.config.from_object(config_class)
    db.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(trekker_bp)

    with app.app_context():
        db.create_all()
        admin = User.query.filter_by(role="admin").first()
        if not admin:
            admin = User(
                name="Admin",
                email=app.config.get("ADMIN_EMAIL", "admin@example.com"),
                password_hash=generate_password_hash(
                    app.config.get("ADMIN_PASSWORD", "admin123")
                ),
                role="admin",
            )
            db.session.add(admin)
            db.session.commit()

    @app.route("/")
    def home():
        return render_template("index.html")

    @app.route("/<path:path>")
    def spa_fallback(path):
        if path.startswith("api/") or path.startswith("assets/"):
            return {"error": "Not found"}, 404
        return render_template("index.html")

    @app.route("/api/register", methods=["POST"])
    def register():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Invalid JSON"}, 400

        name = data.get("name")
        email = data.get("email")
        password = data.get("password")
        phone = data.get("phone", "")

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
            role="trekker",
            phone=phone.strip() if isinstance(phone, str) else "",
        )
        db.session.add(user)
        db.session.commit()
        return {"message": "User registered successfully"}, 201

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
