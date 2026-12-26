"""The scripts of the photos off-site copy fail when the copy is not good.

The scripts come out of the ConfigMap in data/photos/offsite-backup.yaml and
run against stub pg_dump, psql and restic binaries in a temporary directory.
Every failure that a silent backup job would hide has to end in a non-zero
exit code, because the alerts only see whether the Job succeeded.
"""

import os
import pathlib
import sqlite3
import subprocess
import tempfile
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "platform-gitops/infra-components/data/photos/offsite-backup.yaml"
DOCS = [d for d in yaml.safe_load_all(MANIFEST.read_text()) if d]
SCRIPTS = next(d for d in DOCS if d["kind"] == "ConfigMap")["data"]

STUBS = {
    "pg_isready": 'exit "${STUB_READY:-0}"',
    "pg_dump": """for a in "$@"; do case "$a" in --file=*) f=${a#--file=};; esac; done
echo "CREATE TABLE asset();" > "$f"
[ -n "${STUB_CUT:-}" ] || echo "-- PostgreSQL database dump complete" >> "$f"
exit "${STUB_DUMP:-0}"
""",
    # Runs the shell line of dump.sql, as psql does, and writes the list.
    "psql": """while [ $# -gt 0 ]; do [ "$1" = -f ] && f=$2; shift; done
sed -n 's/^\\\\! //p' "$f" | sh
printf '%s\\n' "$ORIG/a b.jpg" "$ORIG/c.jpg" > "$(sed -n 's/^\\\\o \\(.*\\)/\\1/p' "$f")"
echo "${STUB_ROWS:-2}"
exit "${STUB_PSQL:-0}"
""",
    "restic": """case "$1" in
backup)
  [ -n "${STUB_NO_ID:-}" ] ||
    echo '{"message_type":"summary","files_new":2,"snapshot_id":"0a1b"}'
  exit "${STUB_BACKUP:-0}";;
ls)
  [ -z "${STUB_LS_EMPTY:-}" ] || exit 0
  find "$ORIG" -type f | sed 's/^/-rwxrwxrwx  1000  1000     12 2026-12-26 10:22:11 /'
  find "$ORIG" -type d | sed 's/^/drwxrwxrwx  1000  1000      0 2026-12-26 10:22:11 /'
  exit "${STUB_LS:-0}";;
snapshots) echo "$STUB_SNAPSHOTS"; exit "${STUB_LIST:-0}";;
check) echo "$@"; exit "${STUB_CHECK:-0}";;
esac
""",
}


class Scripts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.orig = self.dir / "data/upload"
        for d in ("bin", "dump", "work", "data/upload"):
            (self.dir / d).mkdir(parents=True)
        for name, body in STUBS.items():
            f = self.dir / "bin" / name
            f.write_text("#!/bin/sh\n" + body)
            f.chmod(0o755)
        (self.orig / ".immich").write_text("1")
        (self.orig / "a b.jpg").write_text("a")
        (self.orig / "c.jpg").write_text("c")

    def local(self, name):
        text = SCRIPTS[name].replace("/scripts/dump.sql", f"{self.dir}/dump-local.sql")
        for path in ("/dump/", "/work/", "/data/upload"):
            text = text.replace(path, f"{self.dir}{path}")
        return text

    def run_script(self, name, **env):
        (self.dir / "dump-local.sql").write_text(self.local("dump.sql"))
        text = self.local(name)
        env = {
            "PATH": f"{self.dir}/bin:{os.environ['PATH']}",
            "ORIG": str(self.orig),
            "STUB_SNAPSHOTS": '[{"short_id":"0a1b"}]',
            "DB_TRIES": "2",
            "DB_WAIT": "0",
            **env,
        }
        return subprocess.run(
            ["sh", "-c", text], env=env, capture_output=True, text=True, timeout=30
        )

    def good(self, name, marker, **env):
        r = self.run_script(name, **env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(marker, r.stdout)

    def bad(self, name, marker, **env):
        r = self.run_script(name, **env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("_OK", r.stdout)
        self.assertIn(marker, r.stdout)

    def test_dump(self):
        self.good("dump.sh", "DUMP_OK")
        self.assertTrue((self.dir / "dump/immich.sql").exists())

    def test_dump_failures(self):
        for marker, env in {
            "does not answer": {"STUB_READY": "2"},
            "pg_dump": {"STUB_DUMP": "1"},
            "not complete": {"STUB_CUT": "1"},
            "psql": {"STUB_PSQL": "1"},
            "list of originals is not complete": {"STUB_ROWS": "3"},
        }.items():
            with self.subTest(marker):
                self.bad("dump.sh", marker, **env)
                self.assertFalse((self.dir / "dump/immich.sql").exists())

    def test_backup(self):
        self.good("dump.sh", "DUMP_OK")
        self.good("backup.sh", "BACKUP_OK snapshot=0a1b")

    def test_backup_failures(self):
        self.bad("backup.sh", "no database dump")
        self.good("dump.sh", "DUMP_OK")
        for marker, env in {
            "restic exit code 3": {"STUB_BACKUP": "3"},
            "no snapshot": {"STUB_NO_ID": "1"},
            "cannot be listed": {"STUB_LS": "1"},
            "went away": {"STUB_LS_EMPTY": "1"},
        }.items():
            with self.subTest(marker):
                self.bad("backup.sh", marker, **env)

    def test_backup_with_a_listing_read_in_part(self):
        stub = self.dir / "bin/sed"
        stub.write_text(
            '#!/bin/sh\n/usr/bin/env -i /usr/bin/sed "$@" || exit\n'
            'case "$*" in */list) exit 4;; esac\n'
        )
        stub.chmod(0o755)
        self.good("dump.sh", "DUMP_OK")
        self.bad("backup.sh", "the listing cannot be read")

    def test_backup_without_a_known_original(self):
        self.good("dump.sh", "DUMP_OK")
        (self.orig / "a b.jpg").unlink()
        self.bad("backup.sh", "1 originals in the database are not in the copy")

    def test_backup_with_a_directory_in_place_of_an_original(self):
        self.good("dump.sh", "DUMP_OK")
        (self.orig / "c.jpg").unlink()
        (self.orig / "c.jpg").mkdir()
        self.bad("backup.sh", "1 originals in the database are not in the copy")

    def test_backup_with_an_empty_marker(self):
        self.good("dump.sh", "DUMP_OK")
        (self.orig / ".immich").write_text("")
        self.good("backup.sh", "BACKUP_OK")

    def test_the_dump_and_the_list_share_a_snapshot(self):
        sql = SCRIPTS["dump.sql"]
        order = ["REPEATABLE READ", "pg_export_snapshot", '--snapshot="$SNAPSHOT"', "SELECT \"orig", "COMMIT"]
        self.assertEqual(sorted(order, key=sql.index), order)

    def test_backup_of_an_empty_mount_point(self):
        self.good("dump.sh", "DUMP_OK")
        (self.orig / ".immich").unlink()
        self.bad("backup.sh", "share is not mounted")

    def test_the_list_leaves_out_only_external_and_derived_files(self):
        # An Android motion photo has a second row under /data/encoded-video,
        # outside the share. Counting it would fail every run.
        sql = SCRIPTS["dump.sql"]
        query = sql[sql.index('SELECT "originalPath"') :].split(";")[0]
        db = sqlite3.connect(":memory:")
        db.execute('CREATE TABLE asset ("originalPath" TEXT, "isExternal" BOOL)')
        db.executemany(
            "INSERT INTO asset VALUES (?, ?)",
            [
                ("/data/upload/u/a.jpg", 0),
                ("/data/library/u/b.jpg", 0),
                ("/data/encoded-video/u/x-MP.mp4", 0),
                ("/mnt/external/c.jpg", 1),
            ],
        )
        rows = db.execute(query)
        self.assertEqual(
            [r[0] for r in rows], ["/data/library/u/b.jpg", "/data/upload/u/a.jpg"]
        )

    def test_check(self):
        self.good("check.sh", "CHECK_OK")
        self.bad("check.sh", "restic check, part", STUB_CHECK="1")
        self.bad("check.sh", "cannot be listed", STUB_LIST="1")
        for empty in ("[]", "null", ""):
            self.bad("check.sh", "no backup to check", STUB_SNAPSHOTS=empty)

    def test_check_part_for_every_week(self):
        stub = self.dir / "bin/date"
        parts = set()
        for week in range(1, 54):
            stub.write_text(f"#!/bin/sh\necho {week:02d}\n")
            stub.chmod(0o755)
            out = self.run_script("check.sh").stdout
            parts.add(int(out.split("CHECK_OK part=")[1].split("/")[0]))
        self.assertEqual(parts, set(range(1, 27)))


class Manifest(unittest.TestCase):
    def test_nothing_deletes_from_the_repository(self):
        for name, text in SCRIPTS.items():
            for word in ("forget", "prune", "unlock"):
                self.assertNotIn(word, text, name)

    def test_mounts(self):
        for cron in (d for d in DOCS if d["kind"] == "CronJob"):
            pod = cron["spec"]["jobTemplate"]["spec"]["template"]["spec"]
            claims = [
                v["persistentVolumeClaim"]["claimName"]
                for v in pod["volumes"]
                if "persistentVolumeClaim" in v
            ]
            # photos-media and data-photos-db-0 must never be mounted here.
            self.assertLessEqual(set(claims), {"photos-upload"})
            for c in pod["containers"] + pod.get("initContainers", []):
                for m in c["volumeMounts"]:
                    if m["name"] == "originals":
                        self.assertTrue(m["readOnly"])


if __name__ == "__main__":
    unittest.main()
