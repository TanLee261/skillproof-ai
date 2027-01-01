"""Pinned offline Gitleaks boundary. Reports contain only rule IDs and lines."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import tempfile
import time

CONFIG = Path(__file__).resolve().parents[1] / "config"
MAX_INPUT = 1_000_000
MAX_REPORT = 1024 * 1024
TIMEOUT = 10.0


class SecretScanError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class DetectorFingerprint:
    version: str
    binary_sha256: str
    config_sha256: str
    template_sha256: str


@dataclass(frozen=True)
class SecretFinding:
    rule_id: str
    line_start: int
    line_end: int


def _run(args: list[str], content: bytes, cwd: Path, *, limit: int = MAX_REPORT,
         report_path: Path | None = None) -> tuple[int, bytes]:
    """Bound output and wall time; discard all scanner diagnostics."""
    with tempfile.TemporaryFile(dir=cwd) as source:
        source.write(content)
        source.seek(0)
        proc = subprocess.Popen(
            args, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=cwd, env={"HOME": str(cwd), "PATH": "/usr/bin:/bin", "LANG": "C"},
        )
        output = bytearray()
        deadline = time.monotonic() + TIMEOUT
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    if report_path is not None:
                        try:
                            if report_path.stat().st_size > limit:
                                raise SecretScanError("detector_output_limit")
                        except FileNotFoundError:
                            pass  # Gitleaks replaces its report while starting.
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise SecretScanError("detector_timeout")
                    for key, _ in selector.select(min(remaining, 0.1)):
                        data = os.read(key.fileobj.fileno(), 65536)
                        if not data:
                            selector.unregister(key.fileobj)
                        else:
                            output.extend(data)
                            if len(output) > limit:
                                raise SecretScanError("detector_output_limit")
                try:
                    code = proc.wait(timeout=max(0.001, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    raise SecretScanError("detector_timeout") from None
                if report_path is not None:
                    with report_path.open("rb") as report:
                        data = report.read(limit + 1)
                    if len(data) > limit:
                        raise SecretScanError("detector_output_limit")
                    return code, data
                return code, bytes(output)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdout.close()


def detector_fingerprint(tool_root: Path) -> DetectorFingerprint:
    try:
        lock = json.loads((CONFIG / "gitleaks-lock.json").read_bytes())
        binary = Path(tool_root) / "gitleaks"
        if binary.is_symlink() or not binary.is_file():
            raise SecretScanError("detector_unavailable")
        digest = sha256(binary.read_bytes()).hexdigest()
        if digest != lock["binary_sha256"]:
            raise SecretScanError("detector_pin_mismatch")
        fingerprint = DetectorFingerprint(
            lock["version"], digest,
            sha256((CONFIG / "gitleaks.toml").read_bytes()).hexdigest(),
            sha256((CONFIG / "gitleaks-report.tmpl").read_bytes()).hexdigest(),
        )
        if (fingerprint.config_sha256 != lock["config_sha256"]
                or fingerprint.template_sha256 != lock["template_sha256"]):
            raise SecretScanError("detector_pin_mismatch")
        return fingerprint
    except (OSError, ValueError, KeyError) as exc:
        if isinstance(exc, SecretScanError):
            raise
        raise SecretScanError("detector_unavailable") from None


def _parse_report(code: int, report: bytes) -> tuple[SecretFinding, ...]:
    try:
        values = json.loads(report)
        if not isinstance(values, list) or len(values) > 10_000:
            raise ValueError
        if (code == 0 and values) or (code == 23 and not values) or code not in (0, 23):
            raise ValueError
        findings = []
        for item in values:
            if (not isinstance(item, dict) or set(item) != {"rule_id", "line_start", "line_end"}
                    or not isinstance(item["rule_id"], str)
                    or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", item["rule_id"])
                    or type(item["line_start"]) is not int or type(item["line_end"]) is not int):
                raise ValueError
            findings.append(SecretFinding(**item))
        return tuple(findings)
    except (ValueError, TypeError, KeyError):
        raise SecretScanError("detector_invalid_report") from None


def scan_secret_bytes(
    content: bytes, *, tool_root: Path, scratch_root: Path,
) -> tuple[SecretFinding, ...]:
    if len(content) > MAX_INPUT:
        raise SecretScanError("detector_input_limit")
    fingerprint = detector_fingerprint(tool_root)
    binary = str((Path(tool_root) / "gitleaks").absolute())
    try:
        Path(scratch_root).mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(prefix="secret-review-", dir=scratch_root) as temp:
            cwd = Path(temp)
            ignore = cwd / "ignore"
            ignore.touch(mode=0o600)
            report_file = cwd / "report"
            report_file.touch(mode=0o600)
            input_file = cwd / "input.py"
            with input_file.open("xb") as source:
                os.chmod(input_file, 0o600)
                source.write(content)
            code, version = _run([binary, "version"], b"", cwd, limit=1024)
            if code != 0 or version.decode().strip().removeprefix("v") != fingerprint.version:
                raise SecretScanError("detector_pin_mismatch")
            code, report = _run([
                binary, "dir", str(input_file), "--config", str(CONFIG / "gitleaks.toml"),
                "--report-format", "template", "--report-template", str(CONFIG / "gitleaks-report.tmpl"),
                "--report-path", str(report_file), "--gitleaks-ignore-path", str(ignore),
                "--ignore-gitleaks-allow", "--redact=100", "--no-banner", "--no-color",
                "--log-level=fatal", "--exit-code=23",
            ], content, cwd, report_path=report_file)
            if detector_fingerprint(tool_root) != fingerprint:
                raise SecretScanError("detector_pin_mismatch")
            return _parse_report(code, report)
    except (OSError, UnicodeError):
        raise SecretScanError("detector_unavailable") from None
