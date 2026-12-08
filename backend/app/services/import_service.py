from __future__ import annotations

import csv
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import openpyxl
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import compute_sha256_bytes, hmac_lookup_hash, utc_now
from app.database.session import SessionLocal
from app.models.persons import ImportJob, ImportJobRecord, PersonImage, RegisteredPerson
from app.services.person_service import create_registered_person_record, store_person_image_and_embed
from app.vector_search.index_manager import vector_index
from app.computer_vision.face_engine import face_engine

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="janus-import")
_cancel_events: Dict[str, threading.Event] = {}
_lock = threading.Lock()


def _parse_date(val: Any) -> Optional[date]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _stream_csv_rows(csv_path: Path) -> Iterator[Dict[str, Any]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield dict(row)


def _stream_excel_rows(xlsx_path: Path) -> Iterator[Dict[str, Any]]:
    wb = openpyxl.load_workbook(filename=str(xlsx_path), read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    headers = [str(h).strip() if h is not None else "" for h in next(rows_iter, [])]
    for row in rows_iter:
        yield {headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]}
    wb.close()


def _count_source_rows(job_type: str, source_path: Path) -> int:
    if job_type == "CSV":
        with source_path.open("r", encoding="utf-8-sig", newline="") as f:
            return max(0, sum(1 for _ in f) - 1)
    if job_type == "EXCEL":
        wb = openpyxl.load_workbook(filename=str(source_path), read_only=True)
        ws = wb.active
        count = max(0, (ws.max_row or 1) - 1)
        wb.close()
        return count
    if job_type == "DIRECTORY":
        exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
        return sum(1 for p in source_path.iterdir() if p.is_file() and p.suffix.lower() in exts)
    return 0


def start_import_job_async(job_id: str) -> None:
    with _lock:
        _cancel_events[job_id] = threading.Event()
    _executor.submit(_run_import_job, job_id)


def cancel_import_job(job_id: str) -> bool:
    with _lock:
        ev = _cancel_events.get(job_id)
        if ev:
            ev.set()
            return True
    return False


def _run_import_job(job_id: str) -> None:
    db: Session = SessionLocal()
    cancel_ev = _cancel_events.get(job_id) or threading.Event()
    try:
        job = db.query(ImportJob).filter(ImportJob.id == job_id).first()
        if not job:
            return

        source_path = Path(job.source_path)
        config = json.loads(job.mapping_config_json or "{}")
        images_dir = Path(config.get("images_dir") or source_path.parent)
        col_map = config.get("columns", {})
        skip_duplicate_images = bool(config.get("skip_duplicate_images", True))

        job.status = "RUNNING"
        job.started_at = utc_now()
        if job.total_records == 0:
            job.total_records = _count_source_rows(job.job_type, source_path)
        db.commit()

        if job.job_type == "CSV":
            row_iter = _stream_csv_rows(source_path)
        elif job.job_type == "EXCEL":
            row_iter = _stream_excel_rows(source_path)
        elif job.job_type == "DIRECTORY":
            exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
            files = sorted(p for p in source_path.iterdir() if p.is_file() and p.suffix.lower() in exts)
            row_iter = (
                {
                    "national_id": p.stem,
                    "first_name": p.stem,
                    "family_name": "IMPORTED",
                    "image_filename": p.name,
                }
                for p in files
            )
            images_dir = source_path
        else:
            job.status = "FAILED"
            job.error_summary = f"Unsupported import type: {job.job_type}"
            job.completed_at = utc_now()
            db.commit()
            return

        batch_counter = 0
        for idx, row in enumerate(row_iter):
            if idx < job.checkpoint_offset:
                continue

            if cancel_ev.is_set():
                job.status = "CANCELLED"
                job.completed_at = utc_now()
                db.commit()
                return

            nid_key = col_map.get("national_id", "national_id")
            fn_key = col_map.get("first_name", "first_name")
            ln_key = col_map.get("family_name", "family_name")
            img_key = col_map.get("image_filename", "image_filename")

            national_id = str(row.get(nid_key) or "").strip()
            first_name = str(row.get(fn_key) or "").strip()
            family_name = str(row.get(ln_key) or "").strip()
            image_ref = str(row.get(img_key) or "").strip()

            job.processed_records += 1
            job.checkpoint_offset = idx + 1

            if not national_id or not first_name or not family_name:
                job.failed_count += 1
                db.add(
                    ImportJobRecord(
                        import_job_id=job.id,
                        row_index=idx,
                        external_ref=national_id or None,
                        status="FAILED",
                        error_message="Missing required fields (national_id, first_name, family_name)",
                    )
                )
            else:
                img_bytes: Optional[bytes] = None
                img_error: Optional[str] = None
                if image_ref:
                    img_path = Path(image_ref)
                    if not img_path.is_absolute():
                        img_path = images_dir / image_ref
                    if not img_path.exists():
                        img_error = f"Missing image file: {image_ref}"
                    else:
                        img_bytes = img_path.read_bytes()
                        if skip_duplicate_images:
                            img_hash = compute_sha256_bytes(img_bytes)
                            dup_img = (
                                db.query(PersonImage)
                                .filter(PersonImage.sha256_hash == img_hash)
                                .first()
                            )
                            if dup_img:
                                job.skipped_count += 1
                                db.add(
                                    ImportJobRecord(
                                        import_job_id=job.id,
                                        row_index=idx,
                                        external_ref=national_id,
                                        status="SKIPPED",
                                        error_message="Duplicate image SHA-256",
                                    )
                                )
                                batch_counter += 1
                                if batch_counter >= job.batch_size:
                                    db.commit()
                                    batch_counter = 0
                                continue

                if img_error:
                    job.failed_count += 1
                    db.add(
                        ImportJobRecord(
                            import_job_id=job.id,
                            row_index=idx,
                            external_ref=national_id,
                            status="FAILED",
                            error_message=img_error,
                        )
                    )
                else:
                    nid_hash = hmac_lookup_hash(national_id)
                    existing = (
                        db.query(RegisteredPerson)
                        .filter(RegisteredPerson.national_id_hash == nid_hash)
                        .first()
                    )
                    if existing:
                        job.skipped_count += 1
                        db.add(
                            ImportJobRecord(
                                import_job_id=job.id,
                                row_index=idx,
                                external_ref=national_id,
                                person_id=existing.id,
                                status="SKIPPED",
                                error_message="Duplicate national identity number",
                            )
                        )
                    else:
                        try:
                            person = create_registered_person_record(
                                db,
                                national_id=national_id,
                                first_name=first_name,
                                family_name=family_name,
                                father_name=row.get(col_map.get("father_name", "father_name")),
                                mother_name=row.get(col_map.get("mother_name", "mother_name")),
                                address=row.get(col_map.get("address", "address")),
                                date_of_birth=_parse_date(row.get(col_map.get("date_of_birth", "date_of_birth"))),
                                raw_image_bytes=img_bytes,
                                created_by=job.created_by,
                                add_to_index=True,
                            )
                            job.success_count += 1
                            db.add(
                                ImportJobRecord(
                                    import_job_id=job.id,
                                    row_index=idx,
                                    external_ref=national_id,
                                    person_id=person.id,
                                    status="SUCCESS",
                                )
                            )
                        except Exception as exc:
                            job.failed_count += 1
                            db.add(
                                ImportJobRecord(
                                    import_job_id=job.id,
                                    row_index=idx,
                                    external_ref=national_id,
                                    status="FAILED",
                                    error_message=str(exc),
                                )
                            )

            batch_counter += 1
            if batch_counter >= job.batch_size:
                db.commit()
                batch_counter = 0

        job.status = "COMPLETED"
        job.completed_at = utc_now()
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.query(ImportJob).filter(ImportJob.id == job_id).first()
        if job:
            job.status = "FAILED"
            job.error_summary = str(exc)
            job.completed_at = utc_now()
            db.commit()
    finally:
        db.close()


def retry_failed_biometrics(db: Session) -> Dict[str, int]:
    failed_persons = (
        db.query(RegisteredPerson)
        .filter(RegisteredPerson.biometric_status.in_(["PENDING", "FAILED"]))
        .all()
    )
    retried = 0
    succeeded = 0
    for person in failed_persons:
        p_img = (
            db.query(PersonImage)
            .filter(PersonImage.person_id == person.id, PersonImage.is_primary.is_(True))
            .first()
        )
        if not p_img:
            continue
        retried += 1
        try:
            from app.services.person_service import load_person_image_bytes

            raw = load_person_image_bytes(p_img)
            store_person_image_and_embed(
                db, person=person, raw_bytes=raw, created_by=None, add_to_index=True
            )
            succeeded += 1
        except Exception:
            person.biometric_status = "FAILED"
    db.commit()
    info = face_engine.get_model_info()
    vector_index.rebuild_from_db(db, info["model_name"], info["model_version"])
    return {"retried": retried, "succeeded": succeeded}
