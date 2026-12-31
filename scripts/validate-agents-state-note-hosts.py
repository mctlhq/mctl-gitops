#!/usr/bin/env python3
"""Refuse public agents-state notes that name unpublished or cluster-internal hosts.

`platform-gitops/agents-state/` is committed to this public repository by
mctl-agents (`cwft-mctl-agents-run` writes inbox notes, proposals and the
mentor digest straight to main). Inbox and digest notes are scan output, not
implementation contracts: they do not need to name a host that is absent from
the rest of this repository.

This check scans those notes for:
  - `*.mctl.ai` names that do not appear in the rest of the tree (ingress,
    DNS, docs). A host that was never published here, or that has already
    been removed, is treated as internal.
  - `cluster.local` names and RFC1918 addresses.

Proposal directories are out of scope: they are the implementer's contract
and already discuss hosts that this public GitOps repo publishes.

Exit codes: 0 pass, 1 violation, 2 input error.

Usage:
  validate-agents-state-note-hosts.py
  validate-agents-state-note-hosts.py --selftest
"""

from __future__ import annotations

import argparse
import ipaddress
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS_STATE = ROOT / "platform-gitops" / "agents-state"

HOST_RE = re.compile(r"\b((?:[a-z0-9-]+\.)*mctl\.ai)\b", re.I)
CLUSTER_RE = re.compile(r"\b[a-z0-9.-]+\.cluster\.local\b", re.I)
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

NOTE_GLOBS = (
    "*/inbox/**/*.md",
    "*/inbox/*.md",
    "_mentor/digest/**/*.md",
    "_mentor/digest/*.md",
)

SKIP_DIR_NAMES = {".git", "agents-state", "node_modules", ".worktrees"}
PUBLIC_SUFFIXES = {".md", ".yaml", ".yml", ".tf", ".json"}


def public_hosts(root: Path) -> set[str]:
    hosts = {"mctl.ai", "www.mctl.ai"}
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in PUBLIC_SUFFIXES:
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise RuntimeError(f"unreadable {path}: {exc}") from exc
        hosts.update(h.lower() for h in HOST_RE.findall(text))
    return hosts


def note_paths(agents_state: Path) -> list[Path]:
    found: set[Path] = set()
    for pattern in NOTE_GLOBS:
        found.update(p for p in agents_state.glob(pattern) if p.is_file())
    return sorted(found)


RFC1918 = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def rfc1918(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return False
    return any(addr in net for net in RFC1918)


def findings_for(text: str, allowed: set[str]) -> list[str]:
    hits: list[str] = []
    for host in HOST_RE.findall(text):
        name = host.lower().rstrip(".")
        if name not in allowed:
            hits.append(f"unpublished host {name}")
    for name in CLUSTER_RE.findall(text):
        hits.append(f"cluster-internal name {name.lower()}")
    for raw in IPV4_RE.findall(text):
        if rfc1918(raw):
            hits.append(f"private address {raw}")
    # Preserve order, drop duplicates.
    seen: set[str] = set()
    ordered: list[str] = []
    for hit in hits:
        if hit not in seen:
            seen.add(hit)
            ordered.append(hit)
    return ordered


def check(root: Path) -> list[tuple[Path, str]]:
    agents_state = root / "platform-gitops" / "agents-state"
    if not agents_state.is_dir():
        raise RuntimeError(f"{agents_state} does not exist")
    allowed = public_hosts(root)
    out: list[tuple[Path, str]] = []
    for path in note_paths(agents_state):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise RuntimeError(f"unreadable {path}: {exc}") from exc
        for hit in findings_for(text, allowed):
            out.append((path.relative_to(root), hit))
    return out


def selftest() -> int:
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "platform-gitops" / "services" / "labs" / "demo").mkdir(parents=True)
        (root / "platform-gitops" / "services" / "labs" / "demo" / "values.yaml").write_text(
            "ingress:\n  hosts:\n    - api.mctl.ai\n"
        )
        notes = root / "platform-gitops" / "agents-state" / "mctl-docs" / "inbox"
        notes.mkdir(parents=True)
        digest = root / "platform-gitops" / "agents-state" / "_mentor" / "digest"
        digest.mkdir(parents=True)
        (notes / "ok.md").write_text("Public API is api.mctl.ai.\n")
        (notes / "host.md").write_text("Internal service at hidden.mctl.ai.\n")
        (notes / "cluster.md").write_text(
            "Call http://mctl-api.mctl-api.svc.cluster.local:8080.\n"
        )
        (digest / "priv.md").write_text("Origin 10.42.0.12 answered.\n")
        found = {(str(p), hit) for p, hit in check(root)}

    expect_ok = ("platform-gitops/agents-state/mctl-docs/inbox/ok.md",)
    if any(p == expect_ok[0] for p, _ in found):
        print("self-test FAILED: flagged a public host", file=sys.stderr)
        failures += 1
    for path, needle in (
        (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ),
        (
            "platform-gitops/agents-state/mctl-docs/inbox/cluster.md",
            "cluster-internal name mctl-api.mctl-api.svc.cluster.local",
        ),
        (
            "platform-gitops/agents-state/_mentor/digest/priv.md",
            "private address 10.42.0.12",
        ),
    ):
        if (path, needle) not in found:
            print(f"self-test FAILED: missed {needle} in {path}", file=sys.stderr)
            failures += 1

    if failures:
        print(f"self-test FAILED: {failures} case(s)", file=sys.stderr)
        return 1
    print(
        "validate-agents-state-note-hosts.py self-test: "
        "accepts a published host, rejects an unpublished host, "
        "a cluster.local name and an RFC1918 address"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    try:
        findings = check(args.root)
    except RuntimeError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    if findings:
        print("❌ agents-state notes name unpublished or internal hosts:", file=sys.stderr)
        for path, hit in findings:
            print(f"  {path}: {hit}", file=sys.stderr)
        print(
            "Redact the note, or publish the host in GitOps first. "
            "Git history still holds past mentions; this gate is going-forward only.",
            file=sys.stderr,
        )
        return 1
    n = len(note_paths(args.root / "platform-gitops" / "agents-state"))
    print(f"✅ {n} agents-state inbox/digest note(s) name only published hosts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
