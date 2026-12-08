# JANUS — Performance & Validation Report

## 1. Automated Test Verification
- **Backend Integration & Unit Tests (`pytest -v`):**
  - `tests/test_auth.py::test_health_and_bootstrap_and_auth_flow`: PASSED
  - `tests/test_persons_and_imports.py::test_registered_person_crud_reveal_and_bulk_import`: PASSED
  - `tests/test_full_workflow.py::test_complete_investigation_workflow`: PASSED
- **Frontend Tests (`vitest run`):**
  - `src/__tests__/app.test.tsx`: 3/3 PASSED (LoginPage EN/FR/AR RTL switching, PasswordReverifyModal backend integration, Role-specific AppLayout navigation)
- **Production Bundle (`tsc -b && vite build`):**
  - Compiled cleanly with 0 TypeScript or Vite bundling errors.

## 2. Vector Index Benchmark (Measured on Development Hardware)
Measured using `scripts/benchmark_index.py --count 10000 --dim 512 --queries 50` on synthetic L2-normalized `float32` vectors:
- **Vector Count:** 10,000
- **Embedding Dimension:** 512
- **Matrix Memory Footprint:** 19.53 MB
- **Index Build / Normalize Time:** 0.085 s
- **Query Latency:**
  - Mean: **1.27 ms**
  - P95: **1.51 ms**
  - Max: **7.14 ms**

> **Scaling Note:** Memory scales linearly with `N * dim * 4` bytes (e.g., 100,000 vectors at 512-d ≈ 195.3 MB; 275,598 vectors at 512-d ≈ 538.3 MB). Larger deployments should benchmark on target hardware and may adopt FAISS `IndexIVFFlat` or `IndexHNSWFlat` inside `backend/app/vector_search/index_manager.py`.

## 3. Biometric Accuracy & Limitations
- Without external ONNX neural weights in `models/recognition/`, JANUS runs its deterministic `janus-local-hog-descriptor` fallback, which is intended for pipeline verification and not operational biometric accuracy.
- Operational deployments must install an appropriately licensed ONNX face recognition model and conduct FAR/FRR/ROC validation on authorized representative data.
