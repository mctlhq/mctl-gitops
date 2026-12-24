"""Guard the contract between the etcd snapshot alerts and their metrics (#2222).

The EtcdSnapshot* rules in vm-rules/backup-alerts.yaml read series that exist
only because kube-state-metrics is configured, in the monitoring Application's
helm values, to export K3s ETCDSnapshotFile records. promtool tests the rules
against hand-written series, so nothing there notices when the two sides stop
agreeing: rename a metric or a label in the kube-state-metrics config and the
rule tests stay green while the live alert goes blind.

This renders the bootstrap chart, reads the kube-state-metrics values and
checks:

  1. the custom resource config is enabled and targets
     k3s.cattle.io/v1 ETCDSnapshotFile;
  2. the ClusterRole gets list and watch on etcdsnapshotfiles, without which
     kube-state-metrics exports nothing for them;
  3. the timestamp and readiness gauges read the fields the rules assume
     (status.creationTime, status.readyToUse) and the location label reads
     spec.location;
  4. every k3s_etcdsnapshot_* metric and every label an EtcdSnapshot* rule
     uses is one the config exports;
  5. each store (s3, local) has one EtcdSnapshotStale and one
     EtcdSnapshotMetricAbsent rule, and the pair reads the same selection:
     Stale judges its newest record seen within a lookback window, and
     MetricAbsent is true while it is empty. That is what makes "could not
     observe" distinct from "fresh";
  6. the lookback fits the other windows. It is longer than MetricAbsent's
     `for`, or a store that alternates between stale and unreadable would
     fire neither alert. It is shorter than threshold + `for` - schedule, or a
     blackout that hides a scheduled snapshot would be reported as stale.

The same checks then run against deliberately broken copies, and each break
must be reported.

Needs helm and pyyaml. Run: python3 tests/test_etcd_snapshot_metrics_contract.py
"""
import copy
import pathlib
import re
import subprocess
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]
CHART = REPO / "platform-gitops/bootstrap"
TEMPLATE = "templates/observability/monitoring.yaml"
RULES = REPO / "platform-gitops/infra-components/observability/vm-rules/backup-alerts.yaml"

GVK = {"group": "k3s.cattle.io", "version": "v1", "kind": "ETCDSnapshotFile"}
ALERTS = ("EtcdSnapshotStale", "EtcdSnapshotMetricAbsent")
STORES = ("s3", "local")
# Metric -> the ETCDSnapshotFile field its value must come from.
VALUE_PATHS = {
    "k3s_etcdsnapshot_created_timestamp_seconds": ["status", "creationTime"],
    "k3s_etcdsnapshot_ready": ["status", "readyToUse"],
}
LABEL_PATHS = {
    "etcdsnapshotfile": ["metadata", "name"],
    "location": ["spec", "location"],
}
METRIC_RE = re.compile(r"\bk3s_etcdsnapshot_\w+")
SELECTOR_RE = re.compile(r"\bk3s_etcdsnapshot_\w+\{([^}]*)\}")
MATCHER_RE = re.compile(r"(\w+)\s*(?:=~|!~|!=|=)")
ON_RE = re.compile(r"\b(?:on|ignoring|by|without)\s*\(([^)]*)\)")
STALE_RE = re.compile(r"^time\(\) - max_over_time\(\(max\((.*)\)\)\[(\w+):1m\]\) > (\d+)$")
ABSENT_RE = re.compile(r"^absent\((.*)\)$")
KUBE_TF = REPO / "infrastructure/k3s-preview/kube.tf"
CRON_RE = re.compile(r'etcd-snapshot-schedule-cron\s*=\s*"0 \*/(\d+) \* \* \*"')


def ksm_values():
    out = subprocess.run(
        ["helm", "template", "guard", str(CHART), "-f", str(CHART / "values.yaml"),
         "--show-only", TEMPLATE],
        capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError(f"helm template failed:\n{out.stderr.strip()}")
    for doc in yaml.safe_load_all(out.stdout):
        if (isinstance(doc, dict) and doc.get("kind") == "Application"
                and doc["metadata"]["name"] == "monitoring"):
            for src in doc["spec"]["sources"]:
                if src.get("chart") == "victoria-metrics-k8s-stack":
                    values = yaml.safe_load(src["helm"]["values"])
                    return values.get("kube-state-metrics") or {}
    raise RuntimeError("monitoring Application with the victoria-metrics-k8s-stack source not found")


def snapshot_rules():
    doc = yaml.safe_load(RULES.read_text())
    return [r for g in doc["spec"]["groups"] for r in g["rules"]
            if str(r.get("alert", "")).startswith("EtcdSnapshot")]


def schedule_seconds():
    m = CRON_RE.search(KUBE_TF.read_text())
    if not m:
        raise RuntimeError(f"no 'every N hours' etcd snapshot schedule found in {KUBE_TF}")
    return int(m.group(1)) * 3600


def seconds(duration):
    """Seconds in a single-unit duration such as 45m; None if it is not one."""
    m = re.fullmatch(r"(\d+)([smh])", str(duration))
    return int(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2)] if m else None


def norm(expr):
    return re.sub(r"\s+", " ", expr).strip().replace("( ", "(").replace(" )", ")")


def check(ksm, rules, schedule):
    errs = []
    crs = ksm.get("customResourceState") or {}
    if crs.get("enabled") is not True:
        errs.append("kube-state-metrics customResourceState is not enabled")
    resources = (((crs.get("config") or {}).get("spec") or {}).get("resources")) or []
    res = next((r for r in resources if r.get("groupVersionKind") == GVK), None)
    if res is None:
        errs.append(f"no customResourceState resource for {GVK}")
        res = {}

    granted = any(
        any(g == GVK["group"] for g in (rule.get("apiGroups") or []))
        and "etcdsnapshotfiles" in (rule.get("resources") or [])
        and {"list", "watch"} <= set(rule.get("verbs") or [])
        for rule in ((ksm.get("rbac") or {}).get("extraRules") or []))
    if not granted:
        errs.append("rbac.extraRules does not grant list+watch on k3s.cattle.io etcdsnapshotfiles")

    prefix = res.get("metricNamePrefix", "")
    exported, kinds = {}, {}
    for m in res.get("metrics") or []:
        each = m.get("each") or {}
        kind = str(each.get("type", "")).lower()
        exported[f"{prefix}_{m.get('name')}"] = (each.get(kind) or {}).get("path")
        kinds[f"{prefix}_{m.get('name')}"] = kind
    labels = dict(res.get("labelsFromPath") or {})

    for metric, path in VALUE_PATHS.items():
        if metric not in exported:
            errs.append(f"{metric} is not exported")
        elif exported[metric] != path:
            errs.append(f"{metric} reads {exported[metric]}, expected {path}")
        elif kinds[metric] != "gauge":
            # The rules compare and join on the current value. A Counter (or
            # any other type) with the same path changes what they mean.
            errs.append(f"{metric} is exported as {kinds[metric] or 'no type'}, expected gauge")
    for label, path in LABEL_PATHS.items():
        if labels.get(label) != path:
            errs.append(f"label {label} reads {labels.get(label)}, expected {path}")

    selections, holds, lookbacks = {}, {}, {}
    for r in rules:
        alert, expr = r.get("alert"), norm(str(r.get("expr", "")))
        store = (r.get("labels") or {}).get("storage")
        if alert not in ALERTS:
            errs.append(f"unexpected alert {alert}: add it to this contract test")
            continue
        if store not in STORES:
            errs.append(f"{alert}: storage label {store!r} is not one of {STORES}")
        used = set(METRIC_RE.findall(expr))
        if not used:
            errs.append(f"{alert}[{store}]: reads no k3s_etcdsnapshot_* metric")
        for metric in sorted(used - set(exported)):
            errs.append(f"{alert}[{store}]: metric {metric} is not exported by kube-state-metrics")
        used_labels = set()
        for sel in SELECTOR_RE.findall(expr):
            used_labels.update(MATCHER_RE.findall(sel))
        for grp in ON_RE.findall(expr):
            used_labels.update(x.strip() for x in grp.split(",") if x.strip())
        for label in sorted(used_labels - set(labels)):
            errs.append(f"{alert}[{store}]: label {label} is not exported by kube-state-metrics")
        m = (STALE_RE if alert == "EtcdSnapshotStale" else ABSENT_RE).match(expr)
        if not m:
            errs.append(f"{alert}[{store}]: expression has an unexpected shape: {expr}")
            continue
        if (alert, store) in selections:
            errs.append(f"{alert}[{store}]: defined more than once")
        selections[(alert, store)] = m.group(1).strip()
        holds[(alert, store)] = seconds(r.get("for"))
        if alert == "EtcdSnapshotStale":
            lookbacks[store] = (seconds(m.group(2)), int(m.group(3)))

    for store in STORES:
        stale = selections.get(("EtcdSnapshotStale", store))
        absent = selections.get(("EtcdSnapshotMetricAbsent", store))
        if stale is None:
            errs.append(f"no EtcdSnapshotStale rule for storage={store}")
        if absent is None:
            errs.append(f"no EtcdSnapshotMetricAbsent rule for storage={store}")
        if stale is not None and absent is not None and stale != absent:
            errs.append(
                f"storage={store}: Stale and MetricAbsent read different selections, so a "
                f"state can exist in which neither has anything to say: {stale!r} vs {absent!r}")
        if stale is not None and absent is not None:
            lookback, threshold = lookbacks[store]
            stale_for = holds[("EtcdSnapshotStale", store)]
            absent_for = holds[("EtcdSnapshotMetricAbsent", store)]
            if None in (lookback, stale_for, absent_for):
                errs.append(f"storage={store}: cannot read the lookback or a `for` duration")
            else:
                if lookback <= absent_for:
                    errs.append(
                        f"storage={store}: lookback {lookback}s does not outlast MetricAbsent's "
                        f"for {absent_for}s: alternating stale and unreadable fires neither alert")
                if lookback >= threshold + stale_for - schedule:
                    errs.append(
                        f"storage={store}: lookback {lookback}s is long enough for a blackout "
                        "over a scheduled snapshot to be reported as stale")
        scheme = "s3://" if store == "s3" else "file://"
        for name, sel in (("Stale", stale), ("MetricAbsent", absent)):
            if sel is not None and (f'location=~"{scheme}' not in sel
                                    or "k3s_etcdsnapshot_ready" not in sel or "== 1" not in sel):
                errs.append(f"storage={store}: {name} does not select ready {scheme} records: {sel!r}")
    return errs


def main():
    ksm, rules, schedule = ksm_values(), snapshot_rules(), schedule_seconds()
    errs = check(ksm, rules, schedule)

    def broken(label, mutate, expect=""):
        """`expect` pins the reason, where another check could also object."""
        k, r = copy.deepcopy(ksm), copy.deepcopy(rules)
        mutate(k, r)
        if not any(expect in e for e in check(k, r, schedule)):
            errs.append(f"negative did not fail: {label}")

    def res(k):
        return k["customResourceState"]["config"]["spec"]["resources"][0]

    def rule(r, alert, store):
        return next(x for x in r if x["alert"] == alert and x["labels"]["storage"] == store)

    if not errs:
        broken("customResourceState disabled",
               lambda k, r: k["customResourceState"].update(enabled=False))
        broken("RBAC rule removed", lambda k, r: k["rbac"].update(extraRules=[]))
        broken("RBAC rule without watch",
               lambda k, r: k["rbac"]["extraRules"][0].update(verbs=["list"]))
        broken("wrong kind", lambda k, r: res(k)["groupVersionKind"].update(kind="ETCDSnapshot"))
        broken("metric prefix renamed", lambda k, r: res(k).update(metricNamePrefix="k3s_snapshot"))
        broken("ready metric removed",
               lambda k, r: res(k).update(metrics=[m for m in res(k)["metrics"] if m["name"] != "ready"]))
        broken("timestamp read from metadata.creationTimestamp",
               lambda k, r: res(k)["metrics"][0]["each"]["gauge"].update(path=["metadata", "creationTimestamp"]))
        broken("ready metric exported as a counter",
               lambda k, r: next(m for m in res(k)["metrics"] if m["name"] == "ready")["each"].update(
                   type="Counter", counter=next(
                       m for m in res(k)["metrics"] if m["name"] == "ready")["each"]["gauge"]))
        broken("location label removed", lambda k, r: res(k)["labelsFromPath"].pop("location"))
        broken("join label renamed",
               lambda k, r: res(k)["labelsFromPath"].update(
                   name=res(k)["labelsFromPath"].pop("etcdsnapshotfile")))
        broken("MetricAbsent rule for s3 removed",
               lambda k, r: r.remove(rule(r, "EtcdSnapshotMetricAbsent", "s3")))
        broken("Stale rule for local removed",
               lambda k, r: r.remove(rule(r, "EtcdSnapshotStale", "local")))
        broken("Stale s3 without the ready join",
               lambda k, r: rule(r, "EtcdSnapshotStale", "s3").update(
                   expr='time() - max_over_time((max(k3s_etcdsnapshot_created_timestamp_seconds'
                        '{location=~"s3://.+"}))[45m:1m]) > 46800'),
               expect="Stale does not select ready")
        broken("Stale s3 judged on the current reading only",
               lambda k, r: rule(r, "EtcdSnapshotStale", "s3").update(
                   expr=rule(r, "EtcdSnapshotStale", "s3")["expr"].replace(
                       "max_over_time((max(", "max(").replace("))[45m:1m])", ")")),
               expect="unexpected shape")
        broken("lookback no longer than MetricAbsent's for",
               lambda k, r: rule(r, "EtcdSnapshotStale", "s3").update(
                   expr=rule(r, "EtcdSnapshotStale", "s3")["expr"].replace("[45m:", "[30m:")),
               expect="does not outlast")
        broken("MetricAbsent for raised past the lookback",
               lambda k, r: rule(r, "EtcdSnapshotMetricAbsent", "local").update({"for": "1h"}),
               expect="does not outlast")
        broken("lookback long enough to call a blackout stale",
               lambda k, r: rule(r, "EtcdSnapshotStale", "local").update(
                   expr=rule(r, "EtcdSnapshotStale", "local")["expr"].replace("[45m:", "[70m:")),
               expect="reported as stale")
        broken("unreadable for duration",
               lambda k, r: rule(r, "EtcdSnapshotMetricAbsent", "s3").pop("for"),
               expect="cannot read")
        broken("MetricAbsent s3 reads the other store",
               lambda k, r: rule(r, "EtcdSnapshotMetricAbsent", "s3").update(
                   expr=rule(r, "EtcdSnapshotMetricAbsent", "local")["expr"]))
        broken("rule reads an unexported metric",
               lambda k, r: rule(r, "EtcdSnapshotStale", "s3").update(
                   expr=rule(r, "EtcdSnapshotStale", "s3")["expr"].replace(
                       "k3s_etcdsnapshot_ready", "k3s_etcdsnapshot_ready_to_use")))

    for e in errs:
        print("FAIL:", e)
    if errs:
        sys.exit(1)
    print(f"ok: {len(rules)} etcd snapshot rules match the kube-state-metrics config")


if __name__ == "__main__":
    main()
