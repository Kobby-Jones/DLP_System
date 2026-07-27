"""User management + RBAC tests."""


def _admin_headers(token):
    return {"Authorization": f"Bearer {token}"}


def _get_role_id(client, token, name):
    roles = client.get("/api/v1/roles", headers=_admin_headers(token)).json()
    return next(r["id"] for r in roles if r["name"] == name)


def test_admin_can_create_and_list_users(client, admin_token):
    staff_role = _get_role_id(client, admin_token, "staff")
    r = client.post(
        "/api/v1/users",
        headers=_admin_headers(admin_token),
        json={
            "email": "jane@dlpsystem.com",
            "full_name": "Jane Staff",
            "password": "StaffPass123!",
            "role_id": staff_role,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "jane@dlpsystem.com"

    listing = client.get("/api/v1/users", headers=_admin_headers(admin_token))
    assert listing.status_code == 200
    assert listing.json()["total"] >= 2


def test_duplicate_email_conflict(client, admin_token):
    staff_role = _get_role_id(client, admin_token, "staff")
    payload = {
        "email": "dup@dlpsystem.com",
        "full_name": "Dup",
        "password": "StaffPass123!",
        "role_id": staff_role,
    }
    assert client.post("/api/v1/users", headers=_admin_headers(admin_token), json=payload).status_code == 201
    assert client.post("/api/v1/users", headers=_admin_headers(admin_token), json=payload).status_code == 409


def test_non_admin_cannot_manage_users(client, admin_token):
    # Create a staff user, log in as them, confirm they are forbidden.
    staff_role = _get_role_id(client, admin_token, "staff")
    client.post(
        "/api/v1/users",
        headers=_admin_headers(admin_token),
        json={
            "email": "lowpriv@dlpsystem.com",
            "full_name": "Low Priv",
            "password": "StaffPass123!",
            "role_id": staff_role,
        },
    )
    token = client.post(
        "/api/v1/auth/login",
        data={"username": "lowpriv@dlpsystem.com", "password": "StaffPass123!"},
    ).json()["access_token"]

    assert client.get("/api/v1/users", headers=_admin_headers(token)).status_code == 403
    # But they can read their own profile.
    assert client.get("/api/v1/auth/me", headers=_admin_headers(token)).status_code == 200
