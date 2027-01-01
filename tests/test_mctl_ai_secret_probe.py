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


OAUTH = r'''  as53587_oauth = join(" and ", [
    "ip.src.asnum eq 53587",
    "http.host in {\"api.mctl.ai\" \"auth.mctl.ai\"}",
    "(http.request.uri.path eq \"/oauth/register\" or starts_with(http.request.uri.path, \"/oauth/register/\") or http.request.uri.path eq \"/oauth/authorize\" or starts_with(http.request.uri.path, \"/oauth/authorize/\"))",
  ])'''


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

    # The rule is composed of exactly these three clauses, and the OAuth clause
    # names the ASN, both hosts and both paths, all joined with "and".
    rule = re.search(r'\n      expression  = "(.*)"\n      ref         = "block_archive_probes_apex"', source)
    assert rule, "archive-probe rule not found"
    rule = rule.group(1)
    assert rule.startswith('((http.host eq \\"mctl.ai\\" and '), "apex clause changed"
    assert rule.endswith(
        "}) or (${local.secret_probe}) or (${local.as53587_oauth}))"
    ), "rule no longer composes the three clauses"
    assert OAUTH in source, "AS53587 OAuth clause changed"

    probes = [
        "/.env", "/api/.env", "/.ENV", "/.env.local", "/app/.env.production",
        "/.env.bak", "/.git", "/.git/config", "/a/.git/HEAD", "/.aws/credentials",
        "/.ssh/id_rsa", "/x/wp-config.php", "/wp-config.php.bak",
        "/terraform.tfstate",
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
        ("app.mctl.ai", "/docs/example-wp-config.php"),
        ("app.mctl.ai", "/docs/example-wp-config.php.bak"),
    ]
    failures = [f"not blocked: {p}" for p in probes if not blocked(parts, "mctl.ai", p)]
    failures += [f"blocked: {h}{p}" for h, p in legitimate if blocked(parts, h, p)]

    # The whole rule as deployed: its literal clauses plus the two locals.
    probe = 'http.host ne "git.mctl.ai" and (' + " or ".join(parts) + ")"
    oauth = " and ".join(
        line.strip()[1:-2].replace('\\"', '"') for line in OAUTH.splitlines()[1:-1]
    )
    length = len(
        rule.replace('\\"', '"')
        .replace("${local.secret_probe}", probe)
        .replace("${local.as53587_oauth}", oauth)
    )
    if length > MAX_EXPRESSION:
        failures.append(f"rule expression too long: {length}")

    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    if failures:
        return 1
    print(f"ok: {len(parts)} fragments, {length} characters for the rule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
