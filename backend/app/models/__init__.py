"""Load all mappings before inspecting Base.metadata."""

from . import corpus, index, input_versions, job, repository, scope
from .base import Base

__all__ = ["Base", "corpus", "index", "input_versions", "job", "repository", "scope"]
