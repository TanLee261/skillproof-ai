import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/requirements_context.py"


class RequirementsContextTests(unittest.TestCase):
    def run_context(self, path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            capture_output=True, text=True,
        )

    def test_spec_only_needs_no_plan_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = Path(directory) / "spec.md"
            spec.write_text("# Yêu cầu\nREQ-01: nhập CV", encoding="utf-8")
            result = self.run_context(spec)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["SPEC_CONTENT"], spec.read_text())
            self.assertTrue(data["TEMPLATE_CONTENT"].strip())
            self.assertEqual(list(Path(directory).iterdir()), [spec])

    def test_missing_or_empty_spec_fails_without_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = Path(directory) / "spec.md"
            self.assertNotEqual(self.run_context(spec).returncode, 0)
            spec.write_text(" \n", encoding="utf-8")
            self.assertNotEqual(self.run_context(spec).returncode, 0)
            self.assertEqual(list(Path(directory).iterdir()), [spec])


if __name__ == "__main__":
    unittest.main()
