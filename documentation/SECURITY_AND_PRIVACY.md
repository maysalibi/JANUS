# JANUS — Security, Privacy & Evidence Governance

## 1. Authentication & Session Security
- **Password Hashing:** Argon2id (`argon2-cffi`, `time_cost=3`, `memory_cost=65536`, `parallelism=2`). Plaintext passwords are never stored or logged, and `password_hash` is never serialized to the frontend.
- **Account Lockout:** Repeated failed logins (`MAX_FAILED_LOGIN_ATTEMPTS=5`) lock the account for `LOCKOUT_MINUTES=15` and generate `LOGIN_FAILED` / `LOGIN_BLOCKED_LOCKED` audit events.
- **Session Management:** Signed JWT tokens backed by server-side `user_sessions` (`token_jti`, `expires_at`, `revoked_at`). Logout immediately revokes the session.

## 2. Role-Based Access Control (RBAC) & Least Privilege
- **Roles:** `ADMIN` and `EXPERT`, with granular permission codes (`reveal_sensitive_identity`, `manage_experts`, `manage_persons`, `bulk_import`, `manage_cases`, `manage_evidence`, `run_recognition`, `export_reports`, `view_audit_logs`, `manage_config`).
- **Protected Identity Access:** Administrators do **not** automatically receive `reveal_sensitive_identity`. National IDs are masked (`********1234`) by default. Revealing protected fields (`POST /api/v1/persons/{id}/reveal`) requires both the `reveal_sensitive_identity` permission and backend password re-verification, and is recorded in `audit_logs`.

## 3. Encryption at Rest & Key Management
- Sensitive identity fields (`national_id`, `father_name`, `mother_name`, `address`) and registered-person photographs are encrypted at rest using Fernet (AES-128-CBC + HMAC-SHA256).
- Exact national ID search uses a keyed HMAC-SHA256 (`national_id_hash`) without storing plaintext.
- Local keys are generated once under `storage/.keys/` (excluded from version control) or supplied via `JANUS_JWT_SECRET_KEY`, `JANUS_ENCRYPTION_KEY`, and `JANUS_HMAC_KEY`.

## 4. Evidence Integrity & Immutability
- Original evidence files are validated by media decoding (never by extension alone), hashed with SHA-256, and stored immutably in `storage/evidence/`.
- Extracted frames, face crops, and conservative enhancements are stored separately in `storage/derivatives/` with parent-child provenance and SHA-256 hashes.

## 5. Electron Desktop Hardening
- `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, `webSecurity: true`.
- Renderer communicates with Electron only through an explicit preload allowlist (`window.janusAPI`).
