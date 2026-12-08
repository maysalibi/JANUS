# JANUS — Advanced Facial Recognition & Digital Investigation Management System

**Tagline:** TWO PERSPECTIVES. ONE ANALYTICAL SYSTEM.

JANUS is a local-first Windows desktop application for authorized digital investigations involving surveillance footage, image evidence, facial analysis, facial recognition, registered-person record management, investigation case administration, audit logging, and A4 PDF reporting.

---

## Architecture Overview

- **Desktop Shell:** Electron (`desktop/electron/`) with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and strict IPC allowlist.
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + TanStack Query + Recharts (`desktop/frontend/`), with EN / FR / AR (RTL) localization.
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic + Argon2id + Fernet encryption at rest (`backend/app/`).
- **Computer Vision:** OpenCV 4.x (`cv2`) + `imageio-ffmpeg` + ONNX Runtime (`onnxruntime`) + disk-persisted L2-normalized vector search index (`storage/indexes/`).
- **Reporting:** ReportLab A4 PDF generator (`backend/app/reporting/pdf_generator.py`).

---

## Prerequisites (Windows)

- Python 3.11+ (tested on Python 3.13.6)
- Node.js 20+ & npm 10+

---

## Development Setup & Startup

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Run backend tests:
```powershell
.\.venv\Scripts\python -m pytest -v
```

### 2. Frontend Setup
```powershell
cd desktop\frontend
npm install
npm run build
```

### 3. Single-Command Workstation Launch
From the repository root:
```powershell
.\scripts\start_dev.ps1
```
On first launch, JANUS presents the **Initial System Setup** screen to create the first Administrator account.

---

## Model Installation (Production Biometric Weights)

By default, JANUS ships with:
- **Face Detection:** OpenCV Haar Cascade (`haarcascade_frontalface_default.xml`), or ONNX YuNet if `models/detection/yunet.onnx` is present.
- **Face Recognition:** If an ONNX ArcFace/SFace model (`*.onnx`) is placed in `models/recognition/`, JANUS runs ONNX Runtime (`CUDAExecutionProvider` with `CPUExecutionProvider` fallback). If no `.onnx` model is installed, JANUS uses a deterministic 512-d local HOG/spatial descriptor (`janus-local-hog-descriptor`) and explicitly flags this in the UI and PDF reports.

---

## Database & Backups

- Default local database: `storage/janus.db` (SQLite in WAL mode with foreign keys enforced).
- For multi-user deployments, configure `JANUS_DATABASE_URL` to point to PostgreSQL.
- Administrators can create checksummed backups via **System Configuration -> Create Backup Now** (`POST /api/v1/admin/backup`), stored in `storage/backups/`.

---

## Windows Packaging

```powershell
cd desktop\frontend
npm run build
cd ..
npm install
npm run build:win
```
