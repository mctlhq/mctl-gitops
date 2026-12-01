"""release-gate-watch.yml: a violation alerts, and only a violation says so.

The Verify step is extracted from the workflow and run the way GitHub runs it,
under bash -e, against a converged tree and against deliberate mutations of it.
"""
import copy
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
WF = ROOT / ".github/workflows/release-gate-watch.yml"
doc = yaml.safe_load(WF.read_text())
STEPS = doc["jobs"]["verify"]["steps"]
VERIFY = [s for s in STEPS if s.get("id") == "verify"][0]["run"]
GATE = "platform-gitops/release-gates.yaml"
failures = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {name}")
    if not cond:
        failures.append(f"{name}: {detail}")


def tree(tmp):
    gate = yaml.safe_load((ROOT / GATE).read_text())
    (tmp / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/release-gate.py", tmp / "scripts/release-gate.py")
    (tmp / GATE).parent.mkdir(parents=True)
    shutil.copy(ROOT / GATE, tmp / GATE)
    for g in gate["gates"]:
        for p in g["paths"]:
            (tmp / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / p, tmp / p)
    for h in gate["version_holds"]:
        (tmp / h["file"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / h["file"], tmp / h["file"])
    return gate["gates"][0]["paths"]


def run(mutate=None, script=VERIFY):
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        paths = tree(tmp)
        if mutate:
            mutate(tmp, paths)
        out = tmp / "gh_output"
        out.touch()
        s = tmp / "step.sh"
        s.write_text(script)
        r = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", str(s)], cwd=tmp,
                           capture_output=True, text=True, env={**os.environ, "GITHUB_OUTPUT": str(out)})
        return r.returncode, out.read_text()


def lower_one(tmp, paths):
    v = tmp / paths[0]
    data = yaml.safe_load(v.read_text())
    v.write_text(v.read_text().replace(f'tag: "{data["image"]["tag"]}"', 'tag: "0.0.1"'))


def no_script(tmp, paths):
    (tmp / "scripts/release-gate.py").unlink()


def no_gate(tmp, paths):
    (tmp / GATE).unlink()


rc, out = run()
check("a converged tree passes with no state", rc == 0 and "state=" not in out, f"{rc} {out}")
rc, out = run(lower_one)
check("a drifted group is a violation and goes red", rc == 6 and "state=violated" in out, f"{rc} {out}")
rc, out = run(no_gate)
check("an unreadable gate is a violation and goes red", rc == 6 and "state=violated" in out, f"{rc} {out}")
rc, out = run(no_script)
check("a check that did not run goes red but is no violation",
      rc != 0 and "state=violated" not in out, f"{rc} {out}")

# Remove each part in turn: the alert keys on the state, and bash -e must not
# end the step before it is written.
FORM = "python3 scripts/release-gate.py verify || rc=$?"
assert FORM in VERIFY
rc, out = run(lower_one, script=VERIFY.replace(FORM, "python3 scripts/release-gate.py verify\nrc=$?"))
check("mutant caught: a bare call loses the state under bash -e", "state=violated" not in out, out)
rc, out = run(lower_one, script=VERIFY.replace("state=violated", "state=clean"))
check("mutant caught: the violation state is what the alert keys on", "state=violated" not in out, out)

# The ledger step (mctlhq/mctl-api#1022 S4b), run under bash -e with a stub in
# place of release-ledger-shadow.py: each exit code must land in its own state.
LEDGER_STEPS = doc["jobs"]["ledger"]["steps"]
LEDGER = [s for s in LEDGER_STEPS if s.get("id") == "ledger"][0]["run"]


def ledger_run(code, script=LEDGER):
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        (tmp / "scripts").mkdir()
        (tmp / "scripts/release-ledger-shadow.py").write_text(f"import sys\nsys.exit({code})\n")
        out = tmp / "gh_output"
        out.touch()
        (tmp / "step.sh").write_text(script)
        r = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", str(tmp / "step.sh")], cwd=tmp,
                           capture_output=True, text=True,
                           env={**os.environ, "GITHUB_OUTPUT": str(out), "BEFORE": "a" * 40, "SHA": "b" * 40})
        return r.returncode, out.read_text()


rc, out = ledger_run(0)
check("ledger: approved or shadow passes with no state", rc == 0 and "state=" not in out, f"{rc} {out}")
rc, out = ledger_run(6)
check("ledger: an unapproved enforced write is a violation", rc == 6 and "state=violated" in out, f"{rc} {out}")
rc, out = ledger_run(7)
check("ledger: an unreadable ledger is unknown, never clean",
      rc == 7 and "state=unknown" in out and "violated" not in out, f"{rc} {out}")
rc, out = ledger_run(1)
check("ledger: a crash goes red but is no violation", rc == 1 and "state=" not in out, f"{rc} {out}")
LFORM = "|| rc=$?"
assert LEDGER.count(LFORM) == 1
rc, out = ledger_run(6, LEDGER.replace(LFORM, "\nrc=$?"))
check("mutant caught: a bare ledger call loses the state under bash -e", "state=violated" not in out, out)

on = doc.get(True) or doc.get("on")
check("runs on every push to main", on["push"]["branches"] == ["main"])
check("runs daily, independent of pushes", bool(on["schedule"]))
by_name = {s.get("name", ""): s for s in STEPS}
viol = by_name["Notify Telegram - gate violated"]["if"]
other = by_name["Notify Telegram - the check itself failed"]["if"]
check("the violation alert needs the violated state", "== 'violated'" in viol and "failure()" in viol)
check("the other alert excludes it", "!= 'violated'" in other and "failure()" in other)
check("a pull request never alerts", "!= 'pull_request'" in viol and "!= 'pull_request'" in other)
changed = by_name["Notify Telegram - gated content changed"]["if"]
check("a pull request never alerts about changed content either", "!= 'pull_request'" in changed and "failure()" in changed)


def fires(expr, verify, diff, outcome="success", event="push"):
    """Evaluate a notify `if:` for one combination of step outputs (unset is '').

    `outcome` is verify's step outcome: success, failure (it ran and refused or
    crashed) or skipped.
    """
    py = (expr.replace("&&", " and ").replace("||", " or ")
          .replace("failure()", "True")
          .replace("github.event_name", repr(event))
          .replace("steps.verify.outputs.state", repr(verify))
          .replace("steps.verify.outcome", repr(outcome))
          .replace("steps.diff.outputs.state", repr(diff)))
    return bool(eval(py, {"__builtins__": {}}))


def which(verify, diff, outcome="success"):
    return [n for n, e in (("violated", viol), ("changed", changed), ("could-not-run", other))
            if fires(e, verify, diff, outcome)]


check("main broken alerts as a violation, whatever the diff says",
      which("violated", "", "failure") == ["violated"] and which("violated", "violated", "failure") == ["violated"],
      str(which("violated", "", "failure")))
check("changed gated content with a verified main gets its own text, once",
      which("", "violated", "success") == ["changed"], str(which("", "violated", "success")))
check("changed content with a verify that crashed is could-not-run, never 'main still holds'",
      which("", "violated", "failure") == ["could-not-run"], str(which("", "violated", "failure")))
check("changed content with a verify that was skipped is could-not-run",
      which("", "violated", "skipped") == ["could-not-run"], str(which("", "violated", "skipped")))
check("an unreadable diff is could-not-run, never a violation, never clean",
      which("", "unknown", "success") == ["could-not-run"], str(which("", "unknown", "success")))
check("a failure with no state is could-not-run", which("", "", "failure") == ["could-not-run"], str(which("", "", "failure")))
check("no notify fires on a pull request",
      not any(fires(e, v, d, o, "pull_request") for e in (viol, changed, other)
              for v in ("", "violated") for d in ("", "violated", "unknown") for o in ("success", "failure", "skipped")))
lby = {s.get("name", ""): s for s in LEDGER_STEPS}
lviol = lby["Notify Telegram - ledger violated"]["if"]
lother = lby["Notify Telegram - ledger check could not run"]["if"]
check("a ledger violation alerts as a violation",
      "failure()" in lviol and "steps.ledger.outputs.state == 'violated'" in lviol, lviol)
check("the ledger could-not-run alert excludes a violation, so unknown lands there",
      "failure()" in lother and "steps.ledger.outputs.state != 'violated'" in lother, lother)
check("the ledger step has no if of its own: it is the job's first judgement",
      "if" not in [s for s in LEDGER_STEPS if s.get("id") == "ledger"][0], "")
check("verify no longer carries the ledger step", not [s for s in STEPS if s.get("id") == "ledger"])


def isolation(d):
    """OIDC isolation (P3 of #2774): only the push-only ledger job may mint a token."""
    jobs = d["jobs"]
    top = d.get("permissions") or {}
    led = jobs.get("ledger", {})
    return [
        ("the workflow grants no id-token at the top", "id-token" not in top),
        ("the ledger job runs only on a push", led.get("if", "").strip() == "github.event_name == 'push'"),
        ("the ledger job may mint the reader token and reads contents only",
         led.get("permissions") == {"contents": "read", "id-token": "write"}),
        ("no other job may mint a token",
         all("id-token" not in (j.get("permissions") or {}) for n, j in jobs.items() if n != "ledger")),
        ("every job other than ledger declares no write-all/read-all shorthand",
         all(isinstance(j.get("permissions", {}), dict) for j in jobs.values())),
    ]


for name, ok in isolation(doc):
    check(name, ok)


def mutate(fn):
    d = copy.deepcopy(doc)
    fn(d)
    return d


ISO_MUTANTS = {
    "id-token back on verify": lambda d: d["jobs"]["verify"].setdefault("permissions", {}).update(
        {"contents": "read", "id-token": "write"}),
    "ledger job loses its push-only if": lambda d: d["jobs"]["ledger"].pop("if"),
    "ledger job runs on any event": lambda d: d["jobs"]["ledger"].update({"if": "always()"}),
    "id-token at the workflow level": lambda d: d.setdefault("permissions", {}).update({"id-token": "write"}),
    "verify inherits write-all": lambda d: d["jobs"]["verify"].update({"permissions": "write-all"}),
}
for name, fn in ISO_MUTANTS.items():
    check(f"mutant caught: {name}", not all(ok for _, ok in isolation(mutate(fn))))

conc = doc["concurrency"]["group"]
check("a push gets its own concurrency group per commit",
      "github.sha" in conc and "github.event_name == 'push'" in conc, conc)
check("other triggers share one group per ref", "github.ref" in conc, conc)
check("no run is cancelled mid-flight", doc["concurrency"]["cancel-in-progress"] is False)
vif = by_name["Verify"].get("if", "")
check("Verify runs after a failed comparison and not when cancelled",
      "success()" in vif and "failure()" in vif and "always()" not in vif, vif)
dif = by_name["Compare content with the parent"].get("if", "")
check("the comparison runs only on a push", "github.event_name == 'push'" in dif, dif)

print()
if failures:
    print(f"{len(failures)} FAILURE(S):")
    for f in failures:
        print(" -", f[:300])
    sys.exit(1)
print("all checks passed")
