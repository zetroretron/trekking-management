from backend.routes.auth import auth_bp, role_required
from backend.routes.admin import admin_bp
from backend.routes.staff import staff_bp

__all__ = ["auth_bp", "role_required", "admin_bp", "staff_bp"]
