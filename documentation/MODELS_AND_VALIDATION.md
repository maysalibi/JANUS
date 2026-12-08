# JANUS — Model Documentation & Scientific Validation Framework

## 1. Active Pipeline Components
- **Face Detection:**
  - Primary (if installed): YuNet ONNX (`models/detection/yunet.onnx`).
  - Built-in Default: OpenCV Haar Cascade (`haarcascade_frontalface_default.xml`).
- **Face Embedding:**
  - Primary (if installed): ONNX Runtime (`models/recognition/*.onnx`, e.g., ArcFace / SFace), 112x112 RGB aligned normalization, L2-normalized embedding.
  - Fallback (when no ONNX weights are installed): `janus-local-hog-descriptor` (`1.0-fallback`), 512-d L2-normalized multi-scale HOG + spatial descriptor.
- **Similarity Metric & Index:**
  - Cosine similarity (`COSINE`) computed via inner product on L2-normalized vectors stored in `storage/indexes/active_vectors.npy` with `active_mapping.json`.

## 2. Scientific & Legal Safeguards
- Similarity scores are vector distances in embedding space and **must never be interpreted as probabilities of identity**.
- A candidate result is an investigative lead requiring independent expert examination; JANUS never automatically confirms identity or assigns criminal labels.
- `NO SUPPORTED MATCH FOUND` indicates no candidate met the configured threshold; it does not prove absence from the database.
- Conservative image enhancement does not recover unrecorded facial detail.

## 3. Validation Framework
Before operational deployment with a specific ONNX model and target population, administrators should evaluate:
- **FAR (False Acceptance Rate)** and **FRR (False Rejection Rate)** across candidate similarity thresholds.
- **ROC / DET curves** on representative validation pairs.
- **Quality-stratified performance** (resolution, blur, low-light, occlusion).
- **Subgroup performance** where lawful and supported by authorized validation datasets.
- **Search latency & memory footprint** on target hardware.
