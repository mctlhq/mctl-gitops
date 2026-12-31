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

Unreadable paths, non-UTF-8 notes and symlinks under `agents-state/` fail
closed (exit 2). A host match requires a DNS boundary, so
`hidden.mctl.ai.example.org` does not publish `hidden.mctl.ai`. Combining
marks are folded so they cannot split a published prefix out of a longer
label. URL hosts are parsed with inet_aton, so `http://10.1024/` is
`10.0.4.0`.

Exit codes: 0 pass, 1 violation, 2 input error.

Usage:
  validate-agents-state-note-hosts.py
  validate-agents-state-note-hosts.py --selftest
"""

from __future__ import annotations

import argparse
import html
import ipaddress
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
AGENTS_STATE = ROOT / "platform-gitops" / "agents-state"

# Underscore is Markdown emphasis, not a hostname character. `\w` would
# hide `_hidden.mctl.ai_`. Ideographic and fullwidth stops are normalised
# to `.` before matching so `mctl.ai。example.org` cannot publish the prefix.
HOST_RE = re.compile(
    r"(?<![A-Za-z0-9.-])(?<![^\W_])((?:[A-Za-z0-9-]+\.)*mctl\.ai)(?![A-Za-z0-9-])(?![^\W_])(?!\.[^\W_])",
    re.I,
)
CLUSTER_RE = re.compile(
    r"(?<![A-Za-z0-9.-])(?<![^\W_])((?:[A-Za-z0-9-]+\.)*cluster\.local)(?![A-Za-z0-9-])(?![^\W_])(?!\.[^\W_])",
    re.I,
)
# A dotted quad is an address only when the host ends there.
# `10.42.0.12.example.org` is a DNS name, not RFC1918.
IPV4_RE = re.compile(
    r"(?<![0-9])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![0-9])(?!\.[A-Za-z0-9-])"
)
# Short forms are private only as URL hosts: browsers resolve
# http://10.42.12/ to 10.42.0.12 and http://10.1024/ to 10.0.4.0.
# Components are not capped at three digits; inet_aton accepts the
# overflow. Bare `10.5` in prose is a version.
URL_IP_RE = re.compile(
    r"https?://(\d+(?:\.\d+){0,3})(?![0-9A-Za-z.-])",
    re.I,
)
STOP_CHARS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})


def normalize(text: str) -> str:
    # Unescape before translating stops: `&#x3002;` becomes an ideographic
    # dot only after html.unescape. NFC first so a decomposed letter is one
    # code point; leftover combining marks are folded to a letter so they
    # cannot split `hidden.mctl.ai` out of `caféhidden.mctl.ai`.
    text = unquote(html.unescape(text))
    text = unicodedata.normalize("NFC", text.translate(STOP_CHARS))
    return "".join(
        "x" if unicodedata.category(ch).startswith("M") else ch for ch in text
    )

PUBLIC_SKIP_DIR_NAMES = {".git", "agents-state", "node_modules", ".worktrees"}
NOTE_SKIP_DIR_NAMES = {".git"}
PUBLIC_SUFFIXES = {".md", ".yaml", ".yml", ".tf", ".json"}


def read_utf8(path: Path) -> str:
    if path.is_symlink():
        raise RuntimeError(f"{path} is a symlink")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise RuntimeError(f"unreadable {path}: {exc}") from exc
    if b"\x00" in data:
        raise RuntimeError(f"{path} contains NUL bytes")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"{path} is not UTF-8: {exc}") from exc


def walk_files(root: Path, skip_dir_names: set[str]) -> list[Path]:
    files: list[Path] = []

    def onerror(exc: OSError) -> None:
        raise RuntimeError(f"unreadable directory {exc.filename}: {exc}") from exc

    for dirpath, dirnames, filenames in os.walk(root, onerror=onerror, followlinks=False):
        kept: list[str] = []
        for name in dirnames:
            path = Path(dirpath) / name
            if path.is_symlink():
                # A symlink to a directory lands in dirnames, not filenames.
                files.append(path)
            elif name not in skip_dir_names:
                kept.append(name)
        dirnames[:] = kept
        for name in filenames:
            files.append(Path(dirpath) / name)
    return files


def public_hosts(root: Path) -> set[str]:
    hosts = {"mctl.ai", "www.mctl.ai"}
    for path in walk_files(root, PUBLIC_SKIP_DIR_NAMES):
        if path.suffix.lower() not in PUBLIC_SUFFIXES:
            continue
        if any(part in PUBLIC_SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.is_symlink():
            continue
        text = normalize(read_utf8(path))
        hosts.update(h.lower() for h in HOST_RE.findall(text))
    return hosts


def note_paths(agents_state: Path) -> list[Path]:
    if agents_state.is_symlink():
        raise RuntimeError(f"{agents_state} is a symlink")
    found: list[Path] = []
    for path in walk_files(agents_state, NOTE_SKIP_DIR_NAMES):
        if path.is_symlink():
            # A tenant directory replaced by a symlink would otherwise hide
            # notes under the target, which walk_files does not enter.
            raise RuntimeError(f"{path} is a symlink")
        rel = path.relative_to(agents_state)
        parts = rel.parts
        if "inbox" in parts[:-1]:
            found.append(path)
        elif len(parts) >= 2 and parts[0] == "_mentor" and parts[1] == "digest":
            found.append(path)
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


def dotted_private(parts: list[int]) -> str | None:
    # Browser inet_aton: 10.1 -> 10.0.0.1, 10.42.12 -> 10.42.0.12,
    # 10.42.256 -> 10.42.1.0, 10.1024 -> 10.0.4.0. Only the final
    # component may exceed 255. A single decimal is the 32-bit form.
    if len(parts) == 1 and parts[0] <= 0xFFFFFFFF:
        packed = parts[0]
    elif len(parts) == 2 and parts[0] <= 255 and parts[1] <= 0xFFFFFF:
        packed = (parts[0] << 24) | parts[1]
    elif len(parts) == 3 and parts[0] <= 255 and parts[1] <= 255 and parts[2] <= 0xFFFF:
        packed = (parts[0] << 24) | (parts[1] << 16) | parts[2]
    elif len(parts) == 4 and all(p <= 255 for p in parts):
        packed = (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]
    else:
        return None
    addr = ipaddress.IPv4Address(packed)
    if any(addr in net for net in RFC1918):
        return str(addr)
    return None


def findings_for(text: str, allowed: set[str]) -> list[str]:
    text = normalize(text)
    hits: list[str] = []
    for host in HOST_RE.findall(text):
        name = host.lower().rstrip(".")
        if name not in allowed:
            hits.append(f"unpublished host {name}")
    for name in CLUSTER_RE.findall(text):
        hits.append(f"cluster-internal name {name.lower()}")
    for match in IPV4_RE.finditer(text):
        private = dotted_private([int(p) for p in match.groups()])
        if private:
            hits.append(f"private address {private}")
    for match in URL_IP_RE.finditer(text):
        private = dotted_private([int(p) for p in match.group(1).split(".")])
        if private:
            hits.append(f"private address {private}")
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
        text = read_utf8(path)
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
        docs = root / "docs"
        docs.mkdir()
        (docs / "suffix.md").write_text(
            "See https://hidden.mctl.ai.example.org/docs for the lookalike.\n"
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

        utf16 = notes / "utf16.md"
        utf16.write_bytes("Origin 10.42.0.12 answered.\n".encode("utf-16"))
        try:
            check(root)
            print("self-test FAILED: UTF-16 note was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "not UTF-8" not in str(exc) and "NUL" not in str(exc):
                print(f"self-test FAILED: UTF-16 note raised {exc}", file=sys.stderr)
                failures += 1
        utf16.unlink()

        utf16le = notes / "utf16le.md"
        utf16le.write_bytes("Origin 10.42.0.12 answered.\n".encode("utf-16-le"))
        try:
            check(root)
            print("self-test FAILED: UTF-16LE note was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "NUL" not in str(exc):
                print(f"self-test FAILED: UTF-16LE note raised {exc}", file=sys.stderr)
                failures += 1
        utf16le.unlink()

        hidden_dir = notes / ".worktrees"
        hidden_dir.mkdir()
        (hidden_dir / "note.md").write_text("Origin 10.42.0.12 answered.\n")
        nested = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/.worktrees/note.md",
            "private address 10.42.0.12",
        ) not in nested:
            print("self-test FAILED: skipped a readable .worktrees note", file=sys.stderr)
            failures += 1
        (hidden_dir / "note.md").unlink()
        hidden_dir.rmdir()

        clean = notes / "clean.md"
        clean.write_text("Public API is api.mctl.ai.\n")
        link = notes / "alias.md"
        link.symlink_to("clean.md")
        try:
            check(root)
            print("self-test FAILED: symlink note was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "symlink" not in str(exc):
                print(f"self-test FAILED: symlink note raised {exc}", file=sys.stderr)
                failures += 1
        link.unlink()
        clean.unlink()

        lookalike = notes / "lookalike.md"
        lookalike.write_text("See https://foo.cluster.local.example.org/.\n")
        if any(p.name == "lookalike.md" for p, _ in check(root)):
            print("self-test FAILED: flagged cluster.local.example.org", file=sys.stderr)
            failures += 1
        lookalike.unlink()

        emphasised = notes / "emph.md"
        emphasised.write_text("Host _hidden.mctl.ai_ and _10.42.0.12_.\n")
        emph_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/emph.md",
            "unpublished host hidden.mctl.ai",
        ) not in emph_found or (
            "platform-gitops/agents-state/mctl-docs/inbox/emph.md",
            "private address 10.42.0.12",
        ) not in emph_found:
            print("self-test FAILED: missed Markdown-emphasised host or address", file=sys.stderr)
            failures += 1
        emphasised.unlink()

        (docs / "ideo.md").write_text(
            "See https://hidden.mctl.ai。example.org/docs for the lookalike.\n"
        )
        ideo_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in ideo_found:
            print("self-test FAILED: ideographic stop published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        other = notes / "report.markdown"
        other.write_text("Origin 10.42.0.12 answered.\n")
        other_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/report.markdown",
            "private address 10.42.0.12",
        ) not in other_found:
            print("self-test FAILED: skipped a .markdown note", file=sys.stderr)
            failures += 1
        other.unlink()

        target_dir = root / "platform-gitops" / "agents-state" / "mctl-docs" / "10.42.0.12"
        target_dir.mkdir()
        dir_link = notes / "dirlink.md"
        dir_link.symlink_to(target_dir)
        try:
            check(root)
            print("self-test FAILED: symlink-to-directory note was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "symlink" not in str(exc):
                print(f"self-test FAILED: symlink-to-directory raised {exc}", file=sys.stderr)
                failures += 1
        dir_link.unlink()
        target_dir.rmdir()

        inbox_target = root / "platform-gitops" / "agents-state" / "mctl-docs" / "10.42.0.12"
        inbox_target.mkdir()
        inbox_path = notes
        # Replace the real inbox directory with a symlink.
        for child in list(notes.iterdir()):
            if child.is_file() or child.is_symlink():
                child.unlink()
            elif child.is_dir():
                for nested in child.rglob("*"):
                    if nested.is_file() or nested.is_symlink():
                        nested.unlink()
                child.rmdir()
        notes.rmdir()
        notes.symlink_to(inbox_target)
        try:
            check(root)
            print("self-test FAILED: inbox directory symlink was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "symlink" not in str(exc):
                print(f"self-test FAILED: inbox directory symlink raised {exc}", file=sys.stderr)
                failures += 1
        notes.unlink()
        inbox_target.rmdir()
        notes.mkdir()
        (notes / "ok.md").write_text("Public API is api.mctl.ai.\n")
        (notes / "host.md").write_text("Internal service at hidden.mctl.ai.\n")
        (notes / "cluster.md").write_text(
            "Call http://mctl-api.mctl-api.svc.cluster.local:8080.\n"
        )

        (docs / "letter.md").write_text(
            "See https://hidden.mctl.aié.example.org/docs for the lookalike.\n"
        )
        letter_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in letter_found:
            print("self-test FAILED: unicode letter suffix published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        entity = notes / "entity.md"
        entity.write_text("Origin http://10&#46;42&#46;0&#46;12/\n")
        entity_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/entity.md",
            "private address 10.42.0.12",
        ) not in entity_found:
            print("self-test FAILED: missed HTML-entity address", file=sys.stderr)
            failures += 1
        entity.unlink()

        bare = digest / "search.md"
        bare.write_text("Use cluster.local as the DNS search domain.\n")
        bare_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/_mentor/digest/search.md",
            "cluster-internal name cluster.local",
        ) not in bare_found:
            print("self-test FAILED: missed bare cluster.local", file=sys.stderr)
            failures += 1
        bare.unlink()

        (docs / "entity-host.md").write_text(
            "See https://hidden.mctl.ai&#46;example.org/docs for the lookalike.\n"
        )
        entity_host = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in entity_host:
            print("self-test FAILED: entity suffix published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        encoded_cluster = notes / "encoded-cluster.md"
        encoded_cluster.write_text("See https://svc.cluster&#x3002;local/.\n")
        encoded_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/encoded-cluster.md",
            "cluster-internal name svc.cluster.local",
        ) not in encoded_found:
            print("self-test FAILED: missed entity-encoded cluster.local", file=sys.stderr)
            failures += 1
        encoded_cluster.unlink()

        short_ip = notes / "short-ip.md"
        short_ip.write_text("Origin http://10.42.12/\n")
        short_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/short-ip.md",
            "private address 10.42.0.12",
        ) not in short_found:
            print("self-test FAILED: missed short private address", file=sys.stderr)
            failures += 1
        short_ip.unlink()

        (docs / "unicode-prefix.md").write_text(
            "See https://caféhidden.mctl.ai/docs for the lookalike.\n"
        )
        prefix_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in prefix_found:
            print("self-test FAILED: unicode prefix published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        emph_cluster = notes / "emph-cluster.md"
        emph_cluster.write_text("Use _svc.cluster.local._ internally.\n")
        emph_cluster_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/emph-cluster.md",
            "cluster-internal name svc.cluster.local",
        ) not in emph_cluster_found:
            print("self-test FAILED: missed emphasised cluster.local", file=sys.stderr)
            failures += 1
        emph_cluster.unlink()

        overflow = notes / "overflow-ip.md"
        overflow.write_text("Origin http://10.42.256/\n")
        overflow_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/overflow-ip.md",
            "private address 10.42.1.0",
        ) not in overflow_found:
            print("self-test FAILED: missed overflow short address", file=sys.stderr)
            failures += 1
        overflow.unlink()

        dns_ip = notes / "dns-ip.md"
        dns_ip.write_text("See https://10.42.example.org/.\n")
        if any(p.name == "dns-ip.md" for p, _ in check(root)):
            print("self-test FAILED: flagged numeric DNS prefix", file=sys.stderr)
            failures += 1
        dns_ip.unlink()

        wide_short = notes / "wide-short-ip.md"
        wide_short.write_text("Origin http://10.1024/\n")
        wide_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/wide-short-ip.md",
            "private address 10.0.4.0",
        ) not in wide_found:
            print("self-test FAILED: missed two-part overflow address", file=sys.stderr)
            failures += 1
        wide_short.unlink()

        dns_quad = notes / "dns-quad.md"
        dns_quad.write_text("See https://10.42.0.12.example.org/.\n")
        if any(p.name == "dns-quad.md" for p, _ in check(root)):
            print("self-test FAILED: flagged dotted-quad DNS prefix", file=sys.stderr)
            failures += 1
        dns_quad.unlink()

        (docs / "decomposed-prefix.md").write_text(
            "See https://cafe\u0301hidden.mctl.ai/docs for the lookalike.\n"
        )
        decomposed_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in decomposed_found:
            print(
                "self-test FAILED: combining-mark prefix published hidden.mctl.ai",
                file=sys.stderr,
            )
            failures += 1

        tenant = root / "platform-gitops" / "agents-state" / "mctl-docs"
        archive_inbox = (
            root / "platform-gitops" / "agents-state" / "archive" / "mctl-docs" / "inbox"
        )
        archive_inbox.mkdir(parents=True)
        (archive_inbox / "leak.md").write_text("Origin 10.42.0.12 answered.\n")
        moved = root / "platform-gitops" / "agents-state" / "mctl-docs.real"
        tenant.rename(moved)
        tenant.symlink_to(archive_inbox.parent)
        try:
            check(root)
            print("self-test FAILED: tenant directory symlink was accepted", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "symlink" not in str(exc):
                print(f"self-test FAILED: tenant directory symlink raised {exc}", file=sys.stderr)
                failures += 1
        tenant.unlink()
        moved.rename(tenant)
        (archive_inbox / "leak.md").unlink()
        archive_inbox.rmdir()
        archive_inbox.parent.rmdir()
        archive_inbox.parent.parent.rmdir()

        (docs / "unicode.md").write_text(
            "See https://hidden.mctl.ai.éxample.org/docs for the lookalike.\n"
        )
        unicode_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in unicode_found:
            print(
                "self-test FAILED: unicode suffix published hidden.mctl.ai",
                file=sys.stderr,
            )
            failures += 1

        blocked = root / "platform-gitops" / "agents-state" / "mctl-api" / "inbox"
        blocked.mkdir(parents=True)
        (blocked / "secret.md").write_text("Internal service at hidden.mctl.ai.\n")
        os.chmod(blocked, 0)
        try:
            check(root)
            print("self-test FAILED: unreadable inbox was skipped", file=sys.stderr)
            failures += 1
        except RuntimeError as exc:
            if "unreadable" not in str(exc):
                print(f"self-test FAILED: unreadable inbox raised {exc}", file=sys.stderr)
                failures += 1
        finally:
            os.chmod(blocked, 0o755)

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
        "a cluster.local name and an RFC1918 address, and fails closed "
        "on UTF-16 notes, unreadable inboxes and lookalike suffixes"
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
