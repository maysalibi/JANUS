"""Benchmark vector index search latency and memory on synthetic L2-normalized embeddings.

Usage:
    backend\.venv\Scripts\python scripts\benchmark_index.py --count 10000 --dim 512 --queries 50
"""
from __future__ import annotations

import argparse
import time
import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser(description="JANUS Vector Index Latency Benchmark")
    parser.add_argument("--count", type=int, default=10000, help="Number of synthetic vectors")
    parser.add_argument("--dim", type=int, default=512, help="Embedding dimension")
    parser.add_argument("--queries", type=int, default=50, help="Number of search queries")
    args = parser.parse_args()

    rng = np.random.default_rng(42)
    t0 = time.perf_counter()
    matrix = rng.standard_normal((args.count, args.dim), dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix = matrix / np.maximum(norms, 1e-12)
    build_sec = time.perf_counter() - t0

    queries = rng.standard_normal((args.queries, args.dim), dtype=np.float32)
    q_norms = np.linalg.norm(queries, axis=1, keepdims=True)
    queries = queries / np.maximum(q_norms, 1e-12)

    latencies_ms = []
    for q in queries:
        qs = time.perf_counter()
        scores = matrix @ q
        _ = np.argpartition(scores, -10)[-10:]
        latencies_ms.append((time.perf_counter() - qs) * 1000.0)

    mem_mb = matrix.nbytes / (1024 * 1024)
    print(f"Vectors: {args.count} | Dim: {args.dim} | Matrix Memory: {mem_mb:.2f} MB")
    print(f"Build/Normalize Time: {build_sec:.3f} s")
    print(
        f"Query Latency (ms) -> Mean: {np.mean(latencies_ms):.2f} | P95: {np.percentile(latencies_ms, 95):.2f} | Max: {np.max(latencies_ms):.2f}"
    )


if __name__ == "__main__":
    main()
