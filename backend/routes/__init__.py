from backend.routes.auth import auth_bp, role_required
from backend.routes.admin import admin_bp
from backend.routes.staff import staff_bp
from backend.routes.trekker import trekker_bp

__all__ = ["auth_bp", "admin_bp", "staff_bp", "trekker_bp", "role_required"]
