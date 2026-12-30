"""Regression tests for check.py argument handling."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CheckCLI(unittest.TestCase):
    def test_argument_contract(self):
        script = Path(__file__).with_name("check.py")
        with tempfile.TemporaryDirectory() as directory:
            schema = Path(directory) / "schema.json"
            schema.write_text('{"type":"string"}')
            for args in [[], [schema], [schema, "extra"]]:
                with self.subTest(args=args):
                    result = subprocess.run(
                        [sys.executable, str(script), *args], capture_output=True, text=True
                    )
                    if args:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertNotIn("PASS", result.stdout)
                        self.assertIn("usage:" if len(args) > 1 else "ValidationError", result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
