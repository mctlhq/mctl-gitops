#!/usr/bin/env python3
"""Run the photos restore-drill backup hook against fake data.

The hook is an init container script in
platform-gitops/bootstrap/templates/data/photos.yaml. It must report a copy
as complete only when every step succeeded, never block the server (exit 0,
one time budget), and never let two runs write the same copy. Each case is
checked both ways: the good input passes and the broken one is reported.

Needs bash and GNU coreutils (Linux CI).
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "platform-gitops/bootstrap/templates/data/photos.yaml"


def script() -> str:
    text = SRC.read_text()
    m = re.search(r"\n( *)# drill-backup: start.*?\n(.*?)\n *# drill-backup: end", text, re.S)
    if not m:
        raise SystemExit("drill-backup block not found in photos.yaml")
    indent = len(m.group(1))
    return "\n".join(line[indent:] for line in m.group(2).split("\n")) + "\n"


def run(tmp: Path, *, dump="ok", budget="20", extra_env=None):
    pg = tmp / "pgbin"
    pg.mkdir(exist_ok=True)
    (pg / "pg_isready").write_text("#!/bin/sh\nexit 0\n")
    body = {
        "ok": "#!/bin/sh\nhead -c 40000 /dev/urandom | od -An -tx1\n",
        "fail": "#!/bin/sh\necho partial\nexit 3\n",
        "hang": "#!/bin/sh\nsleep 8\n",
    }[dump]
    (pg / "pg_dump").write_text(body)
    for f in pg.iterdir():
        f.chmod(0o755)
    env = dict(os.environ, DRILL_RUN="1", DRILL_ROOT=str(tmp / "backup"), DRILL_SRC=str(tmp / "data"),
               DRILL_PGBIN=str(pg), DRILL_BUDGET=budget, DRILL_MIN_DUMP="1000")
    env.update(extra_env or {})
    r = subprocess.run(["bash", "-c", script()], env=env, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


def fresh(tmp: Path):
    (tmp / "backup").mkdir()
    up = tmp / "data" / "upload" / "u1"
    up.mkdir(parents=True)
    (up / "a.jpg").write_bytes(b"jpeg-bytes" * 100)
    (tmp / "data" / "upload" / ".immich").write_text("")


failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "\n" + detail))
    if not ok:
        failures.append(name)


with tempfile.TemporaryDirectory() as d:
    t = Path(d); fresh(t)
    rc, out = run(t)
    done = t / "backup/run-1/COMPLETE"
    check("a good copy is reported and marked complete",
          rc == 0 and "DRILL_BACKUP_OK" in out and done.is_file() and done.stat().st_size > 0
          and (t / "backup/run-1/media/upload/u1/a.jpg").read_bytes() == b"jpeg-bytes" * 100
          and "./upload/u1/a.jpg" in out and not (t / "backup/.lock-1").exists(), out)
    rc, out = run(t, dump="fail")
    check("a complete copy is not taken again", rc == 0 and "already complete" in out, out)

with tempfile.TemporaryDirectory() as d:
    t = Path(d); fresh(t)
    rc, out = run(t, dump="fail")
    check("a failed dump exits 0, reports FAILED and leaves no marker",
          rc == 0 and "DRILL_BACKUP_FAILED" in out and "DRILL_BACKUP_OK" not in out
          and not (t / "backup/run-1/COMPLETE").exists() and not (t / "backup/.lock-1").exists(), out)
    rc, out = run(t)
    check("the next run after a failure succeeds", rc == 0 and "DRILL_BACKUP_OK" in out, out)

with tempfile.TemporaryDirectory() as d:
    t = Path(d); fresh(t)
    rc, out = run(t, dump="hang", budget="3")
    check("a hanging step ends at the budget with exit 0 and no marker",
          rc == 0 and "timed out" in out and not (t / "backup/run-1/COMPLETE").exists(), out)

with tempfile.TemporaryDirectory() as d:
    t = Path(d); fresh(t)
    (t / "backup/.lock-1").mkdir()
    rc, out = run(t)
    check("a second run does not write while another holds the lock",
          rc == 0 and "holds the lock" in out and not (t / "backup/run-1").exists(), out)

with tempfile.TemporaryDirectory() as d:
    t = Path(d); fresh(t)
    (t / "backup/run-1").mkdir()
    (t / "backup/run-1/COMPLETE").write_text("")
    rc, out = run(t)
    check("an empty marker is not proof of a complete copy", rc == 0 and "DRILL_BACKUP_OK" in out, out)

sys.exit(1 if failures else 0)
