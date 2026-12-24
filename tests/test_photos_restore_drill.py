#!/usr/bin/env python3
"""Run the restore step of the photos restore drill against fake data.

The step is an init container script in
platform-gitops/infra-components/data/photos/restore-drill.yaml. It must
succeed only when the database rows and the media files equal the copy, and
fail the pod on anything else. psql is a stub that answers from environment
variables; restoring a real database is the drill's own job.

Needs bash and GNU coreutils (Linux CI).
"""
import gzip
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "platform-gitops/infra-components/data/photos/restore-drill.yaml"

# The first row of asset looks like a COPY header on purpose.
DUMP = """SELECT pg_catalog.set_config('search_path', '', false);
COPY public.asset (id, name) FROM stdin;
COPY public.fake (id) FROM stdin;
2\tb
\\.
COPY public."user" (id) FROM stdin;
9
\\.
COPY public.empty (id) FROM stdin;
\\.
"""

PSQL = r"""#!/bin/bash
q=""; while [ $# -gt 0 ]; do [ "$1" = --command ] && q=$2; shift; done
case "$q" in
  "") cat > "$STUB_LOG"; exit ${STUB_LOAD_RC:-0} ;;
  *pg_tables*) echo ${STUB_TABLES:-0} ;;
  *public.asset) echo ${STUB_ASSETS:-2} ;;
  *'public."user"') echo 1 ;;
  *public.empty) echo 0 ;;
  *) echo "unexpected query: $q" >&2; exit 1 ;;
esac
"""


def script() -> str:
    m = re.search(r"\n( *)# drill-restore: start.*?\n(.*?)\n *# drill-restore: end", SRC.read_text(), re.S)
    if not m:
        raise SystemExit("drill-restore block not found in restore-drill.yaml")
    return "\n".join(line[len(m.group(1)):] for line in m.group(2).split("\n")) + "\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def case(name, want_ok, expect, prepare=None, **env):
    with tempfile.TemporaryDirectory() as d:
        t = Path(d)
        run = t / "backup/run-1"
        photo = run / "media/upload/u1/a.jpg"
        photo.parent.mkdir(parents=True)
        photo.write_bytes(b"jpeg")
        dump = gzip.compress(DUMP.encode())
        (run / "dump.sql.gz").write_bytes(dump)
        (run / "DUMP.SHA256").write_text(f"{sha(dump)}  dump.sql.gz\n")
        (run / "SHA256SUMS").write_text(f"{sha(b'jpeg')}  ./upload/u1/a.jpg\n")
        (run / "STARTED").write_text("2026-12-24T00:00:00Z\n")
        (run / "COMPLETE").write_text("2026-12-24T00:01:00Z\n")
        (t / "target").mkdir()
        (t / "bin").mkdir()
        (t / "bin/psql").write_text(PSQL)
        (t / "bin/psql").chmod(0o755)
        if prepare:
            prepare(run, t / "target")
        r = subprocess.run(
            ["bash", "-c", script()], capture_output=True, text=True, timeout=30,
            env=dict(os.environ, DRILL_RUN="1", DRILL_BACKUP=str(t / "backup"), DRILL_TARGET=str(t / "target"),
                     DRILL_PGBIN=str(t / "bin"), STUB_LOG=str(t / "loaded.sql"), **env))
        out = r.stdout + r.stderr
        marker = (t / "target/RESTORED").exists()
        ok = expect in out and (r.returncode == 0) == want_ok and marker == want_ok
        if expect == "DRILL_RESTORE_OK":
            sql = (t / "loaded.sql").read_text()
            ok = (ok and "'public, pg_catalog', true" in sql and "'search_path', ''" not in sql
                  and (t / "target/media/upload/u1/a.jpg").read_bytes() == b"jpeg" and "tables=3" in out)
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"\nrc={r.returncode}\n{out}"))
        return ok


results = [
    case("a good copy is restored", True, "DRILL_RESTORE_OK"),
    case("a finished restore is not repeated", True, "already done",
         lambda run, target: (target / "RESTORED").write_text("then\n"), STUB_LOAD_RC="3"),
    case("an incomplete copy is refused", False, "step=copy-complete",
         lambda run, target: (run / "COMPLETE").write_text("")),
    case("a damaged dump is refused", False, "step=dump-checksum",
         lambda run, target: (run / "dump.sql.gz").write_bytes(gzip.compress(b"other"))),
    case("a damaged media file fails the step", False, "step=media",
         lambda run, target: (run / "media/upload/u1/a.jpg").write_bytes(b"jpeX")),
    case("a database that is not empty is refused", False, "step=empty-database", STUB_TABLES="5"),
    case("a failed load fails the step", False, "step=load-dump", STUB_LOAD_RC="3"),
    case("a missing row fails the step", False, "public.asset: dump 2, restored 1", STUB_ASSETS="1"),
]
sys.exit(0 if all(results) else 1)
