#!/usr/bin/env python3
"""Assert that every release this platform cut has actually been deployed.

The failure this exists for (#1006) produced no job, no log and no failed
step: `release-deploy` was refused at startup, so nothing inside a run could
have noticed. Eleven hours of releases were cut, merged and believed shipped
while no image was built and no tag moved. The lesson is that the check has to
ask what the pipeline was supposed to *produce*, from outside any run of it.

So this compares two facts that exist independently of the deploy machinery:
the latest GitHub release of a source repository, and the image tag committed
in this repository. If a release is older than the grace period and the
deployed tag still does not match it, the deploy did not happen, whatever the
workflow history says.

Coverage is declared in .github/deploy-signal.yaml and is itself checked: a
service on disk with no entry is an error, and so is an entry for a file that
is gone. A check that silently covers less than it did yesterday is the same
class of defect as the one it is watching for.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / ".github" / "deploy-signal.yaml"
SERVICES_GLOB = "platform-gitops/services/*/*/values.yaml"
# First-party images whose tag is inline in an Argo CD Application (#1292).
# There is no values.yaml for these, so SERVICES_GLOB cannot see them.
BOOTSTRAP_GLOB = "platform-gitops/bootstrap/templates/mctl-platform/*.yaml"
BOOTSTRAP_IMAGE_RE = re.compile(
    r"^\s*repository:\s*(?:ghcr\.io/)?mctlhq/\S+\s*\n\s*tag:", re.M)

# A release needs time to become a deployment: image build, the gitops commit,
# then Argo CD picking it up (3 min poll + jitter + refs cache, ~8 min at the
# tail per argocd-freshness.sh). 45 minutes is comfortably past that and still
# well inside the window where someone can act on the alert.
DEFAULT_GRACE_MINUTES = 45

MAIN_TAG_RE = re.compile(r"^main-[0-9a-f]{7,40}$")
SHA_TAG_RE = re.compile(r"^[0-9a-f]{7,40}$")


class Drift(Exception):
    pass


def entry_repr(entry):
    """Short, readable rendering of a manifest entry for an error message."""
    return ", ".join(f"{k}: {v}" for k, v in entry.items()) or "(empty entry)"


def read_manifest(path=MANIFEST):
    """Load the manifest and reject anything the rest of the pass cannot walk.

    Structural validation lives here rather than in check(), because check()
    is not the only caller that iterates the list — main() prints a summary
    from it too, and a guard that only one of them applies is not a guard.
    """
    doc = yaml.safe_load(path.read_text())
    if not isinstance(doc, dict):
        raise Drift(f"{path} does not parse as a mapping")
    services = doc.get("services")
    if not services:
        raise Drift(f"{path} declares no services; refusing to pass on an empty manifest")
    if not isinstance(services, list):
        raise Drift(f"{path}: services must be a list, got {type(services).__name__}")
    for i, entry in enumerate(services):
        if not isinstance(entry, dict):
            raise Drift(f"{path}: entry #{i + 1} is a {type(entry).__name__}, not a mapping")
        if not entry.get("path"):
            raise Drift(f"{path}: entry #{i + 1} has no path: {entry_repr(entry)}")
    return services


def read_bootstrap(path=MANIFEST):
    """The `bootstrap:` entries of the manifest, validated; [] when absent.

    Absent is a legitimate manifest, and bootstrap_on_disk() then reports every
    first-party template as uncovered. Only `unmapped` is accepted here: reading
    an inline tag out of a string-in-YAML is not implemented (#1292 option 1),
    so a kind that implied watching would claim cover nobody provides.
    """
    doc = yaml.safe_load(path.read_text())
    entries = doc.get("bootstrap") if isinstance(doc, dict) else None
    if entries is None:
        return []
    if not isinstance(entries, list):
        raise Drift(f"{path}: bootstrap must be a list, got {type(entries).__name__}")
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise Drift(f"{path}: bootstrap entry #{i + 1} is a {type(entry).__name__}, not a mapping")
        if not entry.get("path"):
            raise Drift(f"{path}: bootstrap entry #{i + 1} has no path: {entry_repr(entry)}")
    return entries


def bootstrap_on_disk():
    """Bootstrap templates that deploy a first-party (mctlhq) image by inline tag."""
    out = []
    for path in REPO_ROOT.glob(BOOTSTRAP_GLOB):
        if BOOTSTRAP_IMAGE_RE.search(path.read_text()):
            out.append(str(path.relative_to(REPO_ROOT)))
    return sorted(out)


def check_bootstrap(entries):
    """Problems with bootstrap coverage. Unmapped-with-reason is reported, not red."""
    problems = []
    declared = [e["path"] for e in entries]
    if len(declared) != len(set(declared)):
        dupes = sorted({p for p in declared if declared.count(p) > 1})
        problems.append(f"bootstrap lists the same template twice: {', '.join(dupes)}")
    for e in entries:
        extra = [k for k in e if k not in ("path", "unmapped")]
        reason = e.get("unmapped")
        if extra or not (isinstance(reason, str) and reason.strip()):
            problems.append(
                f"bootstrap entry {e['path']}: must be path + a non-empty unmapped reason "
                f"(found {entry_repr(e)}); inline-tag watching is not implemented"
            )
    on_disk = set(bootstrap_on_disk())
    for missing in sorted(on_disk - set(declared)):
        problems.append(
            f"{missing} deploys a first-party image by inline tag but has no entry under "
            "bootstrap: in .github/deploy-signal.yaml — add one with an unmapped reason"
        )
    for stale in sorted(set(declared) - on_disk):
        problems.append(f"bootstrap entry {stale} names a template that no longer deploys a first-party inline tag")
    return problems


def image_block(doc):
    """The image mapping of a parsed values.yaml, or {} for anything else.

    A chart may disable a component with a bare `image:` (None), and nothing
    stops a file from setting `image:` to a scalar or the whole document to a
    list. None of those deploy an image, and none of them should end the run
    in an AttributeError.
    """
    if not isinstance(doc, dict):
        return {}
    image = doc.get("image")
    return image if isinstance(image, dict) else {}


def deployed_tag(values_path):
    doc = yaml.safe_load((REPO_ROOT / values_path).read_text())
    image = image_block(doc)
    tag = image.get("tag")
    if tag is None:
        raise Drift(f"{values_path} has no image.tag")
    return str(tag)


def services_on_disk():
    """Every values.yaml that actually deploys an image.

    `or {}` rather than a `.get(key, {})` default on both levels: a chart can
    disable a component with a bare `image:`, which YAML reads as None, and a
    default only applies to a *missing* key. This function decides what
    coverage is measured against, so a crash here would take out the check
    over a service that is not even deployed.
    """
    out = []
    for path in REPO_ROOT.glob(SERVICES_GLOB):
        if image_block(yaml.safe_load(path.read_text())).get("tag") is not None:
            out.append(str(path.relative_to(REPO_ROOT)))
    return sorted(out)


SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def pick_latest(releases):
    """Highest-semver published release of a releases listing, or None.

    The repository's "Latest" flag is not used: it is a manual setting that
    drifts (mctl-agents kept it on 1.117.0 while 1.117.5 was released and
    deployed, so this check reported a release "never reached the cluster"
    that had). Drafts and prereleases are skipped, as /releases/latest skips
    them. Releases that exist but none of whose tags is X.Y.Z are not "no
    release": that is an error, so a tag scheme this check cannot order never
    reads as nothing to deploy.
    """
    published = [r for r in releases if not r.get("draft") and not r.get("prerelease")]
    if not published:
        return None
    best = None
    for r in published:
        m = SEMVER_RE.match(r["tag_name"])
        if m and (best is None or tuple(map(int, m.groups())) > best[0]):
            best = (tuple(map(int, m.groups())), r)
    if best is None:
        raise Drift("releases exist but none has an X.Y.Z tag, so the newest cannot be determined")
    r = best[1]
    return r["tag_name"], datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))


def latest_release(repo, token):
    """Newest published release of a repo (see pick_latest), or None when it
    publishes none.

    None is a fact about the repository, not a reason to pass: the caller
    reports it as a manifest error, because an entry claiming a release_repo
    that has no releases can never fire and would sit here looking like cover.
    """
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases?per_page=100",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "deploy-signal",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as exc:
        # No status is read as "no releases". A repository that has none answers
        # 200 with an empty list; a 404 is GitHub's answer to a token that may
        # not see a private repository, so it says nothing about what was
        # released there.
        raise Drift(f"{repo}: GitHub API returned {exc.code} for the release list")
    except urllib.error.URLError as exc:
        # Fail, do not skip. An unreachable API means this run learned nothing
        # about whether the platform is deployed, and a check that reports
        # "fine" when it could not look is the same no-op as no check at all.
        raise Drift(f"{repo}: could not reach the GitHub API ({exc.reason})")
    if not isinstance(body, list):
        raise Drift(f"{repo}: release list is not a list")
    return pick_latest(body)


REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def check(services, token, grace_minutes, now=None, offline=False):
    """Problems, watched and unmapped counts for the manifest entries.

    offline reads no release: coverage, entry shape, pins and main-tracking
    tags are still checked, release_repo entries are only counted.
    """
    now = now or datetime.now(timezone.utc)
    grace = timedelta(minutes=grace_minutes)
    problems, watched, unmapped = [], 0, 0

    declared = [s["path"] for s in services]
    if len(declared) != len(set(declared)):
        dupes = sorted({p for p in declared if declared.count(p) > 1})
        problems.append(f"manifest lists the same service twice: {', '.join(dupes)}")

    KINDS = ("release_repo", "tracks_main", "pinned_to", "unmapped")
    malformed = set()
    for svc in services:
        kinds = [k for k in KINDS if k in svc]
        if len(kinds) != 1:
            malformed.add(svc.get("path"))
            problems.append(
                f"{svc.get('path', '<no path>')}: an entry must set exactly one of "
                f"release_repo, tracks_main, pinned_to, unmapped — found {kinds or 'none'}. "
                "Resolution below is by fixed priority, so a second kind would be silently "
                "ignored and the service would read as covered while never being checked."
            )
            continue
        # The kind's VALUE must mean that kind. `tracks_main: false` counted
        # as the one kind above, skipped the main branch below and then
        # crashed with a KeyError on release_repo it does not have.
        kind = kinds[0]
        value = svc[kind]
        bad = None
        if kind == "tracks_main" and value is not True:
            bad = f"tracks_main is {value!r}; it can only be true (otherwise use another kind)"
        elif kind == "release_repo" and not (
                isinstance(value, str) and REPO_RE.match(value)):
            bad = f"release_repo is {value!r}; it must be an owner/repo string"
        elif kind == "pinned_to" and (
                isinstance(value, bool) or not isinstance(value, (str, int, float)) or not str(value).strip()):
            bad = f"pinned_to is {value!r}; it must be a non-empty tag"
        elif kind == "unmapped" and not (isinstance(value, str) and value.strip()):
            bad = f"unmapped is {value!r}; it must be a non-empty reason"
        elif "sha_only" in svc and (kind != "tracks_main" or not isinstance(svc["sha_only"], bool)):
            bad = f"sha_only is {svc['sha_only']!r}; it is a boolean and only applies to tracks_main"
        if bad:
            malformed.add(svc.get("path"))
            problems.append(f"{svc.get('path', '<no path>')}: {bad}")

    on_disk = set(services_on_disk())
    for missing in sorted(on_disk - set(declared)):
        problems.append(
            f"{missing} deploys an image but has no entry in .github/deploy-signal.yaml — "
            "add release_repo, tracks_main, pinned_to or unmapped"
        )
    for stale in sorted(set(declared) - on_disk):
        problems.append(f"manifest entry {stale} names a file that no longer deploys an image")

    for svc in services:
        path = svc["path"]
        # Already reported as malformed above; resolving it further would just
        # crash on the key it is missing.
        if path not in on_disk or path in malformed:
            continue
        tag = deployed_tag(path)

        if "unmapped" in svc:
            unmapped += 1
            continue

        if svc.get("tracks_main"):
            pattern = SHA_TAG_RE if svc.get("sha_only") else MAIN_TAG_RE
            if not pattern.match(tag):
                problems.append(
                    f"{path}: declared as tracking main but deployed tag is {tag!r}"
                )
            watched += 1
            continue

        if "pinned_to" in svc:
            if tag != str(svc["pinned_to"]):
                problems.append(
                    f"{path}: pinned to {svc['pinned_to']} in the manifest but "
                    f"{tag} is deployed — decide which is right and update one of them"
                )
            watched += 1
            continue

        if offline:
            watched += 1
            continue

        repo = svc["release_repo"]
        release = latest_release(repo, token)
        if release is None:
            problems.append(
                f"{path}: manifest points at {repo}, which publishes no release that "
                "/releases/latest will return — either none at all, or only prereleases "
                "and drafts. Either way this entry can never detect anything."
            )
            continue
        release_tag, published = release
        watched += 1
        if tag == release_tag:
            continue
        age = now - published
        if age < grace:
            continue
        problems.append(
            f"{path}: {repo} released {release_tag} {int(age.total_seconds() // 60)} min ago "
            f"but {tag} is deployed — the release was cut and never reached the cluster"
        )

    return problems, watched, unmapped


def self_test():
    """A checker that has never been seen to fail is not known to work.

    Each case breaks one thing and asserts this detector notices. The stale
    release case is the one that matters: it is the shape of #1006.
    """
    now = datetime(2026, 9, 3, 12, 0, tzinfo=timezone.utc)
    old_ts = (now - timedelta(hours=11)).isoformat().replace("+00:00", "Z")

    real_disk, real_tag, real_release = services_on_disk, deployed_tag, latest_release
    g = globals()
    try:
        g["services_on_disk"] = lambda: ["a/values.yaml", "b/values.yaml"]
        g["deployed_tag"] = lambda p: {"a/values.yaml": "0.58.0", "b/values.yaml": "0.1.0"}[p]
        g["latest_release"] = lambda repo, token: ("0.59.0", datetime.fromisoformat(old_ts.replace("Z", "+00:00")))

        cases = [
            (
                "a release older than the grace period that never deployed",
                [{"path": "a/values.yaml", "release_repo": "o/r"}, {"path": "b/values.yaml", "unmapped": "x"}],
                "never reached the cluster",
            ),
            (
                "a service on disk with no manifest entry",
                [{"path": "a/values.yaml", "release_repo": "o/r"}],
                "no entry in",
            ),
            (
                "a manifest entry whose file is gone",
                [
                    {"path": "a/values.yaml", "release_repo": "o/r"},
                    {"path": "b/values.yaml", "unmapped": "x"},
                    {"path": "gone/values.yaml", "unmapped": "x"},
                ],
                "no longer deploys an image",
            ),
            (
                "a pin that no longer matches what is deployed",
                [{"path": "a/values.yaml", "pinned_to": "0.59.0"}, {"path": "b/values.yaml", "unmapped": "x"}],
                "pinned to",
            ),
            (
                "a main-tracking service deployed from a version tag",
                [{"path": "a/values.yaml", "tracks_main": True}, {"path": "b/values.yaml", "unmapped": "x"}],
                "declared as tracking main",
            ),
            (
                "an entry that sets two kinds at once",
                [
                    {"path": "a/values.yaml", "release_repo": "o/r", "unmapped": "x"},
                    {"path": "b/values.yaml", "unmapped": "x"},
                ],
                "exactly one of",
            ),
            (
                "an entry that sets no kind at all",
                [{"path": "a/values.yaml"}, {"path": "b/values.yaml", "unmapped": "x"}],
                "exactly one of",
            ),
            (
                "tracks_main: false (a kind whose value means nothing)",
                [{"path": "a/values.yaml", "tracks_main": False}, {"path": "b/values.yaml", "unmapped": "x"}],
                "it can only be true",
            ),
            (
                "an empty release_repo",
                [{"path": "a/values.yaml", "release_repo": ""}, {"path": "b/values.yaml", "unmapped": "x"}],
                "owner/repo string",
            ),
            (
                "a null pinned_to",
                [{"path": "a/values.yaml", "pinned_to": None}, {"path": "b/values.yaml", "unmapped": "x"}],
                "non-empty tag",
            ),
            (
                "an unmapped entry with no reason",
                [{"path": "a/values.yaml", "unmapped": ""}, {"path": "b/values.yaml", "unmapped": "x"}],
                "non-empty reason",
            ),
            (
                "sha_only on a release_repo entry",
                [{"path": "a/values.yaml", "release_repo": "o/r", "sha_only": True},
                 {"path": "b/values.yaml", "unmapped": "x"}],
                "only applies to tracks_main",
            ),
            (
                "the same service declared twice",
                [
                    {"path": "a/values.yaml", "unmapped": "x"},
                    {"path": "a/values.yaml", "unmapped": "x"},
                    {"path": "b/values.yaml", "unmapped": "x"},
                ],
                "same service twice",
            ),
        ]
        for name, services, expected in cases:
            problems, _, _ = check(services, None, DEFAULT_GRACE_MINUTES, now=now)
            if not any(expected in p for p in problems):
                print(f"SELF-TEST FAILED: {name}: expected {expected!r}, got {problems}")
                return 1
            print(f"  detects {name}")

        # A release_repo with nothing for /releases/latest to return is an
        # error, not cover: the entry looks like coverage and can never fire.
        g["latest_release"] = lambda repo, token: None
        problems, _, _ = check(
            [{"path": "a/values.yaml", "release_repo": "o/r"}, {"path": "b/values.yaml", "unmapped": "x"}],
            None, DEFAULT_GRACE_MINUTES, now=now,
        )
        if not any("can never detect anything" in p for p in problems):
            print(f"SELF-TEST FAILED: a repo with no returnable release must be reported, got {problems}")
            return 1
        print("  reports a release_repo with no release to compare against")

        # An unreachable API must stop the run, not let it report health it
        # never verified.
        def unreachable(repo, token):
            raise Drift(f"{repo}: could not reach the GitHub API (simulated)")

        g["latest_release"] = unreachable
        try:
            check(
                [{"path": "a/values.yaml", "release_repo": "o/r"}, {"path": "b/values.yaml", "unmapped": "x"}],
                None, DEFAULT_GRACE_MINUTES, now=now,
            )
        except Drift:
            print("  refuses to pass when the GitHub API cannot be reached")
        else:
            print("SELF-TEST FAILED: an unreachable API must not be reported as healthy")
            return 1
        g["latest_release"] = lambda repo, token: ("0.59.0", datetime.fromisoformat(old_ts.replace("Z", "+00:00")))

        # The pull-request pass has no token for private repositories, so it
        # must not resolve any release, and must still see a coverage gap.
        g["latest_release"] = unreachable
        problems, watched, _ = check(
            [{"path": "a/values.yaml", "release_repo": "o/r"}], None, DEFAULT_GRACE_MINUTES,
            now=now, offline=True,
        )
        if watched != 1 or len(problems) != 1 or "no entry in" not in problems[0]:
            print(f"SELF-TEST FAILED: offline must report only the coverage gap, got {problems}")
            return 1
        print("  checks coverage offline without reading any release")
        g["latest_release"] = lambda repo, token: ("0.59.0", datetime.fromisoformat(old_ts.replace("Z", "+00:00")))

        # And the converse: a healthy platform must not fire, or the alert is noise.
        g["deployed_tag"] = lambda p: {"a/values.yaml": "0.59.0", "b/values.yaml": "0.1.0"}[p]
        problems, watched, unmapped = check(
            [{"path": "a/values.yaml", "release_repo": "o/r"}, {"path": "b/values.yaml", "unmapped": "x"}],
            None, DEFAULT_GRACE_MINUTES, now=now,
        )
        if problems:
            print(f"SELF-TEST FAILED: a deployed release must be silent, got {problems}")
            return 1
        print("  stays silent when the deployed tag matches the release")

        # A release inside the grace period is a deploy in flight, not a fault.
        g["deployed_tag"] = lambda p: {"a/values.yaml": "0.58.0", "b/values.yaml": "0.1.0"}[p]
        g["latest_release"] = lambda repo, token: ("0.59.0", now - timedelta(minutes=5))
        problems, _, _ = check(
            [{"path": "a/values.yaml", "release_repo": "o/r"}, {"path": "b/values.yaml", "unmapped": "x"}],
            None, DEFAULT_GRACE_MINUTES, now=now,
        )
        if problems:
            print(f"SELF-TEST FAILED: a release inside the grace window must be silent, got {problems}")
            return 1
        print("  stays silent while a fresh release is still deploying")
    finally:
        g["services_on_disk"], g["deployed_tag"], g["latest_release"] = real_disk, real_tag, real_release

    # #1292: bootstrap templates with inline first-party tags. Covered by an
    # unmapped entry is green; a new template with no entry, a stale entry and
    # an entry without a reason are red.
    real_boot = bootstrap_on_disk
    try:
        g["bootstrap_on_disk"] = lambda: ["t/a.yaml", "t/b.yaml"]
        ok_entries = [{"path": "t/a.yaml", "unmapped": "r"}, {"path": "t/b.yaml", "unmapped": "r"}]
        boot_cases = [
            ("a bootstrap template with no entry", ok_entries[:1], "has no entry under bootstrap"),
            ("a stale bootstrap entry", ok_entries + [{"path": "t/gone.yaml", "unmapped": "r"}],
             "no longer deploys"),
            ("a bootstrap entry with no reason", [ok_entries[0], {"path": "t/b.yaml", "unmapped": ""}],
             "non-empty unmapped reason"),
            ("a bootstrap entry claiming a watched kind",
             [ok_entries[0], {"path": "t/b.yaml", "release_repo": "o/r"}], "non-empty unmapped reason"),
            ("a bootstrap template listed twice", ok_entries + [ok_entries[0]], "same template twice"),
        ]
        for name, entries, expected in boot_cases:
            problems = check_bootstrap(entries)
            if not any(expected in p for p in problems):
                print(f"SELF-TEST FAILED: {name}: expected {expected!r}, got {problems}")
                return 1
            print(f"  detects {name}")
        if check_bootstrap(ok_entries):
            print(f"SELF-TEST FAILED: converged bootstrap coverage must be silent, got {check_bootstrap(ok_entries)}")
            return 1
        print("  stays silent when every bootstrap template is declared")
    finally:
        g["bootstrap_on_disk"] = real_boot

    # The detector's own pattern must match a real inline first-party tag and
    # ignore upstream chart versions, or the coverage claim is hollow.
    for name, body, want in (
        ("a ghcr first-party image", 'image:\n  repository: ghcr.io/mctlhq/x\n  tag: "1.0.0"\n', True),
        ("a bare mctlhq repository", "image:\n  repository: mctlhq/x\n  tag: 1.0.0\n", True),
        ("an upstream chart version", "chart: x\ntargetRevision: 12.4.2\n", False),
        ("a third-party image", 'image:\n  repository: docker.io/other/x\n  tag: "1"\n', False),
    ):
        if bool(BOOTSTRAP_IMAGE_RE.search(body)) != want:
            print(f"SELF-TEST FAILED: bootstrap detection on {name} should be {want}")
            return 1
    print("  recognises inline first-party tags and ignores upstream versions")

    # A chart can disable a component with a bare `image:`, which YAML reads as
    # None. services_on_disk decides what coverage is measured against, so it
    # has to survive that rather than crash the whole check.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, body in (
            ("deployed", "image:\n  repository: ghcr.io/x/y\n  tag: \"1.0.0\"\n"),
            ("disabled", "image:\n"),
            ("nothing", "replicas: 1\n"),
        ):
            d = root / "platform-gitops" / "services" / "t" / name
            d.mkdir(parents=True)
            (d / "values.yaml").write_text(body)
        real_root = g["REPO_ROOT"]
        try:
            g["REPO_ROOT"] = root
            found = services_on_disk()
        finally:
            g["REPO_ROOT"] = real_root
    if found != ["platform-gitops/services/t/deployed/values.yaml"]:
        print(f"SELF-TEST FAILED: a null image block must be skipped, not crash; got {found}")
        return 1
    print("  survives a values.yaml whose image block is null")

    # read_manifest owns structural validation now, so it is tested through
    # real files rather than through check().
    with tempfile.TemporaryDirectory() as tmp:
        manifest_cases = [
            ("an entry with no path", "services:\n  - unmapped: x\n", "has no path"),
            ("an entry that is not a mapping", "services:\n  - just-a-string\n", "not a mapping"),
            ("services that is not a list", "services:\n  nope: 1\n", "must be a list"),
            ("an empty manifest", "services: []\n", "declares no services"),
            ("a manifest that is not a mapping", "- a\n- b\n", "does not parse as a mapping"),
        ]
        for name, body, expected in manifest_cases:
            f = Path(tmp) / "m.yaml"
            f.write_text(body)
            try:
                read_manifest(f)
            except Drift as exc:
                if expected not in str(exc):
                    print(f"SELF-TEST FAILED: {name}: expected {expected!r}, got {exc}")
                    return 1
                print(f"  rejects {name}")
            else:
                print(f"SELF-TEST FAILED: {name} was accepted")
                return 1

    # The case above proves check() propagates a Drift, but it replaces
    # latest_release wholesale, so it never touches the real URLError branch —
    # a mutation that turned that branch into `return None` survived it. Patch
    # the network instead of the function, so the mapping itself is covered.
    def boom(*_a, **_kw):
        raise urllib.error.URLError("simulated network failure")

    real_urlopen = urllib.request.urlopen
    try:
        urllib.request.urlopen = boom
        try:
            latest_release("o/r", None)
        except Drift as exc:
            if "could not reach" not in str(exc):
                print(f"SELF-TEST FAILED: unreachable API reported as {exc!r}")
                return 1
            print("  turns an unreachable API into a failure, not a None")
        else:
            print("SELF-TEST FAILED: an unreachable API must not be treated as 'no release'")
            return 1
    finally:
        urllib.request.urlopen = real_urlopen

    # A private repository read with a token that cannot see it answers 404.
    for code in (401, 403, 404):
        def refused(*_a, _code=code, **_kw):
            raise urllib.error.HTTPError("u", _code, "simulated", None, None)

        try:
            urllib.request.urlopen = refused
            latest_release("o/r", None)
        except Drift as exc:
            if f"returned {code}" not in str(exc):
                print(f"SELF-TEST FAILED: HTTP {code} reported as {exc!r}")
                return 1
        else:
            print(f"SELF-TEST FAILED: HTTP {code} must not be treated as 'no release'")
            return 1
        finally:
            urllib.request.urlopen = real_urlopen
    print("  turns a refused or not-found release list into a failure, not a None")

    rel = lambda t, ts, **k: {"tag_name": t, "published_at": ts, **k}
    got = pick_latest([
        rel("1.117.0", "2026-11-03T08:41:21Z"),
        rel("1.117.5", "2026-11-29T20:09:51Z"),
        rel("1.117.4", "2026-11-29T16:53:15Z"),
        rel("1.118.0", "2026-12-01T00:00:00Z", prerelease=True),
        rel("1.119.0", "2026-12-02T00:00:00Z", draft=True),
    ])
    if got is None or got[0] != "1.117.5":
        print(f"SELF-TEST FAILED: newest release picked as {got!r}, want 1.117.5 (flag order, prereleases and drafts must not matter)")
        return 1
    if pick_latest([]) is not None or pick_latest([rel("2.0.0", "2026-01-01T00:00:00Z", draft=True)]) is not None:
        print("SELF-TEST FAILED: no published release must be None")
        return 1
    try:
        pick_latest([rel("main-abc123", "2026-01-01T00:00:00Z")])
    except Drift:
        pass
    else:
        print("SELF-TEST FAILED: releases with no X.Y.Z tag must be an error, not None")
        return 1
    print("  picks the highest semver, not the Latest flag")

    print("self-test passed")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--offline", action="store_true",
                    help="check the manifest against the tree without reading any release")
    ap.add_argument("--grace-minutes", type=int, default=DEFAULT_GRACE_MINUTES)
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        services = read_manifest()
        problems, watched, unmapped = check(services, token, args.grace_minutes,
                                           offline=args.offline)
        bootstrap = read_bootstrap()
        problems += check_bootstrap(bootstrap)
    except Drift as exc:
        # Everything this script refuses to continue past is a finding about
        # the platform or its own configuration, and a finding deserves a
        # sentence in the log rather than a stack trace above it.
        print(f"::error::{exc}")
        return 1

    print(f"watched: {watched}   unmapped: {unmapped}   total: {len(services)}")
    if unmapped:
        print("not watched (no release to compare against):")
        for svc in services:
            if "unmapped" in svc:
                print(f"  {svc['path']}: {svc['unmapped']}")

    if bootstrap:
        print(f"bootstrap (inline tags, not watched): {len(bootstrap)}")
        for e in bootstrap:
            print(f"  {e['path']}: {e.get('unmapped')}")

    if problems:
        print()
        for p in problems:
            print(f"::error::{p}")
        return 1
    if args.offline:
        print("manifest matches the tree; releases were not read (--offline)")
        return 0
    print("every watched service is running the release it should be")
    return 0


if __name__ == "__main__":
    sys.exit(main())
