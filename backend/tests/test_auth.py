from __future__ import annotations

def test_health_and_bootstrap_and_auth_flow(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["app"] == "JANUS"

    # Bootstrap status should be true initially
    bs = client.get("/api/v1/auth/bootstrap-status")
    assert bs.status_code == 200
    assert bs.json()["needs_bootstrap"] is True

    # Bootstrap initial admin
    create_res = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "username": "admin.janus",
            "email": "admin@janus.local",
            "full_name": "Chief Administrator",
            "password": "StrongAdminPassword!2026",
        },
    )
    assert create_res.status_code == 201
    admin_data = create_res.json()
    assert admin_data["role"] == "ADMIN"
    assert "reveal_sensitive_identity" not in admin_data["permissions"]
    assert "password_hash" not in admin_data

    # Second bootstrap must be rejected
    second = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "username": "admin2",
            "email": "admin2@janus.local",
            "full_name": "Another",
            "password": "StrongAdminPassword!2026",
        },
    )
    assert second.status_code == 409

    # Login with wrong password
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin.janus", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Login with valid password
    good_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin.janus", "password": "StrongAdminPassword!2026"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Me endpoint
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "admin.janus"

    # Password re-verification
    reverify_fail = client.post(
        "/api/v1/auth/reverify",
        json={"password": "WrongPassword"},
        headers=headers,
    )
    assert reverify_fail.status_code == 401

    reverify_ok = client.post(
        "/api/v1/auth/reverify",
        json={"password": "StrongAdminPassword!2026"},
        headers=headers,
    )
    assert reverify_ok.status_code == 200
    assert reverify_ok.json()["verified"] is True

    # Logout revokes session
    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code == 200

    me_after = client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 401
