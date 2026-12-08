from __future__ import annotations

import csv
import io
import time
from pathlib import Path

import cv2
import numpy as np


def _make_synthetic_face_png_bytes(seed: int = 1) -> bytes:
    """Create a synthetic portrait-like PNG image in memory for testing."""
    rng = np.random.default_rng(seed)
    img = np.full((160, 160, 3), 210, dtype=np.uint8)
    # Face oval
    cv2.ellipse(img, (80, 82), (42, 54), 0, 0, 360, (175, 145, 125), -1)
    # Eyes
    cv2.circle(img, (63, 70), 6, (40, 40, 40), -1)
    cv2.circle(img, (97, 70), 6, (40, 40, 40), -1)
    # Nose & mouth
    cv2.line(img, (80, 74), (80, 94), (120, 95, 80), 2)
    cv2.ellipse(img, (80, 108), (14, 5), 0, 0, 180, (110, 65, 65), 2)
    noise = rng.integers(-5, 6, size=img.shape, dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_registered_person_crud_reveal_and_bulk_import(client, tmp_path):
    # Ensure admin exists (if test runs standalone)
    bs = client.get("/api/v1/auth/bootstrap-status").json()
    if bs["needs_bootstrap"]:
        client.post(
            "/api/v1/auth/bootstrap",
            json={
                "username": "admin.janus",
                "email": "admin@janus.local",
                "full_name": "Chief Administrator",
                "password": "StrongAdminPassword!2026",
            },
        )

    login_res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin.janus", "password": "StrongAdminPassword!2026"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create a registered person
    img_bytes = _make_synthetic_face_png_bytes(10)
    create_res = client.post(
        "/api/v1/persons",
        headers=headers,
        data={
            "national_id": "NID-99887766",
            "first_name": "Karim",
            "family_name": "Benali",
            "father_name": "Ahmed",
            "mother_name": "Fatima",
            "address": "12 Rue de la Paix",
            "date_of_birth": "1988-05-14",
        },
        files={"photo": ("karim.png", io.BytesIO(img_bytes), "image/png")},
    )
    assert create_res.status_code == 201, create_res.text
    person = create_res.json()
    assert person["national_id_masked"] == "********7766"
    assert "national_id" not in person  # Never leaked unmasked!

    # Admin does NOT have reveal_sensitive_identity by default -> 403
    reveal_denied = client.post(
        f"/api/v1/persons/{person['id']}/reveal",
        headers=headers,
        json={"password": "StrongAdminPassword!2026"},
    )
    assert reveal_denied.status_code == 403

    # Bulk CSV import test
    img_dir = tmp_path / "photos"
    img_dir.mkdir()
    (img_dir / "p1.png").write_bytes(_make_synthetic_face_png_bytes(101))
    (img_dir / "p2.png").write_bytes(_make_synthetic_face_png_bytes(102))

    csv_path = tmp_path / "batch.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["national_id", "first_name", "family_name", "image_filename"])
        w.writerow(["NID-11112222", "Leila", "Haddad", "p1.png"])
        w.writerow(["NID-33334444", "Omar", "Ziani", "p2.png"])
        w.writerow(["", "Invalid", "Row", "p1.png"])

    with csv_path.open("rb") as f:
        imp_res = client.post(
            "/api/v1/imports/upload-csv",
            headers=headers,
            data={"images_dir": str(img_dir), "batch_size": "10"},
            files={"file": ("batch.csv", f, "text/csv")},
        )
    assert imp_res.status_code == 200
    job_id = imp_res.json()["id"]

    # Poll briefly for background worker
    for _ in range(30):
        st = client.get(f"/api/v1/imports/{job_id}", headers=headers).json()
        if st["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            break
        time.sleep(0.1)

    assert st["status"] == "COMPLETED"
    assert st["success_count"] == 2
    assert st["failed_count"] == 1

    # Check biometric index status
    idx_st = client.get("/api/v1/biometric-index/status", headers=headers).json()
    assert idx_st["active_persons"] >= 3
    assert idx_st["vectors_in_index"] >= 3
