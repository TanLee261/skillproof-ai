"""Chunks keep exact reviewed code text and AST line locators."""

from app.repo_static_chunks import extract_python_chunks


SHA = "a" * 40


def test_decorated_nested_and_async_definitions_keep_overlapping_spans():
    source = (
        "@decorate\n"
        "class Service:\n"
        "    @classmethod\n"
        "    async def build(cls):\n"
        "        def inner():\n"
        "            return 42\n"
        "        return inner()\n"
    )
    chunks = extract_python_chunks("pkg/service.py", source.encode(), SHA)
    assert [(c.kind, c.name, c.line_start, c.line_end) for c in chunks] == [
        ("class", "Service", 1, 7),
        ("function", "Service.build", 3, 7),
        ("function", "Service.build.inner", 5, 6),
    ]
    assert chunks[0].text == source
    assert chunks[1].text == (
        "    @classmethod\n"
        "    async def build(cls):\n"
        "        def inner():\n"
        "            return 42\n"
        "        return inner()\n"
    )
    assert chunks[2].text == "        def inner():\n            return 42\n"
    assert all(c.path == "pkg/service.py" and c.commit_sha == SHA for c in chunks)


def test_utf8_crlf_and_one_line_definition_preserve_exact_source():
    source = "def café(): return 'đúng'\r\ndef plain(): return 1"
    chunks = extract_python_chunks("unicode.py", source.encode("utf-8"), SHA)
    assert [(c.name, c.line_start, c.line_end, c.text) for c in chunks] == [
        ("café", 1, 1, "def café(): return 'đúng'\r\n"),
        ("plain", 2, 2, "def plain(): return 1"),
    ]


def test_no_definitions_produces_no_chunks():
    assert extract_python_chunks("empty.py", b"import os\nVALUE = 1\n", SHA) == ()


def test_string_control_char_does_not_shift_python_line_locators():
    source = 'banner = """a\vb"""\ndef target():\n    pass\n'
    chunks = extract_python_chunks("control.py", source.encode(), SHA)
    assert [(c.name, c.line_start, c.line_end, c.text) for c in chunks] == [
        ("target", 2, 3, "def target():\n    pass\n"),
    ]
