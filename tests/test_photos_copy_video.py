"""The one-time copy of the transcoded video to the Storage Box.

The script of the init container runs against temporary directories. It needs
GNU find, sha256sum and dd, as in the Immich image.
"""

import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEXT = (ROOT / "platform-gitops/bootstrap/templates/data/photos.yaml").read_text()
SCRIPT = textwrap.dedent(
    TEXT[TEXT.index("                        # copy-video: start"):TEXT.index("# copy-video: end")]
)


@unittest.skipUnless(sys.platform == "linux", "needs GNU tools")
class CopyVideo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old = pathlib.Path(tmp.name, "old")
        self.new = pathlib.Path(tmp.name, "new")
        (self.old / "u/ab").mkdir(parents=True)
        self.new.mkdir()
        (self.old / ".immich").write_text("1")
        (self.old / "u/ab/a video.mp4").write_text("video")

    def run_script(self, path="/usr/bin:/bin"):
        return subprocess.run(
            ["bash", "-c", SCRIPT], capture_output=True, text=True,
            env={"PATH": path, "COPY_OLD": str(self.old), "COPY_NEW": str(self.new)},
        )

    def test_copies_everything_once(self):
        done = self.run_script()
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("COPY_OK files=2", done.stdout)
        self.assertEqual("video", (self.new / "u/ab/a video.mp4").read_text())
        self.assertTrue((self.new / ".immich").is_file())
        (self.old / "u/ab/later").write_text("x")
        again = self.run_script()
        self.assertEqual(0, again.returncode)
        self.assertIn("COPY_SKIPPED", again.stdout)

    def test_refuses_a_source_without_the_marker(self):
        (self.old / ".immich").unlink()
        self.assertNotEqual(0, self.run_script().returncode)
        self.assertFalse((self.new / ".copied-from-volume").exists())

    def test_never_replaces_a_different_file(self):
        (self.new / "u/ab").mkdir(parents=True)
        (self.new / "u/ab/a video.mp4").write_text("other")
        self.assertNotEqual(0, self.run_script().returncode)
        self.assertEqual("other", (self.new / "u/ab/a video.mp4").read_text())

    def test_no_marker_when_the_cache_cannot_be_dropped(self):
        stubs = self.old.parent / "bin"
        stubs.mkdir()
        (stubs / "dd").write_text("#!/bin/sh\nexit 1\n")
        (stubs / "dd").chmod(0o755)
        done = self.run_script(f"{stubs}:/usr/bin:/bin")
        self.assertNotEqual(0, done.returncode)
        self.assertIn("COPY_FAILED cannot drop the cache", done.stdout)
        self.assertFalse((self.new / ".copied-from-volume").exists())


if __name__ == "__main__":
    unittest.main()
