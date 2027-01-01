"""Detector contract: local, pinned, bounded and no source text in results."""

from pathlib import Path

import pytest

from app.repo_secret_detector import SecretScanError, scan_secret_bytes, detector_fingerprint
from app.repo_secret_detector import _parse_report, _run

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / ".tools/gitleaks/8.24.2"


def test_missing_tool_fails_closed(tmp_path):
    with pytest.raises(SecretScanError):
        scan_secret_bytes(b"password='not-a-real-secret'", tool_root=tmp_path,
                          scratch_root=tmp_path)


def test_real_detector_reports_password_without_secret(tmp_path):
    result = scan_secret_bytes(b'password = "SyntheticPassword42!"\n', tool_root=TOOL,
                               scratch_root=tmp_path)
    assert result
    assert all(f.line_start == 1 and f.line_end >= 1 for f in result)
    assert "SyntheticPassword42" not in repr(result)


def test_environment_reference_is_clean(tmp_path):
    assert scan_secret_bytes(b'key = os.environ["API_KEY"]\n', tool_root=TOOL,
                             scratch_root=tmp_path) == ()


def test_allow_comment_and_host_config_cannot_suppress(tmp_path, monkeypatch):
    monkeypatch.setenv("GITLEAKS_CONFIG_TOML", 'title="empty"')
    result = scan_secret_bytes(
        b'password = "SyntheticPassword42!" # gitleaks:allow\n',
        tool_root=TOOL, scratch_root=tmp_path,
    )
    assert result


def test_wrong_binary_hash_is_rejected(tmp_path):
    (tmp_path / "gitleaks").write_bytes(b"not the approved binary")
    with pytest.raises(SecretScanError):
        detector_fingerprint(tmp_path)


def test_modified_managed_config_is_rejected(tmp_path, monkeypatch):
    import shutil
    import app.repo_secret_detector as detector
    config = tmp_path / "config"
    shutil.copytree(detector.CONFIG, config)
    (config / "gitleaks.toml").write_text('title="unapproved"\n')
    monkeypatch.setattr(detector, "CONFIG", config)
    with pytest.raises(SecretScanError, match="pin_mismatch"):
        detector_fingerprint(TOOL)


def test_version_mismatch_fails_and_cleans_scratch(tmp_path, monkeypatch):
    import app.repo_secret_detector as detector
    monkeypatch.setattr(detector, "_run", lambda *args, **kwargs: (0, b"wrong-version"))
    with pytest.raises(SecretScanError, match="pin_mismatch"):
        scan_secret_bytes(b"def f(): pass\n", tool_root=TOOL, scratch_root=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_input_limit_precedes_subprocess(tmp_path):
    with pytest.raises(SecretScanError, match="input_limit"):
        scan_secret_bytes(b"x" * 1_000_001, tool_root=TOOL, scratch_root=tmp_path)


def test_report_file_cap(tmp_path):
    import sys
    report = tmp_path / "report"
    report.touch()
    with pytest.raises(SecretScanError, match="output_limit"):
        _run([sys.executable, "-c",
              "from pathlib import Path; Path('report').write_bytes(b'x'*10000)"],
             b"", tmp_path, limit=100, report_path=report)


@pytest.mark.parametrize("code,report", [
    (23, b"[]"), (1, b"[]"), (0, b"invalid"), (0, b"{}"),
    (23, b'[{"rule_id":"bad","line_start":true,"line_end":1}]'),
])
def test_invalid_reports_fail_closed(code, report):
    with pytest.raises(SecretScanError):
        _parse_report(code, report)


def test_timeout_and_output_cap(tmp_path, monkeypatch):
    import sys
    import app.repo_secret_detector as detector
    monkeypatch.setattr(detector, "TIMEOUT", 0.2)
    with pytest.raises(SecretScanError, match="timeout"):
        _run([sys.executable, "-c", "import time; time.sleep(5)"], b"", tmp_path)
    with pytest.raises(SecretScanError, match="output_limit"):
        _run([sys.executable, "-c", "print('x'*10000)"], b"", tmp_path, limit=100)


@pytest.mark.parametrize("payload", [
    b'ghp_' + b'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8' + b'\n',
    b'url = "https://user:FakePassword42@example.invalid"\n',
    b'-----BEGIN PRIVATE KEY-----\nsynthetic-not-a-key\n-----END PRIVATE KEY-----\n',
])
def test_real_detector_secret_classes(payload, tmp_path):
    assert scan_secret_bytes(payload, tool_root=TOOL, scratch_root=tmp_path)
