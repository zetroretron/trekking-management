from datetime import date, timedelta
import pytest
from backend.app import create_app
from backend.config import Config


@pytest.fixture
def client(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'test.db'}"
        SECRET_KEY = "test-secret"
        ADMIN_EMAIL = "admin@example.com"
        ADMIN_PASSWORD = "admin123"

    app = create_app(TestConfig)
    with app.test_client() as test_client:
        yield test_client, app


def _login(client, email, password):
    return client.post("/api/login", json={"email": email, "password": password})


def test_auth_rbac_and_blacklist(client):
    c, _ = client

    # Unauthenticated access blocked
    assert c.get("/api/admin/dashboard").status_code == 401
    assert c.get("/api/staff/treks").status_code == 401
    assert c.get("/api/trekker/treks").status_code == 401

    # Frontend entry point & built asset load
    home = c.get("/")
    assert home.status_code == 200
    assert b'<div id="app"></div>' in home.data

    # Trekker registration & validation
    assert c.post("/api/register", json={"name": "A", "email": "a@t.com", "password": "short"}).status_code == 400
    r = c.post("/api/register", json={"name": "Alice", "email": "alice@t.com", "password": "password123"})
    assert r.status_code == 201
    assert c.post("/api/register", json={"name": "Alice", "email": "alice@t.com", "password": "password123"}).status_code == 409

    # Trekker cannot access admin or staff routes
    assert _login(c, "alice@t.com", "password123").status_code == 200
    assert c.get("/api/me").get_json()["user"]["role"] == "trekker"
    assert c.get("/api/admin/dashboard").status_code == 403
    assert c.get("/api/staff/treks").status_code == 403

    # Admin seeded programmatically
    assert _login(c, "admin@example.com", "admin123").status_code == 200
    assert c.get("/api/admin/dashboard").status_code == 200

    # Admin blacklists Alice -> Alice cannot log in
    users = c.get("/api/admin/users").get_json()["users"]
    alice_id = next(u["id"] for u in users if u["email"] == "alice@t.com")
    assert c.put(f"/api/admin/users/{alice_id}/blacklist", json={"is_blacklisted": True}).status_code == 200
    assert _login(c, "alice@t.com", "password123").status_code == 403

    # Logout clears session
    assert c.post("/api/logout").status_code == 200
    assert c.get("/api/me").status_code == 401


def test_trek_crud_and_trekker_filters_profile(client):
    c, _ = client
    assert _login(c, "admin@example.com", "admin123").status_code == 200

    start = (date.today() + timedelta(days=2)).isoformat()
    end = (date.today() + timedelta(days=5)).isoformat()

    # Create, update, and delete a trek
    res = c.post("/api/admin/treks", json={
        "name": "Valley of Flowers", "location": "Uttarakhand", "difficulty": "Easy",
        "duration": 4, "available_slots": 8, "start_date": start, "end_date": end, "status": "Open"
    })
    assert res.status_code == 201
    trek_id = res.get_json()["trek"]["id"]

    upd = c.put(f"/api/admin/treks/{trek_id}", json={"available_slots": 10, "difficulty": "Moderate"})
    assert upd.status_code == 200
    assert upd.get_json()["trek"]["available_slots"] == 10

    # Trekker filters & profile update
    assert c.post("/api/register", json={"name": "Neha", "email": "neha@t.com", "password": "password123"}).status_code == 201
    assert _login(c, "neha@t.com", "password123").status_code == 200
    assert len(c.get("/api/trekker/treks?difficulty=Moderate&max_duration=5").get_json()["treks"]) == 1
    assert len(c.get("/api/trekker/treks?difficulty=Hard").get_json()["treks"]) == 0

    prof = c.put("/api/trekker/profile", json={"name": "Neha Sharma", "phone": "9999999999"})
    assert prof.status_code == 200
    assert prof.get_json()["user"]["name"] == "Neha Sharma"

    # Admin deletes trek -> notifies booked trekker and assigned staff
    assert _login(c, "admin@example.com", "admin123").status_code == 200
    s_del = c.post("/api/admin/staff", json={
        "name": "Del Guide", "email": "delg@t.com", "password": "password123"
    }).get_json()["staff"]["id"]
    t_del = c.post("/api/admin/treks", json={
        "name": "Temp Trek", "location": "Goa", "difficulty": "Easy",
        "duration": 2, "available_slots": 4, "start_date": start, "end_date": end,
        "status": "Open", "staff_id": s_del
    }).get_json()["trek"]["id"]

    assert _login(c, "neha@t.com", "password123").status_code == 200
    assert c.post("/api/trekker/bookings", json={"trek_id": t_del}).status_code == 201

    assert _login(c, "admin@example.com", "admin123").status_code == 200
    assert c.delete(f"/api/admin/treks/{t_del}").status_code == 200

    assert _login(c, "neha@t.com", "password123").status_code == 200
    t_notifs = c.get("/api/notifications").get_json()["notifications"]
    assert len(t_notifs) == 1 and "deleted by Admin" in t_notifs[0]["message"]
    assert c.post(f"/api/notifications/{t_notifs[0]['id']}/read").status_code == 200
    assert c.get("/api/notifications").get_json()["notifications"] == []

    assert _login(c, "delg@t.com", "password123").status_code == 200
    s_notifs = c.get("/api/notifications").get_json()["notifications"]
    assert len(s_notifs) == 1 and "Assigned trek 'Temp Trek'" in s_notifs[0]["message"]

    assert _login(c, "admin@example.com", "admin123").status_code == 200
    assert c.delete(f"/api/admin/treks/{trek_id}").status_code == 200
    assert c.get("/api/admin/treks").get_json()["treks"] == []


def test_booking_rules_staff_permissions_and_history(client):
    c, _ = client

    assert _login(c, "admin@example.com", "admin123").status_code == 200
    s1 = c.post("/api/admin/staff", json={
        "name": "Guide One", "email": "s1@t.com", "password": "password123"
    }).get_json()["staff"]["id"]
    s2 = c.post("/api/admin/staff", json={
        "name": "Guide Two", "email": "s2@t.com", "password": "password123"
    }).get_json()["staff"]["id"]

    start = (date.today() + timedelta(days=1)).isoformat()
    end = (date.today() + timedelta(days=3)).isoformat()

    # Invalid trek dates rejected
    assert c.post("/api/admin/treks", json={
        "name": "Bad", "location": "X", "difficulty": "Easy",
        "duration": 2, "available_slots": 1, "start_date": end, "end_date": start
    }).status_code == 400

    trek_id = c.post("/api/admin/treks", json={
        "name": "Kedarkantha", "location": "Uttarakhand", "difficulty": "Moderate",
        "duration": 99, "available_slots": 1, "start_date": start, "end_date": end,
        "status": "Pending", "staff_id": s1, "instructions": "Bring warm layers."
    }).get_json()["trek"]["id"]

    # Duration is auto-calculated from start_date to end_date (inclusive = 3 days)
    all_treks = c.get("/api/admin/treks").get_json()["treks"]
    assert all_treks[0]["duration"] == 3

    # Overlapping trek for the same staff (s1) must be rejected (409)
    overlap = c.post("/api/admin/treks", json={
        "name": "Overlap Trek", "location": "Himachal", "difficulty": "Easy",
        "available_slots": 5, "start_date": start, "end_date": end, "staff_id": s1
    })
    assert overlap.status_code == 409

    assert c.post("/api/register", json={"name": "Bob", "email": "bob@t.com", "password": "password123"}).status_code == 201
    assert c.post("/api/register", json={"name": "Cara", "email": "cara@t.com", "password": "password123"}).status_code == 201

    # Bob cannot book Pending trek
    assert _login(c, "bob@t.com", "password123").status_code == 200
    assert c.post("/api/trekker/bookings", json={"trek_id": trek_id}).status_code == 400

    # Unassigned staff (s2) cannot update trek
    assert _login(c, "s2@t.com", "password123").status_code == 200
    assert c.put(f"/api/staff/treks/{trek_id}", json={"status": "Open"}).status_code == 403

    # Assigned staff (s1) opens trek
    assert _login(c, "s1@t.com", "password123").status_code == 200
    assert c.put(f"/api/staff/treks/{trek_id}", json={"status": "Open"}).status_code == 200

    # Bob books trek; duplicate booking blocked (409)
    assert _login(c, "bob@t.com", "password123").status_code == 200
    b1 = c.post("/api/trekker/bookings", json={"trek_id": trek_id})
    assert b1.status_code == 201
    booking_id = b1.get_json()["booking"]["id"]
    assert c.post("/api/trekker/bookings", json={"trek_id": trek_id}).status_code == 409

    # Cara cannot book when slots == 0
    assert _login(c, "cara@t.com", "password123").status_code == 200
    assert c.post("/api/trekker/bookings", json={"trek_id": trek_id}).status_code == 400

    # Bob cancels -> slot restored -> Cara books
    assert _login(c, "bob@t.com", "password123").status_code == 200
    assert c.post(f"/api/trekker/bookings/{booking_id}/cancel").status_code == 200
    assert _login(c, "cara@t.com", "password123").status_code == 200
    assert c.post("/api/trekker/bookings", json={"trek_id": trek_id}).status_code == 201

    # Staff marks trek Completed -> Cara's booking becomes Completed
    assert _login(c, "s1@t.com", "password123").status_code == 200
    assert c.put(f"/api/staff/treks/{trek_id}", json={"status": "Completed"}).status_code == 200
    parts = c.get(f"/api/staff/treks/{trek_id}/participants").get_json()["participants"]
    assert any(p["user_email"] == "cara@t.com" and p["status"] == "Completed" for p in parts)

    # Admin views all historical bookings & reports
    assert _login(c, "admin@example.com", "admin123").status_code == 200
    all_b = c.get("/api/admin/bookings").get_json()["bookings"]
    assert {b["status"] for b in all_b} == {"Cancelled", "Completed"}
    assert len(c.get("/api/admin/search?q=Kedarkantha").get_json()["treks"]) == 1
    assert "popular_treks" in c.get("/api/admin/reports").get_json()
