from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import List

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


def _load_or_create_secret(file_path: Path, generator) -> str:
    """Load a local secret from a protected key file or generate it once."""
    if file_path.exists():
        return file_path.read_text(encoding="utf-8").strip()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    value = generator()
    file_path.write_text(value, encoding="utf-8")
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JANUS_",
        env_file=str(BACKEND_DIR / ".env"),
        extra="ignore",
    )

    APP_NAME: str = "JANUS"
    APP_FULL_NAME: str = "Advanced Facial Recognition & Digital Investigation Management System"
    APP_TAGLINE: str = "TWO PERSPECTIVES. ONE ANALYTICAL SYSTEM."
    APP_VERSION: str = "1.0.0"

    HOST: str = "127.0.0.1"
    PORT: int = 8742
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "app://janus",
    ]

    # Database
    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'storage' / 'janus.db').as_posix()}"

    # Security & Auth
    JWT_SECRET_KEY: str = ""
    ENCRYPTION_KEY: str = ""
    HMAC_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480  # 8 hours
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15

    # Storage Paths
    STORAGE_ROOT: Path = PROJECT_ROOT / "storage"
    EVIDENCE_DIR: Path = PROJECT_ROOT / "storage" / "evidence"
    DERIVATIVES_DIR: Path = PROJECT_ROOT / "storage" / "derivatives"
    PERSON_IMAGES_DIR: Path = PROJECT_ROOT / "storage" / "registered_person_images"
    REPORTS_DIR: Path = PROJECT_ROOT / "storage" / "reports"
    TEMP_DIR: Path = PROJECT_ROOT / "storage" / "temporary"
    INDEXES_DIR: Path = PROJECT_ROOT / "storage" / "indexes"
    BACKUPS_DIR: Path = PROJECT_ROOT / "storage" / "backups"
    MODELS_DIR: Path = PROJECT_ROOT / "models"

    # Processing & Limits
    MAX_EVIDENCE_UPLOAD_MB: int = 2048
    MAX_IMAGE_UPLOAD_MB: int = 50
    IMPORT_DEFAULT_BATCH_SIZE: int = 250
    IMPORT_MAX_WORKERS: int = 4
    VIDEO_MAX_EXTRACTED_FRAMES: int = 600
    DEFAULT_SIMILARITY_THRESHOLD: float = 0.42
    TOP_K_CANDIDATES: int = 10

    def ensure_directories(self) -> None:
        for path in [
            self.STORAGE_ROOT,
            self.EVIDENCE_DIR,
            self.DERIVATIVES_DIR,
            self.PERSON_IMAGES_DIR,
            self.REPORTS_DIR,
            self.TEMP_DIR,
            self.INDEXES_DIR,
            self.BACKUPS_DIR,
            self.MODELS_DIR / "detection",
            self.MODELS_DIR / "recognition",
            self.MODELS_DIR / "model_metadata",
        ]:
            path.mkdir(parents=True, exist_ok=True)

    def resolve_keys(self) -> None:
        keys_dir = self.STORAGE_ROOT / ".keys"
        if not self.JWT_SECRET_KEY:
            self.JWT_SECRET_KEY = _load_or_create_secret(
                keys_dir / "jwt.key", lambda: secrets.token_urlsafe(48)
            )
        if not self.ENCRYPTION_KEY:
            self.ENCRYPTION_KEY = _load_or_create_secret(
                keys_dir / "fernet.key", lambda: Fernet.generate_key().decode("ascii")
            )
        if not self.HMAC_KEY:
            self.HMAC_KEY = _load_or_create_secret(
                keys_dir / "hmac.key", lambda: secrets.token_hex(32)
            )


settings = Settings()
settings.ensure_directories()
settings.resolve_keys()
