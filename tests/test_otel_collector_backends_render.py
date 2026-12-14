"""issue-903: default-render golden file, fan-out render, eval-manifest render.

Three checks against the `bootstrap` chart, each rendering
`platform-gitops/bootstrap/templates/observability/otel-collector.yaml`
(and, for T5, its two sibling `eval-*.yaml` templates) through `helm
template` and parsing the result -- no pytest, matching the plain
`python3 tests/<file>.py` convention of `tests/test_base_service_otel_env.py`.

T1. The eval-off baseline (committed values plus an overlay setting
    `otelCollector.eval.enabled: false`, with `otelCollector.backends: []`)
    must render the collector's
    OpenTelemetry Collector config byte-for-byte identical to the committed
    golden file `tests/fixtures/otel-collector-config-default.yaml` -- the
    mechanism that makes "this merge changes nothing" a check rather than a
    claim (design.md "Proposed solution" #1). `exporters` must carry exactly
    `debug`, and the traces pipeline's exporter list must be `["debug"]`.

T2. With two `otelCollector.backends` entries (from
    `tests/fixtures/otel-eval-candidates.example-values.yaml`): both render
    as `otlp/<name>` exporters with their own `sending_queue` and
    `retry_on_failure`, `debug` stays present, an entry's `headers` renders
    as an `${env:...}` expansion expression rather than a literal, and
    `numConsumers`/`queueSize` fall back to their defaults when the entry
    omits them. Then the legacy-scalar regression: `backendEndpoint` alone
    still renders `otlp/backend` unchanged, and both keys set render both,
    so the one-key-swap procedure in `docs/runbooks/otel-collector.md` stays
    literally true.

T5. Eval-manifest render. With `otelCollector.eval.enabled: false` (the
    eval-off baseline) no `observability-eval` Namespace and no Application in that
    namespace renders at all. With the example overlay: the Namespace
    carries both `mctl.ai/purpose` and `mctl.ai/teardown-after`; a
    `podSelector: {}` NetworkPolicy exists and its namespace is
    `observability-eval`, never `monitoring`; each candidate Application has
    `automated.prune: true` and no `selfHeal` key; the entry without
    `manifestsPath` renders exactly one source; every Application's
    `targetRevision` is a concrete string.

Tempo round (#1280). Rendered with the sandbox open and its one
    candidate, tempo, as it ran during the soak. The committed render must differ from
    the eval-off baseline only by the appended `otlp/eval-tempo` exporter
    (receivers and processors unchanged), and must emit the "Tempo (eval)"
    Grafana datasource, whose host matches the candidate's otlpEndpoint host.
    The baseline must emit no datasource.

On failure, T1 prints the exact command that regenerates the golden file --
any legitimate future edit to the collector config must regenerate it.

Run: python3 tests/test_otel_collector_backends_render.py
"""
import re
import pathlib
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHART = ROOT / "platform-gitops" / "bootstrap"
DEFAULT_VALUES = CHART / "values.yaml"
EXAMPLE_OVERLAY = ROOT / "tests" / "fixtures" / "otel-eval-candidates.example-values.yaml"
GOLDEN = ROOT / "tests" / "fixtures" / "otel-collector-config-default.yaml"

REGEN_COMMAND = (
    "python3 tests/test_otel_collector_backends_render.py --write-golden"
)

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


def helm_template(*value_files):
    cmd = ["helm", "template", "test", str(CHART)]
    for vf in value_files:
        cmd += ["-f", str(vf)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError(f"helm template failed: {proc.stderr}")
    return list(yaml.safe_load_all(proc.stdout))


def find(docs, kind, name=None, namespace=None):
    out = []
    for d in docs:
        if not d or d.get("kind") != kind:
            continue
        meta = d.get("metadata", {})
        if name is not None and meta.get("name") != name:
            continue
        if namespace is not None and meta.get("namespace") != namespace:
            continue
        out.append(d)
    return out


def collector_config(docs):
    apps = find(docs, "Application", name="otel-collector")
    assert len(apps) == 1, f"expected exactly one otel-collector Application, got {len(apps)}"
    src = apps[0]["spec"]["sources"][0]
    return yaml.safe_load(src["helm"]["values"])["config"]


# --- T1: eval-off baseline render is the golden file -------------------------
#
# bootstrap/values.yaml ships otelCollector.eval.enabled: true while the
# Tempo bake-off (#1280) runs, so the "nothing changes" baseline is rendered
# with an explicit eval-off overlay. The committed default itself is checked
# separately below ("Committed default").

with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
    yaml.safe_dump({"otelCollector": {"eval": {"enabled": False}}}, fh)
    EVAL_OFF = pathlib.Path(fh.name)

# Since the #1280 verdict the committed values ship the permanent Tempo
# (`tracing` + otelCollector.backendEndpoint). Every check below that is
# about the eval machinery or the golden "no backend" baseline renders with
# it switched off, so those checks keep testing what they were written for;
# the shipped render is checked on its own ("Committed default").
with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
    yaml.safe_dump({"otelCollector": {"backendEndpoint": "", "backendInsecure": False},
                    "tracing": {"enabled": False}}, fh)
    NO_TRACING = pathlib.Path(fh.name)

default_docs = helm_template(DEFAULT_VALUES, NO_TRACING, EVAL_OFF)
default_cfg = collector_config(default_docs)
default_rendered = yaml.safe_dump(default_cfg, sort_keys=False, default_flow_style=False, width=100)

if "--write-golden" in sys.argv:
    header = GOLDEN.read_text().split("receivers:")[0] if GOLDEN.exists() else ""
    GOLDEN.write_text(header + default_rendered)
    print(f"wrote {GOLDEN}")
    sys.exit(0)

golden_body = GOLDEN.read_text()
# Strip the leading `#`-comment header before comparing -- only the config
# itself is the golden contract; the regeneration instructions above it are
# free to be edited without failing this check.
golden_cfg_text = "\n".join(
    line for line in golden_body.splitlines() if not line.startswith("#")
).lstrip("\n") + "\n"

check(
    golden_cfg_text == default_rendered,
    f"default render no longer matches {GOLDEN} -- regenerate with: {REGEN_COMMAND}",
)
check(
    list(default_cfg["exporters"].keys()) == ["debug"],
    f"default exporters should be exactly ['debug'], got {list(default_cfg['exporters'].keys())}",
)
check(
    default_cfg["service"]["pipelines"]["traces"]["exporters"] == ["debug"],
    "default traces pipeline exporters should be exactly ['debug'], got "
    f"{default_cfg['service']['pipelines']['traces']['exporters']}",
)

# --- T2: fan-out render ------------------------------------------------------

fanout_docs = helm_template(DEFAULT_VALUES, NO_TRACING, EXAMPLE_OVERLAY)
fanout_cfg = collector_config(fanout_docs)
exporters = fanout_cfg["exporters"]
pipeline_exporters = fanout_cfg["service"]["pipelines"]["traces"]["exporters"]

otlp_keys = sorted(k for k in exporters if k.startswith("otlp/") and k != "otlp/backend")
check(len(otlp_keys) == 2, f"expected exactly two otlp/<name> exporters, got {otlp_keys}")
check("debug" in exporters, "debug exporter missing from fan-out render")
for key in otlp_keys:
    check(key in pipeline_exporters, f"{key} not listed in traces pipeline exporters")
    check("sending_queue" in exporters[key], f"{key} missing its own sending_queue")
    check("retry_on_failure" in exporters[key], f"{key} missing its own retry_on_failure")

candidate_b = exporters.get("otlp/candidate-b", {})
headers = candidate_b.get("headers", {})
check(
    headers.get("authorization", "").startswith("${env:"),
    f"candidate-b headers should be an ${{env:...}} expansion, got {headers.get('authorization')!r}",
)
check(
    candidate_b.get("sending_queue", {}).get("num_consumers") == 8,
    "candidate-b numConsumers override did not render",
)
check(
    candidate_b.get("sending_queue", {}).get("queue_size") == 10000,
    "candidate-b queueSize override did not render",
)
candidate_a = exporters.get("otlp/candidate-a", {})
check(
    candidate_a.get("sending_queue", {}).get("num_consumers") == 4,
    "candidate-a should fall back to the default numConsumers (4)",
)
check(
    candidate_a.get("sending_queue", {}).get("queue_size") == 5000,
    "candidate-a should fall back to the default queueSize (5000)",
)

# Legacy-scalar regression: backendEndpoint alone, and both set together.
with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
    yaml.safe_dump({"otelCollector": {"backendEndpoint": "otlp.example.com:4317"}}, fh)
    legacy_only = pathlib.Path(fh.name)
legacy_docs = helm_template(DEFAULT_VALUES, NO_TRACING, EVAL_OFF, legacy_only)
legacy_cfg = collector_config(legacy_docs)
check(
    "otlp/backend" in legacy_cfg["exporters"] and list(legacy_cfg["exporters"].keys()) == ["debug", "otlp/backend"],
    f"backendEndpoint alone should render exactly [debug, otlp/backend], got {list(legacy_cfg['exporters'].keys())}",
)

with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
    yaml.safe_dump({
        "otelCollector": {
            "backendEndpoint": "otlp.example.com:4317",
            "backends": [{"name": "candidate-a", "endpoint": "candidate-a:4317"}],
        }
    }, fh)
    both_set = pathlib.Path(fh.name)
both_docs = helm_template(DEFAULT_VALUES, NO_TRACING, EVAL_OFF, both_set)
both_cfg = collector_config(both_docs)
check(
    set(both_cfg["exporters"].keys()) == {"debug", "otlp/backend", "otlp/candidate-a"},
    f"both keys set should render both exporters, got {sorted(both_cfg['exporters'].keys())}",
)

# --- T5: eval-manifest render ------------------------------------------------

default_ns = find(default_docs, "Namespace", name="observability-eval")
default_apps = [
    a for a in find(default_docs, "Application")
    if a.get("spec", {}).get("destination", {}).get("namespace") == "observability-eval"
]
check(not default_ns, "default render must not emit the observability-eval Namespace")
check(not default_apps, "default render must not emit any Application into observability-eval")
check(
    not find(default_docs, "ConfigMap", name="tempo-eval-grafana-datasource"),
    "eval-off render must not emit the Tempo (eval) Grafana datasource",
)

eval_ns = find(fanout_docs, "Namespace", name="observability-eval")
check(len(eval_ns) == 1, f"expected exactly one observability-eval Namespace, got {len(eval_ns)}")
if eval_ns:
    ns = eval_ns[0]
    check(
        ns.get("metadata", {}).get("labels", {}).get("mctl.ai/purpose") == "issue-903-spike",
        "observability-eval Namespace missing mctl.ai/purpose label",
    )
    check(
        "mctl.ai/teardown-after" in ns.get("metadata", {}).get("annotations", {}),
        "observability-eval Namespace missing mctl.ai/teardown-after annotation",
    )

deny_all_policies = find(fanout_docs, "NetworkPolicy", name="default-deny-all")
eval_deny_all = [
    p for p in deny_all_policies
    if p.get("spec", {}).get("podSelector") == {} and p["metadata"]["namespace"] == "observability-eval"
]
check(len(eval_deny_all) == 1, "expected one podSelector:{} default-deny-all policy in observability-eval")
monitoring_deny_all = [
    p for p in deny_all_policies
    if p.get("spec", {}).get("podSelector") == {} and p["metadata"]["namespace"] == "monitoring"
]
check(not monitoring_deny_all, "a podSelector:{} policy must never be rendered into monitoring")

eval_apps = [
    a for a in find(fanout_docs, "Application")
    if a.get("spec", {}).get("destination", {}).get("namespace") == "observability-eval"
]
check(len(eval_apps) == 2, f"expected two candidate Applications, got {len(eval_apps)}")
for app in eval_apps:
    sync = app["spec"]["syncPolicy"]["automated"]
    check(sync.get("prune") is True, f"{app['metadata']['name']} must set automated.prune: true")
    check("selfHeal" not in sync, f"{app['metadata']['name']} must not set selfHeal")
    if "sources" in app["spec"]:
        check(len(app["spec"]["sources"]) == 2, f"{app['metadata']['name']} with manifestsPath should have two sources")
    else:
        check("source" in app["spec"], f"{app['metadata']['name']} without manifestsPath should render a single source")
    rev = (app["spec"].get("source") or app["spec"]["sources"][0]).get("targetRevision")
    check(isinstance(rev, str) and rev, f"{app['metadata']['name']} targetRevision must be a concrete string, got {rev!r}")

# --- Quota and limits (issue #1355) -----------------------------------------

default_quota = find(default_docs, "ResourceQuota", name="observability-eval-quota")
default_limitrange = find(default_docs, "LimitRange", name="observability-eval-limits")
check(not default_quota, "default render must not emit the observability-eval-quota ResourceQuota")
check(not default_limitrange, "default render must not emit the observability-eval-limits LimitRange")

eval_quota = find(fanout_docs, "ResourceQuota", name="observability-eval-quota", namespace="observability-eval")
check(len(eval_quota) == 1, f"expected exactly one observability-eval-quota ResourceQuota, got {len(eval_quota)}")
if eval_quota:
    hard = eval_quota[0].get("spec", {}).get("hard", {})
    # The two storage caps, asserted literally: a later values edit that
    # widens either one must fail this check, not just "the quota rendered
    # something". #1280 pins both to zero -- the Tempo candidate keeps its WAL
    # on an emptyDir and its blocks in object storage, and a PVC here would
    # be a paid cloud volume.
    check(
        hard.get("persistentvolumeclaims") == "0",
        f"observability-eval-quota must cap persistentvolumeclaims at \"0\", got {hard.get('persistentvolumeclaims')!r}",
    )
    check(
        hard.get("requests.storage") == "0",
        f"observability-eval-quota must cap requests.storage at \"0\", got {hard.get('requests.storage')!r}",
    )

eval_limitrange = find(fanout_docs, "LimitRange", name="observability-eval-limits", namespace="observability-eval")
check(len(eval_limitrange) == 1, f"expected exactly one observability-eval-limits LimitRange, got {len(eval_limitrange)}")
if eval_limitrange:
    limits = eval_limitrange[0].get("spec", {}).get("limits", [])
    container_limits = [l for l in limits if l.get("type") == "Container"]
    check(len(container_limits) == 1, "observability-eval-limits must have exactly one type: Container entry")
    if container_limits:
        entry = container_limits[0]
        for field in ("default", "defaultRequest", "max"):
            check(field in entry, f"observability-eval-limits Container entry missing {field!r}")

# Sanity check that the two literal assertions above are actually pinned to
# the values input, not a hardcoded coincidence: a values overlay that
# widens persistentvolumeclaims/requests.storage must change the render, so
# a PR that widens either mandated cap in bootstrap/values.yaml is exactly
# what this test catches.
with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
    yaml.safe_dump({
        "otelCollector": {
            "eval": {
                "enabled": True,
                "teardownAfter": "2026-10-31",
                "quota": {"persistentvolumeclaims": "10", "requests.storage": "400Gi"},
            }
        }
    }, fh)
    widened_quota = pathlib.Path(fh.name)
widened_docs = helm_template(DEFAULT_VALUES, NO_TRACING, widened_quota)
widened_quota_obj = find(widened_docs, "ResourceQuota", name="observability-eval-quota")
if widened_quota_obj:
    hard = widened_quota_obj[0].get("spec", {}).get("hard", {})
    check(
        hard.get("persistentvolumeclaims") == "10" and hard.get("requests.storage") == "400Gi",
        "sanity check: a values override of the quota caps should be reflected verbatim in the render "
        "(if this fails, the literal assertions above are not actually pinned to the values input)",
    )

# --- Per-candidate enablement (issue #1355) ---------------------------------

CANDIDATE_TEMPLATE = {
    "repoURL": "https://charts.example.com/cand",
    "chart": "cand",
    "targetRevision": "1.0.0",
}


def _eval_values(eval_enabled, candidates):
    return {"otelCollector": {"eval": {"enabled": eval_enabled, "teardownAfter": "2026-10-31", "candidates": candidates}}}


def _write_values(doc):
    fh = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
    yaml.safe_dump(doc, fh)
    fh.close()
    return pathlib.Path(fh.name)


def _eval_apps(docs):
    return [
        a for a in find(docs, "Application")
        if a.get("spec", {}).get("destination", {}).get("namespace") == "observability-eval"
    ]


all_disabled = _write_values(_eval_values(True, [
    {"name": "cand-a", "enabled": False, **CANDIDATE_TEMPLATE},
    {"name": "cand-b", "enabled": False, **CANDIDATE_TEMPLATE},
]))
all_disabled_docs = helm_template(DEFAULT_VALUES, NO_TRACING, all_disabled)
check(
    len(_eval_apps(all_disabled_docs)) == 0,
    "eval.enabled=true with every candidate disabled must render zero Applications into observability-eval",
)

one_enabled = _write_values(_eval_values(True, [
    {"name": "cand-a", "enabled": True, **CANDIDATE_TEMPLATE},
    {"name": "cand-b", "enabled": False, **CANDIDATE_TEMPLATE},
]))
one_enabled_docs = helm_template(DEFAULT_VALUES, NO_TRACING, one_enabled)
one_enabled_apps = _eval_apps(one_enabled_docs)
check(
    len(one_enabled_apps) == 1,
    f"exactly one candidate enabled must render exactly one Application, got {len(one_enabled_apps)}",
)
if one_enabled_apps:
    check(
        one_enabled_apps[0]["metadata"]["name"] == "otel-eval-cand-a",
        f"the enabled candidate's Application should be otel-eval-cand-a, got {one_enabled_apps[0]['metadata']['name']}",
    )

candidate_on_eval_off = _write_values(_eval_values(False, [
    {"name": "cand-a", "enabled": True, **CANDIDATE_TEMPLATE},
]))
candidate_on_eval_off_docs = helm_template(DEFAULT_VALUES, NO_TRACING, candidate_on_eval_off)
check(
    len(_eval_apps(candidate_on_eval_off_docs)) == 0,
    "a candidate flag true while eval.enabled is false must render nothing -- the namespace guard dominates",
)
check(
    not find(candidate_on_eval_off_docs, "Namespace", name="observability-eval"),
    "a candidate flag true while eval.enabled is false must not render the observability-eval Namespace either",
)

# --- Fan-out derived from candidates (issue #1355) ---------------------------

one_enabled_with_endpoint = _write_values(_eval_values(True, [
    {"name": "cand-a", "enabled": True, "otlpEndpoint": "cand-a.observability-eval.svc.cluster.local:4317", "insecure": True, **CANDIDATE_TEMPLATE},
    {"name": "cand-b", "enabled": False, "otlpEndpoint": "cand-b.observability-eval.svc.cluster.local:4317", **CANDIDATE_TEMPLATE},
]))
fanout_one_docs = helm_template(DEFAULT_VALUES, NO_TRACING, one_enabled_with_endpoint)
fanout_one_cfg = collector_config(fanout_one_docs)
eval_exporter_keys = [k for k in fanout_one_cfg["exporters"] if k.startswith("otlp/eval-")]
check(eval_exporter_keys == ["otlp/eval-cand-a"], f"expected exactly one otlp/eval-<name> exporter, got {eval_exporter_keys}")
check(
    fanout_one_cfg["service"]["pipelines"]["traces"]["exporters"] == ["debug", "otlp/eval-cand-a"],
    f"traces pipeline exporters should be exactly [debug, otlp/eval-cand-a], got {fanout_one_cfg['service']['pipelines']['traces']['exporters']}",
)
check(
    "sending_queue" in fanout_one_cfg["exporters"]["otlp/eval-cand-a"],
    "otlp/eval-cand-a missing its own sending_queue",
)
check(
    "retry_on_failure" in fanout_one_cfg["exporters"]["otlp/eval-cand-a"],
    "otlp/eval-cand-a missing its own retry_on_failure",
)

# Structural diff: with one candidate enabled, receivers and the ordered
# processor list of the traces pipeline must be byte-equal to the default
# render -- the ONLY difference is the appended exporter.
check(
    fanout_one_cfg["service"]["pipelines"]["traces"]["receivers"] == default_cfg["service"]["pipelines"]["traces"]["receivers"],
    "enabling a candidate must not change the traces pipeline's receivers",
)
check(
    fanout_one_cfg["service"]["pipelines"]["traces"]["processors"] == default_cfg["service"]["pipelines"]["traces"]["processors"],
    "enabling a candidate must not change the traces pipeline's ordered processor list",
)

# All eval candidate flags off (but present, with an otlpEndpoint) must
# render no otlp/eval-* exporter at all and leave the pipeline exactly
# ["debug"] -- same invariant T1 proves for an empty candidates list, proved
# again here for a non-empty-but-disabled list.
all_off_with_endpoint = _write_values(_eval_values(True, [
    {"name": "cand-a", "enabled": False, "otlpEndpoint": "cand-a.observability-eval.svc.cluster.local:4317", **CANDIDATE_TEMPLATE},
]))
all_off_docs = helm_template(DEFAULT_VALUES, NO_TRACING, all_off_with_endpoint)
all_off_cfg = collector_config(all_off_docs)
check(
    not [k for k in all_off_cfg["exporters"] if k.startswith("otlp/eval-")],
    "every candidate disabled must render no otlp/eval-* exporter even with eval.enabled=true",
)
check(
    all_off_cfg["service"]["pipelines"]["traces"]["exporters"] == ["debug"],
    "every candidate disabled must leave the traces pipeline exporters exactly ['debug']",
)


def valid_eval_headers(headers):
    """Every header value must be an ${env:...} expansion, never a literal --
    the same rule test_otel_collector_backends_render.py already enforces
    for otelCollector.backends[].headers (see candidate_b above)."""
    if not headers:
        return True
    return all(str(v).startswith("${env:") for v in headers.values())


# Prove the validator actually distinguishes the two cases before trusting
# it against the real committed candidates below.
assert valid_eval_headers(None) is True
assert valid_eval_headers({"authorization": "${env:CANDIDATE_AUTH_HEADER}"}) is True
assert valid_eval_headers({"authorization": "hardcoded-secret-value"}) is False

# A literal (non-${env:) header value on an eval candidate must fail this
# render test -- rendered here to prove the assertion actually fires, not
# folded into `failures` (which would fail the whole suite).
literal_header_candidate = _write_values(_eval_values(True, [
    {
        "name": "cand-a",
        "enabled": True,
        "otlpEndpoint": "cand-a.observability-eval.svc.cluster.local:4317",
        "headers": {"authorization": "not-an-env-expansion"},
        **CANDIDATE_TEMPLATE,
    },
]))
literal_header_docs = helm_template(DEFAULT_VALUES, NO_TRACING, literal_header_candidate)
literal_header_cfg = collector_config(literal_header_docs)
literal_headers = literal_header_cfg["exporters"].get("otlp/eval-cand-a", {}).get("headers", {})
check(
    not valid_eval_headers(literal_headers),
    "sanity check: a literal header value fixture should be rejected by valid_eval_headers "
    "(if this fails, the negative-case fixture above stopped exercising the literal-value path)",
)

# Every real, committed eval candidate must satisfy the same rule.
committed_candidates = yaml.safe_load(DEFAULT_VALUES.read_text())["otelCollector"]["eval"]["candidates"]
for candidate in committed_candidates:
    check(
        valid_eval_headers(candidate.get("headers")),
        f"committed candidate {candidate.get('name')!r} has a header value that is not an ${{env:...}} expansion",
    )

# --- Committed tempo candidate actually renders (#1355, #1280) ---------------
# Every check above only exercises fabricated candidates (cand-a, cand-b,
# CANDIDATE_TEMPLATE). The one candidate this repo actually ships -- tempo,
# committed in bootstrap/values.yaml -- must be rendered through `helm
# template` for real, and its pins asserted literally: the community
# monolithic chart, 1 replica, 14-day retention, WAL on a size-capped
# emptyDir, object-storage settings that are ${...} placeholders filled from
# the tempo-r2 Secret at runtime (never a literal endpoint or bucket), and
# no chart-rendered ServiceMonitor (the VMServiceScrape in its manifestsPath
# is the one scrape).

tempo_candidate = next(c for c in committed_candidates if c.get("name") == "tempo")
tempo_enabled = dict(tempo_candidate, enabled=True)

tempo_values = _write_values(_eval_values(True, [tempo_enabled]))
tempo_docs = helm_template(DEFAULT_VALUES, NO_TRACING, tempo_values)
tempo_apps = _eval_apps(tempo_docs)
check(len(tempo_apps) == 1, f"expected exactly one tempo Application, got {len(tempo_apps)}")
if tempo_apps:
    tempo_app = tempo_apps[0]
    check(
        tempo_app["metadata"]["name"] == "otel-eval-tempo",
        f"the tempo candidate's Application should be otel-eval-tempo, got {tempo_app['metadata']['name']}",
    )
    sources = tempo_app["spec"].get("sources") or []
    check(
        len(sources) == 2 and "source" not in tempo_app["spec"],
        "otel-eval-tempo has a manifestsPath, so it should render exactly two sources, "
        f"got {sorted(tempo_app['spec'])!r} with {len(sources)} sources",
    )
    source = sources[0] if sources else {}
    check(
        source.get("repoURL") == "https://grafana-community.github.io/helm-charts",
        f"tempo chart repoURL should be the grafana-community repo, got {source.get('repoURL')!r}",
    )
    check(source.get("chart") == "tempo", f"tempo chart should be 'tempo' (monolithic), got {source.get('chart')!r}")
    check(source.get("targetRevision") == "2.4.0", f"tempo chart should be pinned to 2.4.0, got {source.get('targetRevision')!r}")
    if len(sources) == 2:
        check(
            sources[1].get("path") == tempo_candidate.get("manifestsPath"),
            f"tempo's second source should be its manifestsPath, got {sources[1].get('path')!r}",
        )
    vo = source.get("helm", {}).get("valuesObject", {})
    t = vo.get("tempo", {})
    check(vo.get("replicas") == 1, f"tempo replicas should be 1, got {vo.get('replicas')!r}")
    check(t.get("retention") == "336h", f"tempo retention should be 336h (14 days), got {t.get('retention')!r}")
    check(t.get("memBallastSizeMbs") == 0, f"tempo memBallastSizeMbs should be 0 (GOMEMLIMIT governs), got {t.get('memBallastSizeMbs')!r}")
    check(t.get("reportingEnabled") is False, "tempo usage reporting should be disabled")
    env = {e.get("name"): e.get("value") for e in t.get("extraEnv", [])}
    check(env.get("GOMEMLIMIT") == "800MiB", f"tempo GOMEMLIMIT should be 800MiB, got {env.get('GOMEMLIMIT')!r}")
    check(
        t.get("resources", {}).get("limits", {}).get("memory") == "1Gi",
        f"tempo memory limit should be 1Gi, got {t.get('resources', {}).get('limits', {}).get('memory')!r}",
    )
    check(
        t.get("extraArgs", {}).get("config.expand-env") == "true",
        "tempo must run with -config.expand-env=true, or the ${...} storage placeholders are used verbatim",
    )
    check(
        [e.get("secretRef", {}).get("name") for e in t.get("extraEnvFrom", [])] == ["tempo-r2"],
        "tempo must take its object-storage settings from the tempo-r2 Secret via envFrom",
    )
    check(vo.get("persistence", {}).get("enabled") is False, "tempo persistence must be disabled (quota allows no PVC)")
    wal_vols = [v for v in vo.get("extraVolumes", []) if "emptyDir" in v]
    check(
        len(wal_vols) == 1 and wal_vols[0]["emptyDir"].get("sizeLimit") == "2Gi",
        f"tempo WAL should be one emptyDir with sizeLimit 2Gi, got {wal_vols!r}",
    )
    check(vo.get("serviceMonitor", {}).get("enabled") is False, "the chart's ServiceMonitor must stay disabled")
    s3 = t.get("storage", {}).get("trace", {}).get("s3", {})
    check(t.get("storage", {}).get("trace", {}).get("backend") == "s3", "tempo trace backend should be s3")
    for key, var in (
        ("bucket", "TEMPO_S3_BUCKET"),
        ("endpoint", "TEMPO_S3_ENDPOINT"),
        ("access_key", "TEMPO_S3_ACCESS_KEY"),
        ("secret_key", "TEMPO_S3_SECRET_KEY"),
    ):
        check(
            s3.get(key) == "${" + var + "}",
            f"tempo storage.trace.s3.{key} must be the ${{{var}}} placeholder, never a literal, got {s3.get(key)!r}",
        )
    check(s3.get("insecure") in (None, False), "tempo must reach object storage over TLS (s3.insecure unset/false)")

# A manifestsPath directory becomes a second ArgoCD source synced as raw
# Kubernetes manifests (no Chart.yaml), so every YAML document in it must be a
# resource. ArgoCD's repo-server skips a non-resource file there in silence
# (configuration that looks in force but is not), and hard-fails manifest
# generation if the file's bytes contain apiVersion:, kind: and metadata:
# anywhere, comments included. Either way it only surfaces once the candidate
# is enabled -- exactly the case no default render can catch.
for cand in committed_candidates:
    mpath = cand.get("manifestsPath")
    if not mpath:
        continue
    mdir = ROOT / mpath
    check(mdir.is_dir(), f"candidate {cand.get('name')!r} manifestsPath {mpath} does not exist")
    for f in sorted(mdir.rglob("*.y*ml")) if mdir.is_dir() else []:
        for doc in yaml.safe_load_all(f.read_text()):
            if doc is None:
                continue
            check(
                isinstance(doc, dict) and "apiVersion" in doc and "kind" in doc,
                f"{f.relative_to(ROOT)} is under candidate {cand.get('name')!r}'s manifestsPath "
                "but is not a Kubernetes resource (no apiVersion/kind); ArgoCD would fail to sync it",
            )

tempo_fanout_cfg = collector_config(tempo_docs)
tempo_pipeline_exporters = tempo_fanout_cfg["service"]["pipelines"]["traces"]["exporters"]
check(
    "otlp/eval-tempo" in tempo_pipeline_exporters,
    f"otlp/eval-tempo missing from traces pipeline exporters, got {tempo_pipeline_exporters}",
)

def _loki_ds_raw(docs):
    cms = find(docs, "ConfigMap", name="loki-grafana-datasource", namespace="monitoring")
    return yaml.safe_load(next(iter(cms[0]["data"].values())))["datasources"][0] if cms else {}


# --- Committed default: sandbox closed, permanent Tempo on -------------------
# The soak closed on 2026-10-22 (#2073) and the verdict adopted Tempo as a
# separate deployment in `tracing` (docs/plans/tempo-adoption.md). Nothing
# from the bake-off may render; the permanent Tempo must render whole and
# self-consistent: the collector exports to the Service the Application
# deploys, Grafana reads the same Service, and Loki links to that datasource.

shipped_docs = helm_template(DEFAULT_VALUES)
shipped_cfg = collector_config(shipped_docs)
check(
    not [e for e in shipped_cfg["exporters"] if e.startswith("otlp/eval-")],
    f"committed default still renders an eval exporter: {list(shipped_cfg['exporters'])}",
)
check(not find(shipped_docs, "ConfigMap", name="tempo-eval-grafana-datasource"),
      "committed default still renders the Tempo (eval) datasource")
check(not find(shipped_docs, "Namespace", name="observability-eval"),
      "committed default still renders the observability-eval Namespace")
check(not _eval_apps(shipped_docs), "committed default still renders an observability-eval candidate Application")

TEMPO_OTLP = "tempo.tracing.svc.cluster.local:4317"
check(
    shipped_cfg["service"]["pipelines"]["traces"]["exporters"] == ["debug", "otlp/backend"],
    f"committed traces pipeline should be [debug, otlp/backend], got {shipped_cfg['service']['pipelines']['traces']['exporters']}",
)
backend = shipped_cfg["exporters"].get("otlp/backend", {})
check(backend.get("endpoint") == TEMPO_OTLP, f"otlp/backend should target {TEMPO_OTLP}, got {backend.get('endpoint')!r}")
check(backend.get("tls") == {"insecure": True},
      f"otlp/backend to Tempo's plaintext receiver needs tls.insecure, got {backend.get('tls')!r}")
check(
    shipped_cfg["receivers"] == default_cfg["receivers"] and shipped_cfg["processors"] == default_cfg["processors"]
    and {k: v for k, v in shipped_cfg["exporters"].items() if k != "otlp/backend"} == default_cfg["exporters"],
    "adopting Tempo may add otlp/backend and nothing else to the collector config",
)

# backendInsecure off renders no tls block: the key is opt-in, not a default.
tls_off_docs = helm_template(DEFAULT_VALUES, _write_values({"otelCollector": {"backendInsecure": False}}))
check("tls" not in collector_config(tls_off_docs)["exporters"].get("otlp/backend", {}),
      "backendInsecure: false must not render a tls block on otlp/backend")

ns = find(shipped_docs, "Namespace", name="tracing")
check(len(ns) == 1, f"committed default should render the tracing Namespace once, got {len(ns)}")
# root-app renders nothing namespaced inside `tracing` (gitops#1925 deadlock):
# only the Namespace itself, everything else comes from the Application.
in_tracing = [(d["kind"], d["metadata"]["name"]) for d in shipped_docs
              if d and d.get("metadata", {}).get("namespace") == "tracing"]
check(not in_tracing, f"root-app must not render namespaced resources into tracing, got {in_tracing}")

apps = find(shipped_docs, "Application", name="tracing-tempo", namespace="argocd")
check(len(apps) == 1, f"expected one tracing-tempo Application, got {len(apps)}")
tempo_values = {}
if apps:
    spec = apps[0]["spec"]
    check(spec["destination"]["namespace"] == "tracing", f"tracing-tempo deploys to {spec['destination']['namespace']!r}")
    check(spec["project"] == "default", "tracing-tempo should run in project default")
    auto = spec.get("syncPolicy", {}).get("automated", {})
    check(auto.get("prune") is True and auto.get("selfHeal") is True,
          f"the permanent Tempo is reconciled (prune + selfHeal), got {auto!r}")
    chart_src, path_src = spec["sources"]
    check((chart_src["chart"], chart_src["targetRevision"]) == ("tempo", "2.4.0"),
          f"tracing-tempo must pin the measured chart tempo 2.4.0, got {chart_src.get('chart')!r} {chart_src.get('targetRevision')!r}")
    tempo_values = chart_src["helm"]["valuesObject"]
    manifests_dir = ROOT / path_src["path"]
    check(manifests_dir.is_dir(), f"tracing-tempo manifestsPath {path_src['path']} does not exist")
    manifest_docs = [d for f in sorted(manifests_dir.glob("*.yaml")) for d in yaml.safe_load_all(f.read_text()) if d]
    check(all(d["metadata"].get("namespace") == "tracing" for d in manifest_docs),
          "every tracing/tempo manifest must be namespaced to tracing")
    deny = [d for d in manifest_docs if d["kind"] == "NetworkPolicy" and d["metadata"]["name"] == "default-deny-all"]
    check(len(deny) == 1 and deny[0]["spec"]["podSelector"] == {}
          and set(deny[0]["spec"]["policyTypes"]) == {"Ingress", "Egress"},
          "tracing needs its namespace-wide default-deny-all NetworkPolicy")
    quota = [d for d in manifest_docs if d["kind"] == "ResourceQuota"]
    check(len(quota) == 1 and quota[0]["spec"]["hard"].get("persistentvolumeclaims") == "0"
          and quota[0]["spec"]["hard"].get("requests.storage") == "0",
          "tracing's ResourceQuota must refuse PVCs (billed volumes; the WAL is an emptyDir)")
    def _wave(d):
        return int((d["metadata"].get("annotations") or {}).get("argocd.argoproj.io/sync-wave", "0"))
    check(all(_wave(d) < 0 for d in manifest_docs if d["kind"] in ("NetworkPolicy", "ResourceQuota", "LimitRange", "ExternalSecret")),
          "policies, quota and the R2 ExternalSecret must sync before the StatefulSet (negative waves)")

t = tempo_values.get("tempo", {})
check(tempo_values.get("persistence", {}).get("enabled") is False, "the permanent Tempo must not request a PVC")
check(t.get("retention") == "336h", f"retention should be 336h, got {t.get('retention')!r}")
check(t.get("resources", {}).get("limits") == {"cpu": "2", "memory": "2Gi"},
      f"Tempo limits should be 2 CPU / 2Gi, got {t.get('resources', {}).get('limits')!r}")
check({e["name"]: e["value"] for e in t.get("extraEnv", [])}.get("GOMEMLIMIT") == "1600MiB",
      "GOMEMLIMIT should be 1600MiB under the 2Gi limit")
check(t.get("querier", {}).get("max_concurrent_queries") == 4, "querier max_concurrent_queries should be bounded to 4")
check(t.get("queryFrontend", {}).get("api_timeout") == "1m", "query-frontend api_timeout must bound every read (default is none)")
check(t.get("queryFrontend", {}).get("max_outstanding_per_tenant") == 100,
      "query-frontend max_outstanding_per_tenant should be bounded to 100")
check(t.get("storage", {}).get("trace", {}).get("backend") == "s3", "Tempo blocks belong in R2 (s3 backend)")
check(tempo_values.get("fullnameOverride") == "tempo", "the Service name must not depend on the release name")

project = find(shipped_docs, "AppProject", name="default")
if project:
    dests = {d["namespace"] for d in project[0]["spec"]["destinations"]}
    check("tracing" in dests, "project default must permit the tracing namespace")
    check("observability-eval" not in dests, "project default must not keep the closed sandbox's namespace")
    check(chart_src["repoURL"] in project[0]["spec"]["sourceRepos"] if apps else False,
          "project default must permit the Tempo chart repository")

perm_ds = find(shipped_docs, "ConfigMap", name="tempo-grafana-datasource", namespace="monitoring")
check(len(perm_ds) == 1, f"expected one Tempo datasource ConfigMap, got {len(perm_ds)}")
if perm_ds:
    prov = yaml.safe_load(next(iter(perm_ds[0]["data"].values())))
    ds = prov["datasources"][0]
    check((ds.get("name"), ds.get("uid"), ds.get("type")) == ("Tempo", "tempo", "tempo"),
          f"unexpected permanent datasource identity: {ds.get('name')!r} {ds.get('uid')!r} {ds.get('type')!r}")
    check(ds.get("url", "").split("://", 1)[-1].rsplit(":", 1)[0] == TEMPO_OTLP.rsplit(":", 1)[0],
          f"Grafana must read the Service the collector writes to, got {ds.get('url')!r}")
    check({"name": "Tempo (eval)", "orgId": 1} in prov.get("deleteDatasources", []),
          "the provisioning file must delete the leftover Tempo (eval) datasource (the API refuses read-only ones)")
    check(ds.get("jsonData", {}).get("tracesToLogsV2", {}).get("datasourceUid") == "P8E80F9AEF21F6940",
          "Tempo -> Loki links must point at the Loki uid")
shipped_derived = _loki_ds_raw(shipped_docs).get("jsonData", {}).get("derivedFields", [])
check([(f.get("name"), f.get("datasourceUid")) for f in shipped_derived] == [("trace_id", "tempo")],
      f"Loki's trace_id link must point at the permanent Tempo (uid tempo), got {shipped_derived!r}")

# --- Tempo round as it ran (#1280) -------------------------------------------
# The committed tempo candidate rendered with the sandbox open, as it was
# during the soak. Relative to the eval-off baseline the collector gains
# exactly one exporter and nothing else; the Grafana datasource renders and
# points at the same Service the collector exports to.

committed_docs = helm_template(
    DEFAULT_VALUES, NO_TRACING, _write_values(_eval_values(True, [dict(tempo_candidate, enabled=True)]))
)
committed_cfg = collector_config(committed_docs)
committed_traces = committed_cfg["service"]["pipelines"]["traces"]
check(
    list(committed_cfg["exporters"].keys()) == ["debug", "otlp/eval-tempo"],
    f"committed exporters should be exactly [debug, otlp/eval-tempo], got {list(committed_cfg['exporters'].keys())}",
)
check(
    committed_traces["exporters"] == ["debug", "otlp/eval-tempo"],
    f"committed traces pipeline exporters should be [debug, otlp/eval-tempo], got {committed_traces['exporters']}",
)
check(
    committed_traces["receivers"] == default_cfg["service"]["pipelines"]["traces"]["receivers"]
    and committed_traces["processors"] == default_cfg["service"]["pipelines"]["traces"]["processors"],
    "the committed default must not change the traces pipeline's receivers or processors",
)
check(
    committed_cfg["receivers"] == default_cfg["receivers"] and committed_cfg["processors"] == default_cfg["processors"],
    "the committed default must not change the collector's receivers or processors blocks",
)
check(
    {k: v for k, v in committed_cfg["service"]["pipelines"].items() if k != "traces"}
    == {k: v for k, v in default_cfg["service"]["pipelines"].items() if k != "traces"},
    "the committed default must not change any non-traces pipeline",
)

committed_ds = find(committed_docs, "ConfigMap", name="tempo-eval-grafana-datasource", namespace="monitoring")
check(len(committed_ds) == 1, f"committed default should emit one Tempo (eval) datasource, got {len(committed_ds)}")
if committed_ds:
    ds_doc = yaml.safe_load(next(iter(committed_ds[0]["data"].values())))
    ds = ds_doc["datasources"][0]
    check(committed_ds[0]["metadata"]["labels"].get("grafana_datasource") == "1", "datasource ConfigMap needs grafana_datasource: \"1\"")
    check(ds.get("type") == "tempo" and ds.get("uid") == "tempo-eval", f"unexpected datasource type/uid: {ds!r}")
    ds_host = ds.get("url", "").split("://", 1)[-1].rsplit(":", 1)[0]
    otlp_host = tempo_candidate["otlpEndpoint"].rsplit(":", 1)[0]
    check(ds_host == otlp_host, f"datasource host {ds_host!r} should match the tempo otlpEndpoint host {otlp_host!r}")

# Loki <-> Tempo navigation (agent#97). The Loki datasource keeps its live uid
# (Grafana cannot change a provisioned uid in place), gains a trace_id derived
# field only while the tempo candidate is rendered, and the Tempo datasource's
# trace-to-logs link points back at that same uid.
LOKI_UID = "P8E80F9AEF21F6940"


def _loki_ds(docs):
    cms = find(docs, "ConfigMap", name="loki-grafana-datasource", namespace="monitoring")
    check(len(cms) == 1, f"expected one Loki datasource ConfigMap, got {len(cms)}")
    if not cms:
        return {}
    return yaml.safe_load(next(iter(cms[0]["data"].values())))["datasources"][0]


loki_on = _loki_ds(committed_docs)
check(loki_on.get("uid") == LOKI_UID, f"Loki datasource uid must stay {LOKI_UID}, got {loki_on.get('uid')!r}")
derived = loki_on.get("jsonData", {}).get("derivedFields", [])
check(
    [(f.get("name"), f.get("datasourceUid")) for f in derived] == [("trace_id", "tempo-eval")],
    f"eval-on Loki datasource needs exactly one trace_id derived field to tempo-eval, got {derived!r}",
)
if derived:
    import re as _re
    m = _re.search(derived[0]["matcherRegex"], "INFO:x:msg trace_id=" + "ab" * 16 + " span_id=" + "cd" * 8)
    check(m is not None and m.group(1) == "ab" * 16, "trace_id matcherRegex must capture the 32-hex trace id")
    # "$$" is Grafana's provisioning escape: an unescaped ${...} is read as an
    # environment variable at load time and expands to nothing.
    check(derived[0].get("url") == "$${__value.raw}", f"derived field url must be $${{__value.raw}}, got {derived[0].get('url')!r}")

if committed_ds:
    t2l = yaml.safe_load(next(iter(committed_ds[0]["data"].values())))["datasources"][0].get("jsonData", {}).get("tracesToLogsV2", {})
    check(t2l.get("datasourceUid") == LOKI_UID, f"tracesToLogsV2 must point at the Loki uid, got {t2l!r}")
    check(
        {(t.get("key"), t.get("value")) for t in t2l.get("tags", [])}
        == {("k8s.namespace.name", "namespace"), ("k8s.pod.name", "pod")},
        f"tracesToLogsV2 must map the span's namespace and pod onto the promtail labels, got {t2l.get('tags')!r}",
    )
    check(t2l.get("query") == "{$${__tags}}", f"tracesToLogsV2 query must be the mapped-tags selector, got {t2l.get('query')!r}")

loki_off = _loki_ds(default_docs)
check(loki_off.get("uid") == LOKI_UID, "eval-off Loki datasource must keep the same uid")
check(
    not loki_off.get("jsonData", {}).get("derivedFields"),
    "eval-off Loki datasource must not link to a Tempo datasource that does not exist",
)

# Tempo disabled with the sandbox open: no datasource pointing at nothing.
tempo_off = _write_values(_eval_values(True, [dict(tempo_candidate, enabled=False)]))
tempo_off_docs = helm_template(DEFAULT_VALUES, NO_TRACING, tempo_off)
check(
    not find(tempo_off_docs, "ConfigMap", name="tempo-eval-grafana-datasource"),
    "a disabled tempo candidate must not emit the Tempo (eval) datasource",
)
check(
    not _loki_ds(tempo_off_docs).get("jsonData", {}).get("derivedFields"),
    "a disabled tempo candidate must not leave a Loki derived field pointing at tempo-eval",
)

# mctl-api as a producer: it must export to the collector's in-cluster Service
# (never a public hostname) from a namespace the collector's NetworkPolicy
# admits; a miss drops every span with only a rate-limited warning in the pod.
api_apps = find(committed_docs, "Application", name="admins-mctl-api")
check(len(api_apps) == 1, f"expected one admins-mctl-api Application, got {len(api_apps)}")


def check_only_inline_values(app_doc, helm_keys):
    """This test reads helm.values, so nothing else may override it."""
    name = app_doc["metadata"]["name"]
    spec = app_doc["spec"]
    first, rest = spec["sources"][0], spec["sources"][1:]
    check(
        "source" not in spec
        and set(first["helm"]) == helm_keys
        and not any("helm" in source or "chart" in source for source in rest),
        f"{name}: only an inline helm.values may configure the chart (no valuesObject, valueFiles, "
        "parameters or second chart source) without a review of this guard",
    )


if api_apps:
    check_only_inline_values(api_apps[0], {"releaseName", "values"})
    api_values = yaml.safe_load(api_apps[0]["spec"]["sources"][0]["helm"]["values"])
    api_env = api_values["env"]
    # Merging syncs automatically, so export must not be switched on for an
    # image that would export caller data: 4.187.0 and older keep client
    # addresses and raw paths on spans and forward caller baggage. This also
    # rejects a later rollback below that line while export stays on.
    api_tag = str(api_values["image"]["tag"])
    # Other OTEL_ variables turn export on by themselves (TRACES_ENDPOINT),
    # redirect it, silence it or add caller ids, so only the one below is
    # allowed. Secrets mounted through envFrom are outside this check.
    otel_extra = sorted(k for k in api_env if k.startswith("OTEL_") and k != "OTEL_EXPORTER_OTLP_ENDPOINT")
    check(not otel_extra, f"mctl-api must not set other OTEL_ variables without a review of this guard: {otel_extra}")
    api_endpoint = api_env.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    # No endpoint means export is off, which is the documented rollback and
    # must stay mergeable. Everything below only applies while export is on.
    if api_endpoint:
        check(
            api_values["image"].get("repository") == "ghcr.io/mctlhq/mctl-api",
            "mctl-api must run its own image while export is on: the tag floor means nothing for another one",
        )
        check(
            re.fullmatch(r"\d+\.\d+\.\d+", api_tag) is not None
            and tuple(map(int, api_tag.split("."))) > (4, 187, 0),
            f"mctl-api {api_tag} must not export spans: bump image.tag to the release with the telemetry redaction first",
        )
        check(
            api_endpoint == "http://otel-collector.monitoring.svc.cluster.local:4318",
            f"mctl-api OTLP endpoint must be the collector Service, got {api_endpoint!r}",
        )
        netpol = yaml.safe_load(
            (ROOT / "platform-gitops/infra-components/observability/otel-collector/networkpolicy.yaml").read_text()
        )
        api_ns = api_apps[0]["spec"]["destination"]["namespace"]
        # Ingress is only half: an egress policy on the producer side, or a
        # proxy, would drop the spans as silently.
        producer_docs = list(committed_docs)
        for manifest in sorted((ROOT / "platform-gitops/infra-components/mctl-platform/mctl-api").glob("*.yaml")):
            producer_docs += list(yaml.safe_load_all(manifest.read_text()))
        egress_policies = [
            d["metadata"]["name"]
            for d in find(producer_docs, "NetworkPolicy", namespace=api_ns)
            if "Egress" in d["spec"].get("policyTypes", []) or "egress" in d["spec"]
        ]
        check(not egress_policies, f"egress policy in {api_ns} needs a review of this guard: {egress_policies}")
        proxies = sorted(k for k in api_env if k.upper() in ("HTTP_PROXY", "ALL_PROXY"))
        check(not proxies, f"a proxy for mctl-api needs a review of this guard: {proxies}")
        # The URL is only right while the collector still serves it.
        collector_apps = find(committed_docs, "Application", name="otel-collector")
        check(len(collector_apps) == 1, f"expected one otel-collector Application, got {len(collector_apps)}")
        for app_doc in collector_apps:
            check_only_inline_values(app_doc, {"values"})
            collector = yaml.safe_load(app_doc["spec"]["sources"][0]["helm"]["values"])
            config = collector.get("config", {})
            otlp = (config.get("receivers") or {}).get("otlp") or {}
            traces = (config.get("service", {}).get("pipelines") or {}).get("traces") or {}
            # Exact values, not presence: a loopback bind, a remapped port, a
            # disabled Service or a pipeline without otlp all drop every span.
            check(
                app_doc["spec"]["destination"]["namespace"] == "monitoring"
                and collector.get("fullnameOverride") == "otel-collector"
                and collector.get("service", {}).get("enabled", True) is True
                and collector.get("ports", {}).get("otlp-http") == {"enabled": True}
                and (otlp.get("protocols") or {}).get("http") == {"endpoint": "0.0.0.0:4318"}
                and "otlp" in traces.get("receivers", []),
                "the otel-collector Application no longer takes OTLP/HTTP traces at otel-collector.monitoring:4318",
            )
        # The rules mean nothing unless this policy still guards the collector.
        check(
            netpol["kind"] == "NetworkPolicy"
            and netpol["metadata"]["namespace"] == "monitoring"
            and "Ingress" in netpol["spec"]["policyTypes"]
            and netpol["spec"]["podSelector"]
            == {
                "matchLabels": {
                    "app.kubernetes.io/name": "opentelemetry-collector",
                    "app.kubernetes.io/instance": "otel-collector",
                }
            },
            "collector NetworkPolicy no longer selects the otel-collector pods in monitoring for ingress",
        )
        # Every selector term narrows a peer (labels, expressions, podSelector
        # are all ANDed), so only the exact whole-namespace form counts, and
        # only in a TCP 4318 rule. Anything else fails until it is reviewed.
        whole_namespace = {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": api_ns}}}
        admitted = any(
            whole_namespace in rule.get("from", [])
            and any(
                port.get("port") == 4318 and port.get("protocol", "TCP") == "TCP"
                for port in rule.get("ports", [])
            )
            for rule in netpol["spec"]["ingress"]
        )
        check(admitted, f"collector NetworkPolicy does not admit mctl-api's namespace {api_ns!r} on TCP 4318")

if failures:
    for f in failures:
        print(f"FAIL: {f}", file=sys.stderr)
    sys.exit(1)
print("otel-collector backends/eval render: default matches golden, fan-out and eval manifests correct")
