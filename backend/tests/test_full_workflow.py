from __future__ import annotations

import io
import time

import cv2
import numpy as np


def _make_face_image(seed: int = 42) -> np.ndarray:
    img = np.full((240, 240, 3), 215, dtype=np.uint8)
    cv2.ellipse(img, (120, 120), (55, 72), 0, 0, 360, (180, 150, 130), -1)
    cv2.circle(img, (98, 104), 8, (35, 35, 35), -1)
    cv2.circle(img, (142, 104), 8, (35, 35, 35), -1)
    cv2.line(img, (120, 108), (120, 136), (110, 85, 70), 2)
    cv2.ellipse(img, (120, 154), (18, 7), 0, 0, 180, (100, 60, 60), 2)
    return img


def _make_sample_avi_bytes(tmp_path) -> bytes:
    video_path = tmp_path / "cctv_sample.avi"
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (240, 240))
    frame = _make_face_image(42)
    for _ in range(15):
        writer.write(frame)
    writer.release()
    return video_path.read_bytes()


def test_complete_investigation_workflow(client, tmp_path):
    # 1. Ensure bootstrap & login as admin, then create an Expert account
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
    admin_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin.janus", "password": "StrongAdminPassword!2026"},
    ).json()["access_token"]
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    exp_res = client.post(
        "/api/v1/admin/users",
        headers=admin_h,
        json={
            "username": "expert.sara",
            "email": "sara@janus.local",
            "full_name": "Dr. Sara Amrani",
            "badge_number": "INV-402",
            "department": "Digital Forensics",
            "role": "EXPERT",
            "password": "ExpertPassword!2026",
        },
    )
    assert exp_res.status_code == 201

    # Register a person with the same synthetic face
    ok, png_buf = cv2.imencode(".png", _make_face_image(42))
    assert ok
    client.post(
        "/api/v1/persons",
        headers=admin_h,
        data={
            "national_id": "NID-77889900",
            "first_name": "Tariq",
            "family_name": "Mansour",
        },
        files={"photo": ("tariq.png", io.BytesIO(png_buf.tobytes()), "image/png")},
    )

    # Login as Expert
    exp_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "expert.sara", "password": "ExpertPassword!2026"},
    ).json()["access_token"]
    exp_h = {"Authorization": f"Bearer {exp_tok}"}

    # 2. Create Investigation Case (annual YYYY-NNN number)
    case_res = client.post(
        "/api/v1/cases",
        headers=exp_h,
        json={
            "title": "Entrance Camera Incident",
            "description": "Surveillance clip review at north gate",
            "category": "Surveillance Review",
            "incident_location": "North Gate",
        },
    )
    assert case_res.status_code == 201
    case = case_res.json()
    assert "-" in case["case_number"]

    # 3. Start Work Session
    ws_res = client.post(f"/api/v1/cases/{case['id']}/sessions/start", headers=exp_h)
    assert ws_res.status_code == 200
    session_id = ws_res.json()["session_id"]

    # 4. Upload sample AVI video evidence
    avi_bytes = _make_sample_avi_bytes(tmp_path)
    ev_res = client.post(
        "/api/v1/evidence/upload",
        headers=exp_h,
        data={"case_id": case["id"], "camera_identifier": "CAM-NORTH-01"},
        files={"file": ("cctv_sample.avi", io.BytesIO(avi_bytes), "video/x-msvideo")},
    )
    assert ev_res.status_code == 201, ev_res.text
    ev = ev_res.json()
    assert ev["media_type"] == "VIDEO"
    assert len(ev["sha256_hash"]) == 64

    # Verify SHA-256 integrity
    ver = client.post(f"/api/v1/evidence/{ev['id']}/verify-hash", headers=exp_h).json()
    assert ver["verified"] is True

    # 5. Capture manual snapshot & run interval video analysis
    snap = client.post(
        "/api/v1/video-analysis/manual-snapshot",
        headers=exp_h,
        json={"evidence_id": ev["id"], "timestamp_ms": 100},
    )
    assert snap.status_code == 200
    frame_id = snap.json()["frame_id"]

    # Check extracted frames
    frames = client.get(f"/api/v1/video-analysis/frames?case_id={case['id']}", headers=exp_h).json()
    assert any(f["id"] == frame_id for f in frames)

    # Also upload a still image evidence & enhance it conservatively
    img_ev = client.post(
        "/api/v1/evidence/upload",
        headers=exp_h,
        data={"case_id": case["id"], "source_description": "Still frame capture"},
        files={"file": ("probe.png", io.BytesIO(png_buf.tobytes()), "image/png")},
    ).json()

    enh_res = client.post(
        "/api/v1/enhancement/apply",
        headers=exp_h,
        json={
            "case_id": case["id"],
            "source_type": "EVIDENCE",
            "source_id": img_ev["id"],
            "brightness": 5.0,
            "contrast": 1.1,
            "clahe_clip": 1.5,
            "sharpen_amount": 0.2,
        },
    )
    assert enh_res.status_code == 200
    deriv_id = enh_res.json()["output_derivative_id"]

    # 6. Run Facial Recognition Search on enhanced derivative
    rec_res = client.post(
        "/api/v1/recognition/search",
        headers=exp_h,
        json={
            "case_id": case["id"],
            "source_type": "DERIVATIVE",
            "source_id": deriv_id,
            "threshold": 0.3,
            "top_k": 10,
        },
    )
    assert rec_res.status_code == 201, rec_res.text
    search = rec_res.json()
    assert search["used_enhanced_derivative"] is True
    assert search["outcome"] in {"CANDIDATES_FOUND", "NO_SUPPORTED_MATCH"}

    # 7. Record Expert Review
    cand_id = search["candidates"][0]["id"] if search["candidates"] else None
    rev_res = client.post(
        f"/api/v1/recognition/searches/{search['id']}/review",
        headers=exp_h,
        json={
            "selected_candidate_id": cand_id,
            "decision": "RETAINED" if cand_id else "INCONCLUSIVE",
            "observations": "Synthetic test review completed with documented quality metrics.",
            "image_quality_limitations": "Synthetic test image",
        },
    )
    assert rev_res.status_code == 201

    # 8. End Work Session
    end_ws = client.post(
        f"/api/v1/cases/{case['id']}/sessions/{session_id}/end",
        headers=exp_h,
    )
    assert end_ws.status_code == 200
    assert end_ws.json()["status"] == "CLOSED"

    # 9. Generate PDF Investigation Report
    rpt_res = client.post(
        "/api/v1/reports/generate",
        headers=exp_h,
        json={"report_type": "COMPLETE_INVESTIGATION", "case_id": case["id"]},
    )
    assert rpt_res.status_code == 201
    rpt = rpt_res.json()
    pdf_dl = client.get(f"/api/v1/reports/{rpt['id']}/download", headers=exp_h)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content[:4] == b"%PDF"

    # 10. Check Dashboards & Audit Logs
    exp_dash = client.get("/api/v1/dashboards/expert", headers=exp_h)
    assert exp_dash.status_code == 200
    assert exp_dash.json()["kpis"]["total_assigned_cases"] >= 1

    adm_dash = client.get("/api/v1/dashboards/admin", headers=admin_h)
    assert adm_dash.status_code == 200
    assert adm_dash.json()["kpis"]["total_biometric_searches"] >= 1

    audit = client.get("/api/v1/admin/audit-logs", headers=admin_h)
    assert audit.status_code == 200
    assert audit.json()["total"] >= 5
