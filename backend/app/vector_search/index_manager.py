from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.persons import BiometricEmbeddingMetadata, BiometricIndexVersion, RegisteredPerson


class VectorIndexManager:
    """Thread-safe, disk-persisted vector index with incremental updates and rebuilds."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._vectors: Optional[np.ndarray] = None  # shape (N, D) float32 L2-normalized
        self._person_ids: List[str] = []
        self._image_ids: List[str] = []
        self._version_tag: str = "v1"
        self._dim: int = 512
        self._index_dir = settings.INDEXES_DIR
        self._vectors_path = self._index_dir / "active_vectors.npy"
        self._mapping_path = self._index_dir / "active_mapping.json"
        self._load_from_disk()

    def _load_from_disk(self) -> None:
        with self._lock:
            if self._vectors_path.exists() and self._mapping_path.exists():
                try:
                    self._vectors = np.load(str(self._vectors_path), mmap_mode=None)
                    data = json.loads(self._mapping_path.read_text(encoding="utf-8"))
                    self._person_ids = data.get("person_ids", [])
                    self._image_ids = data.get("image_ids", [])
                    self._version_tag = data.get("version_tag", "v1")
                    self._dim = int(data.get("dim", 512))
                    return
                except Exception:
                    pass
            self._vectors = np.zeros((0, self._dim), dtype=np.float32)
            self._person_ids = []
            self._image_ids = []

    def _persist_to_disk(self) -> None:
        self._index_dir.mkdir(parents=True, exist_ok=True)
        if self._vectors is None:
            self._vectors = np.zeros((0, self._dim), dtype=np.float32)
        np.save(str(self._vectors_path), self._vectors)
        self._mapping_path.write_text(
            json.dumps(
                {
                    "version_tag": self._version_tag,
                    "dim": self._dim,
                    "person_ids": self._person_ids,
                    "image_ids": self._image_ids,
                }
            ),
            encoding="utf-8",
        )

    def add_vector(self, person_id: str, person_image_id: str, vector: np.ndarray) -> int:
        with self._lock:
            vec = np.asarray(vector, dtype=np.float32).reshape(1, -1)
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm

            if self._vectors is None or self._vectors.shape[0] == 0:
                self._dim = int(vec.shape[1])
                self._vectors = vec
            else:
                if vec.shape[1] != self._vectors.shape[1]:
                    raise ValueError(
                        f"Embedding dimension mismatch: expected {self._vectors.shape[1]}, got {vec.shape[1]}"
                    )
                self._vectors = np.vstack([self._vectors, vec])

            self._person_ids.append(person_id)
            self._image_ids.append(person_image_id)
            idx_id = len(self._person_ids) - 1
            self._persist_to_disk()
            return idx_id

    def search(
        self,
        query_vector: np.ndarray,
        *,
        top_k: int = 10,
        threshold: float = 0.42,
        allowed_person_ids: Optional[Set[str]] = None,
    ) -> List[Tuple[str, str, float]]:
        """Return up to top_k (person_id, person_image_id, similarity_score) sorted desc."""
        with self._lock:
            if self._vectors is None or self._vectors.shape[0] == 0:
                return []

            q = np.asarray(query_vector, dtype=np.float32).reshape(-1)
            norm = np.linalg.norm(q)
            if norm > 0:
                q = q / norm

            if q.shape[0] != self._vectors.shape[1]:
                return []

            # Batched matrix-vector dot product (cosine similarity on L2-normalized vectors)
            scores = self._vectors @ q

            # Deduplicate by person_id keeping highest score per person
            best_per_person: Dict[str, Tuple[str, float]] = {}
            for i, score in enumerate(scores):
                pid = self._person_ids[i]
                if allowed_person_ids is not None and pid not in allowed_person_ids:
                    continue
                s_val = float(score)
                if s_val < threshold:
                    continue
                prev = best_per_person.get(pid)
                if prev is None or s_val > prev[1]:
                    best_per_person[pid] = (self._image_ids[i], s_val)

            ranked = sorted(
                [(pid, img_id, sc) for pid, (img_id, sc) in best_per_person.items()],
                key=lambda x: x[2],
                reverse=True,
            )
            return ranked[:top_k]

    def rebuild_from_db(self, db: Session, model_name: str, model_version: str) -> Dict[str, int]:
        with self._lock:
            rows = (
                db.query(BiometricEmbeddingMetadata)
                .join(RegisteredPerson, BiometricEmbeddingMetadata.person_id == RegisteredPerson.id)
                .filter(
                    RegisteredPerson.status == "ACTIVE",
                    BiometricEmbeddingMetadata.status == "INDEXED",
                )
                .all()
            )
            vecs: List[np.ndarray] = []
            pids: List[str] = []
            img_ids: List[str] = []
            for row in rows:
                p = Path(row.embedding_path)
                if not p.exists():
                    continue
                arr = np.load(str(p)).astype(np.float32).reshape(-1)
                norm = np.linalg.norm(arr)
                if norm > 0:
                    arr = arr / norm
                vecs.append(arr)
                pids.append(row.person_id)
                img_ids.append(row.person_image_id)
                row.vector_index_id = len(pids) - 1

            if vecs:
                self._vectors = np.vstack(vecs)
                self._dim = int(self._vectors.shape[1])
            else:
                self._vectors = np.zeros((0, self._dim), dtype=np.float32)

            self._person_ids = pids
            self._image_ids = img_ids
            self._version_tag = f"v{db.query(BiometricIndexVersion).count() + 1}"
            self._persist_to_disk()

            db.query(BiometricIndexVersion).update({"is_active": False})
            db.add(
                BiometricIndexVersion(
                    version_tag=self._version_tag,
                    model_name=model_name,
                    model_version=model_version,
                    index_type="FLAT_COSINE_NPY",
                    total_vectors=len(pids),
                    index_file_path=str(self._vectors_path),
                    mapping_file_path=str(self._mapping_path),
                    is_active=True,
                )
            )
            db.commit()
            return {"indexed_vectors": len(pids)}

    def status(self, db: Session) -> Dict[str, object]:
        with self._lock:
            total_persons = db.query(RegisteredPerson).filter(RegisteredPerson.status == "ACTIVE").count()
            pending = db.query(RegisteredPerson).filter(RegisteredPerson.biometric_status == "PENDING").count()
            indexed = db.query(RegisteredPerson).filter(RegisteredPerson.biometric_status == "INDEXED").count()
            failed = db.query(RegisteredPerson).filter(RegisteredPerson.biometric_status == "FAILED").count()
            requires_review = (
                db.query(RegisteredPerson)
                .filter(RegisteredPerson.biometric_status == "REQUIRES_REVIEW")
                .count()
            )
            return {
                "version_tag": self._version_tag,
                "vectors_in_index": len(self._person_ids),
                "embedding_dim": self._dim,
                "active_persons": total_persons,
                "biometric_pending": pending,
                "biometric_indexed": indexed,
                "biometric_failed": failed,
                "biometric_requires_review": requires_review,
                "consistent": len(self._person_ids) >= indexed,
            }


vector_index = VectorIndexManager()
