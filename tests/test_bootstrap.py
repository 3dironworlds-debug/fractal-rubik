"""Installation safety regression tests (no network calls)."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BootstrapRegressionTests(unittest.TestCase):
    def test_installer_does_not_pass_npm_flags_to_pip(self):
        script = (ROOT / "scripts" / "bootstrap.py").read_text(encoding="utf-8")
        self.assertNotIn("--prefer-offline", script)
        self.assertIn('"--cache-dir", str(PIP_CACHE)', script)
        self.assertIn('"--disable-pip-version-check"', script)
        ast.parse(script)

    def test_installer_never_deletes_installed_or_user_data(self):
        script = (ROOT / "scripts" / "bootstrap.py").read_text(encoding="utf-8")
        self.assertNotIn("shutil.rmtree", script)
        self.assertNotIn("os.remove(", script)
        self.assertNotIn("unlink(", script)
        self.assertIn('if stamp_ok and subprocess.run', script)


if __name__ == "__main__":
    unittest.main()
