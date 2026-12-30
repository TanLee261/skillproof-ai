"""Immutable contracts for exact canonical-skill normalization."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal
from uuid import UUID


def freeze_json(value):
    if isinstance(value, dict):
        return MappingProxyType({key: freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(freeze_json(item) for item in value)
    return value


@dataclass(frozen=True)
class AliasEvidence:
    alias_text: str
    language_tag: str
    source_id: UUID
    source_revision: str
    source_sha256: str
    locators: object

    @classmethod
    def from_row(cls, alias, source):
        return cls(
            alias_text=alias.alias_text, language_tag=alias.language_tag,
            source_id=source.id, source_revision=source.revision_key,
            source_sha256=source.content_sha256, locators=freeze_json(alias.locators),
        )


@dataclass(frozen=True)
class CanonicalCandidate:
    skill_id: UUID
    canonical_key: str
    preferred_label: str
    evidence: tuple[AliasEvidence, ...]


@dataclass(frozen=True)
class AliasLookup:
    matched_language: str | None
    candidates: tuple[CanonicalCandidate, ...]


@dataclass(frozen=True)
class PublishedMetadata:
    index_id: UUID
    corpus_version_id: UUID
