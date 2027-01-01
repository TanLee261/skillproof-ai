"""Conservative whole-chunk exclusion with an explicit policy fingerprint."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from typing import Literal, Sequence
from uuid import UUID

from .models.repository import RepoCodeChunk
from .repo_secret_detector import DetectorFingerprint, SecretFinding


@dataclass(frozen=True)
class ChunkDecision:
    chunk_id: UUID
    decision: Literal["accepted", "excluded"]
    reason_code: str


def denied_path(path: str) -> bool:
    parts = PurePosixPath(path.lower()).parts
    name = parts[-1] if parts else ""
    return (
        name in {".env", ".netrc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
        or name.startswith((".env.", "credentials.", "secrets."))
        or name.endswith((".key", ".p12", ".pfx"))
        or (len(parts) >= 2 and parts[-2:] == (".aws", "credentials"))
    )


def decide_chunks(
    chunks: Sequence[RepoCodeChunk], findings: Sequence[SecretFinding], *,
    line_count: int, deny_file: bool,
) -> tuple[ChunkDecision, ...]:
    unmapped = any(not (1 <= f.line_start <= f.line_end <= line_count) for f in findings)
    deny_file = deny_file or any("private-key" in f.rule_id for f in findings)
    result = []
    for chunk in chunks:
        intersects = any(chunk.line_start <= f.line_end and chunk.line_end >= f.line_start
                         for f in findings)
        reason = ("sensitive_file" if deny_file else "unmapped_finding" if unmapped
                  else "secret_overlap" if intersects else "no_finding")
        result.append(ChunkDecision(chunk.id, "accepted" if reason == "no_finding"
                                    else "excluded", reason))
    return tuple(result)


def policy_fingerprint(detector: DetectorFingerprint) -> str:
    payload = {
        "version": "repo-secret-policy-v1", "detector": asdict(detector),
        "policy_code": sha256(Path(__file__).read_bytes()).hexdigest(),
        "adapter_code": sha256(Path(__file__).with_name("repo_secret_detector.py").read_bytes()).hexdigest(),
        "review_code": sha256(Path(__file__).with_name("repo_secret_reviews.py").read_bytes()).hexdigest(),
    }
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
