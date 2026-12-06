#!/usr/bin/env python3
"""Guard for the #3280 hard rule (ADR 0005, mctlhq/.github#462).

The Cloudflare steering signal classifies slowness only. It must never
suppress, inhibit or downgrade an alert on failing public requests. This
checks the EFFECTIVE routing, not matcher text: it renders the Alertmanager
config the same way scripts/check-alertmanager-routes.py does and asks the
pinned amtool where each alert goes, so regex matchers, catch-all routes,
label-only routes and nested child routes are all seen as Alertmanager sees
them.

Checks:
  1. Protected alerts never resolve to "null" only. The protected set is
     DERIVED, not listed: every alerting rule under vm-rules/ whose expression
     reads a public probe job (a VMProbe in blackbox/vmprobes.yaml whose
     targets are all https URLs). Each is routed with its static labels and
     again with the job and instance of every public target it reads, so a
     route scoped on job or instance is seen too. Exceptions:
       - NULL_BY_DESIGN (EdgeDegradation: it classifies slowness only);
       - SHADOW_ALERTS, only until the expiry read from the
         EdgeClassificationShadowOverdue rule; after it this check fails.
  2. No inhibit rule can be sourced by the steering alert: its source
     matchers are evaluated against EdgeDegradation's labels (a catch-all
     source matches it too), and no inhibit rule mentions the steering
     recording rule.
  3. No failure classification reads the steering signal.
  4. The expected-input inventory in EdgeClassificationInputMissing matches
     the origin-direct VMProbes, every pair's public_instance is a real public
     probe target, and its job is covered by every class alert.

--selftest re-opens each bypass the review of #3280 named (regex, catch-all,
label-only, nested, job-scoped, class and catch-all inhibits, an expired
shadow, a broken inventory, the steering signal in a failure class, a new
public alert nobody listed) and asserts each is caught, after asserting the
real config passes.

Needs helm, pyyaml and amtool (see check-alertmanager-routes.py).
Run: python3 scripts/check-no-steering-inhibition.py [--selftest]
"""

from __future__ import annotations

import copy
import datetime
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "amroutes", ROOT / "scripts" / "check-alertmanager-routes.py")
amroutes = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(amroutes)

VMPROBES = ROOT / "platform-gitops/infra-components/observability/blackbox/vmprobes.yaml"
EDGE_RULES_FILE = "edge-classification-alerts.yaml"

STEERING_ALERT = "EdgeDegradation"
STEERING_SERIES = ("cf_edge", "cf-edge")
# Inputs of the classification: https targets, but not public-failure probes.
EDGE_INPUT_JOBS = {"cf-edge-colo", "cf-edge-trace"}
NULL_BY_DESIGN = {STEERING_ALERT: "classifies slowness only (ADR 0005)"}
SHADOW_ALERTS = {"PublicAccessOutage", "ServiceOutage", "OriginDirectPathFailure"}
SHADOW_RULE = "EdgeClassificationShadowOverdue"
INVENTORY_RULE = "EdgeClassificationInputMissing"
INVENTORY_JOBS = ("cf-edge-colo", "cf-edge-trace", "origin-direct-observer")
# Alerts whose job regex must cover every origin-direct pair's public job.
CLASS_ALERTS = (STEERING_ALERT, "PublicAccessOutage", "ServiceOutage",
                "OriginDirectPathFailure")

JOB_MATCHER = re.compile(r'\bjob\s*(=~|=)\s*"([^"]*)"')


# ---------------------------------------------------------------- the model

def load_rules() -> list[dict]:
    out = []
    for path in sorted(amroutes.RULES_DIR.glob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text()):
            if not isinstance(doc, dict) or doc.get("kind") != "VMRule":
                continue
            for group in doc.get("spec", {}).get("groups") or []:
                for rule in group.get("rules") or []:
                    if "alert" not in rule:
                        continue
                    labels = {k: str(v) for k, v in (rule.get("labels") or {}).items()}
                    labels["alertname"] = rule["alert"]
                    out.append({"file": path.name, "name": rule["alert"],
                                "expr": str(rule.get("expr", "")), "labels": labels})
    return out


def load_probes() -> list[dict]:
    out = []
    for doc in yaml.safe_load_all(VMPROBES.read_text()):
        if not isinstance(doc, dict) or doc.get("kind") != "VMProbe":
            continue
        static = doc["spec"]["targets"]["staticConfig"]
        out.append({"job": doc["spec"]["jobName"],
                    "targets": list(static.get("targets") or []),
                    "labels": dict(static.get("labels") or {})})
    return out


def load_model() -> dict:
    return {"rules": load_rules(), "probes": load_probes()}


def public_jobs(model: dict) -> dict[str, list[str]]:
    jobs: dict[str, list[str]] = {}
    for p in model["probes"]:
        if p["job"] in EDGE_INPUT_JOBS or not p["targets"]:
            continue
        if all(t.startswith("https://") for t in p["targets"]):
            jobs.setdefault(p["job"], []).extend(p["targets"])
    return jobs


def jobs_read(expr: str, jobs: dict[str, list[str]]) -> set[str]:
    hit = set()
    for op, value in JOB_MATCHER.findall(expr):
        for job in jobs:
            if (op == "=" and value == job) or (op == "=~" and re.fullmatch(value, job)):
                hit.add(job)
    return hit


def rule(model: dict, name: str) -> dict | None:
    return next((r for r in model["rules"] if r["name"] == name), None)


def shadow_expiry(model: dict) -> datetime.datetime | None:
    r = rule(model, SHADOW_RULE)
    m = re.search(r"time\(\)\)?\s*>\s*(\d+)", r["expr"]) if r else None
    if not m:
        return None
    return datetime.datetime.fromtimestamp(int(m.group(1)), datetime.timezone.utc)


# ----------------------------------------------------------- matcher logic

MATCHER = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(=~|!~|!=|=)\s*(.*?)\s*$')


def parse_matcher(text: str) -> tuple[str, str, str]:
    m = MATCHER.match(text)
    if not m:
        raise ValueError(f"unparseable matcher {text!r}")
    name, op, value = m.groups()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return name, op, value


def matches(matchers: list[tuple[str, str, str]], labels: dict[str, str]) -> bool:
    """Alertmanager semantics: an absent label has the value ""."""
    for name, op, value in matchers:
        got = labels.get(name, "")
        if op == "=" and got != value:
            return False
        if op == "!=" and got == value:
            return False
        if op == "=~" and not re.fullmatch(value, got):
            return False
        if op == "!~" and re.fullmatch(value, got):
            return False
    return True


def source_matchers(inhibit: dict) -> list[tuple[str, str, str]]:
    out = [parse_matcher(m) for m in inhibit.get("source_matchers") or []]
    out += [(k, "=", str(v)) for k, v in (inhibit.get("source_match") or {}).items()]
    out += [(k, "=~", str(v)) for k, v in (inhibit.get("source_match_re") or {}).items()]
    return out


# ------------------------------------------------------------------ checks

class CachedRouter:
    def __init__(self, amtool: str, config: dict, workdir: Path):
        self.router = amroutes.Router(amtool, config, workdir)
        self.cache: dict[tuple, list[str]] = {}

    def receivers(self, labels: dict[str, str]) -> list[str]:
        key = tuple(sorted(labels.items()))
        if key not in self.cache:
            self.cache[key] = self.router.receivers(labels)
        return self.cache[key]


def problems(config: dict, model: dict, router: CachedRouter,
             now: datetime.datetime, verbose: bool = False) -> list[str]:
    found: list[str] = []
    jobs = public_jobs(model)
    expiry = shadow_expiry(model)
    if expiry is None:
        found.append(f"{SHADOW_RULE} with `time() > <epoch>` not found in "
                     f"{EDGE_RULES_FILE}: the shadow window has no expiry")

    # 1. Effective routing of every protected alert.
    protected = [(r, jobs_read(r["expr"], jobs)) for r in model["rules"]]
    protected = [(r, js) for r, js in protected if js]
    names = {r["name"] for r, _ in protected}
    for must in ("PublicEndpointDown", "PublicAccessOutage", "ServiceOutage"):
        if must not in names:
            found.append(f"{must} is not derived as protected: the derivation "
                         f"from vmprobes.yaml public jobs is broken")
    checked = 0
    for r, js in protected:
        label_sets = [r["labels"]]
        for job in sorted(js):
            for target in jobs[job]:
                label_sets.append({**r["labels"], "job": job, "instance": target})
        for labels in label_sets:
            checked += 1
            got = router.receivers(labels)
            if any(x != "null" for x in got):
                continue
            if r["name"] in NULL_BY_DESIGN:
                continue
            if r["name"] in SHADOW_ALERTS and expiry and now < expiry:
                continue
            why = ("its shadow window expired on " + expiry.isoformat()
                   if r["name"] in SHADOW_ALERTS and expiry else
                   "an alert on failing public requests must reach a person")
            found.append(f"{r['file']}:{r['name']} {labels} resolves to "
                         f"\"null\" only; {why}")
    for name in sorted(SHADOW_ALERTS):
        r = rule(model, name)
        if r and any(x != "null" for x in router.receivers(r["labels"])):
            found.append(f"{name} no longer resolves to \"null\": the shadow is "
                         f"over, so drop it from SHADOW_ALERTS and delete "
                         f"{SHADOW_RULE}")
    if verbose:
        print(f"  {len(protected)} protected alerts, {checked} label sets routed")

    # 2. Inhibit rules.
    steering = rule(model, STEERING_ALERT)
    for i, inhibit in enumerate(config.get("inhibit_rules") or []):
        text = yaml.safe_dump(inhibit)
        if any(s in text for s in STEERING_SERIES):
            found.append(f"inhibit_rules[{i}] mentions the steering signal")
        try:
            src = source_matchers(inhibit)
        except ValueError as err:
            found.append(f"inhibit_rules[{i}]: {err}")
            continue
        if steering and matches(src, steering["labels"]):
            found.append(f"inhibit_rules[{i}] can be sourced by {STEERING_ALERT} "
                         f"(source matchers {src or 'empty: match everything'})")

    # 3. The steering signal is not part of any failure classification.
    for r, _ in protected:
        if r["name"] in NULL_BY_DESIGN:
            continue
        if any(s in r["expr"] for s in STEERING_SERIES):
            found.append(f"{r['file']}:{r['name']} reads the steering signal; "
                         f"it may classify slowness only")

    # 4. Inventory of the origin-direct pairs.
    pairs = [p["labels"].get("public_instance") for p in model["probes"]
             if p["job"] == "origin-direct"]
    if None in pairs:
        found.append("an origin-direct VMProbe has no public_instance label")
    pairs = [p for p in pairs if p]
    target_job = {t: job for job, ts in jobs.items() for t in ts}
    inv = rule(model, INVENTORY_RULE)
    inv_expr = inv["expr"] if inv else ""
    if not inv:
        found.append(f"{INVENTORY_RULE} is missing")
    listed_pairs = set(re.findall(r'public_instance\s*=\s*"([^"]+)"', inv_expr))
    listed_public = set(re.findall(r'[{,]\s*instance\s*=\s*"([^"]+)"', inv_expr))
    for job in INVENTORY_JOBS:
        if f'job="{job}"' not in inv_expr.replace(" ", ""):
            found.append(f"inventory: {INVENTORY_RULE} does not watch job {job}")
    for pi in sorted(set(pairs) ^ listed_pairs):
        found.append(f"inventory: origin-direct pair {pi} is "
                     + ("not watched by " + INVENTORY_RULE if pi in pairs
                        else "listed in " + INVENTORY_RULE + " but has no VMProbe"))
    for pi in sorted(set(pairs) ^ listed_public):
        found.append(f"inventory: public counterpart {pi} is "
                     + ("not watched by " + INVENTORY_RULE if pi in pairs
                        else "watched by " + INVENTORY_RULE + " but has no pair"))
    for pi in pairs:
        job = target_job.get(pi)
        if job is None:
            found.append(f"inventory: {pi} is not a target of any public probe")
            continue
        for name in CLASS_ALERTS:
            r = rule(model, name)
            if r is None:
                found.append(f"{name} is missing from {EDGE_RULES_FILE}")
            elif job not in jobs_read(r["expr"], jobs):
                found.append(f"inventory: {name} does not read job {job}, so "
                             f"the pair for {pi} is never classified by it")
    return found


# --------------------------------------------------------------- self-test

def selftest(config: dict, model: dict, amtool: str, workdir: Path) -> int:
    now = datetime.datetime.now(datetime.timezone.utc)
    base_router = CachedRouter(amtool, config, workdir)
    failed = 0
    base = problems(config, model, base_router, now)
    if base:
        print("self-test FAILED: the real config already fails:", *base,
              sep="\n  ", file=sys.stderr)
        return 1

    def route_first(route):
        def mutate(cfg, mdl):
            cfg["route"]["routes"].insert(0, route)
        return mutate

    def inhibit(rule_):
        def mutate(cfg, mdl):
            cfg.setdefault("inhibit_rules", []).append(rule_)
        return mutate

    def drop_pair_from_inventory(cfg, mdl):
        r = rule(mdl, INVENTORY_RULE)
        r["expr"] = re.sub(r'\n\s*or absent\(probe_success\{job="origin-direct", '
                           r'public_instance="https://docs\.mctl\.ai/"\}\)', "",
                           r["expr"])

    def steering_in_failure(cfg, mdl):
        r = rule(mdl, "PublicAccessOutage")
        r["expr"] += "\nunless on () (mctl:cf_edge_off_region == 1)"

    def new_public_alert(cfg, mdl):
        mdl["rules"].append({
            "file": "new.yaml", "name": "DocsPublicDown",
            "expr": 'probe_success{job="platform-web"} == 0',
            "labels": {"alertname": "DocsPublicDown", "severity": "critical"}})
        cfg["route"]["routes"].insert(
            0, {"receiver": "null", "matchers": ['alertname = "DocsPublicDown"']})

    cases = [
        ("regex null route", route_first(
            {"receiver": "null", "matchers": ['alertname =~ "Public.*"']}),
         "PublicEndpointDown", None),
        ("catch-all null route", route_first({"receiver": "null"}),
         "PublicEndpointDown", None),
        ("label-only null route", route_first(
            {"receiver": "null",
             "matchers": ['severity = "critical"', 'service = "platform"']}),
         "PublicEndpointDown", None),
        ("null child under a telegram parent", route_first(
            {"receiver": "telegram", "matchers": ['service = "platform"'],
             "routes": [{"receiver": "null",
                         "matchers": ['alertname = "PublicEndpointDown"']}]}),
         "PublicEndpointDown", None),
        ("job-scoped null route", route_first(
            {"receiver": "null", "matchers": ['job = "mctl-api-healthz"']}),
         "mctl-api-healthz", None),
        ("class-sourced inhibit", inhibit(
            {"source_matchers": ['class = "edge-degradation"'],
             "target_matchers": ['severity = "critical"']}),
         "sourced by EdgeDegradation", None),
        ("regex-sourced inhibit", inhibit(
            {"source_matchers": ['alertname =~ "Edge.*"'],
             "target_matchers": ['alertname = "PublicEndpointDown"']}),
         "sourced by EdgeDegradation", None),
        ("catch-all-sourced inhibit", inhibit(
            {"target_matchers": ['alertname = "PublicEndpointDown"']}),
         "sourced by EdgeDegradation", None),
        ("expired shadow", lambda cfg, mdl: None, "shadow window expired",
         datetime.timedelta(days=3650)),
        ("pair missing from the inventory", drop_pair_from_inventory,
         "https://docs.mctl.ai/ is not watched", None),
        ("steering signal in a failure class", steering_in_failure,
         "reads the steering signal", None),
        ("new public alert routed to null", new_public_alert,
         "DocsPublicDown", None),
    ]
    for name, mutate, expect, shift in cases:
        cfg, mdl = copy.deepcopy(config), copy.deepcopy(model)
        mutate(cfg, mdl)
        router = base_router if cfg == config else CachedRouter(amtool, cfg, workdir)
        got = problems(cfg, mdl, router, now + shift if shift else now)
        if not any(expect in p for p in got):
            print(f"self-test FAILED: {name}: no problem mentioning {expect!r}. "
                  f"Got: {got}", file=sys.stderr)
            failed = 1
    if not failed:
        print(f"check-no-steering-inhibition.py self-test: real config "
              f"accepted, all {len(cases)} mutations caught")
    return failed


def main(argv: list[str]) -> int:
    if argv not in ([], ["--selftest"]):
        print(__doc__, file=sys.stderr)
        return 2
    config = amroutes.render_config()
    model = load_model()
    amtool = amroutes.find_amtool()
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        if argv == ["--selftest"]:
            return selftest(config, model, amtool, workdir)
        print("== steering never suppresses a public-failure alert (#3280) ==")
        found = problems(config, model, CachedRouter(amtool, config, workdir),
                         datetime.datetime.now(datetime.timezone.utc),
                         verbose=True)
    for p in found:
        print(f"::error::{p}")
    if not found:
        print("steering guard: OK")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
