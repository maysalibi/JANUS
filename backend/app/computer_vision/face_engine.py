from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import settings

try:
    import onnxruntime as ort
except ImportError:
    ort = None


@dataclass
class DetectedFace:
    x: int
    y: int
    w: int
    h: int
    confidence: float
    landmarks: Optional[List[Tuple[float, float]]] = None


@dataclass
class EmbeddingResult:
    vector: np.ndarray
    model_name: str
    model_version: str
    preprocessing_version: str
    embedding_dim: int
    is_fallback_descriptor: bool


def assess_image_quality(
    bgr_img: np.ndarray,
    face_bbox: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    """Compute transparent, deterministic image quality metrics."""
    if bgr_img is None or bgr_img.size == 0:
        return {
            "width": 0,
            "height": 0,
            "blur_laplacian": 0.0,
            "brightness": 0.0,
            "contrast": 0.0,
            "noise_estimate": 0.0,
            "face_width": 0,
            "face_height": 0,
            "suitability_score": 0.0,
            "suitable_for_comparison": False,
            "warnings": ["EMPTY_OR_UNREADABLE_IMAGE"],
        }

    h, w = bgr_img.shape[:2]
    gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY) if len(bgr_img.shape) == 3 else bgr_img

    # Focus on face region if provided
    roi = gray
    face_w, face_h = w, h
    if face_bbox is not None:
        fx, fy, fw, fh = face_bbox
        x0 = max(0, fx)
        y0 = max(0, fy)
        x1 = min(w, fx + fw)
        y1 = min(h, fy + fh)
        if x1 > x0 and y1 > y0:
            roi = gray[y0:y1, x0:x1]
            face_w = x1 - x0
            face_h = y1 - y0

    lap_var = float(cv2.Laplacian(roi, cv2.CV_64F).var())
    brightness = float(np.mean(roi))
    contrast = float(np.std(roi))

    # Noise estimate via median absolute deviation of high-pass residual
    blurred = cv2.GaussianBlur(roi, (3, 3), 0)
    residual = roi.astype(np.float32) - blurred.astype(np.float32)
    noise_est = float(np.median(np.abs(residual)) * 1.4826)

    warnings: List[str] = []
    score = 100.0

    if face_w < 48 or face_h < 48:
        warnings.append("LOW_FACE_RESOLUTION (<48px)")
        score -= 35.0
    elif face_w < 80 or face_h < 80:
        warnings.append("MODERATE_FACE_RESOLUTION (<80px)")
        score -= 15.0

    if lap_var < 35.0:
        warnings.append("SEVERE_MOTION_OR_DEFOCUS_BLUR")
        score -= 35.0
    elif lap_var < 80.0:
        warnings.append("MODERATE_BLUR")
        score -= 15.0

    if brightness < 45.0:
        warnings.append("LOW_LIGHT_UNDEREXPOSED")
        score -= 20.0
    elif brightness > 215.0:
        warnings.append("OVEREXPOSED")
        score -= 20.0

    if contrast < 22.0:
        warnings.append("LOW_CONTRAST")
        score -= 15.0

    if noise_est > 18.0:
        warnings.append("HIGH_SENSOR_NOISE")
        score -= 10.0

    score = max(0.0, min(100.0, round(score, 2)))
    suitable = score >= 45.0 and face_w >= 32 and face_h >= 32

    return {
        "width": int(w),
        "height": int(h),
        "blur_laplacian": round(lap_var, 2),
        "brightness": round(brightness, 2),
        "contrast": round(contrast, 2),
        "noise_estimate": round(noise_est, 2),
        "face_width": int(face_w),
        "face_height": int(face_h),
        "suitability_score": score,
        "suitable_for_comparison": suitable,
        "warnings": warnings,
    }


class FaceEngine:
    """Real face detection + embedding extraction engine (ONNX with OpenCV fallback)."""

    def __init__(self) -> None:
        self._haar_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self._rec_session = None
        self._rec_model_name = "janus-local-hog-descriptor"
        self._rec_model_version = "1.0-fallback"
        self._rec_dim = 512
        self._is_fallback = True
        self._load_recognition_model()

    def _load_recognition_model(self) -> None:
        rec_dir = settings.MODELS_DIR / "recognition"
        if not rec_dir.exists() or ort is None:
            return
        candidates = sorted(rec_dir.glob("*.onnx"))
        if not candidates:
            return
        model_path = candidates[0]
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        try:
            self._rec_session = ort.InferenceSession(str(model_path), providers=providers)
            self._rec_model_name = model_path.stem
            self._rec_model_version = "onnx-1.0"
            out_shape = self._rec_session.get_outputs()[0].shape
            if out_shape and isinstance(out_shape[-1], int):
                self._rec_dim = out_shape[-1]
            self._is_fallback = False
        except Exception:
            self._rec_session = None
            self._is_fallback = True

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model_name": self._rec_model_name,
            "model_version": self._rec_model_version,
            "preprocessing_version": "aligned-112x112-rgb-v1",
            "embedding_dim": self._rec_dim,
            "is_fallback_descriptor": self._is_fallback,
            "detector": "yunet-onnx" if (settings.MODELS_DIR / "detection" / "yunet.onnx").exists() else "opencv-haar-frontalface",
            "similarity_metric": "COSINE",
        }

    def detect_faces(self, bgr_img: np.ndarray, min_size: int = 32) -> List[DetectedFace]:
        if bgr_img is None or bgr_img.size == 0:
            return []

        yunet_path = settings.MODELS_DIR / "detection" / "yunet.onnx"
        if yunet_path.exists() and hasattr(cv2, "FaceDetectorYN"):
            h, w = bgr_img.shape[:2]
            detector = cv2.FaceDetectorYN.create(str(yunet_path), "", (w, h), 0.6, 0.3, 5000)
            _, faces = detector.detect(bgr_img)
            results: List[DetectedFace] = []
            if faces is not None:
                for f in faces:
                    x, y, bw, bh = int(f[0]), int(f[1]), int(f[2]), int(f[3])
                    conf = float(f[14])
                    if bw >= min_size and bh >= min_size:
                        landmarks = [
                            (float(f[4]), float(f[5])),
                            (float(f[6]), float(f[7])),
                            (float(f[8]), float(f[9])),
                            (float(f[10]), float(f[11])),
                            (float(f[12]), float(f[13])),
                        ]
                        results.append(DetectedFace(x=max(0, x), y=max(0, y), w=bw, h=bh, confidence=conf, landmarks=landmarks))
            return results

        gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY) if len(bgr_img.shape) == 3 else bgr_img
        gray = cv2.equalizeHist(gray)
        rects, reject_levels, level_weights = self._haar_cascade.detectMultiScale3(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(min_size, min_size),
            outputRejectLevels=True,
        )
        results = []
        if len(rects) > 0:
            for (x, y, bw, bh), weight in zip(rects, level_weights):
                conf = float(min(0.99, max(0.35, 1.0 / (1.0 + np.exp(-float(weight) * 0.5)))))
                results.append(DetectedFace(x=int(x), y=int(y), w=int(bw), h=int(bh), confidence=round(conf, 4)))
        return results

    def crop_face(self, bgr_img: np.ndarray, bbox: Tuple[int, int, int, int], margin: float = 0.18) -> np.ndarray:
        h, w = bgr_img.shape[:2]
        x, y, bw, bh = bbox
        mx = int(bw * margin)
        my = int(bh * margin)
        x0 = max(0, x - mx)
        y0 = max(0, y - my)
        x1 = min(w, x + bw + mx)
        y1 = min(h, y + bh + my)
        return bgr_img[y0:y1, x0:x1].copy()

    def extract_embedding(self, bgr_face: np.ndarray) -> EmbeddingResult:
        resized = cv2.resize(bgr_face, (112, 112), interpolation=cv2.INTER_AREA)

        if self._rec_session is not None:
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
            normed = (rgb - 127.5) / 128.0
            blob = np.transpose(normed, (2, 0, 1))[np.newaxis, ...]
            input_name = self._rec_session.get_inputs()[0].name
            outputs = self._rec_session.run(None, {input_name: blob})
            vec = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            return EmbeddingResult(
                vector=vec,
                model_name=self._rec_model_name,
                model_version=self._rec_model_version,
                preprocessing_version="aligned-112x112-rgb-v1",
                embedding_dim=int(vec.shape[0]),
                is_fallback_descriptor=False,
            )

        # Deterministic multi-scale HOG + spatial color/gradient descriptor (512-d)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        hog = cv2.HOGDescriptor((64, 64), (16, 16), (8, 8), (8, 8), 9)
        g64 = cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA)
        hog_vec = hog.compute(g64).reshape(-1).astype(np.float32)

        # Compact spatial grid features from 16x16 grayscale & color channels
        g16 = cv2.resize(gray, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32).reshape(-1) / 255.0
        combined = np.concatenate([hog_vec, g16])
        if combined.shape[0] >= 512:
            vec = combined[:512].copy()
        else:
            vec = np.pad(combined, (0, 512 - combined.shape[0]))
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm

        return EmbeddingResult(
            vector=vec.astype(np.float32),
            model_name=self._rec_model_name,
            model_version=self._rec_model_version,
            preprocessing_version="aligned-112x112-hog-v1",
            embedding_dim=512,
            is_fallback_descriptor=True,
        )


face_engine = FaceEngine()
