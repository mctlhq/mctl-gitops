"""The share canary of the photos pilot succeeds only if it read something.

The command comes out of data/photos/share-probe.yaml and runs against a file
in a temporary directory. dd and timeout are stubs: the stub dd, like BusyBox
dd, exits 0 on an empty file.
"""

import os
import pathlib
import subprocess
import tempfile
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "platform-gitops/infra-components/data/photos/share-probe.yaml"
CRONJOB = yaml.safe_load(MANIFEST.read_text())
COMMAND = CRONJOB["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]["command"]
TARGET = "/data/upload/.immich"

STUBS = {
    # The deadline is one second here, whatever the manifest says.
    "timeout": """shift
"$@" & pid=$!
(sleep 1; kill "$pid") >/dev/null 2>&1 & watcher=$!
wait "$pid"; status=$?
kill "$watcher" 2>/dev/null
exit "$status"
""",
    "dd": """for a in "$@"; do case "$a" in if=*) f=${a#if=};; of=*) o=${a#of=};; esac; done
cat "$f" > "${o:-/dev/stdout}" || exit 1
[ -z "$STUB_HANG" ] || exec sleep "$STUB_HANG"
exit "${STUB_DD:-0}"
""",
}


class ShareProbe(unittest.TestCase):
    def run_probe(self, content, **env):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            for name, body in STUBS.items():
                (tmp / name).write_text("#!/bin/sh\n" + body + "\n")
                (tmp / name).chmod(0o755)
            share = tmp / ".immich"
            if content is not None:
                share.write_bytes(content)
            command = [a.replace(TARGET, str(share)) for a in COMMAND]
            self.assertNotEqual(command, COMMAND, "the probe no longer reads " + TARGET)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", **env}
            return subprocess.run(command, env=env, capture_output=True, timeout=30).returncode

    def test_read_succeeds(self):
        self.assertEqual(self.run_probe(b"1766745600000"), 0)

    def test_empty_file_fails(self):
        self.assertNotEqual(self.run_probe(b""), 0)

    def test_missing_file_fails(self):
        self.assertNotEqual(self.run_probe(None), 0)

    def test_failed_read_fails(self):
        self.assertNotEqual(self.run_probe(b"", STUB_DD="1"), 0)

    def test_read_killed_after_some_bytes_fails(self):
        self.assertNotEqual(self.run_probe(b"1766745600000", STUB_HANG="10"), 0)

    def test_error_after_some_bytes_fails(self):
        self.assertNotEqual(self.run_probe(b"1766745600000", STUB_DD="1"), 0)

    def test_reads_past_the_cache(self):
        self.assertIn("iflag=direct", " ".join(COMMAND))


if __name__ == "__main__":
    unittest.main()
