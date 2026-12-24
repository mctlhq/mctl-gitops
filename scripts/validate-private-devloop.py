"""Render S3 fixtures and real worker charts. No API client or cluster access."""

import argparse
import hashlib
import json
import re
import subprocess
from functools import cache
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE_SERVICE = "platform-gitops/helm-charts/base-service"
# Review the rendered command independently of a change to the chart's script.
PREPULL_VERIFY_SHA256 = "619432f674ae99d7ce388080ea446976c6b852ee077e8fb2c6ebcfa56c704c9b"
SCHEDULING = {"nodeSelector", "affinity", "tolerations"}
WORKER_POD_SECURITY = {
    "fsGroup": 1000,
    "runAsGroup": 1000,
    "runAsNonRoot": True,
    "runAsUser": 1000,
    "seccompProfile": {"type": "RuntimeDefault"},
}
WORKER_CONTAINER_SECURITY = {
    "allowPrivilegeEscalation": False,
    "capabilities": {"drop": ["ALL"]},
    "readOnlyRootFilesystem": True,
    "runAsNonRoot": True,
}
TEAM = "admins"
FIXTURE = "scripts/tests/fixtures/private-devloop"
RUNNER = "mctl-agents-private-runner"
EXECUTOR = "mctl-agents-private-executor"
TOKEN = {"audience": "mctl-api-agent-run", "expirationSeconds": 600, "path": "token"}
SCOPES = ("investigate", "implement")
WORKFLOW_UIDS = {
    "investigate": "11111111-1111-4111-8111-111111111111",
    "implement": "22222222-2222-4222-8222-222222222222",
}
# Operators must be able to disable telemetry, change rollout and tune
# resource limits without editing a credential check during an incident.
WORKER_ENV = {
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "OTEL_EXPORTER_OTLP_PROTOCOL",
    "OTEL_RESOURCE_ATTRIBUTES",
    "LIFECYCLE_ROLLOUT_MODE",
    "LOG_LEVEL",
    "MCTL_TRACE_ARGO_PARAM",
    "MCTL_TRACE_WORKFLOW_TYPES",
    "TEMPORAL_ADDRESS",
    "TEMPORAL_NAMESPACE",
}
WORKER_ROLES = {
    "mctl-agents-worker": (
        "control",
        {
            "EXECUTION_REQUEST_DISPATCHER",
            "GITHUB_TOKEN_FILE",
            "MALLOC_ARENA_MAX",
            "MCTL_POLICY_APPROVALS",
            "PYTHONDONTWRITEBYTECODE",
        },
    ),
    "mctl-agents-worker-exec": ("execution", set()),
    "mctl-agents-worker-implement": ("implementation", {"IMPLEMENTATION_MAX_CONCURRENT_ACTIVITIES"}),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same_fields(actual, expected):
    # Python equality collapses booleans and integers. Kubernetes does not.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def render(chart, *args, release="test"):
    raw = subprocess.check_output(["helm", "template", release, chart, "--include-crds", *args], cwd=ROOT)
    return list(yaml.safe_load_all(raw))


def one(docs, kind):
    items = [doc for doc in docs if doc["kind"] == kind]
    require(len(items) == 1, f"expected one {kind}")
    return items[0]["spec"]


def worker(docs, name):
    try:
        worker_inventory(docs, name)
        check_worker(docs, name)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        reason = str(exc) if type(exc) is ValueError else "unexpected schema"
        raise ValueError(f"DevLoop isolation for {name}: {reason}. See {FIXTURE}/README.md") from None


def worker_inventory(docs, name):
    # The ApplicationSet derives the namespace and release from the service path.
    release = TEAM + "-" + name
    base = release + "-base-service"
    expected = {
        ("v1", "Service", base),
        ("apps/v1", "Deployment", base),
        ("external-secrets.io/v1beta1", "ExternalSecret", base),
    }
    if name == "mctl-agents-worker":
        expected.update(
            {
                ("v1", "ServiceAccount", "prepull-verifier"),
                ("apps/v1", "DaemonSet", base + "-prepull"),
                ("batch/v1", "Job", base + "-prepull-verify"),
            }
        )
    for doc in docs:
        meta = doc["metadata"]
        require(set(meta) <= {"name", "namespace", "labels", "annotations"}, "unexpected worker metadata")
        require(
            meta["labels"] == {
                "helm.sh/chart": "base-service-0.1.0",
                "app.kubernetes.io/name": "base-service",
                "app.kubernetes.io/instance": release,
                "app.kubernetes.io/managed-by": "Helm",
            },
            "unexpected chart labels",
        )
        if doc["kind"] in ("Deployment", "DaemonSet", "Job"):
            pod_meta = doc["spec"]["template"]["metadata"]
            require(set(pod_meta) <= {"labels", "annotations"}, "unexpected pod metadata")
        require(meta.get("namespace", TEAM) == TEAM, "unexpected resource namespace")
        identity = (doc["apiVersion"], doc["kind"], meta["name"])
        require(identity in expected, "unexpected or duplicate chart resource")
        expected.remove(identity)
        annotations = {}
        if doc["kind"] in ("ServiceAccount", "Job"):
            annotations = {
                "argocd.argoproj.io/hook": "PreSync",
                "argocd.argoproj.io/sync-wave": "-1" if doc["kind"] == "ServiceAccount" else "0",
                "argocd.argoproj.io/hook-delete-policy": "BeforeHookCreation",
            }
        elif doc["kind"] == "Deployment" and name == "mctl-agents-worker" and meta.get("annotations"):
            # replaceOnSync can be removed after the Recreate transition.
            annotations = {"argocd.argoproj.io/sync-options": "Replace=true"}
        require(meta.get("annotations", {}) == annotations, "unexpected " + doc["kind"] + " annotations")
        if doc["kind"] == "ServiceAccount":
            require(set(doc) == {"apiVersion", "kind", "metadata"}, "unexpected verifier credentials")
        if doc["kind"] == "Job":
            # A normal single Pod Job must actually run the PreSync verifier.
            # No custom completion, suspension or success policy.
            spec = doc["spec"]
            require(
                set(spec) == {"template", "backoffLimit", "activeDeadlineSeconds"}
                and type(spec["backoffLimit"]) is int
                and spec["backoffLimit"] == 0
                and type(spec["activeDeadlineSeconds"]) is int
                and 0 < spec["activeDeadlineSeconds"] < 2**63,
                "unexpected prepull Job execution policy",
            )
    require(not expected, "missing worker resource")
    if name == "mctl-agents-worker":
        deployment = one(docs, "Deployment")["template"]["spec"]
        daemon = one(docs, "DaemonSet")
        labels = prepull_labels(release)
        require(
            set(daemon) == {"selector", "updateStrategy", "template"}
            and daemon["updateStrategy"] == {"type": "RollingUpdate", "rollingUpdate": {"maxUnavailable": "100%"}}
            and daemon["selector"] == {"matchLabels": labels}
            and daemon["template"]["metadata"]["labels"] == labels,
            "unexpected prepull rollout or selector",
        )
        for kind in ("Job", "DaemonSet"):
            check_prepull(one(docs, kind)["template"], kind, release, base, deployment)


def prepull_labels(release):
    return {"app.kubernetes.io/name": "base-service-prepull", "app.kubernetes.io/instance": release}


def check_prepull(template, kind, release, base, deployment):
    """The image preload and verification pods must have no worker secrets."""
    pod = template["spec"]
    check_scheduling(pod)
    # A required inter-pod rule can make the preload depend on a Pod
    # that cannot start until this preload finishes (or exclude its node).
    for rule in ("podAffinity", "podAntiAffinity"):
        terms = pod.get("affinity", {}).get(rule, {})
        require(not terms.get("requiredDuringSchedulingIgnoredDuringExecution"),
                "preload cannot depend on other pods")
    verify = kind == "Job"
    specific = (
        {"restartPolicy", "serviceAccountName"}
        if verify
        else {"terminationGracePeriodSeconds", "automountServiceAccountToken"}
    )
    if not verify:
        for key in SCHEDULING:
            require(pod.get(key) == deployment.get(key), "prepull scheduling differs from worker")
        specific |= SCHEDULING.intersection(pod)
    require(
        template["metadata"].get("annotations") in (None, {})
        and set(pod) == {"containers", "imagePullSecrets", "securityContext"} | specific
        and pod["imagePullSecrets"] == [{"name": "ghcr-credentials"}]
        and same_fields(pod["securityContext"], {
            "runAsGroup": 65534,
            "runAsNonRoot": True,
            "runAsUser": 65534,
            "seccompProfile": {"type": "RuntimeDefault"},
        })
        and len(pod["containers"]) == 1,
        "unexpected prepull identity, volume or container",
    )
    c = pod["containers"][0]
    check_resources(c["resources"])
    keys = {"name", "image", "command", "securityContext", "resources"}
    require(
        set(c) == keys | ({"env"} if verify else {"imagePullPolicy"})
        and same_fields(c["securityContext"], {
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
            "readOnlyRootFilesystem": True,
        }),
        "unexpected prepull container fields",
    )
    if not verify:
        require(
            pod["automountServiceAccountToken"] is False
            and c["name"] == "hold"
            and c["command"] == ["sleep", "infinity"]
            and c["imagePullPolicy"] == "IfNotPresent"
            and re.fullmatch(r"ghcr\.io/mctlhq/mctl-agents:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}@sha256:[0-9a-f]{64}", c["image"]),
            "unexpected prepull DaemonSet",
        )
        return
    require(
        template["metadata"]["labels"]
        == {"app.kubernetes.io/name": "base-service-prepull-verify", "app.kubernetes.io/instance": release}
        and pod["serviceAccountName"] == "prepull-verifier"
        and pod["restartPolicy"] == "Never"
        and c["name"] == "verify"
        and len(c["command"]) == 3
        and c["command"][:2] == ["sh", "-c"]
        and hashlib.sha256(c["command"][2].encode()).hexdigest() == PREPULL_VERIFY_SHA256
        and re.fullmatch(
            r"ghcr\.io/mctlhq/mctl-workflow-tools:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}@sha256:[0-9a-f]{64}", c["image"]
        ),
        "unexpected prepull verifier",
    )
    env = {e["name"]: e for e in c["env"]}
    wait = env.get("RBAC_WAIT_SECONDS", {}).get("value", "")
    require(len(env) == len(c["env"]) and re.fullmatch("[0-9]+", wait), "unexpected verifier environment")
    literals = {
        "DEPLOYMENT": base,
        "CONTAINER": "base-service",
        "DAEMONSET": base + "-prepull",
        "POD_SELECTOR": ",".join(f"{k}={v}" for k, v in prepull_labels(release).items()),
        "RBAC_WAIT_SECONDS": wait,
        "TARGET_REF": deployment["containers"][0]["image"],
    }
    expected = {k: {"name": k, "value": v} for k, v in literals.items()}
    expected["NAMESPACE"] = {
        "name": "NAMESPACE",
        "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}},
    }
    require(same_fields(env, expected), "unexpected verifier environment source")


def check_resources(resources):
    # The worker charts use millicores and binary memory units. Keep values
    # tunable and check each request against its corresponding limit.
    def quantity(key, value):
        if key == "cpu":
            match = re.fullmatch(r"([0-9]+)(m?)", str(value))
            require(match, "unexpected worker CPU quantity")
            return int(match[1]) * (1 if match[2] else 1000)
        match = re.fullmatch(r"([0-9]+)(Ki|Mi|Gi)", str(value))
        require(match, "unexpected worker memory quantity")
        return int(match[1]) * {"Ki": 1, "Mi": 1024, "Gi": 1024**2}[match[2]]

    requests, limits = resources["requests"], resources["limits"]
    require(
        set(resources) == {"requests", "limits"}
        and set(requests) == {"cpu", "memory"}
        and {"memory"} <= set(limits) <= set(requests),
        "unexpected worker resources",
    )
    for key, value in requests.items():
        amount = quantity(key, value)
        require(amount > 0 and (key not in limits or amount <= quantity(key, limits[key])), "invalid worker budget")


@cache
def declared_replicas(name):
    values = ROOT / "platform-gitops/services" / TEAM / name / "values.yaml"
    return yaml.safe_load(values.read_text())["replicaCount"]


def label_part(text):
    return isinstance(text, str) and re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9._-]{0,61}[A-Za-z0-9])?", text)


def label_key(key):
    prefix, slash, name = key.rpartition("/")
    return label_part(name) and (
        not slash or (
            0 < len(prefix) <= 253
            and all(re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", part) for part in prefix.split("."))
        )
    )


def check_term(term):
    # Only label selectors are supported, never direct node names.
    require(isinstance(term, dict) and set(term) == {"matchExpressions"}, "unexpected node selector term")
    expressions = term["matchExpressions"]
    require(isinstance(expressions, list) and expressions, "empty node selector")
    for expr in expressions:
        require(isinstance(expr, dict) and set(expr) <= {"key", "operator", "values"}, "unexpected selector")
        require(isinstance(expr.get("key"), str) and label_key(expr["key"]), "invalid affinity key")
        values = expr.get("values", [])
        require(isinstance(values, list) and all(v == "" or label_part(v) for v in values), "invalid values")
        op = expr.get("operator")
        if op in ("Gt", "Lt"):
            require(len(values) == 1 and re.fullmatch("[0-9]+", values[0])
                    and int(values[0]) < 2**63, "invalid numeric selector")
        elif op in ("In", "NotIn"):
            require(values, "empty affinity values")
        else:
            require(op in ("Exists", "DoesNotExist") and not values, "invalid selector operator")


def check_pod_affinity(term):
    require(isinstance(term, dict) and set(term) <= {"labelSelector", "topologyKey", "namespaces"}
            and term.get("namespaces", []) in ([], [TEAM]),
            "only same-namespace pod affinity is supported")
    require(isinstance(term.get("topologyKey"), str) and label_key(term["topologyKey"]), "invalid topology key")
    selector = term.get("labelSelector", {})
    require(isinstance(selector, dict) and set(selector) <= {"matchLabels", "matchExpressions"},
            "invalid affinity selector")
    labels = selector.get("matchLabels", {})
    require(isinstance(labels, dict), "invalid affinity labels")
    for k, v in labels.items():
        require(isinstance(k, str) and label_key(k) and (v == "" or label_part(v)), "invalid affinity label")
    expressions = selector.get("matchExpressions", [])
    require(isinstance(expressions, list), "invalid affinity expressions")
    for expr in expressions:
        require(isinstance(expr, dict) and expr.get("operator") in ("In", "NotIn", "Exists", "DoesNotExist"),
                "invalid pod affinity operator")
        check_term({"matchExpressions": [expr]})


def check_scheduling(pod):
    affinity = pod.get("affinity", {})
    required = "requiredDuringSchedulingIgnoredDuringExecution"
    preferred = "preferredDuringSchedulingIgnoredDuringExecution"
    require(isinstance(affinity, dict) and set(affinity) <= {"nodeAffinity", "podAffinity", "podAntiAffinity"},
            "unsupported worker affinity")
    for k in ("podAffinity", "podAntiAffinity"):
        rules = affinity.get(k, {})
        require(isinstance(rules, dict) and set(rules) <= {required, preferred}, "unknown pod affinity")
        for key in (required, preferred):
            terms = rules.get(key, [])
            require(isinstance(terms, list), "invalid pod affinity terms")
            for entry in terms:
                if key == preferred:
                    require(isinstance(entry, dict) and set(entry) == {"weight", "podAffinityTerm"}
                            and type(entry["weight"]) is int and 1 <= entry["weight"] <= 100, "invalid weight")
                    entry = entry["podAffinityTerm"]
                check_pod_affinity(entry)
    node = affinity.get("nodeAffinity", {})
    require(isinstance(node, dict) and set(node) <= {required, preferred}, "unknown node affinity")
    if required in node:
        rule = node[required]
        require(isinstance(rule, dict) and set(rule) == {"nodeSelectorTerms"}, "invalid required selector")
        terms = rule["nodeSelectorTerms"]
        require(isinstance(terms, list) and terms, "missing node selector terms")
        for term in terms:
            check_term(term)
    require(isinstance(node.get(preferred, []), list), "invalid preferences")
    for pref in node.get(preferred, []):
        require(isinstance(pref, dict) and set(pref) == {"weight", "preference"}
                and type(pref["weight"]) is int and 1 <= pref["weight"] <= 100, "invalid preference")
        check_term(pref["preference"])
    require("topologySpreadConstraints" not in pod and "priorityClassName" not in pod,
            "unsupported worker placement or priority")
    grace = pod.get("terminationGracePeriodSeconds", 30)
    require(type(grace) is int and 0 <= grace < 2**63, "invalid worker termination grace period")
    selector = pod.get("nodeSelector", {})
    require(isinstance(selector, dict), "unexpected worker node selector")
    for key, value in selector.items():
        require(label_key(key) and (value == "" or label_part(value)), "invalid worker node label")
    check_tolerations(pod.get("tolerations", []))


def check_tolerations(entries):
    require(isinstance(entries, list), "invalid toleration list")
    for entry in entries:
        key, value = entry.get("key", ""), entry.get("value", "")
        op, effect = entry.get("operator", "Equal"), entry.get("effect", "")
        require(
            set(entry) <= {"key", "value", "operator", "effect", "tolerationSeconds"}
            and (key == "" or label_key(key)) and (value == "" or label_part(value))
            and ((op == "Equal" and key) or (op == "Exists" and not value))
            and effect in ("", "NoSchedule", "NoExecute", "PreferNoSchedule"),
            "invalid worker toleration",
        )
        if "tolerationSeconds" in entry:
            seconds = entry["tolerationSeconds"]
            require(effect == "NoExecute" and type(seconds) is int and 0 <= seconds < 2**63, "invalid toleration time")


def check_worker(docs, name):
    deployment = one(docs, "Deployment")
    service = one(docs, "Service")
    require(set(service) == {"type", "ports", "selector"} and service["type"] == "ClusterIP", "worker service drift")
    require(
        set(deployment) <= {
            "replicas", "revisionHistoryLimit", "selector", "strategy", "template",
            "progressDeadlineSeconds", "minReadySeconds", "paused",
        }
        and deployment.get("paused", False) is False,
        "unexpected or paused worker deployment",
    )
    check_scheduling(deployment["template"]["spec"])
    # Recreate prevents overlap between versions. Only implementation
    # has a fixed replica invariant (validate-implement-worker-singleton.py).
    strategy = deployment.get("strategy", {})
    if name == "mctl-agents-worker-exec":
        require(strategy in ({}, {"type": "RollingUpdate"}), "unexpected execution worker strategy")
    else:
        require(strategy == {"type": "Recreate"}, "unexpected worker rollout strategy")
    minimum = deployment.get("minReadySeconds", 0)
    deadline = deployment.get("progressDeadlineSeconds", 600)
    history = deployment.get("revisionHistoryLimit", 10)
    require(
        type(minimum) is int and type(deadline) is int and 0 <= minimum < deadline < 2**31
        and type(history) is int and 0 <= history < 2**31,
        "invalid worker rollout timing or history",
    )
    replicas = deployment["replicas"]
    require(same_fields(replicas, declared_replicas(name)), "worker replica count differs from values")
    require(type(replicas) is int and 0 <= replicas < 2**31, "invalid worker replica count")
    if name == "mctl-agents-worker-implement":
        require(replicas == 1, "implementation worker must remain a singleton")
    template = deployment["template"]
    labels = {"app.kubernetes.io/name": "base-service", "app.kubernetes.io/instance": TEAM + "-" + name}
    require(
        deployment["selector"] == {"matchLabels": labels}
        and template["metadata"]["labels"] == labels
        and one(docs, "Service")["selector"] == labels,
        "worker selectors or labels differ",
    )
    require(template["metadata"].get("annotations") in (None, {}), "unreviewed worker pod annotations")
    pod = template["spec"]
    require(pod.get("automountServiceAccountToken") is False, "worker automount")
    require(
        not pod.get("initContainers") and not pod.get("ephemeralContainers") and len(pod["containers"]) == 1,
        "unexpected worker containers",
    )
    container = pod["containers"][0]
    check_resources(container["resources"])
    require(
        same_fields(container["ports"], [{"name": "http", "containerPort": 8080, "protocol": "TCP"}])
        and same_fields(one(docs, "Service")["ports"], [
            {"name": "http", "port": 8080, "protocol": "TCP", "targetPort": "http"}
        ]),
        "unexpected worker service or container ports",
    )
    # These are the credential-bearing public workers. Review any new
    # execution, networking, identity or injection surfaces explicitly.
    require(
        set(pod)
        <= {
            "containers",
            "automountServiceAccountToken",
            "imagePullSecrets",
            "securityContext",
            "volumes",
            "terminationGracePeriodSeconds",
            "priorityClassName",
            "topologySpreadConstraints",
        }
        | SCHEDULING
        and set(container)
        <= {
            "name",
            "image",
            "imagePullPolicy",
            "securityContext",
            "command",
            "ports",
            "resources",
            "env",
            "envFrom",
            "lifecycle",
            "volumeMounts",
        }
        and container["name"] == "base-service"
        and container["imagePullPolicy"] in ("Always", "IfNotPresent"),
        "unexpected worker pod or container fields",
    )
    require(
        re.fullmatch(
            r"ghcr\.io/mctlhq/mctl-agents:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}(?:@sha256:[a-f0-9]{64})?",
            container["image"],
        ),
        "unexpected worker image repository",
    )
    secret = name + "-secrets"
    require(
        container.get("envFrom") == [{"secretRef": {"name": secret}}],
        "unknown worker envFrom",
    )
    role, extra = WORKER_ROLES[name]
    require(
        container.get("command") == ["python", "-m", "orchestrator.temporal.worker", "--role", role]
        and "args" not in container,
        "unexpected worker command",
    )
    env = container["env"] if container.get("env") is not None else []
    require(
        isinstance(env, list)
        and all(
            set(v) == {"name", "value"} and isinstance(v["value"], str) and "$(" not in v["value"]
            for v in env
        )
        and len(env) == len({v["name"] for v in env})
        and {v["name"] for v in env} <= WORKER_ENV | extra,
        "unexpected worker environment",
    )
    if role == "control":
        require(
            {"name": "GITHUB_TOKEN_FILE", "value": "/var/run/secrets/github/GITHUB_TOKEN"} in env,
            "missing or redirected GitHub credential file",
        )
    volumes = [{"name": "writable-tmp", "emptyDir": {}}]
    mounted = [{"name": "writable-tmp", "mountPath": "/tmp"}]
    if role == "control":
        volumes.insert(
            0,
            {
                "name": "github-token",
                "secret": {
                    "secretName": secret,
                    "items": [{"key": "GITHUB_TOKEN", "path": "GITHUB_TOKEN"}],
                },
            },
        )
        mounted.insert(0, {"name": "github-token", "mountPath": "/var/run/secrets/github", "readOnly": True})
        volumes.append({"name": "writable-home-app-local", "emptyDir": {}})
        mounted.append({"name": "writable-home-app-local", "mountPath": "/home/app/.local"})
    require(pod.get("volumes") == volumes, "unexpected worker volumes")
    require(same_fields(container.get("volumeMounts"), mounted), "unexpected worker mounts")
    require(
        pod.get("imagePullSecrets") == [{"name": "ghcr-credentials"}]
        and same_fields(pod["securityContext"], WORKER_POD_SECURITY)
        and same_fields(container["securityContext"], WORKER_CONTAINER_SECURITY),
        "unexpected worker identity or privileges",
    )
    if "lifecycle" in container:
        seconds = container["lifecycle"]["preStop"]["sleep"]["seconds"]
        require(
            type(seconds) is int and 0 < seconds <= pod.get("terminationGracePeriodSeconds", 30)
            and container["lifecycle"] == {"preStop": {"sleep": {"seconds": seconds}}},
            "unexpected worker hook",
        )
    external = one(docs, "ExternalSecret")
    interval = re.fullmatch(r"([0-9]+)([smh])", external["refreshInterval"])
    require(
        interval and 0 < int(interval[1]) * {"s": 1, "m": 60, "h": 3600}[interval[2]] < 2**63 // 10**9,
        "invalid secret refresh duration",
    )
    require(
        set(external) == {"refreshInterval", "secretStoreRef", "target", "data"}
        and external["target"] == {"name": secret, "creationPolicy": "Owner"},
        "unknown secret source",
    )
    expected = {"MCTL_TOKEN": ("platform/mctl-agents", "mctl-token")}
    if name == "mctl-agents-worker":
        expected.update(
            CLAUDE_CODE_OAUTH_TOKEN=("platform/mctl-agents", "claude-code-oauth-token"),
            GITHUB_TOKEN=("platform/mctl-agent/tokens", "github-token"),
        )
    require(
        external["secretStoreRef"] == {"name": "vault-backend", "kind": "ClusterSecretStore"},
        "unknown secret store",
    )
    require(
        len(external["data"]) == len(expected)
        and {v["secretKey"] for v in external["data"]} == expected.keys(),
        "unexpected worker secret keys",
    )
    for entry in external["data"]:
        ref = entry["remoteRef"]
        require(
            set(entry) == {"secretKey", "remoteRef"}
            and ref
            == {
                "key": expected[entry["secretKey"]][0],
                "property": expected[entry["secretKey"]][1],
                "conversionStrategy": "Default",
                "decodingStrategy": "None",
                "metadataPolicy": "None",
            },
            "worker secret remapped",
        )


def argo_template(spec):
    result = deepcopy(spec["templates"][0])
    result.update(inputs={}, outputs={}, metadata={})
    containers = result["containerSet"]["containers"]
    containers[0]["args"][1] = "we_fixture_shared"
    for c in [*result["initContainers"], *containers]:
        c["resources"] = {}
    return result


def pod_identity(meta, scope):
    name = f"mctl-agents-private-{scope}-1234abcd"
    require(
        same_fields(meta, {
            "name": name,
            "namespace": "argo-workflows",
            "creationTimestamp": None,
            "labels": {
                "workflows.argoproj.io/completed": "false",
                "workflows.argoproj.io/workflow": name,
            },
            "annotations": {
                "kubectl.kubernetes.io/default-container": "producer",
                "workflows.argoproj.io/node-id": name,
                "workflows.argoproj.io/node-name": name,
                "workflows.argoproj.io/pod-gc-strategy": "OnPodCompletion/5s",
            },
            "ownerReferences": [
                {
                    "apiVersion": "argoproj.io/v1alpha1",
                    "kind": "Workflow",
                    "name": name,
                    "uid": WORKFLOW_UIDS[scope],
                    "controller": True,
                    "blockOwnerDeletion": True,
                }
            ],
        }),
        "unexpected fixture Pod owner, labels or metadata",
    )


def pod_environment(c, scope, embedded):
    """Accept only fields injected by the pinned, offline Argo controller."""
    name = c["name"]
    workflow = f"mctl-agents-private-{scope}-1234abcd"
    require("envFrom" not in c, "unexpected pod envFrom")
    values = c.get("env", [])
    env = {v["name"]: v for v in values}
    require(len(env) == len(values), "duplicate pod environment")
    deadline = env.get("ARGO_DEADLINE", {}).get("value", "")
    require(
        re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", deadline),
        "invalid Argo deadline",
    )
    literals = {
        "ARGO_CONTAINER_NAME": name,
        "ARGO_NODE_ID": workflow,
        "ARGO_INCLUDE_SCRIPT_OUTPUT": "false",
        "ARGO_DEADLINE": deadline,
        "ARGO_PROGRESS_FILE": "/var/run/argo/progress",
        "ARGO_PROGRESS_PATCH_TICK_DURATION": "1m0s",
        "ARGO_PROGRESS_FILE_TICK_DURATION": "3s",
    }
    expected = {}
    if name in ("init", "wait"):
        literals["ARGO_WORKFLOW_NAME"] = workflow
        literals["ARGO_WORKFLOW_UID"] = WORKFLOW_UIDS[scope]
        for field in ("name", "uid"):
            key = "ARGO_POD_" + field.upper()
            expected[key] = {
                "name": key,
                "valueFrom": {"fieldRef": {"apiVersion": "v1", "fieldPath": "metadata." + field}},
            }
    if name in ("init", "layout"):
        raw = env.get("ARGO_TEMPLATE", {}).get("value", "null")
        require(same_fields(json.loads(raw), embedded), "unexpected embedded template")
        literals["ARGO_TEMPLATE"] = raw
    expected.update({k: {"name": k, "value": v} for k, v in literals.items()})
    require(same_fields(env, expected), "unexpected pod environment")


def mounts(containers, rendered=False):
    names = ["layout", "controller", "producer"]
    if rendered:
        names += ["init", "wait"]
    require(sorted(c["name"] for c in containers) == sorted(names), "unexpected container")
    for c in containers:
        name = c["name"]
        volumes = c.get("volumeMounts", [])
        if rendered:
            runtime = [{"name": "var-run-argo", "mountPath": "/var/run/argo"}]
            if name == "wait":
                runtime.insert(0, {"name": "tmp-dir-argo", "mountPath": "/tmp", "subPath": "0"})
            require(same_fields(volumes[-len(runtime) :], runtime), "unexpected Argo runtime mounts")
            volumes = volumes[: -len(runtime)]
        if name in ("init", "wait"):
            require(
                same_fields(volumes, [
                    {
                        "name": "exec-sa-token",
                        "readOnly": True,
                        "mountPath": "/var/run/secrets/kubernetes.io/serviceaccount",
                    }
                ]),
                "executor mount leak",
            )
            continue
        expected = [{"name": "job", "mountPath": "/job"}]
        if name == "controller":
            expected.append(
                {
                    "name": "exchange",
                    "mountPath": "/var/run/secrets/mctl-api",
                    "readOnly": True,
                }
            )
        elif name == "producer":
            expected = [
                {"name": "job", "mountPath": "/workspace", "subPath": "workspace"},
                {
                    "name": "job",
                    "mountPath": "/source",
                    "subPath": "source",
                    "readOnly": True,
                },
            ]
        require(same_fields(volumes, expected), f"unexpected {name} mounts")
        ctx = c["securityContext"]
        require(
            same_fields(ctx, {
                "runAsUser": 10002 if name == "producer" else 10001,
                "runAsGroup": 20000,
                "readOnlyRootFilesystem": True,
                "allowPrivilegeEscalation": False,
                "capabilities": {"drop": ["ALL"]},
            }),
            "unsafe container context",
        )


def template(spec, scope):
    require(
        set(spec)
        == {
            "entrypoint",
            "serviceAccountName",
            "automountServiceAccountToken",
            "executor",
            "arguments",
            "archiveLogs",
            "activeDeadlineSeconds",
            "podGC",
            "securityContext",
            "templates",
        },
        "unexpected workflow fields",
    )
    require(
        spec["serviceAccountName"] == RUNNER
        and spec["automountServiceAccountToken"] is False
        and spec["executor"] == {"serviceAccountName": EXECUTOR},
        "job identity",
    )
    require(
        spec["archiveLogs"] is False
        and spec["podGC"] == {"strategy": "OnPodCompletion"}
        and type(spec["activeDeadlineSeconds"]) is int and spec["activeDeadlineSeconds"] == 1800,
        "retention",
    )
    require(
        same_fields(spec["securityContext"], {
            "runAsNonRoot": True,
            "fsGroup": 20000,
            "seccompProfile": {"type": "RuntimeDefault"},
        }),
        "pod context",
    )
    require(
        spec["arguments"] == {"parameters": [{"name": "execution_id"}]},
        "job parameters",
    )
    (t,) = spec["templates"]
    require(
        set(t) == {"name", "volumes", "initContainers", "containerSet"}
        and t["name"] == spec["entrypoint"] == "isolated",
        "unexpected step or output",
    )
    require(
        same_fields(t["volumes"], [
            {"name": "job", "emptyDir": {"medium": "Memory", "sizeLimit": "256Mi"}},
            {
                "name": "exchange",
                "projected": {"sources": [{"serviceAccountToken": TOKEN}]},
            },
        ]),
        "job volumes",
    )
    require(set(t["containerSet"]) == {"containers"}, "shared mount or retry")
    (layout,) = t["initContainers"]
    controller, agent = t["containerSet"]["containers"]
    require(
        [layout["name"], controller["name"], agent["name"]] == ["layout", "controller", "producer"],
        "wrong phases",
    )
    mounts([layout, controller, agent])
    for c, command, args in [
        (layout, "layout", []),
        (controller, "controller", [scope, "{{workflow.parameters.execution_id}}"]),
        (agent, "agent", [scope]),
    ]:
        image = "agent" if command == "agent" else "control"
        require(
            c["image"] == f"fixture.invalid/private-{image}:offline"
            and c["command"] == ["/private/" + command]
            and c.get("args", []) == args
            and set(c) <= {"name", "command", "image", "args", "securityContext", "volumeMounts"},
            "unexpected command, credentials or image",
        )


def reject(check, obj, path, value):
    changed = deepcopy(obj)
    target = changed
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    try:
        check(changed)
    except ValueError:
        return
    raise ValueError(f"mutation accepted at {path}")


def check_pod_container(c, scope, embedded):
    pod_environment(c, scope, embedded)
    name = c["name"]
    flags = ["--loglevel", "info", "--log-format", "text", "--gloglevel", ""]
    allowed = {"name", "image", "command", "resources", "volumeMounts", "env"}
    if name in ("init", "wait"):
        command = ["argoexec", name, *flags]
        image = "quay.io/argoproj/argoexec:v0.0.0"
    else:
        allowed.add("securityContext")
        originals = [
            *embedded["initContainers"],
            *embedded["containerSet"]["containers"],
        ]
        original = next(v for v in originals if v["name"] == name)
        image = original["image"]
        command = original["command"]
        if name != "layout":
            allowed.add("args")
            command = ["/var/run/argo/argoexec", "emissary", *flags, "--", *command]
            require(c.get("args") == original["args"], "unexpected controller arguments")
    require(
        set(c) == allowed and c["image"] == image and c["command"] == command and c["resources"] == {},
        "unexpected pod container",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path)
    parser.add_argument("--pods", type=Path)
    opts = parser.parse_args()
    for namespaces in ([], [TEAM]):
        term = {"topologyKey": "zone", "namespaces": namespaces}
        check_pod_affinity(term)
        reject(check_pod_affinity, term, ("namespaces",), [TEAM, "other"])
    workers = sorted((ROOT / "platform-gitops/services/admins").glob("mctl-agents-worker*"))
    require(
        [p.name for p in workers] == sorted(WORKER_ROLES),
        "review new worker identities",
    )
    for name in WORKER_ROLES:
        docs = render(
            BASE_SERVICE,
            "--namespace",
            TEAM,
            "-f",
            f"platform-gitops/services/{TEAM}/{name}/values.yaml",
            release=TEAM + "-" + name,
        )
        worker(docs, name)
        index = next(i for i, d in enumerate(docs) if d["kind"] == "Deployment")
        base = (index, "spec", "template", "spec", "containers", 0)
        for path in (("selector", "matchLabels"), ("template", "metadata", "labels")):
            reject(lambda d, name=name: worker(d, name), docs, (index, "spec", *path, "drift"), "true")
        service_index = next(i for i, d in enumerate(docs) if d["kind"] == "Service")
        reject(lambda d, name=name: worker(d, name), docs, (service_index, "spec", "clusterIP"), "not-an-ip")
        reject(lambda d, name=name: worker(d, name), docs, (index, "spec", "paused"), True)
        for invalid in (
            {"operator": "Bogus", "key": "fixture"},
            {"operator": "Exists", "key": "bad/key/extra"},
            {"operator": "Equal", "key": "node.example/pool", "value": "bad/value"},
            {"operator": "Exists", "value": "other"},
            {"operator": "Equal"},
            {"operator": "Exists", "effect": "NoSchedule", "tolerationSeconds": 1},
        ):
            synced = deepcopy(docs)
            for obj in synced:
                if obj["kind"] == "DaemonSet":
                    obj["spec"]["template"]["spec"]["tolerations"] = [invalid]
            reject(lambda d, name=name: worker(d, name), synced, base[:-2] + ("tolerations",), [invalid])
        for field, value in (
            ("affinity", {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [{"matchExpressions": [{"key": "pool", "operator": "Bogus"}]}],
            }}}),
            ("topologySpreadConstraints", [{"maxSkew": 0, "topologyKey": "zone", "whenUnsatisfiable": "DoNotSchedule"}]),
            ("priorityClassName", "unknown"),
        ):
            synced = deepcopy(docs)
            for obj in synced:
                if obj["kind"] == "DaemonSet":
                    obj["spec"]["template"]["spec"][field] = value
            reject(lambda d, name=name: worker(d, name), synced, base[:-2] + (field,), value)
        for invalid in ({"pool": "bad/value"}, {"bad./key": "ok"}, {"a" * 64: "ok"}):
            synced = deepcopy(docs)
            for obj in synced:
                if obj["kind"] == "DaemonSet":
                    obj["spec"]["template"]["spec"]["nodeSelector"] = invalid
            reject(lambda d, name=name: worker(d, name), synced, base[:-2] + ("nodeSelector",), invalid)
        for grace in ("soon", True, -1, 2**63):
            reject(lambda d, name=name: worker(d, name), docs, base[:-2] + ("terminationGracePeriodSeconds",), grace)
        secret_index = next(i for i, d in enumerate(docs) if d["kind"] == "ExternalSecret")
        for invalid in ("tomorrow", "0s", "00m", "0h"):
            reject(lambda d, name=name: worker(d, name), docs, (secret_index, "spec", "refreshInterval"), invalid)
        conflict = {"type": "Recreate", "rollingUpdate": {"maxSurge": 1}}
        reject(lambda d, name=name: worker(d, name), docs, (index, "spec", "strategy"), conflict)
        reject(lambda d, name=name: worker(d, name), docs, (index, "spec", "replicas"), declared_replicas(name) + 1)
        timing = deepcopy(docs)
        timing[index]["spec"].update(minReadySeconds=20, progressDeadlineSeconds=21)
        worker(timing, name)
        for deadline in (10, 20, True, 2**31):
            reject(lambda d, name=name: worker(d, name), timing, (index, "spec", "progressDeadlineSeconds"), deadline)
        for port in (0, 65536, 8080.0):
            reject(lambda d, name=name: worker(d, name), docs, base + ("ports", 0, "containerPort"), port)
        for replicas in (-1, True, 2**31):
            reject(lambda d, name=name: worker(d, name), docs, (index, "spec", "replicas"), replicas)
        # Mutate both sides of the inequality independently of operator tuning.
        oversized = {"requests": {"cpu": "200m", "memory": "3Gi"}, "limits": {"cpu": "100m", "memory": "8Gi"}}
        reject(lambda d, name=name: worker(d, name), docs, base + ("resources",), oversized)
        # Exercise documented incident controls independently of the current values.
        adjusted = deepcopy(docs)
        check_env = adjusted[index]["spec"]["template"]["spec"]["containers"][0]
        current = check_env.pop("env", None) or []
        if name != "mctl-agents-worker":
            worker(adjusted, name)
            check_env["env"] = []
            worker(adjusted, name)
        check_env["env"] = [v for v in current if v["name"] == "GITHUB_TOKEN_FILE"] + [
            {"name": "LOG_LEVEL", "value": "debug"},
            {"name": "LIFECYCLE_ROLLOUT_MODE", "value": "off"},
        ]
        if name == "mctl-agents-worker":
            check_env["env"].append({"name": "EXECUTION_REQUEST_DISPATCHER", "value": "false"})
            reject(
                lambda d, name=name: worker(d, name),
                docs,
                base + ("env",),
                [v for v in current if v["name"] != "GITHUB_TOKEN_FILE"],
            )
            reject(lambda d, name=name: worker(d, name), adjusted, base + ("env", 0, "value"), "/other")
        elif name == "mctl-agents-worker-implement":
            check_env["env"].append({"name": "IMPLEMENTATION_MAX_CONCURRENT_ACTIVITIES", "value": "2"})
        worker(adjusted, name)
        tuned = deepcopy(adjusted)
        target = tuned[index]["spec"]["template"]["spec"]["containers"][0]
        target["resources"] = {"requests": {"cpu": "1m", "memory": "3Gi"}, "limits": {"memory": "8Gi"}}
        target["lifecycle"] = {"preStop": {"sleep": {"seconds": 5}}}
        tuned[index]["spec"]["template"]["spec"]["terminationGracePeriodSeconds"] = 5
        worker(tuned, name)
        reject(lambda d, name=name: worker(d, name), tuned, base + ("lifecycle", "preStop", "sleep", "seconds"), 6)
        # Mutation paths below operate on this known non-empty fixture.
        env = check_env["env"]
        for path, value in [
            (("securityContext", "runAsNonRoot"), 1),
            (("lifecycle",), {"preStop": {}}),
            (("lifecycle",), {"preStop": {"sleep": {"seconds": True}}}),
            (("securityContext", "runAsNonRoot"), False),
            (("securityContext", "runAsUser"), 0),
            (("securityContext", "seccompProfile"), {"type": "Unconfined"}),
            (("imagePullPolicy",), "Never"),
            (("name",), "other"),
            (("env",), [*env, {"name": "OTEL_RESOURCE_ATTRIBUTES", "value": "worker.label=$(MCTL_TOKEN)"}]),
            (("env",), [*env, {"name": "PRIVATE_WRITER_API_KEY", "value": "fixture"}]),
            (("env", 0, "name"), "PRIVATE_ACCESS"),
            (
                ("env", 0, "valueFrom"),
                {"secretKeyRef": {"name": "other", "key": "key"}},
            ),
            (("env",), [*env, env[0]]),
            (("envFrom",), [{"secretRef": {"name": "other"}}]),
            (("args",), ["unexpected"]),
            (("volumeMounts",), []),
            (("volumeMounts", 0, "mountPath"), "/other"),
            (("volumeMounts", 0, "readOnly"), False),
            (("securityContext", "privileged"), True),
            (("lifecycle",), {"postStart": {"exec": {"command": ["other"]}}}),
            (("startupProbe",), {"exec": {"command": ["other"]}}),
            (("readinessProbe",), {"exec": {"command": ["other"]}}),
            (("livenessProbe",), {"exec": {"command": ["other"]}}),
            (("livenessProbe",), {"httpGet": {"path": "/healthz", "port": "http"}}),
            (("image",), "fixture.invalid/other:test"),
        ]:
            reject(lambda d, name=name: worker(d, name), adjusted, base + path, value)
        for field, value in [
            ("securityContext", {**WORKER_POD_SECURITY, "runAsUser": 0}),
            ("hostNetwork", True),
            ("serviceAccountName", "other"),
        ]:
            reject(
                lambda d, name=name: worker(d, name), docs, (index, "spec", "template", "spec", field), value
            )
        reject(
            lambda d, name=name: worker(d, name),
            docs,
            (index, "spec", "template", "spec", "volumes"),
            [{"name": "exchange", "projected": {}}],
        )
        external = next(i for i, d in enumerate(docs) if d["kind"] == "ExternalSecret")
        for i in range(len(docs)):
            reject(lambda d, name=name: worker(d, name), docs, (i, "metadata", "namespace"), "other")
            reject(lambda d, name=name: worker(d, name), docs, (i, "metadata", "finalizers"), ["example.invalid/hold"])
            reject(
                lambda d, name=name: worker(d, name), docs, (i, "metadata", "labels"),
                {**docs[i]["metadata"]["labels"], "example.invalid/pool": "bad/value"},
            )
            if docs[i]["kind"] in ("Deployment", "DaemonSet", "Job"):
                reject(
                    lambda d, name=name: worker(d, name), docs,
                    (i, "spec", "template", "metadata", "finalizers"), ["example.invalid/hold"],
                )
                reject(
                    lambda d, name=name: worker(d, name), docs,
                    (i, "spec", "template", "metadata", "annotations"), [],
                )
            reject(
                lambda d, name=name: worker(d, name),
                docs,
                (i, "metadata", "annotations"),
                {**docs[i]["metadata"].get("annotations", {}), "argocd.argoproj.io/hook": "Skip"},
            )
        extra = {
            "apiVersion": "batch/v1",
            "kind": "Job",
            "metadata": {"name": "other"},
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {"name": "other", "envFrom": [{"secretRef": {"name": name + "-secrets"}}]}
                        ]
                    }
                }
            },
        }
        reject(lambda d, name=name: worker(d, name), [*docs, None], (-1,), extra)
        if name == "mctl-agents-worker":
            for kind in ("DaemonSet", "Job"):
                i = next(i for i, d in enumerate(docs) if d["kind"] == kind)
                pod = (i, "spec", "template", "spec")
                reject(lambda d, name=name: worker(d, name), docs, pod + ("terminationGracePeriodSeconds",), "soon")
                reject(
                    lambda d, name=name: worker(d, name),
                    docs,
                    pod + ("containers", 0, "resources"),
                    oversized,
                )
                image = docs[i]["spec"]["template"]["spec"]["containers"][0]["image"]
                repo, ref = image.split(":", 1)
                digest = ref.split("@", 1)[1]
                for tag in ("-stage", ".stage", "x" * 129):
                    reject(
                        lambda d, name=name: worker(d, name),
                        docs,
                        pod + ("containers", 0, "image"),
                        f"{repo}:{tag}@{digest}",
                    )
                if kind == "Job":
                    reject(
                        lambda d, name=name: worker(d, name),
                        docs,
                        (i, "spec", "template", "metadata", "labels", "batch.kubernetes.io/job-name"),
                        "other",
                    )
                    env = docs[i]["spec"]["template"]["spec"]["containers"][0]["env"]
                    selector = next(n for n, entry in enumerate(env) if entry["name"] == "POD_SELECTOR")
                    reject(
                        lambda d, name=name: worker(d, name),
                        docs,
                        pod + ("containers", 0, "env", selector, "value"),
                        "app.kubernetes.io/name=base-service-prepull",
                    )
                    for field, value in (
                        ("completions", 0),
                        ("parallelism", 0),
                        ("suspend", True),
                        ("backoffLimit", 1),
                        ("activeDeadlineSeconds", 0),
                        ("activeDeadlineSeconds", 2**63),
                    ):
                        reject(lambda d, name=name: worker(d, name), docs, (i, "spec", field), value)
                    reject(
                        lambda d, name=name: worker(d, name),
                        docs,
                        pod + ("containers", 0, "command"),
                        ["sh", "-c", "exit 0"],
                    )
                else:
                    reject(
                        lambda d, name=name: worker(d, name),
                        docs,
                        pod + ("containers", 0, "imagePullPolicy"),
                        "Never",
                    )
                    for path, value in (
                        (("updateStrategy",), {"type": "OnDelete"}),
                        (("updateStrategy", "rollingUpdate", "maxUnavailable"), 0),
                        (("selector", "matchLabels"), {"app.kubernetes.io/name": "base-service-prepull"}),
                        (("selector", "matchExpressions"), []),
                        (("template", "metadata", "labels", "app.kubernetes.io/instance"), "other"),
                    ):
                        reject(lambda d, name=name: worker(d, name), docs, (i, "spec", *path), value)
                    scheduled = deepcopy(docs)
                    for field, value in (
                        ("nodeSelector", {"zone": "fixture"}),
                        ("affinity", {"nodeAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": [
                            {"weight": 10, "preference": {"matchExpressions": [
                                {"key": "pool", "operator": "In", "values": ["workers"]},
                            ]}},
                        ]}, "podAntiAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": [
                            {"weight": 50, "podAffinityTerm": {
                                "topologyKey": "kubernetes.io/hostname", "namespaces": [TEAM],
                                "labelSelector": {"matchLabels": {"app": "worker"}},
                            }},
                        ]}}),
                        ("tolerations", [{"key": "fixture", "operator": "Exists"}]),
                    ):
                        scheduled[index]["spec"]["template"]["spec"][field] = value
                        scheduled[i]["spec"]["template"]["spec"][field] = value
                        reject(lambda d, name=name: worker(d, name), scheduled, pod + (field,), None)
                    worker(scheduled, name)
                    for rule in ("podAffinity", "podAntiAffinity"):
                        hard = {rule: {"requiredDuringSchedulingIgnoredDuringExecution": [{
                            "topologyKey": "kubernetes.io/hostname",
                            "labelSelector": {"matchLabels": {"app.kubernetes.io/name": "base-service"}},
                        }]}}
                        blocked = deepcopy(scheduled)
                        blocked[index]["spec"]["template"]["spec"]["affinity"] = hard
                        reject(lambda d, name=name: worker(d, name), blocked, pod + ("affinity",), hard)
                for path, value in [
                    (("volumes",), [{"name": "other", "secret": {"secretName": name + "-secrets"}}]),
                    (("containers", 0, "envFrom"), [{"secretRef": {"name": name + "-secrets"}}]),
                    (("containers", 0, "command"), ["other"]),
                    (("initContainers",), [{"name": "other"}]),
                ]:
                    reject(lambda d, name=name: worker(d, name), docs, pod + path, value)
        reject(
            lambda d, name=name: worker(d, name),
            docs,
            (external, "spec", "data", 0, "remoteRef", "property"),
            "private-writer",
        )
        print(name, "worker mounts and secret references OK")
    fixtures = render(FIXTURE)
    require(len(fixtures) == 4, "unexpected objects")
    for scope in SCOPES:
        name = "mctl-agents-private-" + scope
        selected = [d for d in fixtures if d["metadata"]["name"] in (name, name + "-1234abcd")]
        spec = one(selected, "ClusterWorkflowTemplate")
        template(spec, scope)
        def submission(value, name=name):
            require(
                same_fields(value, {
                    "workflowTemplateRef": {"name": name, "clusterScope": True},
                    "arguments": {"parameters": [{"name": "execution_id", "value": "we_fixture_shared"}]},
                }),
                "unexpected submission",
            )

        workflow = one(selected, "Workflow")
        submission(workflow)
        reject(submission, workflow, ("workflowTemplateRef", "clusterScope"), 1)
        for d in selected:
            require(
                d["apiVersion"] == "argoproj.io/v1alpha1"
                and set(d) == {"apiVersion", "kind", "metadata", "spec"},
                "unexpected workflow document",
            )
            expected = name if d["kind"] == "ClusterWorkflowTemplate" else name + "-1234abcd"
            require(d["metadata"] == {"name": expected}, "unexpected metadata")
            if opts.export:
                (opts.export / f"{scope}-{d['kind']}.json").write_text(json.dumps(d))
        t = ("templates", 0)
        producer = (*t, "containerSet", "containers", 1)
        for path, value in [
            (("securityContext", "runAsNonRoot"), 1),
            (("activeDeadlineSeconds",), 1800.0),
            ((*t, "volumes", 1, "projected", "sources", 0, "serviceAccountToken", "expirationSeconds"), 600.0),
            (("automountServiceAccountToken",), True),
            (("podSpecPatch",), "{}"),
            ((*t, "outputs"), {"artifacts": []}),
            ((*t, "retryStrategy"), {"limit": 1}),
            ((*t, "volumes", 0, "hostPath"), {}),
            ((*producer, "name"), "main"),
            ((*producer, "envFrom"), [{"secretRef": {"name": "unexpected"}}]),
            ((*producer, "volumeMounts", 0, "subPath"), "control"),
            ((*producer, "volumeMounts", 0, "name"), "exchange"),
            ((*producer, "volumeMounts", 0, "subPath"), "source"),
            ((*producer, "volumeMounts", 1, "readOnly"), False),
            ((*producer, "volumeMounts", 1, "subPath"), "control"),
            ((*producer, "volumeMounts", 1, "mountPath"), "/job"),
            ((*producer, "volumeMounts", 1, "name"), "exchange"),
        ]:
            reject(lambda s, scope=scope: template(s, scope), spec, path, value)
        if opts.pods:
            pod = json.loads((opts.pods / f"{scope}-pod.json").read_text())
            pod_identity(pod["metadata"], scope)
            for path, value in [
                (("ownerReferences", 0, "uid"), "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
                (("ownerReferences", 0, "controller"), 1),
                (("ownerReferences", 0, "controller"), False),
                (("ownerReferences", 0, "name"), "other"),
                (("labels", "workflows.argoproj.io/workflow"), "other"),
                (("labels", "mctl.ai/scm-private-read"), "true"),
                (("namespace",), "other"),
            ]:
                reject(lambda meta, scope=scope: pod_identity(meta, scope), pod["metadata"], path, value)
            p = pod["spec"]
            require(
                set(p)
                == {
                    "volumes",
                    "initContainers",
                    "containers",
                    "restartPolicy",
                    "activeDeadlineSeconds",
                    "serviceAccountName",
                    "automountServiceAccountToken",
                    "securityContext",
                }
                and same_fields(p["securityContext"], spec["securityContext"])
                and type(p["activeDeadlineSeconds"]) is int
                and 0 < p["activeDeadlineSeconds"] <= spec["activeDeadlineSeconds"],
                "unexpected pod spec",
            )
            require(
                p["serviceAccountName"] == RUNNER and p["automountServiceAccountToken"] is False,
                "pod identity",
            )
            containers = p["initContainers"] + p["containers"]
            require(
                [c["name"] for c in p["initContainers"]] == ["init", "layout"],
                "unexpected init sequence",
            )
            mounts(containers, rendered=True)
            for idx, entry in enumerate(containers):
                if entry["name"] in ("init", "wait"):
                    reject(lambda items: mounts(items, rendered=True), containers,
                           (idx, "volumeMounts", 0, "readOnly"), 1)
            embedded = argo_template(spec)
            for c in containers:
                check_pod_container(c, scope, embedded)
                for idx, entry in enumerate(c["env"]):
                    if entry["name"] == "ARGO_TEMPLATE":
                        invalid = deepcopy(embedded)
                        mount = invalid["containerSet"]["containers"][1]["volumeMounts"][1]
                        require(mount.get("readOnly") is True, "missing source mount")
                        mount["readOnly"] = 1
                        reject(lambda v: check_pod_container(v, scope, embedded), c,
                               ("env", idx, "value"), json.dumps(invalid))
                for path, value in [
                    (("envFrom",), [{"secretRef": {"name": "other"}}]),
                    (
                        ("env", 0, "valueFrom"),
                        {"secretKeyRef": {"name": "other", "key": "key"}},
                    ),
                    (("env",), [*c["env"], {"name": "OTHER", "value": "fixture"}]),
                    (("env",), [*c["env"], c["env"][0]]),
                    (("image",), "fixture.invalid/unexpected"),
                    (("command",), ["unexpected"]),
                ]:
                    reject(
                        lambda v, scope=scope, embedded=embedded: check_pod_container(v, scope, embedded),
                        c,
                        path,
                        value,
                    )
            require(p["restartPolicy"] == "Never", "pod retry")
            volumes = {v["name"]: v for v in p["volumes"]}
            require(
                len(p["volumes"]) == 5
                and set(volumes) == {"job", "exchange", "var-run-argo", "tmp-dir-argo", "exec-sa-token"},
                "controller volume set",
            )
            for key in ("var-run-argo", "tmp-dir-argo"):
                require(
                    volumes[key] == {"name": key, "emptyDir": {}},
                    "unexpected Argo runtime volume",
                )
            for v in spec["templates"][0]["volumes"]:
                require(same_fields(volumes[v["name"]], v), "changed volume source")
            require(
                volumes["exec-sa-token"]
                == {
                    "name": "exec-sa-token",
                    "secret": {"secretName": EXECUTOR + ".service-account-token"},
                },
                "unexpected executor identity",
            )
            print(scope, "controller Pod OK")
        print(scope, "template, submission and negative cases OK")


if __name__ == "__main__":
    main()
