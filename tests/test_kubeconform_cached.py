#!/usr/bin/env python3
"""scripts/ci/kubeconform-cached.sh retries a failed schema download and nothing else.

Runs the real wrapper against a stub kubeconform. A download that never succeeds
must stay a failure: a schema nobody could read is not a valid manifest.
"""
import os, pathlib, subprocess, sys, tempfile
import yaml

REPO = pathlib.Path(__file__).resolve().parent.parent
WRAPPER = REPO / "scripts/ci/kubeconform-cached.sh"
WF = REPO / ".github/workflows/validate-manifests.yml"
STUB = """#!/usr/bin/env bash
echo x >> "$STATE/calls"
cat > "$STATE/stdin"
printf '%s\\n' "$*" > "$STATE/args"
if [ "$(wc -l < "$STATE/calls")" -le "$FAILS" ]; then echo "$MSG"; exit 1; fi
echo "Summary: ok"
"""
DOWNLOAD = "f.yaml - Service a failed validation: failed downloading schema at https://x: giving up after 3 attempt(s)"
HTTP_500 = "f.yaml - Service a failed validation: error while downloading schema at https://x - received HTTP status 500"
INVALID = "f.yaml - Service a is invalid: problem validating schema"
MISSING = "f.yaml - Foo a failed validation: could not find schema for Foo"
fails = []


def run(fail_times, msg, args=("-strict", "f.yaml"), stdin="", first=None):
    with tempfile.TemporaryDirectory() as d:
        stub = pathlib.Path(d, "stub")
        stub.write_text(STUB)
        stub.chmod(0o755)
        env = {**os.environ, "STATE": d, "KUBECONFORM_BIN": str(stub), "KUBECONFORM_CACHE": f"{d}/schemas",
               "KUBECONFORM_ATTEMPTS": "3", "KUBECONFORM_RETRY_DELAY": "0"}
        if first:  # an earlier call in the same job that never succeeds
            subprocess.run([str(WRAPPER), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={**env, "FAILS": "99", "MSG": first})
            pathlib.Path(d, "calls").unlink()
        r = subprocess.run([str(WRAPPER), *args], input=stdin, capture_output=True, text=True,
                           env={**env, "FAILS": str(fail_times), "MSG": msg})
        return (r.returncode, len(pathlib.Path(d, "calls").read_text().splitlines()), r.stdout,
                pathlib.Path(d, "stdin").read_text(), pathlib.Path(d, "args").read_text().replace(d, "D"))


def check(cond, msg):
    if not cond:
        fails.append(msg)


rc, calls, out, _, args = run(0, "")
check((rc, calls) == (0, 1), "a passing run must run once and pass")
check(args.startswith("-cache D/schemas -strict"), f"the cache must be passed on, got {args!r}")
for msg in (DOWNLOAD, HTTP_500):
    rc, calls, out, _, _ = run(2, msg)
    check((rc, calls) == (0, 3), f"must retry until the download works: {msg}")
    check(msg not in out, "a retried attempt must not leave its errors in the output")
    rc, calls, out, _, _ = run(99, msg)
    check((rc, calls) == (1, 3) and msg in out, f"must fail when the attempts run out: {msg}")
for msg in (INVALID, MISSING):
    rc, calls, out, _, _ = run(99, msg)
    check((rc, calls) == (1, 1) and msg in out, f"must fail at once: {msg}")
rc, calls, *_ = run(99, DOWNLOAD, first=DOWNLOAD)
check((rc, calls) == (1, 1), "after one call gave up, later calls must try once and still fail")
rc, calls, *_ = run(2, DOWNLOAD, first=INVALID)
check((rc, calls) == (0, 3), "an invalid manifest must not switch off the retries of later calls")
rc, calls, _, stdin, _ = run(2, DOWNLOAD, ("-strict", "-"), "kind: A\n")
check((rc, calls, stdin) == (0, 3, "kind: A\n"), "stdin must reach the last attempt too")

wf = yaml.safe_load(WF.read_text())
check(wf["env"]["SCHEMA_LOCATION"].startswith("http"), "SCHEMA_LOCATION must start with http, or kubeconform reads it as a path")
for job, spec in wf["jobs"].items():
    steps = spec["steps"]
    uses = [s.get("uses", "") for s in steps]
    runs = "\n".join(s.get("run", "") for s in steps)
    if "kubeconform " in runs or "validate-glovo-m1-staging.py" in runs:
        check("./.github/actions/setup-kubeconform" in uses, f"{job}: calls kubeconform without setup-kubeconform")
        check(any(s.get("uses") == "./.github/actions/save-kubeconform-schemas" and s.get("if") == "always()" for s in steps),
              f"{job}: does not save the schema cache with if: always()")
    check("-schema-location default" not in runs, f"{job}: uses the unpinned default schemas")

if fails:
    sys.exit("\n".join(f"FAIL: {m}" for m in fails))
print("ok: kubeconform-cached retries only failed downloads, and every kubeconform job is cached")
