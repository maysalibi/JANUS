# JANUS — System Architecture & Implementation Plan

**Full Name:** Advanced Facial Recognition & Digital Investigation Management System  
**Tagline:** TWO PERSPECTIVES. ONE ANALYTICAL SYSTEM.  
**Platform:** Windows-first Desktop Application (Electron + React + TypeScript + FastAPI + Python)

---

## 1. High-Level Architecture

JANUS is structured into five cleanly separated layers:

1. **Desktop Shell (`desktop/electron/`):**
   - Electron main process with `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`.
   - Strict preload IPC bridge (`preload/index.ts`) exposing only allowlisted operations (file dialogs, window controls, backend health, local print/PDF save).
   - Automatic backend lifecycle orchestration on startup/shutdown in packaged mode so users do not need multiple terminals.

2. **Desktop Presentation (`desktop/frontend/`):**
   - React 18 + TypeScript + Vite + Tailwind CSS.
   - TanStack Query for server state, React Hook Form + Zod for validated forms, Recharts for real-data analytics, Lucide React for icons.
   - Institutional dark theme (`#080B10` main background, `#111923` panels, `#54B6D0` ice-blue accent) with `Inter`, `IBM Plex Mono`, and `JetBrains Mono` typography.
   - i18n architecture supporting English (`en`), French (`fr`), and Arabic (`ar` with automatic `dir="rtl"` layout switching).

3. **Application & Security Backend (`backend/app/`):**
   - FastAPI + Pydantic v2 + SQLAlchemy 2.x + Alembic migrations.
   - Authentication via Argon2id (`argon2-cffi`) + signed HTTP-only/bearer session tokens with server-side `user_sessions` tracking, expiration, and login-attempt monitoring.
   - Role-Based Access Control (RBAC) for `ADMIN` and `EXPERT` plus explicit permission flags (`reveal_sensitive_identity`, `manage_experts`, `bulk_import`, `export_reports`, etc.).
   - Password re-verification gate before revealing masked national IDs or protected identity fields.
   - Encryption at rest (AES-256-GCM / Fernet via `cryptography`) for sensitive identity fields and stored biometric/evidence files, with configurable key management.
   - Append-only `audit_logs` for all sensitive operations.

4. **Computer Vision & Biometric Pipeline (`backend/app/computer_vision/`, `video_processing/`, `facial_recognition/`, `vector_search/`):**
   - **Video Processing:** OpenCV + FFmpeg (`imageio-ffmpeg` or system `ffmpeg`) for metadata inspection, frame extraction (interval, time-range, manual snapshot, scene-change), and immutable original preservation.
   - **Face Detection & Tracking:** OpenCV DNN / YuNet / Haar-cascade fallback or ONNX face detector, plus IoU/centroid-based multi-frame face tracking.
   - **Image Quality & Enhancement:** Blur (Laplacian variance), brightness, contrast, noise estimation, resolution, face size; conservative non-generative enhancements (brightness/contrast/CLAHE, NLM denoising, unsharp mask, alignment).
   - **Facial Recognition & Vector Search:** ONNX Runtime ArcFace/SFace-compatible embedding pipeline (CPU + optional CUDA) + FAISS (`IndexFlatIP` / `IndexIVFFlat` with ID mapping and versioned persistence, with pure-NumPy exact cosine fallback if FAISS is unavailable). Supports incremental additions, soft-delete filtering, and full rebuilds.

5. **Background Job & Storage Layer (`backend/app/workers/`, `storage/`):**
   - Persistent `background_jobs` / domain job tables (`import_jobs`, `video_processing_jobs`, `image_enhancement_jobs`) with bounded concurrency, batching, checkpointing, cancellation, and error isolation.
   - Controlled filesystem storage (`storage/evidence/`, `storage/derivatives/`, `storage/registered_person_images/`, `storage/reports/`, `storage/temporary/`, `storage/indexes/`) with SHA-256 integrity hashing.

---

## 2. Central Investigation Workflow (End-to-End Traceability)

1. **Case Creation:** Expert or Admin creates an `InvestigationCase` -> backend transactionally assigns `YYYY-NNN` via `case_sequences`.
2. **Work Session Start:** Opening a case creates a `CaseWorkSession` (UTC start/end, duplicate active-session prevention, crash recovery).
3. **Evidence Intake:** Investigator uploads video/image -> validated by magic bytes/codec/dimensions, hashed (SHA-256), stored immutably in `storage/evidence/`.
4. **Video Analysis:** Background worker extracts frames (`ExtractedFrame`) with exact timestamp, frame number, and extraction config, then runs face detection (`FaceDetection`), tracking (`FaceTrack`), and creates `FacialObservation` crops.
5. **Quality & Enhancement:** Investigator selects observations -> runs quality assessment and optional conservative enhancement (`ImageEnhancementJob` -> `EvidenceDerivative` with parent hash and parameters).
6. **Facial Recognition Search:** Investigator submits an observation or derivative -> embedding generated -> vector index searched -> top-10 `RecognitionCandidate` records stored with similarity scores, model version, and threshold.
7. **Comparison & Expert Review:** Investigator compares source/enhanced/candidate images side-by-side and records an immutable `ExpertReview` decision (`EXPERT_CONFIRMED_ASSOCIATION`, `NO_SUPPORTED_MATCH`, `INCONCLUSIVE`, etc.).
8. **Reporting & Audit:** Investigator generates an A4 PDF report (`GeneratedReport`) with full provenance, hashes, model metadata, limitations, and signature blocks. Every step is logged in `case_activity_events` and `audit_logs`.
