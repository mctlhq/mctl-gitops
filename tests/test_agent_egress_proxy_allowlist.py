"""agent-egress-proxy stage switch and stage B allowlist (mctlhq/mctl-gitops#2159).

The proxy for mctl-agents step pods has two manifest directories under
platform-gitops/infra-components/mctl-platform:

  mctl-agents-egress-proxy            stage A, allow-all, log every host
  mctl-agents-egress-proxy-allowlist  stage B, CONNECT :443 to listed hosts

bootstrap/values.yaml `mctlAgentsEgressProxy.allowlist.enabled` picks which
one the `mctl-agents-egress-proxy` Application syncs. This test keeps three
promises:

T1. The flag is a real switch. The default render points at stage A, `true`
    points at stage B, and a value that is not a boolean (or a missing key)
    fails the render: it must never fall back to allow-all silently.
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

Every check is also run against deliberate mutations of the real files
(MUTANTS below) and must fail on each one. A check that cannot fail is not a
check.

`helm` missing, a render that fails, an unreadable file or an empty fixture
are failures, not skips: an input that could not be read proves nothing.

The evaluator covers only the ACL types these two configs use (port, method,
dst, dstdomain, dstdom_regex). An unknown type is an error. It does not
replace `squid -k parse` on the pinned image, which the runbook requires
before the flag is turned on.

Run: python3 tests/test_agent_egress_proxy_allowlist.py   (needs helm, pyyaml)
"""
from __future__ import annotations

import copy
import ipaddress
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "platform-gitops" / "bootstrap"
BASE = "platform-gitops/infra-components/mctl-platform/mctl-agents-egress-proxy"
STAGE_A = ROOT / BASE
STAGE_B = ROOT / (BASE + "-allowlist")
FIXTURE = ROOT / "tests" / "fixtures" / "agent_egress_proxy" / "observed-hosts.tsv"
APP = "mctl-agents-egress-proxy"
FLAG = "mctlAgentsEgressProxy.allowlist.enabled"
ANNOTATION = "mctl.ai/squid-config-revision"
PLACEHOLDER_HOST = "productionresultssa<N>.blob.core.windows.net"
# The storage accounts seen in the log; the regex must admit all of them.
PLACEHOLDER_NUMBERS = list(range(0, 20)) + [30, 31, 32]
EXPECTED_PATTERNS = {r"^productionresultssa[0-9]+\.blob\.core\.windows\.net$"}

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

def load_dir(path: Path) -> dict[tuple, dict]:
    if not path.is_dir():
        raise Unreadable(f"{path} is not a directory")
    objects: dict[tuple, dict] = {}
    files = sorted(path.glob("*.yaml"))
    if not files:
        raise Unreadable(f"{path} holds no *.yaml")
    for file in files:
        for doc in yaml.safe_load_all(file.read_text()):
            if doc is None:
                continue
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

class Conf:
    def __init__(self, text: str) -> None:
        self.acls: dict[str, tuple[str, list[str]]] = {}
        self.rules: list[tuple[str, list[str]]] = []
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip() if raw.lstrip().startswith("#") else raw.strip()
            if not line:
                continue
            words = line.split()
            if words[0] == "acl":
                if len(words) < 4:
                    raise Unreadable(f"short acl line: {raw!r}")
                name, kind, values = words[1], words[2], words[3:]
                if name in self.acls and self.acls[name][0] != kind:
                    raise Unreadable(f"acl {name} has two types")
                self.acls.setdefault(name, (kind, []))[1].extend(values)
            elif words[0] == "http_access":
                if len(words) < 3 or words[1] not in ("allow", "deny"):
                    raise Unreadable(f"bad http_access line: {raw!r}")
                self.rules.append((words[1], words[2:]))
        if not self.rules:
            raise Unreadable("squid.conf has no http_access rule")

    def _match(self, name: str, method: str, host: str, port: int) -> bool:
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
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                # A name: Squid would resolve it. None of the names used here
                # resolves to link-local or loopback.
                return False
            return any(address in ipaddress.ip_network(v) for v in values
                       if ipaddress.ip_network(v).version == address.version)
        if kind == "dstdomain":
            for value in values:
                if value.startswith("."):
                    if host == value[1:] or host.endswith(value):
                        return True
                elif host == value:
                    return True
            return False
        if kind == "dstdom_regex":
            flags = 0
            for value in values:
                if value == "-i":
                    flags = re.IGNORECASE
                    continue
                if re.search(value, host, flags):
                    return True
            return False
        raise Unreadable(f"acl {name}: type {kind} is not modelled")

    def decide(self, method: str, host: str, port: int) -> str:
        for action, names in self.rules:
            if all(self._match(n[1:], method, host, port) is False if n.startswith("!")
                   else self._match(n, method, host, port) for n in names):
                return action
        # Squid would apply the opposite of the last rule. Neither config may
        # rely on that, so it is reported as its own answer and every check
        # treats it as wrong.
        return "no rule matched"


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
              and conf.acls[names[1]][0] in ("dstdomain", "dstdom_regex"))
        if not ok:
            problems.append(f"allow rule {names} is not `CONNECT <dstdomain or dstdom_regex acl>`")
    if allows:
        first_allow = allows[0][0]
        guards = [["!Safe_ports"], ["CONNECT", "!SSL_ports"], ["to_linklocal"], ["to_loopback"]]
        before = [names for action, names in conf.rules[:first_allow] if action == "deny"]
        for guard in guards:
            if guard not in before:
                problems.append(f"`http_access deny {' '.join(guard)}` does not come "
                                "before the first allow")

    listed: list[str] = []
    patterns: set[str] = set()
    for kind, values in conf.acls.values():
        if kind == "dstdomain":
            listed.extend(values)
        if kind == "dstdom_regex":
            patterns.update(v for v in values if v != "-i")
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


def render(*extra: str) -> subprocess.CompletedProcess:
    if not shutil.which("helm"):
        raise Unreadable("helm is not on PATH: the bootstrap chart was not rendered")
    return subprocess.run(
        ["helm", "template", "test", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml"), *extra],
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


def check_flag() -> list[str]:
    problems: list[str] = []
    if app_path(render()) != BASE:
        problems.append("the default render does not sync the stage A directory")
    if app_path(render("--set", f"{FLAG}=false")) != BASE:
        problems.append(f"{FLAG}=false does not sync the stage A directory")
    if app_path(render("--set", f"{FLAG}=true")) != BASE + "-allowlist":
        problems.append(f"{FLAG}=true does not sync the stage B directory")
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


def stage_b_mutants(conf: str) -> list[tuple[str, str]]:
    return [
        ("an observed host dropped from the list",
         _without_line(conf, "acl allowed_hosts dstdomain api.telegram.org")),
        ("a held host added to the list",
         _replaced(conf, "acl allowed_hosts dstdomain api.telegram.org",
                   "acl allowed_hosts dstdomain api.telegram.org www.educative.io")),
        ("an unobserved host added to the list",
         _replaced(conf, "acl allowed_hosts dstdomain api.telegram.org",
                   "acl allowed_hosts dstdomain api.telegram.org pastebin.com")),
        ("a leading dot on a listed host",
         _replaced(conf, "dstdomain api.github.com github.com", "dstdomain api.github.com .github.com")),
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


def main() -> int:
    failures: list[str] = []
    try:
        stage_a, stage_b = load_dir(STAGE_A), load_dir(STAGE_B)
        conf_a, conf_b = squid_conf(stage_a), squid_conf(stage_b)
        fixture = load_fixture(FIXTURE.read_text())

        failures += [f"T1 {p}" for p in check_flag()]
        failures += [f"T2 {p}" for p in check_parity(stage_a, stage_b)]
        failures += [f"T3 {p}" for p in check_stage_a(conf_a)]
        failures += [f"T3 {p}" for p in check_stage_b(conf_b, fixture)]

        mutants = 0
        for label, mutant in stage_b_mutants(conf_b):
            mutants += 1
            if not check_stage_b(mutant, fixture):
                failures.append(f"mutant not caught by T3: {label}")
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
          f"{len(CONTROLS)} control requests refused; {mutants} mutants caught")
    return 0


if __name__ == "__main__":
    sys.exit(main())
