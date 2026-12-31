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
`hidden.mctl.ai.example.org` does not publish `hidden.mctl.ai`. NFKC maps
fullwidth letters to ASCII. Combining marks stay attached to their label
during allowlisting so they cannot invent a different published name.
URL hosts are parsed with inet_aton, so `http://10.1024/` is `10.0.4.0`
and `http://012.0.0.1/` is `10.0.0.1`.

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
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
AGENTS_STATE = ROOT / "platform-gitops" / "agents-state"

# Underscore is Markdown emphasis in notes, so `_hidden.mctl.ai_` still
# matches. Allowlisting uses HOST_ALLOW_RE, where `_` stays inside the
# label: `backup_hidden.mctl.ai` must not publish `hidden.mctl.ai`.
HOST_RE = re.compile(
    r"(?<![A-Za-z0-9.-])(?<![^\W_])((?:[^\W_]+(?:-+[^\W_]+)*\.)*mctl\.ai)(?![A-Za-z0-9-])(?![^\W_])(?!\.[^\W_])",
    re.I,
)
HOST_ALLOW_RE = re.compile(
    r"(?<![A-Za-z0-9._-])(?<![^\W])((?:[^\W_]+(?:[-_]+[^\W_]+)*\.)*mctl\.ai)(?![A-Za-z0-9_-])(?![^\W])(?!\.[^\W])",
    re.I,
)
CLUSTER_RE = re.compile(
    r"(?<![A-Za-z0-9.-])(?<![^\W_])((?:[A-Za-z0-9-]+\.)*cluster\.local)(?![A-Za-z0-9-])(?![^\W_])(?!\.[^\W_])",
    re.I,
)
# A dotted numeric host is an address only when the name ends there.
# Continuation after the quad is checked in Python so a Unicode label
# such as `.éxample.org` is not treated as a bare address.
IPV4_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9.-])((?:0[xX][0-9A-Fa-f]+|\d+)(?:\.(?:0[xX][0-9A-Fa-f]+|\d+)){3})"
)
# URL hosts are parsed with urllib after the raw URL is located, so a
# percent-encoded `#` in userinfo cannot hide the authority. Bare `10.5`
# in prose stays a version.
URL_RE = re.compile(
    r"(?:[a-z][a-z0-9+.-]*:)?//[^\s<>\"]+",
    re.I,
)
STOP_CHARS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})


def canonical_host(name: str) -> str:
    # Punycode each label directly. Python's IDNA codec maps `ß` to `ss`,
    # but browsers keep `faß` as `xn--fa-hia`.
    name = name.lower().rstrip(".")
    labels: list[str] = []
    for label in name.split("."):
        if not label or label.isascii():
            labels.append(label)
            continue
        try:
            labels.append("xn--" + label.encode("punycode").decode("ascii"))
        except UnicodeError:
            labels.append(label)
    return ".".join(labels)


def normalize(text: str) -> str:
    # Unescape before translating stops: `&#x3002;` becomes an ideographic
    # dot only after html.unescape. NFKC maps fullwidth letters to ASCII
    # and composes `e` + acute into `é`, so a longer label cannot publish
    # its ASCII tail. Combining marks stay in the text: replacing them
    # would invent a different hostname.
    text = unquote(html.unescape(text))
    text = unicodedata.normalize("NFKC", text.translate(STOP_CHARS))
    # Soft hyphen and other format characters are ignored by IDNA, so
    # `mc\u00adtl.ai` is `mctl.ai` to a browser.
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def _host_neighbour(ch: str) -> bool:
    # Letters, digits, marks and symbols can belong to a distinct hostname.
    # Punctuation such as `」` or `—` is a boundary.
    return unicodedata.category(ch)[0] in "LMN" or unicodedata.category(ch) == "So"


def strip_marks(text: str) -> str:
    return "".join(ch for ch in text if not unicodedata.category(ch).startswith("M"))


def iter_names(
    pattern: re.Pattern[str], text: str, *, ascii_host: bool = False
) -> list[str]:
    names: list[str] = []
    for match in pattern.finditer(text):
        start, end = match.start(1), match.end(1)
        if start > 0 and unicodedata.category(text[start - 1]).startswith("M"):
            continue
        if end < len(text) and unicodedata.category(text[end]).startswith("M"):
            continue
        if ascii_host:
            if start > 0 and _host_neighbour(text[start - 1]):
                continue
            if end < len(text) and _host_neighbour(text[end]):
                continue
            if (
                end + 1 < len(text)
                and text[end] == "."
                and _host_neighbour(text[end + 1])
            ):
                continue
        names.append(match.group(1))
    return names

PUBLIC_SKIP_DIR_NAMES = {".git", "agents-state", "node_modules", ".worktrees"}
NOTE_SKIP_DIR_NAMES = {".git"}
PUBLIC_SUFFIXES = {".md", ".markdown", ".yaml", ".yml", ".tf", ".json"}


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


def tracked_files(root: Path) -> set[Path] | None:
    # Allowlist only files that a commit can publish. Untracked notes in the
    # working tree must not make an unpublished host look public.
    try:
        listed = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            check=False,
            capture_output=True,
        )
    except OSError:
        return None
    if listed.returncode != 0:
        return None
    return {root / name for name in listed.stdout.decode("utf-8").split("\0") if name}


def public_hosts(root: Path) -> set[str]:
    hosts = {"mctl.ai", "www.mctl.ai"}
    tracked = tracked_files(root)
    for path in walk_files(root, PUBLIC_SKIP_DIR_NAMES):
        if tracked is not None and path not in tracked:
            continue
        if path.suffix.lower() not in PUBLIC_SUFFIXES:
            continue
        rel = path.relative_to(root)
        if any(part in PUBLIC_SKIP_DIR_NAMES for part in rel.parts):
            continue
        if path.is_symlink():
            continue
        text = re.sub(
            r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])",
            r"\1",
            normalize(read_utf8(path)),
        )
        hosts.update(
            canonical_host(h) for h in iter_names(HOST_ALLOW_RE, text, ascii_host=True)
        )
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


def parse_ipv4_part(part: str) -> int | None:
    # WHATWG / inet_aton: 0x hex, leading 0 octal, otherwise decimal.
    if not part:
        return None
    if part.lower().startswith("0x"):
        digits = part[2:]
        # Browsers treat an empty hex payload (`0x`) as zero.
        if not digits:
            return 0
        if any(ch not in "0123456789abcdefABCDEF" for ch in digits):
            return None
        return int(digits, 16)
    if part.startswith("0") and len(part) > 1:
        if any(ch not in "01234567" for ch in part):
            return None
        return int(part, 8)
    if not part.isascii() or not part.isdigit():
        return None
    return int(part, 10)


def parse_ipv4_host(host: str) -> list[int] | None:
    host = host.rstrip(".")
    if not host or host.startswith("["):
        return None
    parts = host.split(".")
    if not 1 <= len(parts) <= 4:
        return None
    parsed: list[int] = []
    for part in parts:
        value = parse_ipv4_part(part)
        if value is None:
            return None
        parsed.append(value)
    return parsed


def dotted_private(parts: list[int]) -> str | None:
    # Browser inet_aton: 10.1 -> 10.0.0.1, 10.42.12 -> 10.42.0.12,
    # 10.42.256 -> 10.42.1.0, 10.1024 -> 10.0.4.0, 012.0.0.1 -> 10.0.0.1.
    # Only the final component may exceed 255. A single decimal is the
    # 32-bit form.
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


def hostname_continues(text: str, end: int, start: int = 0) -> bool:
    if end >= len(text):
        return False
    ch = text[end]
    if ch.isalnum() or ch in "-%":
        return True
    # Trailing `_` is Markdown emphasis (`_10.42.0.12_`), not a DNS label.
    if ch == "_":
        if start > 0 and text[start - 1] == "_":
            return False
        return end + 1 < len(text) and (
            text[end + 1].isalnum() or text[end + 1] in ".-_"
        )
    if ch == "." and end + 1 < len(text):
        nxt = text[end + 1]
        return nxt.isalnum() or nxt in "-_"
    return False


def authority_host(raw: str) -> tuple[str | None, str]:
    try:
        parsed = urlparse(raw)
        host = parsed.hostname
        rest = parsed.path or ""
        if parsed.query:
            rest += "?" + parsed.query
        if parsed.fragment:
            rest += "#" + parsed.fragment
    except ValueError:
        rest = raw.split("://", 1)[-1]
        if rest.startswith("//"):
            rest = rest[2:]
        authority, _, tail = rest.partition("/")
        authority = authority.split("?", 1)[0].split("#", 1)[0]
        if "@" in authority:
            authority = authority.rsplit("@", 1)[1]
        host = authority.split(":", 1)[0] or None
        rest = "/" + tail if tail else ""
    if not host and rest.startswith("/"):
        # `https:///10.1024/` leaves netloc empty; browsers still use the
        # first path segment as the host. Query and fragment are not part
        # of that segment.
        segment = rest.lstrip("/").split("/", 1)[0]
        segment = segment.split("?", 1)[0].split("#", 1)[0]
        if segment:
            host = segment
    if host:
        host = unquote(host).rstrip(".")
    return host, rest


def url_authority_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for match in URL_RE.finditer(text):
        raw = match.group(0)
        scheme = raw.find("//")
        if scheme < 0:
            continue
        start = match.start() + scheme + 2
        rest = raw[scheme + 2 :]
        cut = len(rest)
        for sep in "/?#":
            pos = rest.find(sep)
            if pos >= 0:
                cut = min(cut, pos)
        spans.append((start, start + cut))
    return spans


def iter_urls(text: str) -> list[str]:
    urls: list[str] = []
    pos = 0
    while True:
        match = URL_RE.search(text, pos)
        if match is None:
            break
        raw = match.group(0)
        # Angle-delimited Markdown destinations may contain `)`. Otherwise
        # keep balanced parentheses in userinfo and stop at the `)` that
        # closes a Markdown link.
        angled = match.start() > 0 and text[match.start() - 1] == "<"
        depth = 0
        end = 0
        for index, ch in enumerate(raw):
            if angled and ch == ">":
                break
            if not angled and ch == "(":
                depth += 1
            elif not angled and ch == ")":
                if depth == 0:
                    break
                depth -= 1
            end = index + 1
        urls.append(raw[:end].rstrip(".,;]>\"'"))
        pos = match.start() + max(end, 1)
    return urls


def url_hosts(text: str) -> list[tuple[str | None, str]]:
    found: list[tuple[str | None, str]] = []
    for raw in iter_urls(text):
        found.append(authority_host(raw))
    return found


def private_from_host(host: str) -> str | None:
    parts = parse_ipv4_host(host)
    if parts is not None:
        return dotted_private(parts)
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return None
    mapped = addr.ipv4_mapped if isinstance(addr, ipaddress.IPv6Address) else None
    if mapped is not None and any(mapped in net for net in RFC1918):
        return str(mapped)
    return None


def userinfo_of(raw: str) -> str:
    rest = raw.split("://", 1)[-1]
    if rest.startswith("//"):
        rest = rest[2:]
    authority = rest.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "@" not in authority:
        return ""
    # Keep percent-encoding: `%23` is not a fragment delimiter in userinfo.
    return authority.rsplit("@", 1)[0]


def findings_for(text: str, allowed: set[str]) -> list[str]:
    # Markdown escapes `\/` in links. Drop those slashes' backslashes
    # before URL matching so `http:\/\/10.1024/` is still a URL.
    text = re.sub(r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])", r"\1", text)
    allowed = {canonical_host(name) for name in allowed}
    # Locate URLs before document-wide unquote: `%23` in userinfo is `#`,
    # and unquoting first would hide the authority from the parser.
    hits: list[str] = []
    # Parse the original URLs only. Document-wide unquote turns `%23` in
    # userinfo into `#`, which would make the parser treat a userinfo
    # prefix as the host.
    pending = list(iter_urls(text))
    seen_raw: set[str] = set()
    while pending:
        raw = pending.pop()
        if raw in seen_raw:
            continue
        seen_raw.add(raw)
        host, rest = authority_host(raw)
        pending.extend(iter_urls(rest))
        if host:
            name = normalize(host).lower()
            private = private_from_host(name)
            if private:
                hits.append(f"private address {private}")
            if name == "mctl.ai" or name.endswith(".mctl.ai"):
                canon = canonical_host(name)
                if canon not in allowed:
                    hits.append(f"unpublished host {canon}")
            if name == "cluster.local" or name.endswith(".cluster.local"):
                hits.append(f"cluster-internal name {name}")
        userinfo = userinfo_of(raw)
        for found in re.finditer(
            r"(?:0[xX][0-9A-Fa-f]+|\d+)(?:\.(?:0[xX][0-9A-Fa-f]+|\d+)){1,3}",
            userinfo,
        ):
            if hostname_continues(userinfo, found.end(), found.start()):
                continue
            private = private_from_host(found.group(0))
            if private:
                hits.append(f"private address {private}")
        # Paths use four-part addresses only. `/releases/10.5` is a version.
        for found in re.finditer(
            r"(?:0[xX][0-9A-Fa-f]+|\d+)(?:\.(?:0[xX][0-9A-Fa-f]+|\d+)){3}",
            rest,
        ):
            if hostname_continues(rest, found.end(), found.start()):
                continue
            private = private_from_host(found.group(0))
            if private:
                hits.append(f"private address {private}")
    # HTML entities hide short hosts from the raw parser (`&#46;` contains
    # `#`). Decode entities only, so `%23` in userinfo stays encoded.
    if "&" in text:
        for host, _rest in url_hosts(html.unescape(text)):
            if not host:
                continue
            private = private_from_host(normalize(host).lower())
            if private:
                hits.append(f"private address {private}")
    for found in re.finditer(r"\[([0-9A-Fa-f:.]+)\]", text):
        private = private_from_host(found.group(1))
        if private:
            hits.append(f"private address {private}")
    text = normalize(text)
    # Notes also match with combining marks removed, so an overlay cannot
    # hide `hidden.mctl.ai`. Allowlisting does not strip marks: that would
    # invent a different published name.
    scan = strip_marks(text)
    for pattern in (HOST_RE, HOST_ALLOW_RE):
        full_names = {
            canonical_host(host)
            for host in iter_names(HOST_ALLOW_RE, text) + iter_names(HOST_ALLOW_RE, scan)
        }
        for host in iter_names(pattern, text):
            name = canonical_host(host)
            if any(longer != name and longer.endswith(name) for longer in full_names):
                continue
            if name not in allowed:
                hits.append(f"unpublished host {name}")
        for host in iter_names(pattern, scan):
            name = canonical_host(host)
            if any(longer != name and longer.endswith(name) for longer in full_names):
                continue
            if name not in allowed:
                hits.append(f"unpublished host {name}")
    # A combining mark makes a distinct name even when the same note also
    # spells the published ASCII host.
    if scan != text:
        index_map: list[int] = []
        for index, ch in enumerate(text):
            if not unicodedata.category(ch).startswith("M"):
                index_map.append(index)
        for match in HOST_RE.finditer(scan):
            start = index_map[match.start(1)]
            end = index_map[match.end(1) - 1] + 1
            if text[start:end] != match.group(1):
                hits.append(f"unpublished host {canonical_host(match.group(1))}")
    for name in iter_names(CLUSTER_RE, scan):
        hits.append(f"cluster-internal name {name.lower()}")
    for match in IPV4_TOKEN_RE.finditer(scan):
        if hostname_continues(scan, match.end(1), match.start(1)):
            continue
        private = private_from_host(match.group(1))
        if private:
            hits.append(f"private address {private}")
    # `http:/10.1024/` is accepted by browsers and resolves to 10.0.4.0.
    for match in re.finditer(r"https?:/([^/\s]+)", scan, re.I):
        private = private_from_host(match.group(1))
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

        octal_ip = notes / "octal-ip.md"
        octal_ip.write_text("Origin http://012.0.0.1/\n")
        octal_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/octal-ip.md",
            "private address 10.0.0.1",
        ) not in octal_found:
            print("self-test FAILED: missed octal private address", file=sys.stderr)
            failures += 1
        octal_ip.unlink()

        trailing_dot = notes / "trailing-dot-ip.md"
        trailing_dot.write_text("Origin http://10.1024./\n")
        trailing_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/trailing-dot-ip.md",
            "private address 10.0.4.0",
        ) not in trailing_found:
            print("self-test FAILED: missed trailing-dot short address", file=sys.stderr)
            failures += 1
        trailing_dot.unlink()

        hyphen_dns = notes / "hyphen-dns.md"
        hyphen_dns.write_text("See https://10.42.0.12-backup.example.org/.\n")
        if any(p.name == "hyphen-dns.md" for p, _ in check(root)):
            print("self-test FAILED: flagged hyphenated DNS prefix", file=sys.stderr)
            failures += 1
        hyphen_dns.unlink()

        fullwidth = notes / "fullwidth.md"
        fullwidth.write_text("Internal https://ｈｉｄｄｅｎ.mctl.ai/\n")
        fullwidth_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/fullwidth.md",
            "unpublished host hidden.mctl.ai",
        ) not in fullwidth_found:
            print("self-test FAILED: missed fullwidth unpublished host", file=sys.stderr)
            failures += 1
        fullwidth.unlink()

        (docs / "overlay.md").write_text(
            "See https://demo\u0338.mctl.ai/docs for the lookalike.\n"
        )
        overlay_note = notes / "overlay-note.md"
        overlay_note.write_text("Internal service at demox.mctl.ai.\n")
        overlay_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/overlay-note.md",
            "unpublished host demox.mctl.ai",
        ) not in overlay_found:
            print(
                "self-test FAILED: combining overlay published demox.mctl.ai",
                file=sys.stderr,
            )
            failures += 1
        overlay_note.unlink()

        soft = notes / "soft-hyphen.md"
        soft.write_text("See https://hidden.mc\u00adtl.ai/\n")
        soft_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/soft-hyphen.md",
            "unpublished host hidden.mctl.ai",
        ) not in soft_found:
            print("self-test FAILED: missed soft-hyphen unpublished host", file=sys.stderr)
            failures += 1
        soft.unlink()

        scheme_rel = notes / "scheme-rel.md"
        scheme_rel.write_text("origin(//10.1024/)\n")
        scheme_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/scheme-rel.md",
            "private address 10.0.4.0",
        ) not in scheme_found:
            print("self-test FAILED: missed scheme-relative short address", file=sys.stderr)
            failures += 1
        scheme_rel.unlink()

        (docs / "underscore-host.md").write_text(
            "See https://backup_hidden.mctl.ai/docs for the lookalike.\n"
        )
        underscore_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in underscore_found:
            print(
                "self-test FAILED: underscore label published hidden.mctl.ai",
                file=sys.stderr,
            )
            failures += 1

        unicode_dns = notes / "unicode-dns-ip.md"
        unicode_dns.write_text("See https://10.42.0.12.éxample.org/.\n")
        if any(p.name == "unicode-dns-ip.md" for p, _ in check(root)):
            print("self-test FAILED: flagged Unicode DNS suffix after IPv4", file=sys.stderr)
            failures += 1
        unicode_dns.unlink()

        userinfo = notes / "userinfo-ip.md"
        userinfo.write_text("See https://name%23tag@10.1024/\n")
        userinfo_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/userinfo-ip.md",
            "private address 10.0.4.0",
        ) not in userinfo_found:
            print("self-test FAILED: missed userinfo short address", file=sys.stderr)
            failures += 1
        userinfo.unlink()

        under_host = notes / "under-host.md"
        under_host.write_text("See https://backup_api.mctl.ai/\n")
        under_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/under-host.md",
            "unpublished host backup_api.mctl.ai",
        ) not in under_found:
            print("self-test FAILED: missed underscore URL hostname", file=sys.stderr)
            failures += 1
        under_host.unlink()

        (docs / "snowman.md").write_text(
            "See https://\u2603hidden.mctl.ai/docs for the lookalike.\n"
        )
        snowman_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in snowman_found:
            print("self-test FAILED: snowman prefix published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        under_dns = notes / "under-dns-ip.md"
        under_dns.write_text("See https://10.42.0.12_.example.org/\n")
        if any(p.name == "under-dns-ip.md" for p, _ in check(root)):
            print("self-test FAILED: flagged underscore DNS suffix after IPv4", file=sys.stderr)
            failures += 1
        under_dns.unlink()

        ethiopic = notes / "ethiopic-dns.md"
        ethiopic.write_text("See https://\u1369.example.org/\n")
        try:
            if any(p.name == "ethiopic-dns.md" for p, _ in check(root)):
                print("self-test FAILED: flagged Ethiopic DNS label", file=sys.stderr)
                failures += 1
        except Exception as exc:
            print(f"self-test FAILED: Ethiopic DNS label raised {exc}", file=sys.stderr)
            failures += 1
        ethiopic.unlink()

        path_ip = notes / "path-ip.md"
        path_ip.write_text("See https://example.org/statusorigin10.42.0.12\n")
        path_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/path-ip.md",
            "private address 10.42.0.12",
        ) not in path_found:
            print("self-test FAILED: missed address in URL path", file=sys.stderr)
            failures += 1
        path_ip.unlink()

        triple = notes / "triple-slash.md"
        triple.write_text("See https:///10.1024/\n")
        triple_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/triple-slash.md",
            "private address 10.0.4.0",
        ) not in triple_found:
            print("self-test FAILED: missed triple-slash short address", file=sys.stderr)
            failures += 1
        triple.unlink()

        (docs / "snowman-suffix.md").write_text(
            "See https://hidden.mctl.ai.\u2603/docs for the lookalike.\n"
        )
        suffix_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in suffix_found:
            print("self-test FAILED: snowman suffix published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        bracket = notes / "bracket-userinfo.md"
        bracket.write_text("See https://user%5Btag@example.org/\n")
        try:
            check(root)
        except Exception as exc:
            print(f"self-test FAILED: bracket userinfo raised {exc}", file=sys.stderr)
            failures += 1
        bracket.unlink()

        userinfo_ip = notes / "userinfo-literal.md"
        userinfo_ip.write_text("See https://10.42.0.12@example.org/\n")
        userinfo_ip_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/userinfo-literal.md",
            "private address 10.42.0.12",
        ) not in userinfo_ip_found:
            print("self-test FAILED: missed userinfo literal address", file=sys.stderr)
            failures += 1
        userinfo_ip.unlink()

        mapped = notes / "mapped-ip.md"
        mapped.write_text("See http://[::ffff:10.42.0.12]/\n")
        mapped_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/mapped-ip.md",
            "private address 10.42.0.12",
        ) not in mapped_found:
            print("self-test FAILED: missed IPv4-mapped address", file=sys.stderr)
            failures += 1
        mapped.unlink()

        glued = notes / "glued-links.md"
        glued.write_text("public(https://example.org/)origin(http://10.1024/)\n")
        glued_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/glued-links.md",
            "private address 10.0.4.0",
        ) not in glued_found:
            print("self-test FAILED: missed address in adjacent Markdown link", file=sys.stderr)
            failures += 1
        glued.unlink()

        triple_query = notes / "triple-query.md"
        triple_query.write_text("See https:///10.1024?probe=1\n")
        triple_query_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/triple-query.md",
            "private address 10.0.4.0",
        ) not in triple_query_found:
            print("self-test FAILED: missed triple-slash query address", file=sys.stderr)
            failures += 1
        triple_query.unlink()

        hash_user = notes / "hash-userinfo.md"
        hash_user.write_text("See https://10.1024%23build@example.org/\n")
        if any(p.name == "hash-userinfo.md" for p, _ in check(root)):
            print("self-test FAILED: flagged encoded hash userinfo as private host", file=sys.stderr)
            failures += 1
        hash_user.unlink()

        entity_short = notes / "entity-short.md"
        entity_short.write_text("See http://10&#46;1024/\n")
        entity_short_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/entity-short.md",
            "private address 10.0.4.0",
        ) not in entity_short_found:
            print("self-test FAILED: missed entity-encoded short address", file=sys.stderr)
            failures += 1
        entity_short.unlink()

        mapped_hex = notes / "mapped-hex.md"
        mapped_hex.write_text("See http://[::ffff:a2a:c]/\n")
        mapped_hex_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/mapped-hex.md",
            "private address 10.42.0.12",
        ) not in mapped_hex_found:
            print("self-test FAILED: missed hexadecimal mapped address", file=sys.stderr)
            failures += 1
        mapped_hex.unlink()

        idn = notes / "idn-host.md"
        idn.write_text("Internal caf\u00e9.mctl.ai\n")
        idn_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/idn-host.md",
            "unpublished host xn--caf-dma.mctl.ai",
        ) not in idn_found:
            print("self-test FAILED: missed unpublished IDN host", file=sys.stderr)
            failures += 1
        idn.unlink()

        version_path = notes / "version-path.md"
        version_path.write_text("See https://example.org/releases/10.5\n")
        if any(p.name == "version-path.md" for p, _ in check(root)):
            print("self-test FAILED: flagged release version as private address", file=sys.stderr)
            failures += 1
        version_path.unlink()

        dbl = notes / "double-hyphen.md"
        dbl.write_text("Internal service--preview.mctl.ai\n")
        dbl_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/double-hyphen.md",
            "unpublished host service--preview.mctl.ai",
        ) not in dbl_found:
            print("self-test FAILED: missed double-hyphen unpublished host", file=sys.stderr)
            failures += 1
        dbl.unlink()

        (docs / "puny.md").write_text("Published xn--caf-dma.mctl.ai\n")
        puny_note = notes / "puny-note.md"
        puny_note.write_text("See caf\u00e9.mctl.ai\n")
        if any(p.name == "puny-note.md" for p, _ in check(root)):
            print("self-test FAILED: Unicode spelling of a published IDN host was rejected", file=sys.stderr)
            failures += 1
        puny_note.unlink()

        escaped = notes / "escaped-url.md"
        escaped.write_text("origin(http:\\/\\/10.1024/)\n")
        escaped_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/escaped-url.md",
            "private address 10.0.4.0",
        ) not in escaped_found:
            print("self-test FAILED: missed Markdown-escaped short address", file=sys.stderr)
            failures += 1
        escaped.unlink()

        hash_entity = notes / "hash-entity.md"
        hash_entity.write_text("See https://10.1024%23build@example.org/ and &#169;\n")
        if any(p.name == "hash-entity.md" for p, _ in check(root)):
            print("self-test FAILED: unrelated entity reparsed encoded userinfo", file=sys.stderr)
            failures += 1
        hash_entity.unlink()

        path_dns = notes / "path-dns-ip.md"
        path_dns.write_text("See https://example.org/docs/10.42.0.12.example.org/\n")
        if any(p.name == "path-dns-ip.md" for p, _ in check(root)):
            print("self-test FAILED: flagged DNS name in URL path", file=sys.stderr)
            failures += 1
        path_dns.unlink()

        sharp = notes / "sharp-s.md"
        sharp.write_text("See https://fa\u00df.mctl.ai/\n")
        sharp_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/sharp-s.md",
            "unpublished host xn--fa-hia.mctl.ai",
        ) not in sharp_found:
            print("self-test FAILED: mapped sharp-s host onto ss", file=sys.stderr)
            failures += 1
        sharp.unlink()

        escaped_dot = notes / "escaped-dot.md"
        escaped_dot.write_text("origin(http://10\\.1024/)\n")
        escaped_dot_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/escaped-dot.md",
            "private address 10.0.4.0",
        ) not in escaped_dot_found:
            print("self-test FAILED: missed Markdown-escaped dotted address", file=sys.stderr)
            failures += 1
        escaped_dot.unlink()

        (docs / "cjk-quote.md").write_text("The endpoint is api.mctl.ai\u300d\n")
        quote_note = notes / "quote-note.md"
        quote_note.write_text("Public API is api.mctl.ai.\n")
        if any(p.name == "quote-note.md" for p, _ in check(root)):
            print("self-test FAILED: CJK punctuation hid a published host", file=sys.stderr)
            failures += 1
        quote_note.unlink()

        paren_user = notes / "paren-userinfo.md"
        paren_user.write_text("origin(http://user(name)@10.1024/)\n")
        paren_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/paren-userinfo.md",
            "private address 10.0.4.0",
        ) not in paren_found:
            print("self-test FAILED: missed short address after parenthesized userinfo", file=sys.stderr)
            failures += 1
        paren_user.unlink()

        empty_hex = notes / "empty-hex.md"
        empty_hex.write_text("See http://10.0x/\n")
        empty_hex_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/empty-hex.md",
            "private address 10.0.0.0",
        ) not in empty_hex_found:
            print("self-test FAILED: missed empty-hex private address", file=sys.stderr)
            failures += 1
        empty_hex.unlink()

        (docs / "cafe.md").write_text("Published cafe.mctl.ai\n")
        overlay_host = notes / "overlay-host.md"
        overlay_host.write_text("Internal cafe\u0338.mctl.ai\n")
        overlay_host_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/overlay-host.md",
            "unpublished host cafe.mctl.ai",
        ) not in overlay_host_found:
            print("self-test FAILED: combining mark hid a distinct host", file=sys.stderr)
            failures += 1
        overlay_host.unlink()

        (docs / "endpoints.markdown").write_text("Documented preview.mctl.ai\n")
        markdown_note = notes / "markdown-pub.md"
        markdown_note.write_text("See preview.mctl.ai\n")
        if any(p.name == "markdown-pub.md" for p, _ in check(root)):
            print("self-test FAILED: .markdown publication was ignored", file=sys.stderr)
            failures += 1
        markdown_note.unlink()

        both = notes / "marked-and-plain.md"
        both.write_text("See cafe.mctl.ai and cafe\u0338.mctl.ai\n")
        (docs / "cafe.md").write_text("Published cafe.mctl.ai\n")
        both_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/marked-and-plain.md",
            "unpublished host cafe.mctl.ai",
        ) not in both_found:
            print("self-test FAILED: marked host passed beside its ASCII spelling", file=sys.stderr)
            failures += 1
        both.unlink()

        under_plain = notes / "under-plain.md"
        under_plain.write_text("Internal backup_api.mctl.ai\n")
        under_plain_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/under-plain.md",
            "unpublished host backup_api.mctl.ai",
        ) not in under_plain_found:
            print("self-test FAILED: missed underscore host in prose", file=sys.stderr)
            failures += 1
        under_plain.unlink()

        (docs / "escaped-dot-host.md").write_text(
            "See https://hidden.mctl.ai\\.example.org/\n"
        )
        escaped_host = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/host.md",
            "unpublished host hidden.mctl.ai",
        ) not in escaped_host:
            print("self-test FAILED: escaped dot published hidden.mctl.ai", file=sys.stderr)
            failures += 1

        nested = notes / "nested-url.md"
        nested.write_text("See https://example.org/nexthttp://10.1024/\n")
        nested_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/nested-url.md",
            "private address 10.0.4.0",
        ) not in nested_found:
            print("self-test FAILED: missed nested short address", file=sys.stderr)
            failures += 1
        nested.unlink()

        apostrophe = notes / "apostrophe-user.md"
        apostrophe.write_text("Origin(http://o'connor@10.1024/)\n")
        apostrophe_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/apostrophe-user.md",
            "private address 10.0.4.0",
        ) not in apostrophe_found:
            print("self-test FAILED: missed address after apostrophe userinfo", file=sys.stderr)
            failures += 1
        apostrophe.unlink()

        single = notes / "single-slash.md"
        single.write_text("Origin(http:/10.1024/)\n")
        single_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/single-slash.md",
            "private address 10.0.4.0",
        ) not in single_found:
            print("self-test FAILED: missed single-slash short address", file=sys.stderr)
            failures += 1
        single.unlink()

        angled = notes / "angled-user.md"
        angled.write_text("Origin(<http://user)@10.1024/>)\n")
        angled_found = {(str(p), hit) for p, hit in check(root)}
        if (
            "platform-gitops/agents-state/mctl-docs/inbox/angled-user.md",
            "private address 10.0.4.0",
        ) not in angled_found:
            print("self-test FAILED: missed angle-delimited userinfo address", file=sys.stderr)
            failures += 1
        angled.unlink()

        (docs / "backup.md").write_text("Published backup_api.mctl.ai\n")
        backup_note = notes / "backup-pub.md"
        backup_note.write_text("See backup_api.mctl.ai\n")
        # api.mctl.ai is also published in this fixture; the suffix must not
        # be required separately when the full underscore host is named.
        if any(
            p.name == "backup-pub.md" and hit == "unpublished host api.mctl.ai"
            for p, hit in check(root)
        ):
            print("self-test FAILED: flagged suffix of a published underscore host", file=sys.stderr)
            failures += 1
        backup_note.unlink()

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
