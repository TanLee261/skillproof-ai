"""Immutable, privacy-bounded JD priority contracts."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, Mapping
from uuid import UUID

from app.skill_normalization_types import CanonicalCandidate

Priority = Literal["mandatory", "preferred", "uncertain", "not_applicable"]
PriorityReason = Literal[
    "mandatory_heading", "required_clause", "preferred_heading", "preferred_clause",
    "negated_clause", "uncertain_conflict", "uncertain_context", "source_kind_cv",
]


@dataclass(frozen=True)
class PriorityDecision:
    priority: Priority
    reason: PriorityReason
    evidence_locator: Mapping[str, str | int] | None

    def __post_init__(self):
        if self.evidence_locator is not None:
            object.__setattr__(self, "evidence_locator", MappingProxyType(dict(self.evidence_locator)))


@dataclass(frozen=True)
class PriorityResult:
    mention_index: int
    mention: object | None
    priority: Priority | None
    priority_reason: PriorityReason | None
    evidence_locator: Mapping[str, str | int] | None
    source_id: UUID | None
    source_revision: str | None
    source_sha256: str | None
    index_id: UUID | None = None
    corpus_version_id: UUID | None = None
    normalization_status: str | None = None
    canonical_skill_id: UUID | None = None
    candidates: tuple[CanonicalCandidate, ...] = ()
    reason_code: Literal["source_unavailable", "invalid_context"] | None = None

    def __post_init__(self):
        if self.evidence_locator is not None:
            object.__setattr__(self, "evidence_locator", MappingProxyType(dict(self.evidence_locator)))


@dataclass(frozen=True)
class PriorityBatch:
    extraction_status: str
    results: tuple[PriorityResult, ...]
