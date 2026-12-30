"""Read declaration names and keys, never config values or remote includes."""

import configparser
import re
import tomllib
from pathlib import PurePosixPath

from .repo_static_types import Fact, ScanIssue

_KEY = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*[:=]\s*(.*)$")
_TABLE = re.compile(r"^\s*\[([A-Za-z0-9_.-]+)\]\s*(?:#.*)?$")
_PACKAGE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[A-Za-z0-9,._-]+\])?(?=$|[\s<>=!~;])")


def _package(value: str) -> str | None:
    value = value.strip()
    if "://" in value or "@" in value or value.startswith(("-", "#")):
        return None
    match = _PACKAGE.match(value)
    if not match:
        return None
    rest = value[match.end():].strip()
    if rest and not re.match(r"^(?:[<>=!~;]|\[[^]]+\])", rest):
        return None
    return re.sub(r"[-_.]+", "-", match.group(1)).lower()


def _fact(kind: str, name: str, path: str, line: int, commit: str) -> Fact:
    return Fact(kind, name, path, line, line, commit)


def _toml(
    path: str, text: str, commit: str,
) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]:
    try:
        parsed = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return (), (ScanIssue(path, "invalid_config"),)
    lines = text.splitlines()
    facts: list[Fact] = []
    issues: list[ScanIssue] = []
    table = ""
    locations: dict[tuple[str, str], list[int]] = {}
    for index, line in enumerate(lines, 1):
        if line.lstrip().startswith("[["):
            table = "\0"
            issues.append(ScanIssue(path, "ambiguous_locator"))
            continue
        header = _TABLE.match(line)
        if header:
            table = header.group(1)
            continue
        match = _KEY.match(line)
        if not match:
            continue
        key = match.group(1)
        scope: object = parsed
        for part in table.split(".") if table else ():
            scope = scope.get(part) if isinstance(scope, dict) else None
        if isinstance(scope, dict) and key in scope:
            locations.setdefault((table, key), []).append(index)
    for (section, key), hits in locations.items():
        if len(hits) != 1:
            issues.append(ScanIssue(path, "ambiguous_locator"))
            continue
        facts.append(_fact("config_key", f"{section}.{key}".strip("."), path, hits[0], commit))

    def add_dependency(value: str, line: int | None):
        package = _package(value)
        if package and line:
            facts.append(_fact("dependency", package, path, line, commit))
        else:
            issues.append(ScanIssue(path, "unsupported_dependency" if not package else "ambiguous_locator"))

    for section, data in (
        ("project", parsed.get("project", {})),
        ("project.optional-dependencies", parsed.get("project", {}).get("optional-dependencies", {})
         if isinstance(parsed.get("project"), dict) else {}),
        ("tool.poetry.dependencies", parsed.get("tool", {}).get("poetry", {}).get("dependencies", {})
         if isinstance(parsed.get("tool"), dict) and isinstance(parsed["tool"].get("poetry"), dict) else {}),
    ):
        if not isinstance(data, dict):
            continue
        for key, values in data.items():
            if section == "project" and key != "dependencies":
                continue
            if section == "tool.poetry.dependencies":
                if key == "python":
                    continue
                line = locations.get((section, key), [])
                add_dependency(key, line[0] if len(line) == 1 else None)
                continue
            if not isinstance(values, list):
                issues.append(ScanIssue(path, "unsupported_dependency"))
                continue
            hits = locations.get((section, key), [])
            if len(hits) != 1:
                issues.append(ScanIssue(path, "ambiguous_locator"))
                continue
            start = hits[0]
            candidates: list[tuple[str, int]] = []
            for index in range(start - 1, len(lines)):
                source = lines[index].strip()
                if index > start - 1 and (_TABLE.match(source) or _KEY.match(source)):
                    break
                fragment = source.split("=", 1)[1].strip() if index == start - 1 else source
                try:
                    parsed_line = tomllib.loads("v = " + fragment.rstrip(",")).get("v")
                except tomllib.TOMLDecodeError:
                    continue
                if isinstance(parsed_line, str):
                    candidates.append((parsed_line, index + 1))
                elif isinstance(parsed_line, list):
                    candidates.extend((item, index + 1) for item in parsed_line if isinstance(item, str))
            if [item for item, _ in candidates] != values:
                issues.append(ScanIssue(path, "ambiguous_locator"))
                continue
            for item, line in candidates:
                add_dependency(item, line)
    return tuple(facts), tuple(issues)


def _ini(
    path: str, text: str, commit: str,
) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]:
    parsed = configparser.ConfigParser(interpolation=None, strict=True)
    parsed.optionxform = str
    try:
        parsed.read_string(text)
    except configparser.Error:
        return (), (ScanIssue(path, "invalid_config"),)
    facts: list[Fact] = []
    issues: list[ScanIssue] = []
    section = ""
    active = False
    for index, line in enumerate(text.splitlines(), 1):
        header = _TABLE.match(line)
        if header:
            section = header.group(1)
            active = False
            continue
        match = _KEY.match(line)
        if match:
            key, value = match.groups()
            active = section == "options" and key == "install_requires" or (
                section == "options.extras_require"
            )
            if section in parsed and key in parsed[section]:
                facts.append(_fact("config_key", f"{section}.{key}", path, index, commit))
            if not active:
                continue
            if value.strip():
                package = _package(value)
                if package:
                    facts.append(_fact("dependency", package, path, index, commit))
                else:
                    issues.append(ScanIssue(path, "unsupported_dependency"))
            continue
        if active and line.strip() and not line.lstrip().startswith(("#", ";")):
            package = _package(line)
            if package:
                facts.append(_fact("dependency", package, path, index, commit))
            else:
                issues.append(ScanIssue(path, "unsupported_dependency"))
    return tuple(facts), tuple(issues)


def parse_declarations(
    path: str, content: bytes, commit_sha: str,
) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]:
    """Extract only safely attributable declarations from UTF-8 config text."""
    try:
        text = content.decode("utf-8")
    except UnicodeError:
        return (), (ScanIssue(path, "invalid_config"),)
    name = PurePosixPath(path).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        facts = []
        issues = []
        for index, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            package = _package(line)
            if package:
                facts.append(_fact("dependency", package, path, index, commit_sha))
            else:
                issues.append(ScanIssue(path, "unsupported_dependency"))
        return tuple(facts), tuple(issues)
    if name.endswith(".toml"):
        return _toml(path, text, commit_sha)
    return _ini(path, text, commit_sha)
