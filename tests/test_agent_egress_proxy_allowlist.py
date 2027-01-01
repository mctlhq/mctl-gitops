"""agent-egress-proxy stage switch and stage B allowlist (mctlhq/mctl-gitops#2159).

The proxy for mctl-agents step pods has two manifest directories under
platform-gitops/infra-components/mctl-platform:

  mctl-agents-egress-proxy            stage A, allow-all, log every host
  mctl-agents-egress-proxy-allowlist  stage B, CONNECT :443 to listed hosts

bootstrap/values.yaml `mctlAgentsEgressProxy.allowlist.enabled` picks which
one the `mctl-agents-egress-proxy` Application syncs. This test keeps three
promises:

T1. The flag is a real switch. `false` renders the stage A directory, `true`
    the stage B one, and a value that is not a boolean (or a missing key)
    fails the render: it must never fall back to allow-all silently. The
    checked-in value may be either boolean, so that the documented one-line
    flip passes this test; it must be a boolean, and the render without
    overrides must sync the directory it names.
T2. The two directories differ only in squid.conf and in the pod annotation
    mctl.ai/squid-config-revision, and they do differ in both: the flip must
    change the config and must roll the Deployment, because Squid reads its
    config only at start.
T3. The stage B squid.conf does what the observed-host table says. The
    http_access rules are evaluated the way Squid does (first match wins) for
    every host in tests/fixtures/agent_egress_proxy/observed-hosts.tsv:
    `allow` hosts pass, `hold` hosts and a set of control hosts are refused,
    the list holds nothing that was not observed, and the last rule is
    `deny all`. The stage A config is evaluated with the same code and must
    still allow an arbitrary host, so the evaluator is known to answer both
    ways on real input.
T4. No request that names an IP address is allowed. For such a request Squid
    matches dstdomain and dstdom_regex against the PTR record of the address
    unless the ACL carries `-n`, and whoever owns an address writes its PTR.
    The evaluator therefore plays the attacker: a name ACL without `-n`
    matches an IP-literal host whenever that helps the request through. The
    config must hold two guards, each sufficient alone: `-n` on every name
    ACL line, and a deny for IP-literal hosts before the first allow.

Every check is also run against deliberate mutations of the real files
(MUTANTS below) and must fail on each one. A check that cannot fail is not a
check.

`helm` missing, a render that fails, an unreadable file, a directory that
cannot be listed to the end or an empty fixture are failures, not skips: an input that could not be read proves nothing.

The evaluator covers only the ACL types these two configs use (port, method,
dst, dstdomain, dstdom_regex) and the options `-n`, `-i`, `+i`. An unknown
type or option is an error. It is a model, written from the Squid
documentation of `acl`, and has not been compared with a running Squid: it
does not replace `squid -k parse` and the live refusal checks on the pinned
image, which the runbook requires before the flag is turned on.

Run: python3 tests/test_agent_egress_proxy_allowlist.py   (needs helm, pyyaml)
"""
from __future__ import annotations

import copy
import errno
import ipaddress
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "platform-gitops" / "bootstrap"
BASE = "platform-gitops/infra-components/mctl-platform/mctl-agents-egress-proxy"
STAGE_A = ROOT / BASE
STAGE_B = ROOT / (BASE + "-allowlist")
FIXTURE = ROOT / "tests" / "fixtures" / "agent_egress_proxy" / "observed-hosts.tsv"
APP = "mctl-agents-egress-proxy"
STAGE_PATHS = {False: BASE, True: BASE + "-allowlist"}
FLAG = "mctlAgentsEgressProxy.allowlist.enabled"
ANNOTATION = "mctl.ai/squid-config-revision"
REAL_SCANDIR = os.scandir
PLACEHOLDER_HOST = "productionresultssa<N>.blob.core.windows.net"
# The storage accounts seen in the log; the regex must admit all of them.
PLACEHOLDER_NUMBERS = list(range(0, 20)) + [30, 31, 32]
EXPECTED_PATTERNS = {r"^productionresultssa[0-9]+\.blob\.core\.windows\.net$"}
# The deny for IP-literal hosts: dotted IPv4, and IPv6, which Squid hands to
# the ACL in brackets.
IP_LITERAL_ACL = "to_ip_literal"
IP_LITERAL_PATTERNS = {r"^[0-9.]+$", r"^\["}
NAME_KINDS = ("dstdomain", "dstdom_regex")

# Never observed, must be refused by stage B. (method, host, port, why)
CONTROLS = [
    ("CONNECT", "example.com", 443, "an arbitrary host"),
    ("CONNECT", "sub.api.github.com", 443, "a subdomain of a listed host"),
    ("CONNECT", "api.github.com.example.com", 443, "a listed name as a prefix"),
    ("CONNECT", "evil.blob.core.windows.net", 443, "another Azure storage account"),
    ("CONNECT", "xproductionresultssa1.blob.core.windows.net", 443,
     "the storage pattern with a prefix"),
    ("CONNECT", "productionresultssa1.blob.core.windows.net.example.com", 443,
     "the storage pattern with a suffix"),
    ("CONNECT", "productionresultssa.blob.core.windows.net", 443,
     "the storage pattern without a number"),
    ("CONNECT", "203.0.113.10", 443, "a public IPv4 literal, PTR set by its owner"),
    ("CONNECT", "[2001:db8::10]", 443, "a public IPv6 literal, PTR set by its owner"),
    ("CONNECT", "169.254.169.254", 443, "instance metadata"),
    ("CONNECT", "127.0.0.1", 443, "loopback"),
    ("CONNECT", "api.github.com", 22, "a listed host on another port"),
    ("CONNECT", "api.github.com", 80, "CONNECT to port 80"),
    ("GET", "api.github.com", 80, "plain HTTP to a listed host"),
    ("GET", "dl-cdn.alpinelinux.org", 80, "plain HTTP to the package mirror"),
]


class Unreadable(Exception):
    """An input could not be read or understood. Never treated as empty."""


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def manifest_files(path: Path) -> list[Path]:
    """Every manifest Argo CD would read from the directory.

    os.listdir raises when the scan fails, at the start or half way through.
    Path.glob and Path.is_dir swallow such errors, which turns "could not
    read" into "holds nothing"."""
    names = sorted(os.listdir(path))
    files = [name for name in names if name.endswith(".yaml")]
    skipped = [name for name in names if name.endswith((".yml", ".json", ".jsonnet"))]
    if skipped:
        raise Unreadable(f"{path}: Argo CD would sync {skipped}, which this test does not read")
    if not files:
        raise Unreadable(f"{path} holds no *.yaml")
    return [path / name for name in files]


def load_dir(path: Path) -> dict[tuple, dict]:
    objects: dict[tuple, dict] = {}
    for file in manifest_files(path):
        docs = list(yaml.safe_load_all(file.read_text()))
        if not any(docs):
            raise Unreadable(f"{file} holds no object")
        for doc in docs:
            if doc is None:
                continue
            if not isinstance(doc, dict):
                raise Unreadable(f"{file}: a document is not an object")
            meta = doc.get("metadata") or {}
            key = (doc.get("kind"), meta.get("namespace"), meta.get("name"))
            if None in key:
                raise Unreadable(f"{file}: object without kind/namespace/name")
            if key in objects:
                raise Unreadable(f"{path}: {key} is defined twice")
            objects[key] = doc
    return objects


def squid_conf(objects: dict[tuple, dict]) -> str:
    maps = [o for (kind, _, _), o in objects.items() if kind == "ConfigMap"]
    if len(maps) != 1:
        raise Unreadable(f"expected one ConfigMap, got {len(maps)}")
    conf = (maps[0].get("data") or {}).get("squid.conf")
    if not isinstance(conf, str) or not conf.strip():
        raise Unreadable("ConfigMap has no squid.conf")
    return conf


def revision(objects: dict[tuple, dict]) -> str:
    deployments = [o for (kind, _, _), o in objects.items() if kind == "Deployment"]
    if len(deployments) != 1:
        raise Unreadable(f"expected one Deployment, got {len(deployments)}")
    annotations = deployments[0]["spec"]["template"]["metadata"].get("annotations") or {}
    value = annotations.get(ANNOTATION)
    if not isinstance(value, str) or not value:
        raise Unreadable(f"Deployment pod template has no {ANNOTATION}")
    return value


def load_fixture(text: str) -> dict[str, str]:
    """host -> decision. The placeholder row is expanded to concrete hosts."""
    hosts: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = line.split("\t")
        if len(cells) != 6:
            raise Unreadable(f"fixture line {number}: expected 6 columns, got {len(cells)}")
        host, decision = cells[0], cells[1]
        if decision not in ("allow", "hold"):
            raise Unreadable(f"fixture line {number}: decision {decision!r}")
        names = ([PLACEHOLDER_HOST.replace("<N>", str(n)) for n in PLACEHOLDER_NUMBERS]
                 if host == PLACEHOLDER_HOST else [host])
        for name in names:
            if not re.fullmatch(r"[a-z0-9.-]+", name):
                raise Unreadable(f"fixture line {number}: host {name!r}")
            if name in hosts:
                raise Unreadable(f"fixture line {number}: {name} listed twice")
            hosts[name] = decision
    if not any(d == "allow" for d in hosts.values()):
        raise Unreadable("fixture lists no allowed host")
    if not any(d == "hold" for d in hosts.values()):
        raise Unreadable("fixture lists no held host")
    return hosts


# --------------------------------------------------------------------------
# A small model of Squid's http_access evaluation
# --------------------------------------------------------------------------

def literal_ip(host: str):
    """The address a request host names, or None for a domain name."""
    try:
        return ipaddress.ip_address(host[1:-1] if host.startswith("[") else host)
    except ValueError:
        return None


class Conf:
    def __init__(self, text: str) -> None:
        # name -> (type, values). For dstdom_regex the values keep `-i`/`+i`,
        # which switch case sensitivity for the patterns after them.
        self.acls: dict[str, tuple[str, list[str]]] = {}
        # name -> one bool per `acl` line: does the line carry `-n`?
        self.no_lookup: dict[str, list[bool]] = {}
        self.rules: list[tuple[str, list[str]]] = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            words = line.split()
            if words[0] == "acl":
                if len(words) < 4:
                    raise Unreadable(f"short acl line: {raw!r}")
                name, kind, values = words[1], words[2], words[3:]
                if name in self.acls and self.acls[name][0] != kind:
                    raise Unreadable(f"acl {name} has two types")
                options = []
                while values and values[0][:1] in "-+":
                    options.append(values.pop(0))
                allowed = {"dstdomain": {"-n"}, "dstdom_regex": {"-n", "-i", "+i"}}.get(kind, set())
                for option in options:
                    if option not in allowed:
                        raise Unreadable(f"acl {name}: option {option} on a {kind} "
                                         "acl is not modelled")
                if not values:
                    raise Unreadable(f"acl line without a value: {raw!r}")
                if any(v[:1] in "-+" for v in values) and kind != "dstdom_regex":
                    raise Unreadable(f"acl {name}: option after the first value: {raw!r}")
                kept = [o for o in options if o != "-n"] + values
                self.acls.setdefault(name, (kind, []))[1].extend(kept)
                self.no_lookup.setdefault(name, []).append("-n" in options)
            elif words[0] == "http_access":
                if len(words) < 3 or words[1] not in ("allow", "deny"):
                    raise Unreadable(f"bad http_access line: {raw!r}")
                self.rules.append((words[1], words[2:]))
        if not self.rules:
            raise Unreadable("squid.conf has no http_access rule")

    def lookup_banned(self, name: str) -> bool:
        """`-n` on every line of the acl. One line without it is treated as
        lookups allowed for the whole acl, the reading that is safe to assume."""
        return all(self.no_lookup[name])

    def _match(self, name: str, method: str, host: str, port: int, ptr_matches: bool) -> bool:
        if name == "all":
            return True
        if name not in self.acls:
            raise Unreadable(f"http_access uses undefined acl {name}")
        kind, values = self.acls[name]
        if kind == "port":
            return str(port) in values
        if kind == "method":
            return method in values
        if kind == "dst":
            address = literal_ip(host)
            if address is None:
                # A name: Squid would resolve it. None of the names used here
                # resolves to link-local or loopback.
                return False
            return any(address in ipaddress.ip_network(v) for v in values
                       if ipaddress.ip_network(v).version == address.version)
        if kind in NAME_KINDS:
            if kind == "dstdomain":
                matched = any(host == v[1:] or host.endswith(v) if v.startswith(".")
                              else host == v for v in values)
            else:
                matched, flags = False, 0
                for value in values:
                    if value in ("-i", "+i"):
                        flags = re.IGNORECASE if value == "-i" else 0
                    elif re.search(value, host, flags):
                        matched = True
            if matched:
                return True
            # No match on the text of the host. If the host is an address,
            # Squid now looks up its PTR record and matches that, unless the
            # acl says `-n`. The PTR is whatever the owner of the address
            # published, so the caller chooses the outcome.
            if literal_ip(host) is not None and not self.lookup_banned(name):
                return ptr_matches
            return False
        raise Unreadable(f"acl {name}: type {kind} is not modelled")

    def _evaluate(self, method: str, host: str, port: int, ptr_matches: bool) -> str:
        for action, names in self.rules:
            if all(not self._match(n[1:], method, host, port, ptr_matches) if n.startswith("!")
                   else self._match(n, method, host, port, ptr_matches) for n in names):
                return action
        # Squid would apply the opposite of the last rule. Neither config may
        # rely on that, so it is reported as its own answer and every check
        # treats it as wrong.
        return "no rule matched"

    def decide(self, method: str, host: str, port: int) -> str:
        """The answer most favourable to the client. A request that names an
        address is evaluated with a PTR record that matches every name ACL and
        with one that matches none; `allow` wins if either gets through."""
        outcomes = {self._evaluate(method, host, port, ptr) for ptr in (False, True)}
        for answer in ("allow", "no rule matched"):
            if answer in outcomes:
                return answer
        return "deny"


# --------------------------------------------------------------------------
# Checks. Each returns the list of problems it found.
# --------------------------------------------------------------------------

def check_parity(stage_a: dict[tuple, dict], stage_b: dict[tuple, dict]) -> list[str]:
    problems: list[str] = []
    if set(stage_a) != set(stage_b):
        problems.append(f"the directories hold different objects: "
                        f"{sorted(map(str, set(stage_a) ^ set(stage_b)))}")
        return problems
    if squid_conf(stage_a) == squid_conf(stage_b):
        problems.append("stage B squid.conf equals stage A: the flag would change nothing")
    if revision(stage_a) == revision(stage_b):
        problems.append(f"{ANNOTATION} is the same in both stages: the flip would "
                        "not roll the Deployment and Squid would keep the old config")

    def normalised(objects: dict[tuple, dict]) -> dict[tuple, dict]:
        out = copy.deepcopy(objects)
        for (kind, _, _), obj in out.items():
            if kind == "ConfigMap":
                obj["data"]["squid.conf"] = "<squid.conf>"
            if kind == "Deployment":
                obj["spec"]["template"]["metadata"]["annotations"][ANNOTATION] = "<revision>"
        return out

    left, right = normalised(stage_a), normalised(stage_b)
    for key in sorted(left, key=str):
        if left[key] != right[key]:
            problems.append(f"{key} differs between the stages outside squid.conf "
                            f"and {ANNOTATION}")
    return problems


def check_stage_a(conf_text: str) -> list[str]:
    problems: list[str] = []
    conf = Conf(conf_text)
    if conf.decide("CONNECT", "example.com", 443) != "allow":
        problems.append("stage A no longer allows an arbitrary host: it is the "
                        "allow-all stage that runs while the flag is off")
    if conf.decide("CONNECT", "169.254.169.254", 443) != "deny":
        problems.append("stage A proxies to instance metadata")
    return problems


def check_stage_b(conf_text: str, fixture: dict[str, str]) -> list[str]:
    problems: list[str] = []
    conf = Conf(conf_text)

    if conf.rules[-1] != ("deny", ["all"]):
        problems.append(f"the last http_access rule is {conf.rules[-1]}, not `deny all`")
    allows = [(i, names) for i, (action, names) in enumerate(conf.rules) if action == "allow"]
    if not allows:
        problems.append("stage B allows nothing")
    for _, names in allows:
        ok = (len(names) == 2 and names[0] == "CONNECT" and names[1] in conf.acls
              and conf.acls[names[1]][0] in NAME_KINDS)
        if not ok:
            problems.append(f"allow rule {names} is not `CONNECT <dstdomain or dstdom_regex acl>`")
    if allows:
        first_allow = allows[0][0]
        guards = [["!Safe_ports"], ["CONNECT", "!SSL_ports"], ["to_linklocal"], ["to_loopback"],
                  [IP_LITERAL_ACL]]
        before = [names for action, names in conf.rules[:first_allow] if action == "deny"]
        for guard in guards:
            if guard not in before:
                problems.append(f"`http_access deny {' '.join(guard)}` does not come "
                                "before the first allow")

    # T4, guard one: no name ACL may fall back to a reverse lookup.
    for name, (kind, _) in sorted(conf.acls.items()):
        if kind in NAME_KINDS and not conf.lookup_banned(name):
            problems.append(f"acl {name} ({kind}) has a line without `-n`: for a request "
                            "that names an IP, Squid matches it against the PTR record")
    # T4, guard two: the deny for IP-literal hosts is the expected one.
    kind, values = conf.acls.get(IP_LITERAL_ACL, (None, []))
    if kind != "dstdom_regex" or set(values) != IP_LITERAL_PATTERNS:
        problems.append(f"acl {IP_LITERAL_ACL} is {kind} {sorted(values)}, expected "
                        f"dstdom_regex {sorted(IP_LITERAL_PATTERNS)}")

    # The list is what the allow rules name; deny ACLs are not part of it.
    allow_acls = {names[-1] for _, names in allows}
    listed: list[str] = []
    patterns: set[str] = set()
    for name, (kind, values) in conf.acls.items():
        if name not in allow_acls:
            continue
        if kind == "dstdomain":
            listed.extend(values)
        if kind == "dstdom_regex":
            patterns.update(v for v in values if v not in ("-i", "+i"))
    for value in listed:
        if value.startswith("."):
            problems.append(f"dstdomain {value} has a leading dot and admits subdomains")
        if fixture.get(value) != "allow":
            problems.append(f"dstdomain {value} is not an `allow` row of the observed-host table")
    for value in sorted({v for v in listed if listed.count(v) > 1}):
        problems.append(f"dstdomain {value} is listed twice")
    if patterns != EXPECTED_PATTERNS:
        problems.append(f"dstdom_regex patterns are {sorted(patterns)}, "
                        f"expected {sorted(EXPECTED_PATTERNS)}")

    for host, decision in sorted(fixture.items()):
        got = conf.decide("CONNECT", host, 443)
        if decision == "allow" and got != "allow":
            problems.append(f"observed host {host} is refused")
        if decision == "hold" and got != "deny":
            problems.append(f"held host {host} is allowed")
    for method, host, port, why in CONTROLS:
        if conf.decide(method, host, port) != "deny":
            problems.append(f"{method} {host}:{port} is allowed ({why})")
    return problems


def render(*extra: str, chart: Path = BOOTSTRAP) -> subprocess.CompletedProcess:
    if not shutil.which("helm"):
        raise Unreadable("helm is not on PATH: the bootstrap chart was not rendered")
    return subprocess.run(
        ["helm", "template", "test", str(chart), "-f", str(chart / "values.yaml"), *extra],
        capture_output=True, text=True)


def app_path(result: subprocess.CompletedProcess) -> str:
    if result.returncode != 0:
        raise Unreadable(f"helm template failed: {result.stderr.strip()[-400:]}")
    apps = [d for d in yaml.safe_load_all(result.stdout)
            if d and d.get("kind") == "Application" and d["metadata"].get("name") == APP]
    if len(apps) != 1:
        raise Unreadable(f"expected one Application {APP}, got {len(apps)}")
    source = apps[0]["spec"].get("source") or {}
    if set(source) != {"repoURL", "targetRevision", "path"}:
        raise Unreadable(f"Application {APP} source has unexpected keys {sorted(source)}")
    return source["path"]


def check_checked_in_flag(chart: Path = BOOTSTRAP) -> list[str]:
    """The value in the chart's own values.yaml: either boolean is fine, and
    the render without overrides must sync the directory that value names."""
    node = yaml.safe_load((chart / "values.yaml").read_text())
    for key in FLAG.split("."):
        if not isinstance(node, dict) or key not in node:
            return [f"the checked-in values.yaml has no {FLAG}"]
        node = node[key]
    if not isinstance(node, bool):
        return [f"the checked-in {FLAG} is {node!r}, not a boolean"]
    path = app_path(render(chart=chart))
    if path != STAGE_PATHS[node]:
        return [f"the checked-in {FLAG} is {node}, but the render syncs {path}"]
    return []


def check_flag() -> list[str]:
    """Both values, set explicitly: independent of the checked-in one."""
    problems: list[str] = []
    for value, expected in STAGE_PATHS.items():
        path = app_path(render("--set", f"{FLAG}={str(value).lower()}"))
        if path != expected:
            problems.append(f"{FLAG}={value} syncs {path}, expected {expected}")
    for label, args in (
        ("a string that is not a boolean", ["--set-string", f"{FLAG}=ture"]),
        ("the string \"true\"", ["--set-string", f"{FLAG}=true"]),
        ("a missing key", ["--set", "mctlAgentsEgressProxy=null"]),
    ):
        result = render(*args)
        if result.returncode == 0:
            problems.append(f"{label} renders instead of failing")
        elif FLAG not in result.stderr:
            problems.append(f"{label} fails, but not with the flag's own message")
    return problems


# --------------------------------------------------------------------------
# Mutations: each must make its check fail.
# --------------------------------------------------------------------------

def _without_line(text: str, needle: str) -> str:
    lines = text.splitlines()
    kept = [line for line in lines if needle not in line]
    if len(kept) != len(lines) - 1:
        raise Unreadable(f"mutation anchor {needle!r} matches {len(lines) - len(kept)} lines")
    return "\n".join(kept) + "\n"


def _replaced(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise Unreadable(f"mutation anchor {old!r} matches {text.count(old)} times")
    return text.replace(old, new)


def _without_no_lookup(text: str) -> str:
    """Every name ACL of the allowlist back to reverse lookups allowed."""
    out = text.replace("acl allowed_hosts dstdomain -n ", "acl allowed_hosts dstdomain ")
    out = out.replace("acl allowed_patterns dstdom_regex -n ", "acl allowed_patterns dstdom_regex ")
    left = [line for line in out.splitlines()
            if line.strip().startswith("acl allowed_") and " -n " in line]
    if left or out == text:
        raise Unreadable(f"mutation: `-n` was not removed from every allowlist acl line: {left}")
    return out


def stage_b_mutants(conf: str) -> list[tuple[str, str, str]]:
    """(label, mutated squid.conf, text a reported problem must contain)."""
    ipv4 = "CONNECT 203.0.113.10:443 is allowed"
    ipv6 = "CONNECT [2001:db8::10]:443 is allowed"
    no_guard = _without_line(conf, "http_access deny to_ip_literal")
    return [(label, text, "") for label, text in _list_mutants(conf)] + [
        # T4. Each guard removed alone is caught by its own structural check
        # while the other still refuses the request; both removed is the
        # config as first drafted, and the request then gets through.
        ("`-n` dropped from one dstdomain line",
         _replaced(conf, "dstdomain -n cafe.github.com", "dstdomain cafe.github.com"),
         "acl allowed_hosts (dstdomain) has a line without `-n`"),
        ("`-n` dropped from the storage pattern",
         _replaced(conf, "dstdom_regex -n -i ^productionresultssa", "dstdom_regex -i ^productionresultssa"),
         "acl allowed_patterns (dstdom_regex) has a line without `-n`"),
        ("the IP-literal deny removed", no_guard, "`http_access deny to_ip_literal` does not come"),
        ("the IP-literal deny moved after the allows",
         _replaced(no_guard, "http_access deny all", "http_access deny to_ip_literal\nhttp_access deny all"),
         "`http_access deny to_ip_literal` does not come"),
        ("the IP-literal pattern narrowed to IPv4",
         _replaced(conf, "acl to_ip_literal dstdom_regex -n ^[0-9.]+$ ^\\[",
                   "acl to_ip_literal dstdom_regex -n ^[0-9.]+$"),
         "acl to_ip_literal is"),
        ("both IP guards removed: IPv4 literal", _without_no_lookup(no_guard), ipv4),
        ("both IP guards removed: IPv6 literal", _without_no_lookup(no_guard), ipv6),
        ("`-n` dropped everywhere and the deny narrowed to IPv4",
         _without_no_lookup(_replaced(conf, "acl to_ip_literal dstdom_regex -n ^[0-9.]+$ ^\\[",
                                      "acl to_ip_literal dstdom_regex -n ^[0-9.]+$")),
         ipv6),
    ]


def _list_mutants(conf: str) -> list[tuple[str, str]]:
    return [
        ("an observed host dropped from the list",
         _without_line(conf, "acl allowed_hosts dstdomain -n api.telegram.org")),
        ("a held host added to the list",
         _replaced(conf, "acl allowed_hosts dstdomain -n api.telegram.org",
                   "acl allowed_hosts dstdomain -n api.telegram.org www.educative.io")),
        ("an unobserved host added to the list",
         _replaced(conf, "acl allowed_hosts dstdomain -n api.telegram.org",
                   "acl allowed_hosts dstdomain -n api.telegram.org pastebin.com")),
        ("a leading dot on a listed host",
         _replaced(conf, "dstdomain -n api.github.com github.com",
                   "dstdomain -n api.github.com .github.com")),
        ("the storage pattern left unanchored",
         _replaced(conf, r"^productionresultssa[0-9]+\.blob\.core\.windows\.net$",
                   r"productionresultssa[0-9]+\.blob\.core\.windows\.net")),
        ("the storage pattern widened to every account",
         _replaced(conf, r"^productionresultssa[0-9]+\.blob\.core\.windows\.net$",
                   r"\.blob\.core\.windows\.net$")),
        ("the final rule turned into allow all",
         _replaced(conf, "http_access deny all", "http_access allow all")),
        ("the final deny removed", _without_line(conf, "http_access deny all")),
        ("plain HTTP allowed to listed hosts",
         _replaced(conf, "http_access allow CONNECT allowed_hosts", "http_access allow allowed_hosts")),
        ("the link-local guard removed", _without_line(conf, "http_access deny to_linklocal")),
        ("the port guard removed", _without_line(conf, "http_access deny CONNECT !SSL_ports")),
    ]


def parity_mutants(stage_a: dict, stage_b: dict) -> list[tuple[str, dict]]:
    def edit(fn):
        out = copy.deepcopy(stage_b)
        fn(out)
        return out

    def by_kind(objects: dict, kind: str) -> dict:
        return next(o for (k, _, _), o in objects.items() if k == kind)

    def same_revision(o):
        by_kind(o, "Deployment")["spec"]["template"]["metadata"]["annotations"][ANNOTATION] = revision(stage_a)

    def same_conf(o):
        by_kind(o, "ConfigMap")["data"]["squid.conf"] = squid_conf(stage_a)

    def other_image(o):
        by_kind(o, "Deployment")["spec"]["template"]["spec"]["containers"][0]["image"] = "example/squid:1"

    def wider_ingress(o):
        policy = next(v for (k, _, n), v in o.items() if k == "NetworkPolicy" and n == "allow-agent-ingress")
        policy["spec"]["ingress"][0]["from"][0].pop("podSelector")

    def drop_pdb(o):
        o.pop(next(k for k in o if k[0] == "PodDisruptionBudget"))

    return [
        ("the revision annotation equal in both stages", edit(same_revision)),
        ("squid.conf equal in both stages", edit(same_conf)),
        ("a different image in stage B", edit(other_image)),
        ("a wider proxy ingress policy in stage B", edit(wider_ingress)),
        ("the PodDisruptionBudget missing from stage B", edit(drop_pdb)),
    ]


def check_checked_in_variants() -> tuple[int, list[str]]:
    """Run check_checked_in_flag on copies of the chart that differ only in the
    flag. Both booleans must pass (the flip is a one-line PR and this test is
    part of a required check); everything else must be reported."""
    text = (BOOTSTRAP / "values.yaml").read_text()
    block = re.compile(r"^mctlAgentsEgressProxy:\n  allowlist:\n    enabled: .*\n", re.M)
    if len(block.findall(text)) != 1:
        raise Unreadable(f"values.yaml: the {FLAG} block was not found exactly once")
    head = "mctlAgentsEgressProxy:\n  allowlist:\n"
    variants = [
        ("false", head + "    enabled: false\n", None),
        ("true", head + "    enabled: true\n", None),
        ("a typo", head + "    enabled: ture\n", "not a boolean"),
        ("a quoted boolean", head + "    enabled: \"true\"\n", "not a boolean"),
        ("a number", head + "    enabled: 1\n", "not a boolean"),
        ("null", head + "    enabled:\n", "not a boolean"),
        ("a missing key", "mctlAgentsEgressProxy:\n  allowlist: {}\n", f"has no {FLAG}"),
        ("a missing block", "", f"has no {FLAG}"),
    ]
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        chart = Path(tmp) / "bootstrap"
        shutil.copytree(BOOTSTRAP, chart)
        for label, replacement, expected in variants:
            (chart / "values.yaml").write_text(block.sub(lambda _: replacement, text))
            found = check_checked_in_flag(chart)
            if expected is None and found:
                failures.append(f"checked-in {label} is not accepted: {found}")
            if expected is not None and not any(expected in problem for problem in found):
                failures.append(f"mutant not caught by T1: checked-in {label}: got {found}")
        # A render that ignores the checked-in value must be reported for one
        # of the two booleans.
        (chart / "templates" / "_mctl-agents-egress-proxy.tpl").write_text(
            '{{- define "mctlAgentsEgressProxy.pathSuffix" -}}{{- end -}}\n')
        (chart / "values.yaml").write_text(block.sub(lambda _: variants[1][1], text))
        if not check_checked_in_flag(chart):
            failures.append("mutant not caught by T1: a chart that ignores the checked-in value")
    return len(variants) - 2 + 1, failures


def check_scan_errors() -> tuple[int, list[str]]:
    """A directory scan that fails must surface as that error. The scan yields
    proxy.yaml first and fails before networkpolicy.yaml, so a reader that
    keeps what it already has would return a shorter list."""
    failures: list[str] = []
    codes = (errno.EIO, errno.EACCES)
    for code in codes:
        error = OSError(code, "injected scan error")

        class BrokenScan:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return None

            def __iter__(self):
                with REAL_SCANDIR(STAGE_A) as entries:
                    yield next(e for e in entries if e.name == "proxy.yaml")
                raise error

        with mock.patch("os.listdir", side_effect=error), \
                mock.patch("os.scandir", side_effect=lambda *_: BrokenScan()):
            try:
                objects = load_dir(STAGE_A)
            except OSError as exc:
                if exc is error:
                    continue
                failures.append(f"injected scan error {code} surfaced as {exc!r}")
            except Unreadable as exc:
                failures.append(f"injected scan error {code} was swallowed and read as: {exc}")
            else:
                failures.append(f"injected scan error {code} was swallowed: "
                                f"{len(objects)} objects returned")
    return len(codes), failures


def check_unread_manifests() -> tuple[int, list[str]]:
    """A manifest that holds nothing, or one this test does not read."""
    failures: list[str] = []
    cases = (("an emptied manifest", "networkpolicy.yaml", "# truncated\n"),
             ("a .yml manifest", "extra.yml", "kind: ConfigMap\n"))
    for label, name, content in cases:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "stage"
            shutil.copytree(STAGE_A, stage)
            (stage / name).write_text(content)
            try:
                load_dir(stage)
            except Unreadable:
                continue
            failures.append(f"mutant not caught: {label} was accepted")
    return len(cases), failures


def main() -> int:
    failures: list[str] = []
    try:
        stage_a, stage_b = load_dir(STAGE_A), load_dir(STAGE_B)
        conf_a, conf_b = squid_conf(stage_a), squid_conf(stage_b)
        fixture = load_fixture(FIXTURE.read_text())

        failures += [f"T1 {p}" for p in check_checked_in_flag() + check_flag()]
        failures += [f"T2 {p}" for p in check_parity(stage_a, stage_b)]
        failures += [f"T3 {p}" for p in check_stage_a(conf_a)]
        failures += [f"T3 {p}" for p in check_stage_b(conf_b, fixture)]

        mutants = 0
        for check in (check_checked_in_variants, check_scan_errors, check_unread_manifests):
            count, found = check()
            mutants += count
            failures += found
        for label, mutant, expected in stage_b_mutants(conf_b):
            mutants += 1
            found = check_stage_b(mutant, fixture)
            if not found:
                failures.append(f"mutant not caught by T3/T4: {label}")
            elif expected and not any(expected in problem for problem in found):
                failures.append(f"mutant caught for the wrong reason: {label}: "
                                f"expected a problem with {expected!r}, got {found}")
        for label, mutant in parity_mutants(stage_a, stage_b):
            mutants += 1
            if not check_parity(stage_a, mutant):
                failures.append(f"mutant not caught by T2: {label}")
        # The stage B config is not allow-all, so it must fail the stage A check.
        mutants += 1
        if not check_stage_a(conf_b):
            failures.append("mutant not caught by T3: stage A replaced by a deny-by-default config")
        # A fixture that cannot be read must raise, never read as "no hosts".
        for label, text in (("an empty fixture", ""),
                            ("a fixture with a short row", "api.github.com\tallow\n"),
                            ("a fixture with an unknown decision",
                             "api.github.com\tmaybe\tg\t1\tx\ty\n")):
            mutants += 1
            try:
                load_fixture(text)
            except Unreadable:
                continue
            failures.append(f"mutant not caught: {label} was accepted")
    except Unreadable as exc:
        print(f"FAIL: could not read an input: {exc}", file=sys.stderr)
        return 1
    except (OSError, yaml.YAMLError, KeyError, TypeError) as exc:
        print(f"FAIL: could not read an input: {exc!r}", file=sys.stderr)
        return 1

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    allowed = sum(1 for d in fixture.values() if d == "allow")
    held = sum(1 for d in fixture.values() if d == "hold")
    print(f"OK: flag switches the stage; directories match outside squid.conf and "
          f"{ANNOTATION}; {allowed} observed hosts allowed, {held} held and "
          f"{len(CONTROLS)} control requests refused, IP literals included; "
          f"{mutants} mutants caught")
    return 0


if __name__ == "__main__":
    sys.exit(main())
