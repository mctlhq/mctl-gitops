#!/usr/bin/env python3
"""The zitadel-iac run applies family data only if ESO synced it after the run started.

Runs helm-charts/zitadel-iac/files/wait-family.sh, the script the pod runs,
with stubbed `date` and `sleep` (a fake clock) and a directory laid out like a
mounted Secret. ESO keeps the old Secret when it cannot read Vault, so a
revocation must either reach the run or fail it.

The last test removes the protection from the script and expects the old data
to get through: without that the refusals here would prove nothing.
"""

import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHART = ROOT / "platform-gitops/helm-charts/zitadel-iac"
SCRIPT = (CHART / "files/wait-family.sh").read_text()
START = 1_000_000

OLD = '{"p1":"granted"}'
NEW = '{"p1":"withdrawn"}'

DATE_STUB = '#!/bin/sh\ncat "$STATE/clock"\n'
# Advances the clock, then lets the scenario change the mounted Secret.
SLEEP_STUB = """#!/bin/sh
now=$(($(cat "$STATE/clock") + $1))
echo "$now" >"$STATE/clock"
if [ -f "$STATE/at" ] && [ "$now" -ge "$(cat "$STATE/at")" ]; then
  rm "$STATE/at"
  ln -sfn "$STATE/next" "$STATE/secret/next.tmp"
  rm "$STATE/secret/..data"
  mv "$STATE/secret/next.tmp" "$STATE/secret/..data"
fi
"""


def revision(path, stamp, data):
    path.mkdir()
    if stamp is not None:
        (path / "synced_at").write_text(stamp)
    (path / "family.json").write_text(data)


def run(first, later=None, script=SCRIPT):
    """first: (stamp, data) mounted at start. later: (seconds, stamp, data)."""
    with tempfile.TemporaryDirectory() as tmp:
        state = pathlib.Path(tmp)
        (state / "clock").write_text(f"{START}\n")
        (state / "secret").mkdir()
        revision(state / "first", *first)
        (state / "secret/..data").symlink_to(state / "first")
        if later:
            after, stamp, data = later
            (state / "at").write_text(f"{START + after}\n")
            revision(state / "next", stamp, data)
        (state / "bin").mkdir()
        for name, body in (("date", DATE_STUB), ("sleep", SLEEP_STUB)):
            (state / "bin" / name).write_text(body)
            (state / "bin" / name).chmod(0o755)
        return subprocess.run(
            ["/bin/sh", "-c", f'set -eu\n{script}\nwait_for_fresh_family "$STATE/secret"\n'
             'printf "APPLIED %s\\n" "$TF_VAR_family_users"\n'],
            env={"PATH": f"{state / 'bin'}:/usr/bin:/bin", "STATE": str(state)},
            capture_output=True,
            text=True,
            timeout=60,
        )


class FamilyWait(unittest.TestCase):
    def assert_refused(self, result):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("refusing", result.stdout)
        self.assertNotIn("APPLIED", result.stdout)

    def assert_applied(self, result, data):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"APPLIED {data}\n", result.stdout)

    def test_secret_that_is_never_refreshed_is_refused(self):
        # ESO cannot read Vault: synced moments before the run, then frozen.
        self.assert_refused(run((str(START - 5), OLD)))

    def test_revocation_synced_after_the_start_is_applied(self):
        self.assert_applied(run((str(START - 5), OLD), (120, str(START + 100), NEW)), NEW)

    def test_refresh_inside_the_margin_is_not_enough(self):
        # Its Vault read may have preceded the start.
        self.assert_refused(run((str(START - 5), OLD), (30, str(START + 89), OLD)))

    def test_margin_boundary_is_accepted(self):
        self.assert_applied(run((str(START - 5), OLD), (100, str(START + 90), NEW)), NEW)

    def test_missing_or_unreadable_stamp_is_refused(self):
        for stamp in (None, "", "2999-01-01T00:00:00Z", "-1"):
            with self.subTest(stamp=stamp):
                self.assert_refused(run((stamp, OLD)))

    def test_without_the_protection_the_old_data_gets_through(self):
        broken = SCRIPT.replace("margin=90", "margin=-3600")
        self.assertNotEqual(broken, SCRIPT)
        self.assert_applied(run((str(START - 5), OLD), script=broken), OLD)


class Wiring(unittest.TestCase):
    def test_pod_runs_the_script_before_tofu_and_takes_no_family_env(self):
        pod = (CHART / "templates/_pod.tpl").read_text()
        self.assertIn('.Files.Get "files/wait-family.sh"', pod)
        self.assertLess(pod.index("wait_for_fresh_family /family"), pod.index("tofu init"))
        self.assertIn("secretName: zitadel-iac-family", pod)
        self.assertNotIn("TF_VAR_family", pod)

    def test_eso_stamps_every_render_in_unix_time(self):
        manifest = (ROOT / "platform-gitops/infra-components/identity/zitadel/externalsecret.yaml").read_text()
        family = next(d for d in manifest.split("\n---\n") if "\n  name: zitadel-iac-family\n" in d)
        self.assertIn("synced_at: '{{ now | unixEpoch }}'", family)
        self.assertIn("refreshInterval: 30s", family)


if __name__ == "__main__":
    unittest.main()
