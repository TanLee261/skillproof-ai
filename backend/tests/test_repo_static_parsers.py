"""Static parser behavior on synthetic untrusted source bytes."""

from pathlib import Path

from app.repo_static_config import parse_declarations
from app.repo_static_python import parse_python


def test_python_imports_and_nested_definitions_have_real_ast_lines():
    content = (
        b"import os.path\n"
        b"from collections import deque\n"
        b"class Engine:\n"
        b"    def backward(self):\n"
        b"        def inner():\n"
        b"            pass\n"
        b"        return inner()\n"
    )
    facts, issues = parse_python("engine.py", content, "a" * 40)
    assert issues == ()
    assert [(f.kind, f.name, f.line_start, f.line_end) for f in facts] == [
        ("import", "os.path", 1, 1),
        ("import", "collections", 2, 2),
        ("definition", "Engine", 3, 7),
        ("definition", "Engine.backward", 4, 7),
        ("definition", "Engine.backward.inner", 5, 6),
    ]
    assert all(f.path == "engine.py" and f.commit_sha == "a" * 40 for f in facts)


def test_python_side_effects_never_run(tmp_path: Path):
    marker = tmp_path / "side-effect"
    content = f"open({str(marker)!r}, 'w').write('oops')\ndef safe():\n    pass\n".encode()
    facts, issues = parse_python("unsafe.py", content, "a" * 40)
    assert not marker.exists()
    assert issues == ()
    assert [f.name for f in facts] == ["safe"]


def test_invalid_python_records_issue_without_claiming_facts():
    for content in (b"def broken(:\n", b"\xff"):
        facts, issues = parse_python("broken.py", content, "a" * 40)
        assert facts == ()
        assert issues[0].code == "invalid_python"
        assert issues[0].path == "broken.py"


def test_toml_dependencies_and_keys_have_source_lines_without_values():
    text = b'''[project]
dependencies = [
  "sqlalchemy>=2",
  "fastapi",
]
secret = "api-token-should-not-leak"
[project.optional-dependencies]
dev = ["pytest", "ruff"]
[tool.poetry.dependencies]
python = "^3.11"
requests = "^2"
'''
    facts, issues = parse_declarations("pyproject.toml", text, "a" * 40)
    assert issues == ()
    assert [(f.name, f.line_start) for f in facts if f.kind == "dependency"] == [
        ("sqlalchemy", 3), ("fastapi", 4), ("pytest", 8), ("ruff", 8),
        ("requests", 11),
    ]
    assert ("project.secret", 6) in [
        (f.name, f.line_start) for f in facts if f.kind == "config_key"
    ]
    assert all("api-token" not in str(f) for f in facts)


def test_cfg_dependencies_and_keys_have_locators():
    content = b'''[options]
install_requires =
    sqlalchemy>=1.4
    requests>=2
[options.extras_require]
dev =
    pytest
[settings]
password = dont-publish-this
'''
    facts, issues = parse_declarations("setup.cfg", content, "b" * 40)
    assert issues == ()
    assert [(f.name, f.line_start) for f in facts if f.kind == "dependency"] == [
        ("sqlalchemy", 3), ("requests", 4), ("pytest", 7),
    ]
    assert any(
        f.kind == "config_key" and f.name == "settings.password" and f.line_start == 9
        for f in facts
    )
    assert all("dont-publish" not in str(f) for f in facts)


def test_requirements_includes_editable_and_url_are_never_followed_or_echoed():
    content = b"requests>=2\n-r ../outside.txt\n-e git+https://token@evil.test/code\nfoo @ https://token@evil.test/wheel\n"
    facts, issues = parse_declarations("requirements-dev.txt", content, "c" * 40)
    assert [(f.kind, f.name, f.line_start) for f in facts] == [
        ("dependency", "requests", 1),
    ]
    assert [i.code for i in issues] == ["unsupported_dependency"] * 3
    assert "token" not in repr((facts, issues))


def test_unlocatable_toml_declaration_is_not_fabricated():
    content = b'[project]\ndependencies = [\n    """hidden\\nvalue""",\n]\n'
    facts, issues = parse_declarations("pyproject.toml", content, "a" * 40)
    assert not [f for f in facts if f.kind == "dependency"]
    assert issues


def test_invalid_config_is_not_claimed_as_complete():
    for path, content in (
        ("pyproject.toml", b"[project\ndependencies = []"),
        ("setup.cfg", b"[options\ninstall_requires = foo"),
        ("custom.ini", b"\xff"),
    ):
        facts, issues = parse_declarations(path, content, "a" * 40)
        assert facts == ()
        assert issues[0].code == "invalid_config"


def test_toml_array_tables_without_safe_key_locator_mark_incomplete():
    content = b'[[tool.builders]]\nname = "no-value-leak"\n'
    facts, issues = parse_declarations("pyproject.toml", content, "a" * 40)
    assert not [f for f in facts if f.kind == "config_key"]
    assert any(issue.code == "ambiguous_locator" for issue in issues)
