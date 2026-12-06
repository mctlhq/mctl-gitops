#!/usr/bin/env python3
"""Fail when a manifest adds a call to a public MCTL hostname that is not reviewed.

A pod that calls one of the cluster's own public hostnames (api.mctl.ai,
tg.mctl.ai, ...) takes the path pod -> Cloudflare edge -> Hetzner LB ->
Traefik -> pod, which adds seconds of latency at peak hours (mctl-gitops#3144).
mctlhq/mctl-gitops#3279 removes those hairpins; this check stops them coming
back (mctlhq/mctl-gitops#3284, epic mctlhq/.github#462).

It scans rendered manifests (helm template output) and raw YAML for URLs and
bare hosts on the configured MCTL domains and compares each finding, identified
by (source, workload, variable, destination), with the reviewed allowlist
platform-gitops/governance/public-endpoint-dependencies.yaml. See
docs/runbooks/public-endpoint-dependencies.md.

Exit codes: 0 pass, 1 violation (new finding, stale or invalid entry),
2 input error (unreadable or unparseable input; never an empty finding set).

Usage:
  validate-public-endpoint-dependencies.py [--allowlist PATH]
      [--render SOURCE=FILE ...] [--raw DIR ...]
  validate-public-endpoint-dependencies.py --print-baseline --render ... --raw ...
  validate-public-endpoint-dependencies.py --selftest
"""

from __future__ import annotations

import argparse
import base64
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ALLOWLIST = (
    ROOT / "platform-gitops" / "governance" / "public-endpoint-dependencies.yaml"
)
FIXTURES = ROOT / "tests" / "fixtures" / "public-endpoint-dependencies"
SCHEMA = "mctl-public-endpoint-dependencies/v1"

CLASSES = {
    "oidc-issuer",
    "oauth-audience",
    "oauth-redirect",
    "link-generation",
    "outside-in-probe",
    "pending-migration",
    "justified-exception",
}
NEEDS_EVIDENCE = {"oidc-issuer", "oauth-audience", "link-generation"}
NEEDS_TRACKED_BY = {"pending-migration", "justified-exception"}
DEFAULT_PORTS = {"http": 80, "ws": 80, "https": 443, "wss": 443}

POD_TEMPLATE_PATHS = {
    "Deployment": ("spec", "template", "spec"),
    "StatefulSet": ("spec", "template", "spec"),
    "DaemonSet": ("spec", "template", "spec"),
    "ReplicaSet": ("spec", "template", "spec"),
    "Job": ("spec", "template", "spec"),
    "CronJob": ("spec", "jobTemplate", "spec", "template", "spec"),
    "Rollout": ("spec", "template", "spec"),
    "Pod": ("spec",),
}
WORKFLOW_TEMPLATE_PATHS = {
    "Workflow": ("spec", "templates"),
    "WorkflowTemplate": ("spec", "templates"),
    "ClusterWorkflowTemplate": ("spec", "templates"),
    "CronWorkflow": ("spec", "workflowSpec", "templates"),
}
ENV_LIKE_KEYS = {"env", "extraEnv", "envVars"}
SHELLS = {"sh", "bash", "zsh", "dash", "ash"}


class CheckError(Exception):
    """The inputs could not be read; distinct from a violation."""


# ---------------------------------------------------------------- parsing

# Argo and Helm double-brace expressions ({{inputs.parameters.x}},
# {{ .Values.x }}) are reference segments like $(VAR): the host they produce
# is only known at run time, so a destination holding one is literal.
BRACE = r"\{\{[^{}\n]*\}\}"
REF = re.compile(rf"\$\([^()]*\)|{BRACE}")
REF_SHELL = re.compile(rf"\$\([^()]*\)|{BRACE}|\$\{{[^{{}}]*\}}|\$[A-Za-z_][A-Za-z0-9_]*")
_UNIT = rf"(?:\$\([^()\s]*\)|\$\{{[^{{}}\s]*\}}|{BRACE}|[^\s\"'<>\\,;`()|{{}}])"
SCHEME_URL = re.compile(rf"(?<![A-Za-z0-9+.\-])[A-Za-z][A-Za-z0-9+.\-]*://{_UNIT}*")
SLASH_URL = re.compile(rf"(?<![A-Za-z0-9:/.\-])//{_UNIT}+")
_LABEL = rf"(?:\$\([^()\s]*\)|\$\{{[^{{}}\s]*\}}|{BRACE}|[A-Za-z0-9_$\-])+"
_PORT = rf"(?:\d+|\$\([^()\s]*\)|\$\{{[^{{}}\s]*\}}|{BRACE}|\$\w+)"
BARE_HOST = re.compile(
    rf"(?<![A-Za-z0-9_.$@/:\-]){_LABEL}(?:\.{_LABEL})+(?::{_PORT})?"
)


@dataclass(frozen=True)
class Cand:
    destination: str
    host: str
    literal: bool


def _in_domains(host: str, domains: list[str]) -> bool:
    h = host.lower()
    return any(h == d or h.endswith("." + d) for d in domains)


def parse_candidate(raw: str, domains: list[str], shell: bool) -> Cand | None:
    """Parse one tokenized candidate; None when its host is not an MCTL host.

    Reference segments are masked first so they never reach IDNA or the
    host/port split, then restored in the destination.
    """
    refs: list[str] = []

    def mask(m: re.Match) -> str:
        refs.append(m.group(0))
        return f"\x00{len(refs) - 1}\x00"

    def restore(s: str) -> str:
        return re.sub(r"\x00(\d+)\x00", lambda m: refs[int(m.group(1))], s)

    work = (REF_SHELL if shell else REF).sub(mask, raw)
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.\-]*)://(.*)$", work, re.S)
    if m:
        scheme: str | None = m.group(1).lower()
        form = "scheme"
        rest = m.group(2)
    elif work.startswith("//"):
        scheme, form, rest = None, "slashes", work[2:]
    else:
        scheme, form, rest = None, "bare", work
    cut = re.search(r"[/?#]", rest)
    authority = rest[: cut.start()] if cut else rest
    tail = rest[cut.start():] if cut else ""
    path = re.split(r"[?#]", tail, maxsplit=1)[0]
    hostport = authority.rpartition("@")[2]
    if hostport.startswith("["):
        return None
    host, port = hostport, ""
    if ":" in hostport:
        host, _, port = hostport.rpartition(":")
        if not (port.isdigit() or "\x00" in port):
            port = ""
    if not host:
        return None
    literal = "\x00" in host or "\x00" in port
    if not literal:
        try:
            host_n = host.lower().rstrip(".").encode("idna").decode("ascii")
        except UnicodeError:
            literal = True
    if literal:
        host_n = restore(host.lower().rstrip("."))
    if not host_n or not _in_domains(host_n, domains):
        return None
    if port.isdigit():
        port = str(int(port))
        if scheme and DEFAULT_PORTS.get(scheme) == int(port):
            port = ""
    port = restore(port)
    hp = host_n + (f":{port}" if port else "")
    if form == "bare":
        return Cand(hp, host_n, literal)
    path = restore(path)
    if path == "/":
        path = ""
    if form == "scheme":
        return Cand(f"{scheme}://{hp}{path}", host_n, literal)
    return Cand(f"//{hp}{path}", host_n, literal)


def tokenize(text: str, domains: list[str], bare: bool, shell: bool) -> list[Cand]:
    """Every MCTL candidate in `text`, one per destination, in order."""
    out: list[Cand] = []
    work = text

    def blank(m: re.Match) -> str:
        return " " * (m.end() - m.start())

    patterns = [(SCHEME_URL, True), (SLASH_URL, True)]
    if bare:
        patterns.append((BARE_HOST, False))
    for pat, is_url in patterns:
        found = list(pat.finditer(work))
        for m in found:
            raw = m.group(0)
            if is_url:
                raw = raw.rstrip(".,;:")
            cand = parse_candidate(raw, domains, shell)
            if cand and cand not in out:
                out.append(cand)
        work = pat.sub(blank, work)
    return out


def expand_refs(value: str, env: dict[str, str]) -> str:
    """Kubelet $(VAR) expansion: one pass, $$ is an escape, unresolved stays."""
    out: list[str] = []
    i = 0
    n = len(value)
    while i < n:
        if value[i] == "$" and i + 1 < n:
            if value[i + 1] == "$":
                out.append("$")
                i += 2
                continue
            if value[i + 1] == "(":
                j = value.find(")", i + 2)
                if j != -1:
                    name = value[i + 2 : j]
                    if name in env:
                        out.append(env[name])
                    else:
                        out.append(value[i : j + 1])
                    i = j + 1
                    continue
        out.append(value[i])
        i += 1
    return "".join(out)


# ---------------------------------------------------------- script comments


def interpreter(script: dict) -> str:
    cmd = script.get("command") or []
    if not cmd or not isinstance(cmd, list):
        return ""
    first = str(cmd[0]).rsplit("/", 1)[-1]
    if first == "env" and len(cmd) > 1:
        first = str(cmd[1]).rsplit("/", 1)[-1]
    return first


def strip_comment_lines(source: str, interp: str) -> str:
    """Blank `#` comment lines for shell or Python; anything else is scanned in full.

    A `#` line inside a heredoc body or a Python triple-quoted string is data,
    not a comment, and an unterminated tracker leaves the rest scanned.
    """
    is_shell = interp in SHELLS
    is_py = re.fullmatch(r"python[0-9.]*", interp) is not None
    if not (is_shell or is_py):
        return source
    out: list[str] = []
    heredocs: list[str] = []
    in_str: str | None = None
    for line in source.split("\n"):
        stripped = line.strip()
        if is_shell:
            if heredocs:
                if stripped == heredocs[0]:
                    heredocs.pop(0)
                out.append(line)
                continue
            if stripped.startswith("#"):
                out.append("")
                continue
            for m in re.finditer(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1", line):
                heredocs.append(m.group(2))
            out.append(line)
        else:
            started_in_str = in_str is not None
            if not started_in_str and stripped.startswith("#"):
                out.append("")
                continue
            for m in re.finditer(r'"""|\'\'\'', line):
                if in_str is None:
                    in_str = m.group(0)
                elif m.group(0) == in_str:
                    in_str = None
            out.append(line)
    return "\n".join(out)


# -------------------------------------------------------------- extraction


@dataclass(frozen=True)
class Finding:
    source: str
    workload: str
    variable: str
    destination: str
    literal: bool
    host: str

    @property
    def key(self) -> tuple:
        return (self.source, self.workload, self.variable, self.destination)


class Extractor:
    def __init__(self, domains: list[str]):
        self.domains = domains
        self.found: dict[tuple, Finding] = {}

    def add(self, source, workload, variable, text, bare, shell=False):
        if not isinstance(text, str):
            return
        for c in tokenize(text, self.domains, bare, shell):
            f = Finding(source, workload, variable, c.destination, c.literal, c.host)
            self.found.setdefault(f.key, f)

    def container(self, source, workload, prefix, c):
        """env, command and args of one container with kubelet expansion."""
        if not isinstance(c, dict):
            return
        env: dict[str, str] = {}
        for e in c.get("env") or []:
            if not isinstance(e, dict) or "name" not in e:
                continue
            name = str(e["name"])
            val = e.get("value")
            if isinstance(val, str):
                val = expand_refs(val, env)
                env[name] = val
                self.add(source, workload, f"{prefix}.env.{name}", val, bare=True)
        for field in ("command", "args"):
            for i, item in enumerate(c.get(field) or []):
                if isinstance(item, str):
                    self.add(
                        source,
                        workload,
                        f"{prefix}.{field}[{i}]",
                        expand_refs(item, env),
                        bare=True,
                    )

    def pod_spec(self, source, workload, spec):
        if not isinstance(spec, dict):
            return
        for key in ("containers", "initContainers"):
            for c in spec.get(key) or []:
                if isinstance(c, dict):
                    self.container(source, workload, f"{key}.{c.get('name', '')}", c)

    def argo_template(self, source, workload, t):
        if not isinstance(t, dict):
            return
        base = f"templates.{t.get('name', '')}"
        for key in ("container", "script"):
            c = t.get(key)
            if isinstance(c, dict):
                self.container(source, workload, f"{base}.{key}", c)
        script = t.get("script")
        if isinstance(script, dict) and isinstance(script.get("source"), str):
            text = strip_comment_lines(script["source"], interpreter(script))
            self.add(source, workload, f"{base}.script.source", text, True, shell=True)
        for key in ("initContainers", "sidecars"):
            for c in t.get(key) or []:
                if isinstance(c, dict):
                    self.container(source, workload, f"{base}.{key}.{c.get('name', '')}", c)
        cs = t.get("containerSet")
        if isinstance(cs, dict):
            for c in cs.get("containers") or []:
                if isinstance(c, dict):
                    self.container(
                        source, workload, f"{base}.containerSet.{c.get('name', '')}", c
                    )

    def values_tree(self, source, workload, node, path, env_like):
        if isinstance(node, dict):
            for k, v in node.items():
                self.values_tree(
                    source, workload, v, f"{path}.{k}", env_like or k in ENV_LIKE_KEYS
                )
        elif isinstance(node, list):
            for i, v in enumerate(node):
                seg = f"[{i}]"
                if isinstance(v, dict) and isinstance(v.get("name"), str):
                    seg = f".{v['name']}"
                self.values_tree(source, workload, v, path + seg, env_like)
        elif isinstance(node, str):
            self.add(source, workload, path, node, bare=env_like)

    def application(self, source, workload, doc):
        spec = doc.get("spec") or {}
        sources = list(spec.get("sources") or [])
        if spec.get("source"):
            sources.append(spec["source"])
        for src in sources:
            helm = (src or {}).get("helm") or {}
            if helm.get("values"):
                try:
                    tree = yaml.safe_load(helm["values"])
                except yaml.YAMLError as exc:
                    raise CheckError(
                        f"{source}: {workload}: inline helm.values is not valid YAML: {exc}"
                    ) from exc
                self.values_tree(source, workload, tree, "values", False)
            if helm.get("valuesObject"):
                self.values_tree(source, workload, helm["valuesObject"], "values", False)

    def document(self, source: str, doc) -> None:
        if not isinstance(doc, dict):
            return
        kind = doc.get("kind")
        name = (doc.get("metadata") or {}).get("name", "")
        workload = f"{kind}/{name}"
        if kind in POD_TEMPLATE_PATHS:
            node = doc
            for k in POD_TEMPLATE_PATHS[kind]:
                node = (node or {}).get(k) if isinstance(node, dict) else None
            self.pod_spec(source, workload, node)
        elif kind in WORKFLOW_TEMPLATE_PATHS:
            node = doc
            for k in WORKFLOW_TEMPLATE_PATHS[kind]:
                node = (node or {}).get(k) if isinstance(node, dict) else None
            for t in node or []:
                self.argo_template(source, workload, t)
        elif kind == "ConfigMap":
            for k, v in (doc.get("data") or {}).items():
                self.add(source, workload, f"configmap.{k}", v, bare=False)
            for k, v in (doc.get("binaryData") or {}).items():
                try:
                    text = base64.b64decode(str(v)).decode("utf-8", "replace")
                except (ValueError, TypeError) as exc:
                    raise CheckError(f"{source}: {workload}: bad binaryData {k}") from exc
                self.add(source, workload, f"configmap.{k}", text, bare=False)
        elif kind in ("VMProbe", "Probe"):
            targets = (
                ((doc.get("spec") or {}).get("targets") or {}).get("staticConfig") or {}
            ).get("targets") or []
            for i, t in enumerate(targets):
                self.add(source, workload, f"probe.targets[{i}]", t, bare=True)
        elif kind == "Application":
            self.application(source, workload, doc)


def load_docs(text: str, where: str) -> list:
    try:
        return [d for d in yaml.safe_load_all(text) if d is not None]
    except yaml.YAMLError as exc:
        raise CheckError(f"{where}: not valid YAML: {exc}") from exc


def collect(domains, renders: list[tuple[str, Path]], raws: list[Path]) -> list[Finding]:
    ex = Extractor(domains)
    for source, path in renders:
        try:
            text = path.read_text()
        except OSError as exc:
            raise CheckError(f"cannot read render {path}: {exc}") from exc
        docs = load_docs(text, str(path))
        if not docs:
            raise CheckError(f"render {path} holds no documents")
        for d in docs:
            ex.document(source, d)
    for raw in raws:
        if not raw.is_dir():
            raise CheckError(f"--raw {raw} is not a directory")
        for path in sorted([*raw.rglob("*.yaml"), *raw.rglob("*.yml")]):
            rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
            if (
                path.name in ("catalog-info.yaml", "values.yaml")
                or path.name.endswith("_test.yaml")
                or "/vm-rules/tests/generated/" in rel
            ):
                continue
            try:
                text = path.read_text()
            except OSError as exc:
                raise CheckError(f"cannot read {path}: {exc}") from exc
            for d in load_docs(text, rel):
                ex.document(rel, d)
    return list(ex.found.values())


# --------------------------------------------------------------- allowlist


def load_allowlist(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as exc:
        raise CheckError(f"cannot read allowlist {path}: {exc}") from exc
    return check_allowlist_shape(data, str(path))


def check_allowlist_shape(data, where: str) -> dict:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise CheckError(f"{where}: missing schema {SCHEMA}")
    domains = data.get("domains")
    if not isinstance(domains, list) or not domains or not all(
        isinstance(d, str) and d for d in domains
    ):
        raise CheckError(f"{where}: `domains` must be a non-empty list")
    if not isinstance(data.get("entries") or [], list) or not isinstance(
        data.get("externalHosts") or [], list
    ):
        raise CheckError(f"{where}: `entries` and `externalHosts` must be lists")
    return data


def _blank(v) -> bool:
    return not isinstance(v, str) or not v.strip()


def validate_entries(allow: dict) -> tuple[list[str], dict[tuple, dict]]:
    """Return (problems, entries keyed by (source, workload, variable, destination))."""
    domains = allow["domains"]
    problems: list[str] = []
    keyed: dict[tuple, dict] = {}
    for i, e in enumerate(allow.get("entries") or []):
        tag = f"entries[{i}]"
        if not isinstance(e, dict):
            problems.append(f"{tag}: not a mapping")
            continue
        label = f"{tag} ({e.get('workload')} {e.get('variable')} -> {e.get('destination')})"
        bad: list[str] = []
        for f in ("source", "workload", "variable", "destination", "reason", "owner"):
            if _blank(e.get(f)):
                bad.append(f"missing `{f}`")
        cls = e.get("class")
        if cls not in CLASSES:
            bad.append(f"unknown class {cls!r}")
        if cls in NEEDS_EVIDENCE and _blank(e.get("evidence")):
            bad.append(f"class {cls} requires `evidence` (code showing it is never fetched)")
        if cls in NEEDS_TRACKED_BY and _blank(e.get("tracked_by")):
            bad.append(f"class {cls} requires `tracked_by`")
        dest = e.get("destination")
        literal_flag = e.get("literal_reference") is True
        if isinstance(dest, str) and dest.strip() and not _blank(e.get("variable")):
            if re.search(r"[*^|\\\[\]?\s]", dest):
                bad.append("destination must be an exact URL or host, not a pattern")
            else:
                shell = e["variable"].endswith(".script.source")
                cand = parse_candidate(dest, domains, shell)
                if cand is None:
                    bad.append("destination is not an exact normalized MCTL URL or host")
                elif cand.destination != dest:
                    bad.append(f"destination is not in normalized form ({cand.destination})")
                elif cand.literal and not literal_flag:
                    bad.append("destination holds a reference segment: set `literal_reference: true`")
                elif literal_flag and not cand.literal:
                    bad.append("`literal_reference: true` needs a reference segment in the host or port")
        if bad:
            problems.append(f"{label}: " + "; ".join(bad))
            continue
        key = (e["source"], e["workload"], e["variable"], e["destination"])
        if key in keyed:
            problems.append(f"{label}: duplicate entry")
            continue
        keyed[key] = e
    for i, h in enumerate(allow.get("externalHosts") or []):
        tag = f"externalHosts[{i}]"
        if not isinstance(h, dict):
            problems.append(f"{tag}: not a mapping")
            continue
        host = h.get("host")
        bad = []
        if _blank(h.get("reason")) or _blank(h.get("owner")):
            bad.append("needs `reason` and `owner`")
        if _blank(host) or not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*", host):
            bad.append("`host` must be an exact lower-case hostname (no wildcard or leading dot)")
        elif not _in_domains(host, domains):
            bad.append("`host` is not on a configured MCTL domain")
        if bad:
            problems.append(f"{tag} ({host}): " + "; ".join(bad))
    return problems, keyed


def evaluate(findings: list[Finding], allow: dict):
    """Return (new findings, stale entry keys, invalid-entry problems)."""
    problems, keyed = validate_entries(allow)
    external = {h.get("host") for h in allow.get("externalHosts") or [] if isinstance(h, dict)}
    live = [f for f in findings if f.host not in external]
    new = [f for f in live if f.key not in keyed]
    seen = {f.key for f in live}
    stale = [k for k in keyed if k not in seen]
    return new, stale, problems


def stub(f: Finding) -> str:
    lines = [
        f"  - source: {f.source}",
        f"    workload: {f.workload}",
        f"    variable: {f.variable}",
        f"    destination: {yaml.safe_dump(f.destination).strip().removesuffix('...').strip()}",
    ]
    if f.literal:
        lines.append("    literal_reference: true")
    lines += [
        "    class: pending-migration  # or oidc-issuer|oauth-audience|oauth-redirect|link-generation|outside-in-probe|justified-exception",
        "    owner: <team or service>",
        "    tracked_by: mctlhq/mctl-gitops#3279",
        "    reason: <why this stays public or when it moves>",
    ]
    return "\n".join(lines)


def report(new, stale, problems) -> int:
    code = 0
    for f in new:
        code = 1
        print(
            f"::error file={f.source}::{f.workload} {f.variable} points at public "
            f"MCTL destination {f.destination}. Use an internal "
            f"<DEP>_INTERNAL_URL (http://<svc>.<ns>.svc.cluster.local) or add a reviewed "
            f"entry to platform-gitops/governance/public-endpoint-dependencies.yaml:"
        )
        print(stub(f))
    for k in stale:
        code = 1
        print(
            f"::error::stale allowlist entry matches no finding: source={k[0]} "
            f"workload={k[1]} variable={k[2]} destination={k[3]}. Delete it."
        )
    for p in problems:
        code = 1
        print(f"::error::invalid allowlist entry: {p}")
    return code


# ---------------------------------------------------------------- selftest


def _deploy(env=None, args=None, command=None, name="svc", cname="app"):
    c = {"name": cname, "image": "x"}
    if env is not None:
        c["env"] = [{"name": k, "value": v} for k, v in env]
    if args is not None:
        c["args"] = args
    if command is not None:
        c["command"] = command
    return {
        "kind": "Deployment",
        "metadata": {"name": name},
        "spec": {"template": {"spec": {"containers": [c]}}},
    }


def _entry(variable, destination, cls="pending-migration", **kw):
    e = {
        "source": "s",
        "workload": "Deployment/svc",
        "variable": variable,
        "destination": destination,
        "class": cls,
        "owner": "o",
        "reason": "r",
    }
    if cls in NEEDS_TRACKED_BY:
        e["tracked_by"] = "mctlhq/mctl-gitops#3279"
    if cls in NEEDS_EVIDENCE:
        e["evidence"] = "x.go:1"
    e.update(kw)
    return e


DOMAINS = ["mctl.ai", "mctl.me", "mctl.ru"]


def _scan(doc):
    ex = Extractor(DOMAINS)
    ex.document("s", doc)
    return list(ex.found.values())


def _allow(entries=(), external=()):
    return {
        "schema": SCHEMA,
        "domains": DOMAINS,
        "externalHosts": list(external),
        "entries": list(entries),
    }


def _dests(doc):
    return sorted(f.destination for f in _scan(doc))


def _vars(doc):
    return sorted(f.variable for f in _scan(doc))


def selftest() -> int:
    fails: list[str] = []

    def ok(cond, msg):
        if not cond:
            fails.append(msg)

    def rejected(entries, msg, external=()):
        _, _, problems = evaluate([], _allow(entries, external))
        ok(bool(problems), f"expected invalid: {msg}")

    def accepted(entries, msg):
        _, _, problems = evaluate([], _allow(entries))
        ok(not problems, f"expected valid: {msg}: {problems}")

    # Fixture-driven cases: mutation, pass with entry, bad and stale allowlists.
    try:
        fx = FIXTURES
        docs = load_docs((fx / "render.yaml").read_text(), "render.yaml")
        ex = Extractor(DOMAINS)
        for d in docs:
            ex.document("fixture", d)
        findings = list(ex.found.values())
        good = load_allowlist(fx / "allowlist-good.yaml")
        new, stale, problems = evaluate(findings, good)
        ok(not (new or stale or problems), f"good fixture allowlist: {new} {stale} {problems}")
        empty = load_allowlist(fx / "allowlist-empty.yaml")
        new, stale, problems = evaluate(findings, empty)
        names = {(f.workload, f.variable, f.destination) for f in new}
        ok(
            ("Deployment/fx", "containers.app.env.MCTL_API_URL", "https://api.mctl.ai") in names,
            "T1 mutation names variable and destination",
        )
        ok(
            ("ConfigMap/fx-cm", "configmap.base", "https://api.mctl.ai/v1") in names,
            "configmap finding",
        )
        ok(
            ("VMProbe/fx-probe", "probe.targets[0]", "https://tg.mctl.ai/health") in names,
            "vmprobe finding",
        )
        ok(
            ("Application/fx-app", "values.env.SELF_URL", "https://api.mctl.ai") in names,
            "T6 application inline values",
        )
        ok(
            ("ClusterWorkflowTemplate/fx-cwft", "templates.t.script.source", "https://api.mctl.ai/api/v1/x")
            in names,
            "T12 script source",
        )
        ok(not any("svc.cluster.local" in f.destination for f in findings), "T5 internal url")
        ok(not any("claude.ai" in f.destination for f in findings), "T5 non-MCTL host")
        stale_al = load_allowlist(fx / "allowlist-stale.yaml")
        _, stale, _ = evaluate(findings, stale_al)
        ok(len(stale) == 1, "T4 stale entry fails")
        bad = load_allowlist(fx / "allowlist-bad.yaml")
        _, _, problems = evaluate(findings, bad)
        ok(len(problems) >= 4, f"T3 invalid entries fail: {problems}")
    except (CheckError, OSError, KeyError) as exc:
        fails.append(f"fixtures unreadable: {exc}")

    # T1/T2 inline mutation and args.
    d = _deploy(env=[("MCTL_API_URL", "https://api.mctl.ai")])
    ok(_vars(d) == ["containers.app.env.MCTL_API_URL"], "T1 env")
    d = _deploy(args=["https://api.mctl.ai"])
    ok(_vars(d) == ["containers.app.args[0]"], "T1 args")
    f = _scan(_deploy(env=[("U", "https://api.mctl.ai")]))
    new, stale, prob = evaluate(f, _allow([_entry("containers.app.env.U", "https://api.mctl.ai")]))
    # entry source/workload differ from the scan source "s" only by workload name
    ok(not (new or stale or prob), f"T2 valid entry passes {new} {stale} {prob}")

    # T3 entry strictness.
    rejected([_entry("v", "https://api.mctl.ai", reason="")], "T3 no reason")
    rejected([_entry("v", "https://api.mctl.ai", cls="bogus")], "T3 bad class")
    rejected([_entry("v", "https://api.mctl.ai", tracked_by="")], "T3 no tracked_by")
    rejected([_entry("v", "https://api.mctl.ai", owner="")], "T11 no owner")
    rejected([_entry("v", "*.mctl.ai")], "T11 wildcard")
    rejected([_entry("v", "^api\\.mctl\\.ai$")], "T11 regex")
    for c in NEEDS_EVIDENCE:
        rejected([_entry("v", "https://api.mctl.ai", cls=c, evidence="")], f"T11 {c} evidence")
    rejected([], "T11 external wildcard", external=[{"host": "*.mctl.ru", "reason": "r", "owner": "o"}])
    rejected([], "T11 external dot", external=[{"host": ".mctl.ru", "reason": "r", "owner": "o"}])
    rejected([], "T11 external no owner", external=[{"host": "mctl.ru", "reason": "r"}])
    rejected([], "T11 external no reason", external=[{"host": "mctl.ru", "owner": "o"}])

    # T5 / T9 normalization.
    def one(value, **kw):
        return _dests(_deploy(env=[("U", value)]))

    ok(one("http://mctl-api.admins.svc.cluster.local:8080") == [], "T5 internal")
    ok(one("https://claude.ai/x") == [], "T5 non-MCTL")
    ok(one("https://foo.mctl.me") == ["https://foo.mctl.me"], "T5 mctl.me")
    ok(one("https://mctl.ru") == ["https://mctl.ru"], "T5 apex")
    for v in (
        "HTTPS://API.MCTL.AI/",
        "https://api.mctl.ai./",
        "https://api.mctl.ai:443/",
        "https://user@api.mctl.ai/",
        "https://api.mctl.ai",
    ):
        ok(one(v) == ["https://api.mctl.ai"], f"T9 {v}: {one(v)}")
    ok(one("https://api.mctl.ai:8443/") == ["https://api.mctl.ai:8443"], "T9 port")
    ok(one("https://api.mctl.ai/v1") != one("https://api.mctl.ai/v1/"), "T9 path slash")
    for v, want in (
        ("wss://tg.mctl.ai/ws", "wss://tg.mctl.ai/ws"),
        ("grpc://api.mctl.ai", "grpc://api.mctl.ai"),
        ("//api.mctl.ai/x", "//api.mctl.ai/x"),
        ("grpc://api.mctl.ai:443", "grpc://api.mctl.ai:443"),
    ):
        ok(one(v) == [want], f"T9 {v}: {one(v)}")
    ok(one("https://api.mctl.ai.example.com") == [], "T9 suffix lookalike")
    ok(one("https://notmctl.ai") == [], "T9 notmctl")
    ok(one("api.mctl.ai:8443") == ["api.mctl.ai:8443"], "T10 bare host port")
    ok(one("HOST=mctl.ru".split("=")[1]) == ["mctl.ru"], "bare apex")
    ok(one("a https://x.mctl.ai,https://y.mctl.me/p") == ["https://x.mctl.ai", "https://y.mctl.me/p"], "lists")

    # T10 env expansion.
    d = _deploy(
        env=[("HOST", "api.mctl.ai"), ("URL", "https://$(HOST)/v1")],
        args=["--u=https://$(HOST)/v1"],
    )
    got = {f.variable: f.destination for f in _scan(d)}
    ok(got.get("containers.app.env.URL") == "https://api.mctl.ai/v1", f"T10 env expand {got}")
    ok(got.get("containers.app.args[0]") == "https://api.mctl.ai/v1", f"T10 args expand {got}")
    d = _deploy(env=[("URL", "https://$(SUB).mctl.ai/v1"), ("SUB", "api")])
    ok(_dests(d) == ["https://$(SUB).mctl.ai/v1"], f"T10 order {_dests(d)}")
    ok(_scan(d)[0].literal, "T10 literal flag")
    ok(_dests(_deploy(env=[("URL", "https://$(OTHER)/v1")])) == [], "T10 undefined non-MCTL")
    d = _deploy(env=[("SUB", "api"), ("URLS", "https://api.mctl.ai,https://$(X).mctl.ai")])
    ok(_dests(d) == ["https://$(X).mctl.ai", "https://api.mctl.ai"], f"T10 list {_dests(d)}")
    d = _deploy(env=[("HOST", "x"), ("U", "https://$$(HOST).mctl.ai")])
    ok(_dests(d) == ["https://$(HOST).mctl.ai"], f"T10 escape {_dests(d)}")
    ok(_dests(_deploy(env=[("U", "https://api.mctl.ai:$(PORT)/v1")])) == ["https://api.mctl.ai:$(PORT)/v1"], "T10 port ref")
    ok(_dests(_deploy(env=[("USER", "u"), ("U", "https://$(USER)@api.mctl.ai/v1")])) == ["https://api.mctl.ai/v1"], "T10 userinfo ref")
    ok(_dests(_deploy(env=[("U", "https://$(X).notmctl.ai")])) == [], "T10 notmctl ref")
    ok(_dests(_deploy(env=[("U", "https://$(X).MCTL.AI/V")])) == ["https://$(X).mctl.ai/V"], "T10 case")
    lit = "https://$(SUB).mctl.ai/v1"
    accepted([_entry("containers.app.env.U", lit, literal_reference=True)], "T10 literal entry")
    accepted([_entry("containers.app.env.U", "https://api.mctl.ai:$(PORT)/v1", literal_reference=True)], "T10 port literal entry")
    rejected([_entry("v", "https://evil.com/$(X)/mctl.ai", literal_reference=True)], "T10 evil literal")
    rejected([_entry("v", "https://api.mctl.ai/v1", literal_reference=True)], "T10 not literal")
    rejected([_entry("v", "HTTPS://$(SUB).MCTL.AI/v1", literal_reference=True)], "T10 not normalized")
    rejected([_entry("v", lit)], "T10 literal without flag")
    f = _scan(_deploy(env=[("U", lit)]))
    new, stale, prob = evaluate(f, _allow([_entry("containers.app.env.U", lit, literal_reference=True)]))
    ok(not (new or stale or prob), "T10 literal covers finding")

    # T11 exactness.
    f = _scan(_deploy(env=[("HOST", "mctl.ru")]))
    new, _, _ = evaluate(f, _allow([], external=[{"host": "mctl.ru", "reason": "r", "owner": "o"}]))
    ok(not new, "T11 external apex exempts apex")
    f = _scan(_deploy(env=[("HOST", "api.mctl.ru")]))
    new, _, _ = evaluate(f, _allow([], external=[{"host": "mctl.ru", "reason": "r", "owner": "o"}]))
    ok(len(new) == 1, "T11 external apex does not exempt subdomain")
    f = _scan(_deploy(env=[("HOST", "mctl.ru")]))
    new, _, _ = evaluate(f, _allow([_entry("containers.app.env.HOST", "mctl.ru")]))
    ok(not new, "T11 apex entry covers apex")
    f = _scan(_deploy(env=[("U", "https://api.mctl.ai/v2")]))
    new, stale, _ = evaluate(f, _allow([_entry("containers.app.env.U", "https://api.mctl.ai/v1")]))
    ok(len(new) == 1 and len(stale) == 1, "T11 v1 does not cover v2")

    # T12 script text.
    def cwft(source, command=None, **extra):
        script = {"image": "x", "source": source}
        if command:
            script["command"] = command
        script.update(extra)
        return {
            "kind": "ClusterWorkflowTemplate",
            "metadata": {"name": "w"},
            "spec": {"templates": [{"name": "t", "script": script}]},
        }

    d = cwft("echo $(date)\ncurl -fsS https://api.mctl.ai/api/v1/x\n", ["sh"])
    ok(_scan(d)[0].variable == "templates.t.script.source", "T12 script var")
    ok(_scan(d)[0].destination == "https://api.mctl.ai/api/v1/x", "T12 dest")
    ok(len(_scan(d)) == 1, "T12 $(date) is not a literal destination")
    ok(_scan(cwft("# curl https://api.mctl.ai\necho hi\n", ["bash"])) == [], "T12 sh comment")
    ok(_scan(cwft("# curl https://api.mctl.ai\n", ["/usr/bin/env", "python3"])) == [], "T12 env python comment")
    heredoc = "cat <<EOF\n# https://api.mctl.ai\nEOF\n# https://tg.mctl.ai\n"
    ok(_dests(cwft(heredoc, ["sh"])) == ["https://api.mctl.ai"], "T12 heredoc body scanned")
    ok(_dests(cwft("cat <<EOF\n# https://api.mctl.ai\n", ["sh"])) == ["https://api.mctl.ai"], "T12 unterminated heredoc")
    py = 'x = """\n# https://api.mctl.ai\n"""\n# https://tg.mctl.ai\n'
    ok(_dests(cwft(py, ["python"])) == ["https://api.mctl.ai"], "T12 python triple quote")
    ok(_dests(cwft("# https://api.mctl.ai\n", ["node"])) == ["https://api.mctl.ai"], "T12 node full scan")
    ok(_dests(cwft("# https://api.mctl.ai\n")) == ["https://api.mctl.ai"], "T12 no command full scan")
    for src, want in (
        ("curl https://${SUB}.mctl.ai/x", "https://${SUB}.mctl.ai/x"),
        ("curl https://$SUB.mctl.ai/x", "https://$SUB.mctl.ai/x"),
    ):
        fs = _scan(cwft(src, ["sh"]))
        ok(len(fs) == 1 and fs[0].destination == want and fs[0].literal, f"T12 {src}: {fs}")
        accepted([_entry("templates.t.script.source", want, literal_reference=True)], f"T12 entry {want}")
        rejected([_entry("containers.c.env.URL", want, literal_reference=True)], f"T12 entry outside script {want}")
    ok(_dests(cwft("curl https://api.mctl.ai/v1/$(ID)", ["sh"])) == ["https://api.mctl.ai/v1/$(ID)"], "T12 path ref")
    ok(not _scan(cwft("curl https://$(USER)@api.mctl.ai/v1", ["sh"]))[0].literal, "T12 userinfo ref")
    fs = _scan(cwft("curl https://api..mctl.ai/x", ["sh"]))
    ok(len(fs) == 1 and fs[0].literal, "T12 IDNA failure is literal")
    ok(_dests(cwft("curl //api.mctl.ai/x", ["sh"])) == ["//api.mctl.ai/x"], "T12 slashes")
    # scoping
    d = {
        "kind": "ClusterWorkflowTemplate",
        "metadata": {"name": "w"},
        "spec": {
            "templates": [
                {"name": "a", "script": {"source": "curl https://api.mctl.ai/api/v1/x"}},
                {"name": "b", "script": {"source": "curl https://api.mctl.ai/api/v1/x"}},
                {"name": "c", "container": {"image": "x", "args": ["--url=https://tg.mctl.ai"]}},
                {"name": "d", "script": {"image": "x", "args": ["--url=https://tg.mctl.ai"], "source": ""}},
                {
                    "name": "e",
                    "container": {"image": "x"},
                    "sidecars": [{"name": "sc", "env": [{"name": "URL", "value": "https://api.mctl.ai"}]}],
                    "initContainers": [{"name": "ic", "command": ["https://api.mctl.ai"]}],
                    "containerSet": {"containers": [{"name": "cs", "args": ["https://api.mctl.ai"]}]},
                },
            ]
        },
    }
    vs = _vars(d)
    for want in (
        "templates.a.script.source",
        "templates.b.script.source",
        "templates.c.container.args[0]",
        "templates.d.script.args[0]",
        "templates.e.sidecars.sc.env.URL",
        "templates.e.initContainers.ic.command[0]",
        "templates.e.containerSet.cs.args[0]",
    ):
        ok(want in vs, f"T12 variable {want} in {vs}")
    f = [x for x in _scan(d) if x.variable == "templates.b.script.source"]
    new, _, _ = evaluate(f, _allow([_entry("templates.a.script.source", "https://api.mctl.ai/api/v1/x")]))
    ok(len(new) == 1, "T12 scoping across templates")

    # T6 Application inline values.
    app = {
        "kind": "Application",
        "metadata": {"name": "a"},
        "spec": {
            "source": {
                "helm": {
                    "values": "env:\n  SELF_URL: https://api.mctl.ai\n  OAUTH_ALLOWED_REDIRECT_URIS: https://a.mctl.ai/cb,https://b.mctl.me/cb\nbaseUrl: https://api.mctl.ai\n"
                }
            }
        },
    }
    vs = _vars(app)
    ok("values.env.SELF_URL" in vs, "T6 SELF_URL")
    ok(len([f for f in _scan(app) if f.variable == "values.env.OAUTH_ALLOWED_REDIRECT_URIS"]) == 2, "T6 list")
    ok("values.baseUrl" in vs, "T6 leaf url")
    bad = {"kind": "Application", "metadata": {"name": "a"}, "spec": {"source": {"helm": {"values": "a: [unclosed"}}}}
    try:
        _scan(bad)
        fails.append("T6 unparseable values must raise CheckError")
    except CheckError:
        pass

    # T7 skipped files and comments.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        cm = "kind: ConfigMap\nmetadata: {name: c}\ndata:\n  k: https://api.mctl.ai\n"
        (tdp / "catalog-info.yaml").write_text(cm)
        (tdp / "x_test.yaml").write_text(cm)
        (tdp / "real.yaml").write_text("# https://api.mctl.ai\n" + cm.replace("api.mctl.ai", "svc.local"))
        ok(collect(DOMAINS, [], [tdp]) == [], "T7 skipped files and comments")
        (tdp / "real.yaml").write_text(cm)
        ok(len(collect(DOMAINS, [], [tdp])) == 1, "T7 real file scanned")
        try:
            collect(DOMAINS, [("x", tdp / "missing.yaml")], [])
            fails.append("missing render must raise CheckError")
        except CheckError:
            pass

    # T14 Argo/Helm double-brace expressions are reference segments, like $(VAR).
    for src, want in (
        ("curl https://{{inputs.parameters.sub}}.mctl.ai/x", "https://{{inputs.parameters.sub}}.mctl.ai/x"),
        ("curl https://{{ workflow.parameters.sub }}.mctl.ai/x", "https://{{ workflow.parameters.sub }}.mctl.ai/x"),
        ("curl https://api.mctl.ai:{{inputs.parameters.port}}/v1", "https://api.mctl.ai:{{inputs.parameters.port}}/v1"),
    ):
        fs = _scan(cwft(src, ["sh"]))
        ok(len(fs) == 1 and fs[0].destination == want and fs[0].literal, f"T14 script {src}: {fs}")
    d = {
        "kind": "ClusterWorkflowTemplate",
        "metadata": {"name": "w"},
        "spec": {"templates": [{"name": "t", "container": {
            "image": "x",
            "args": ["--url=https://{{inputs.parameters.Sub}}.MCTL.ai/x"],
            "env": [{"name": "HOST", "value": "{{inputs.parameters.sub}}.mctl.ai"}],
        }}]},
    }
    got = {f.variable: (f.destination, f.literal) for f in _scan(d)}
    ok(got.get("templates.t.container.args[0]") == ("https://{{inputs.parameters.Sub}}.mctl.ai/x", True), f"T14 args {got}")
    ok(got.get("templates.t.container.env.HOST") == ("{{inputs.parameters.sub}}.mctl.ai", True), f"T14 bare host {got}")
    ok(_dests(cwft("curl https://api.mctl.ai/v1/{{inputs.parameters.id}}", ["sh"])) == ["https://api.mctl.ai/v1/{{inputs.parameters.id}}"], "T14 path ref")
    ok(not _scan(cwft("curl https://api.mctl.ai/v1/{{inputs.parameters.id}}", ["sh"]))[0].literal, "T14 path ref is not literal")
    ok(_dests(cwft("curl https://{{inputs.parameters.host}}/x", ["sh"])) == [], "T14 whole host is unknowable")
    ok(_dests(cwft("curl https://{{x}}.notmctl.ai/x", ["sh"])) == [], "T14 notmctl")
    lit2 = "https://{{inputs.parameters.sub}}.mctl.ai/x"
    accepted([_entry("templates.t.container.args[0]", lit2, literal_reference=True)], "T14 literal entry")
    accepted([_entry("templates.t.script.source", lit2, literal_reference=True)], "T14 literal script entry")
    rejected([_entry("templates.t.container.args[0]", lit2)], "T14 literal without flag")
    f = _scan(cwft("curl " + lit2, ["sh"]))
    new, stale, prob = evaluate(f, _allow([_entry("templates.t.script.source", lit2, workload="ClusterWorkflowTemplate/w", literal_reference=True)]))
    ok(not (new or stale or prob), "T14 literal covers finding")

    # binaryData.
    cm = {"kind": "ConfigMap", "metadata": {"name": "c"}, "binaryData": {"k": base64.b64encode(b"x https://api.mctl.ai").decode()}}
    ok(_dests(cm) == ["https://api.mctl.ai"], "binaryData decoded")

    for m in fails:
        print(f"selftest FAIL: {m}", file=sys.stderr)
    if fails:
        return 1
    print("selftest ok")
    return 0


# -------------------------------------------------------------------- main


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--allowlist", type=Path, default=DEFAULT_ALLOWLIST)
    ap.add_argument("--render", action="append", default=[], metavar="SOURCE=FILE")
    ap.add_argument("--raw", action="append", default=[], type=Path, metavar="DIR")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--print-baseline", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.selftest:
            return selftest()
        renders = []
        for item in args.render:
            if "=" not in item:
                raise CheckError(f"--render needs SOURCE=FILE, got {item!r}")
            source, _, file = item.partition("=")
            renders.append((source, Path(file)))
        if not renders and not args.raw:
            raise CheckError("nothing to scan: pass --render and/or --raw")
        if args.print_baseline:
            domains = ["mctl.ai", "mctl.me", "mctl.ru"]
            for f in sorted(collect(domains, renders, args.raw), key=lambda f: f.key):
                print(stub(f))
            return 0
        allow = load_allowlist(args.allowlist)
        findings = collect(allow["domains"], renders, args.raw)
        new, stale, problems = evaluate(findings, allow)
        code = report(new, stale, problems)
        if code == 0:
            print(f"public endpoint dependencies ok: {len(findings)} findings, all reviewed")
        return code
    except CheckError as exc:
        print(f"::error::{exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
