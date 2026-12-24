"""build-image.yaml "Validate inputs": control-character and shape guard for
git_ref / image_name / image_tag, and the pull-request-ref classification that
withholds the github_token BuildKit secret and the App token
(mctlhq/mctl-gitops#1029 items 1 and 3, #764).

Runs the step's own script, extracted from the workflow, under bash.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

import yaml

REPO = pathlib.Path(__file__).resolve().parent.parent
WF = REPO / ".github/workflows/build-image.yaml"
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


wf = yaml.safe_load(WF.read_text())
steps = next(iter(wf["jobs"].values()))["steps"]
by_id = {s.get("id"): s for s in steps if s.get("id")}
step = by_id["validate"]
check(steps[0] is step, "Validate inputs must be the first step")
SCRIPT = step["run"]
for key in ("INPUT_GIT_REF", "INPUT_IMAGE_NAME", "INPUT_IMAGE_TAG"):
    check(key in step["env"], f"{key} must be bound through env, not interpolated")

OK = dict(
    INPUT_REPO="mctlhq/mctl-web", INPUT_GIT_REF="main",
    INPUT_IMAGE_NAME="ghcr.io/mctlhq/mctl-web", INPUT_IMAGE_TAG="main-abc1234",
    INPUT_DOCKERFILE_PATH="Dockerfile", INPUT_TEAM_NAME="platform",
    INPUT_COMPONENT_NAME="mctl-web", INPUT_BUILD_ID="123",
)


def run(**over):
    env = {**OK, **over}
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / "out"
        out.touch()
        p = subprocess.run(["bash", "-c", SCRIPT], env={**os.environ, **env, "GITHUB_OUTPUT": str(out)},
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr, out.read_text()


rc, log, out = run()
check(rc == 0 and "untrusted_ref=false" in out, f"plain branch: rc={rc} {log} {out}")

# Newline / control characters in the three inputs (and the rest) refuse.
for name in ("INPUT_GIT_REF", "INPUT_IMAGE_NAME", "INPUT_IMAGE_TAG", "INPUT_REPO", "INPUT_DOCKERFILE_PATH"):
    for bad in ("a\nb=c", "a\rb", "a\tb", "a\x7fb"):
        rc, log, out = run(**{name: bad})
        check(rc != 0 and "control character" in log and not out,
              f"{name}={bad!r} must be refused as a control character: rc={rc} {log}")

# Shape.
for name, bad in [("INPUT_IMAGE_TAG", "bad tag"), ("INPUT_IMAGE_TAG", "-x"), ("INPUT_IMAGE_NAME", "GHCR.io/Up"),
                  ("INPUT_IMAGE_NAME", "ghcr.io/a b"), ("INPUT_GIT_REF", "--upload-pack=x"),
                  ("INPUT_GIT_REF", "a b"), ("INPUT_GIT_REF", ""), ("INPUT_GIT_REF", "a" * 256)]:
    rc, log, out = run(**{name: bad})
    check(rc != 0 and not out, f"{name}={bad!r} must be refused: rc={rc} {log}")

# Legitimate refs still pass, untrusted only for PR refs.
for ref, want in [("feature/x-1", "false"), ("1.2.3", "false"), ("0123456789abcdef0123456789abcdef01234567", "false"),
                  ("refs/heads/main", "false"), ("pulls-fix", "false"), ("fix/pull-up", "false"),
                  ("refs/pull/12/head", "true"), ("refs/pull/12/merge", "true"), ("pull/12/head", "true"),
                  ("PULL/12/head", "true"), ("origin/pull/3/head", "true"), ("refs/remotes/origin/pull/3/head", "true"),
                  ("refs/pull-requests/3/from", "true"), ("x/pull/5/merge", "true")]:
    rc, log, out = run(INPUT_GIT_REF=ref)
    check(rc == 0 and f"untrusted_ref={want}" in out, f"git_ref {ref!r}: want {want}: rc={rc} {log} {out}")

# The credentials are gated on that output.
app = by_id["app_token"]
# Exact expressions: a substring check passes for logically wrong gates
# (e.g. `||` instead of `&&`), so pin the whole expression.
check(app["if"] == "steps.vault_pat.outputs.has_pat != 'true' && steps.validate.outputs.untrusted_ref != 'true'",
      f"app_token if: {app['if']!r}")
push = by_id["push"]
check(push["with"]["secrets"] == (
    "github_token=${{ contains(fromJSON('[\"mctlhq/mctl-web\",\"mctlhq/mctl-docs\",\"mctlhq/mctl-academy\"]'), "
    "inputs.repo) && steps.trust.outputs.trusted == 'true' && secrets.GITHUB_TOKEN || '' }}\n"),
    f"github_token secret: {push['with']['secrets']!r}")

# Source trust: the script that decides who gets a registry login before the
# build, and with it read access to private packages from the Dockerfile.
trust = by_id["trust"]


def decide(direct, untrusted, team, has_pat):
    with tempfile.NamedTemporaryFile() as out:
        r = subprocess.run(["bash", "-c", trust["run"]], capture_output=True, text=True,
                           env={**os.environ, "GITHUB_OUTPUT": out.name, "DIRECT": direct,
                                "UNTRUSTED_REF": untrusted, "TEAM": team, "HAS_PAT": has_pat})
        got = dict(line.split("=", 1) for line in pathlib.Path(out.name).read_text().split())
    return r.returncode, got.get("trusted"), got.get("login_before_build")


for args, want in [
    (("true", "false", "platform", "false"), ("true", "true")),
    (("true", "false", "admins", "false"), ("true", "true")),
    (("true", "false", "labs", "false"), ("true", "true")),
    (("true", "false", "namax66", "false"), ("false", "false")),
    (("true", "false", "labs-x", "false"), ("false", "false")),
    (("true", "false", "", "false"), ("false", "false")),
    (("true", "false", "namax66", "true"), ("false", "true")),
    (("true", "true", "admins", "false"), ("false", "false")),
    (("false", "false", "namax66", "false"), ("true", "true")),
    (("false", "true", "admins", "false"), ("false", "false")),
    (("", "", "namax66", ""), ("false", "false")),
]:
    rc, trusted, login = decide(*args)
    check(rc == 0 and (trusted, login) == want, f"trust{args}: want {want}, got rc={rc} {(trusted, login)}")

check(trust["env"] == {
    "DIRECT": "${{ steps.caller.outputs.direct }}",
    "UNTRUSTED_REF": "${{ steps.validate.outputs.untrusted_ref }}",
    "TEAM": "${{ inputs.team_name }}",
    "HAS_PAT": "${{ steps.vault_pat.outputs.has_pat }}",
}, f"trust env: {trust['env']!r}")

first = "steps.trust.outputs.login_before_build == 'true'"
late = "steps.trust.outputs.login_before_build != 'true'"
# A release image that is already published is handed on, not built again.
build = f"{first} && steps.release_check.outputs.reuse_digest == ''"
names = [s.get("name") for s in steps]
by_name = {s.get("name"): s for s in steps}
check([s.get("name") for s in steps if "docker/login-action" in str(s.get("uses"))]
      == ["Log in to GHCR", "Log in to GHCR after the build"], f"registry logins: {names}")
for name, cond in [("Log in to GHCR", first), ("Build and push", build), ("Build without registry credentials", late),
                   ("Log in to GHCR after the build", late), ("Push the built image", late)]:
    check(by_name[name].get("if") == cond, f"{name} if: {by_name[name].get('if')!r}")
order = [names.index(n) for n in ("Decide source trust", "Log in to GHCR", "Build without registry credentials",
                                  "Log in to GHCR after the build", "Push the built image")]
check(order == sorted(order), f"step order: {names}")
oci = by_id["build_oci"]["with"]
check("secrets" not in oci and "secret-envs" not in oci and "secret-files" not in oci,
      "the credential-free build must receive no secrets")
check(oci["push"] is False and oci["outputs"].startswith("type=oci,"), f"oci build outputs: {oci!r}")
for key in ("context", "file", "build-args", "labels"):
    check(oci[key] == push["with"][key], f"the two builds differ in {key}")

if failures:
    for f in failures:
        print(f"FAIL: {f}", file=sys.stderr)
    sys.exit(1)
print("build-image validate inputs: control chars, shapes, PR-ref classification, credential gates")
