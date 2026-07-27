"""Auth flow tests: login, me, refresh rotation, logout."""


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_login_success_and_me(client, admin_token):
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "admin@dlpsystem.com"
    assert body["role"]["name"] == "admin"
    assert body["is_superuser"] is True


def test_login_wrong_password(client):
    r = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@dlpsystem.com", "password": "nope"},
    )
    assert r.status_code == 401


def test_me_requires_auth(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_refresh_rotates_and_old_token_revoked(client):
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@dlpsystem.com", "password": "AdminPass123!"},
    ).json()
    old_refresh = login["refresh_token"]

    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert r1.status_code == 200
    assert r1.json()["access_token"]

    # Old refresh token was rotated (revoked) and can no longer be used.
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert r2.status_code == 401


def test_logout_revokes_refresh(client):
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@dlpsystem.com", "password": "AdminPass123!"},
    ).json()
    refresh = login["refresh_token"]
    assert client.post("/api/v1/auth/logout", json={"refresh_token": refresh}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh}).status_code == 401
