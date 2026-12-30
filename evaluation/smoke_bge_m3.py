"""Local-only BGE-M3/pgvector smoke check using synthetic, non-private inputs."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
import resource
import subprocess
import time

MODEL = "BAAI/bge-m3"
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
ROOT = Path(__file__).resolve().parents[1]
TEXTS = [
    "Python backend development with FastAPI and PostgreSQL.",
    "Phát triển ứng dụng backend bằng Python và cơ sở dữ liệu PostgreSQL.",
    "Growing tomatoes in a sunny vegetable garden.",
]


def validate_embeddings(vectors: list[list[float]], expected_rows: int) -> None:
    if len(vectors) != expected_rows or not vectors:
        raise ValueError("Unexpected number of embeddings")
    for vector in vectors:
        if len(vector) != 1024 or not all(math.isfinite(x) for x in vector):
            raise ValueError("Expected finite 1024-dimensional embeddings")
        if not math.isclose(sum(x * x for x in vector), 1.0, abs_tol=1e-4):
            raise ValueError("Embedding must be L2-normalized")


def check_pgvector(vectors: list[list[float]], env_file: Path) -> dict:
    import psycopg
    from dotenv import dotenv_values

    settings = {**dotenv_values(env_file, interpolate=False), **os.environ}
    required = ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    if not all(settings.get(key) for key in required):
        raise ValueError("Missing local PostgreSQL configuration")
    # This connection is local to the host, not Docker's internal service name.
    with psycopg.connect(
        host=settings["POSTGRES_HOST"],
        port=int(settings.get("POSTGRES_PORT", "5432")),
        dbname=settings["POSTGRES_DB"],
        user=settings["POSTGRES_USER"],
        password=settings["POSTGRES_PASSWORD"],
        connect_timeout=5,
        options="-c statement_timeout=5000",
    ) as conn:
        conn.execute(
            "CREATE TEMP TABLE bge_smoke "
            "(id integer PRIMARY KEY, embedding vector(1024)) ON COMMIT DROP"
        )
        encoded = [json.dumps(vector) for vector in vectors]
        for index, value in enumerate(encoded):
            conn.execute(
                "INSERT INTO bge_smoke VALUES (%s, %s::vector)", (index, value)
            )
        dimensions = conn.execute(
            "SELECT DISTINCT vector_dims(embedding) FROM bge_smoke"
        ).fetchall()
        nearest = conn.execute(
            "SELECT id, embedding <=> %s::vector AS distance "
            "FROM bge_smoke ORDER BY distance, id LIMIT 1",
            (encoded[0],),
        ).fetchone()
        rejected = False
        try:
            with conn.transaction():
                conn.execute(
                    "INSERT INTO bge_smoke VALUES (999, %s::vector)",
                    (json.dumps(vectors[0][:-1]),),
                )
        except psycopg.errors.DataException:
            rejected = True
        if dimensions != [(1024,)] or nearest is None:
            raise ValueError("Vector roundtrip failed")
        if nearest[0] != 0 or abs(nearest[1]) > 1e-5 or not rejected:
            raise ValueError("Cosine retrieval or dimension rejection failed")
        extension = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()[0]
    return {
        "rows": len(vectors), "dimension": 1024, "nearest_id": nearest[0],
        "self_cosine_distance": nearest[1], "rejects_1023_dimensions": rejected,
        "pgvector_version": extension, "storage": "temporary table dropped on commit",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evaluation/results/bge-m3-smoke.json"
    )
    args = parser.parse_args()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HOME"] = str(ROOT / "data/models/huggingface")
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(4)
    started = time.perf_counter()
    common = {
        "revision": REVISION,
        "trust_remote_code": False,
        "cache_dir": str(ROOT / "data/models/huggingface/hub"),
    }
    tokenizer = AutoTokenizer.from_pretrained(MODEL, **common)
    # Original pinned upstream model has .bin weights only. Torch >= 2.6
    # weights_only loading restricts pickle; no custom model code is trusted.
    model = AutoModel.from_pretrained(
        MODEL, **common, dtype=torch.float32, weights_only=True,
        use_safetensors=False,
    ).to("cpu").eval()
    if model.config.hidden_size != 1024:
        raise ValueError("Unexpected model hidden size")
    load_seconds = time.perf_counter() - started

    def encode() -> list[list[float]]:
        vectors = []
        with torch.inference_mode():
            for text in TEXTS:
                tokens = tokenizer(
                    text, return_tensors="pt", truncation=True, max_length=128
                )
                # Pinned upstream 1_Pooling/config.json specifies CLS pooling.
                cls = model(**tokens).last_hidden_state[:, 0]
                vector = torch.nn.functional.normalize(cls, p=2, dim=1)
                vectors.append(vector[0].tolist())
        validate_embeddings(vectors, expected_rows=len(TEXTS))
        return vectors

    started = time.perf_counter()
    vectors = encode()
    first_encode = time.perf_counter() - started
    warm_seconds = []
    for _ in range(3):
        started = time.perf_counter()
        encode()
        warm_seconds.append(time.perf_counter() - started)
    database_result = check_pgvector(vectors, args.env_file)
    raw_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_bytes = raw_rss if platform.system() == "Darwin" else raw_rss * 1024
    physical_ram = None
    if platform.system() == "Darwin":
        physical_ram = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"]))
    limit = 12 * 1024**3 if physical_ram == 16 * 1024**3 else None
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model": MODEL, "revision": REVISION, "license": "MIT (upstream model card)",
        "platform": platform.platform(), "architecture": platform.machine(),
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("torch", "transformers", "psycopg")},
        "device": "cpu", "dtype": "float32", "threads": 4,
        "batch_size": 1, "max_length": 128, "pooling": "CLS + L2 normalization",
        "synthetic_inputs": TEXTS, "shape": [len(TEXTS), 1024],
        "model_download_and_load_seconds": load_seconds,
        "first_encode_seconds": first_encode,
        "warm_encode_seconds": warm_seconds,
        "peak_process_rss_bytes": peak_bytes,
        "physical_ram_bytes": physical_ram,
        "reference_rss_limit_bytes": limit,
        "within_reference_rss_limit": peak_bytes <= limit if limit else None,
        "database": database_result,
        "scope": "Smoke only; not retrieval quality, full-system RAM, or long-context benchmark.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if limit and peak_bytes > limit else 0


if __name__ == "__main__":
    raise SystemExit(main())
