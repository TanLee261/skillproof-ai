"""Immutable internal DTOs for CV/JD draft lifecycle operations."""

from dataclasses import dataclass
from datetime import datetime
from collections.abc import Mapping
from typing import Literal
from uuid import UUID


Kind = Literal["cv", "jd"]


class InputVersionConflict(RuntimeError):
    """The draft was edited or confirmed since the caller read it."""


class InputVersionUnavailable(RuntimeError):
    """The requested profile, source, or version is not available."""


@dataclass(frozen=True)
class InputItem:
    id: UUID
    item_order: int
    label: str
    source_text: str
    start: int
    end: int
    source_locator: Mapping
    origin: str
    normalization: str
    mapping_status: str
    resolution_state: str
    polarity: str
    canonical_skill_id: UUID | None
    candidate_skill_ids: tuple[UUID, ...]
    priority: str | None = None
    priority_reason: str | None = None


@dataclass(frozen=True)
class InputVersionDetail:
    id: UUID
    profile_id: UUID
    kind: Kind
    source_document_id: UUID
    version_no: int
    state: Literal["draft", "confirmed"]
    source_revision: str
    source_sha256: str
    candidate_version: str
    index_id: UUID
    corpus_version_id: UUID
    extraction_status: str
    edit_version: int
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None
    items: tuple[InputItem, ...]
