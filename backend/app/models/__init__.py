"""Load all mappings before inspecting Base.metadata."""

from . import corpus, index, input_versions, job, repository, scope, repo_secret_review
from .base import Base

__all__ = ["Base", "corpus", "index", "input_versions", "job", "repository", "scope"]
