"""Smoke checks for the backend's isolated Python test environment."""

import sys


def test_python_uses_virtual_environment() -> None:
    assert sys.prefix != sys.base_prefix, (
        "Run tests with backend/.venv/bin/python -m pytest backend"
    )
