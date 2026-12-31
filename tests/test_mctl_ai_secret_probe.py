#!/usr/bin/env python3
"""Evaluate the secret-file probe expression of the mctl.ai WAF rule.

The fragments use a small subset of the Cloudflare rules language, translated
here to Python, so a widened match fails in CI instead of at the edge.
"""

import re
import sys
from pathlib import Path

FIREWALL = (
    Path(__file__).resolve().parent.parent
    / "infrastructure/cloudflare/zones/mctl-ai/firewall.tf"
)
PATH = "lower(http.request.uri.path)"
# Cloudflare rejects a custom rule expression above this length.
MAX_EXPRESSION = 4096


def fragments(source: str) -> list[str]:
    block = re.search(r"secret_probe_fragments = \[\n(.*?)\n  \]", source, re.S).group(1)
    return [line.strip()[1:-2].replace('\\"', '"') for line in block.splitlines()]


def blocked(parts: list[str], host: str, path: str) -> bool:
    if host == "git.mctl.ai":
        return False
    p = path.lower()
    for part in parts:
        if m := re.fullmatch(rf'ends_with\({re.escape(PATH)}, "([^"]+)"\)', part):
            if p.endswith(m.group(1)):
                return True
        elif m := re.fullmatch(rf'{re.escape(PATH)} contains "([^"]+)"', part):
            if m.group(1) in p:
                return True
        else:
            raise AssertionError(f"unknown fragment form: {part}")
    return False


def main() -> int:
    source = FIREWALL.read_text()
    parts = fragments(source)
    assert (
        'secret_probe = "http.host ne \\"git.mctl.ai\\" and '
        '(${join(" or ", local.secret_probe_fragments)})"' in source
    ), "secret_probe no longer excludes git.mctl.ai"

    probes = [
        "/.env", "/api/.env", "/.ENV", "/.env.local", "/app/.env.production",
        "/.env.bak", "/.git", "/.git/config", "/a/.git/HEAD", "/.aws/credentials",
        "/.ssh/id_rsa", "/x/wp-config.php", "/terraform.tfstate",
    ]
    legitimate = [
        ("git.mctl.ai", "/o/r/src/branch/main/.env.example"),
        ("git.mctl.ai", "/o/r/raw/branch/main/.env.production"),
        ("git.mctl.ai", "/o/r/src/branch/main/secrets.json"),
        ("app.mctl.ai", "/.env.example"),
        ("app.mctl.ai", "/docs/.env.sample"),
        ("app.mctl.ai", "/.envoy/health"),
        ("app.mctl.ai", "/.environment"),
        ("app.mctl.ai", "/owner/repo.git/info/refs"),
        ("app.mctl.ai", "/.gitignore"),
    ]
    failures = [f"not blocked: {p}" for p in probes if not blocked(parts, "mctl.ai", p)]
    failures += [f"blocked: {h}{p}" for h, p in legitimate if blocked(parts, h, p)]

    # Upper bound for the whole rule: the fragments plus the other clauses.
    length = sum(len(part) + 4 for part in parts) + 800
    if length > MAX_EXPRESSION:
        failures.append(f"rule expression too long: about {length}")

    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    if failures:
        return 1
    print(f"ok: {len(parts)} fragments, about {length} characters for the rule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
