"""Render S3 fixtures and real worker charts. No API client or cluster access."""

import argparse
import json
import subprocess
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = "scripts/tests/fixtures/private-devloop"
RUNNER = "mctl-agents-private-runner"
EXECUTOR = "mctl-agents-private-executor"
TOKEN = {"audience": "mctl-api-agent-run", "expirationSeconds": 600, "path": "token"}
SCOPES = ("investigate", "implement")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def render(chart, *args):
    raw = subprocess.check_output(["helm", "template", "test", chart, *args], cwd=ROOT)
    return list(yaml.safe_load_all(raw))


def one(docs, kind):
    items = [doc for doc in docs if doc["kind"] == kind]
    require(len(items) == 1, f"expected one {kind}")
    return items[0]["spec"]


def worker(docs, name):
    pod = one(docs, "Deployment")["template"]["spec"]
    require(pod.get("automountServiceAccountToken") is False, "worker automount")
    require(not pod.get("initContainers") and len(pod["containers"]) == 1, "unexpected worker containers")
    container = pod["containers"][0]
    secret = name + "-secrets"
    require(container.get("envFrom") == [{"secretRef": {"name": secret}}], "unknown worker envFrom")
    for env in container.get("env", []):
        require(
            ("valueFrom" not in env and "TOKEN" not in env["name"].upper())
            or env == {"name": "GITHUB_TOKEN_FILE", "value": "/var/run/secrets/github/GITHUB_TOKEN"},
            "unexpected worker credential",
        )
    for volume in pod.get("volumes", []):
        if set(volume) == {"name", "emptyDir"}:
            continue
        require(
            name == "mctl-agents-worker"
            and volume
            == {
                "name": "github-token",
                "secret": {"secretName": secret, "items": [{"key": "GITHUB_TOKEN", "path": "GITHUB_TOKEN"}]},
            },
            "unexpected worker volume",
        )
    external = one(docs, "ExternalSecret")
    require(
        external["target"] == {"name": secret, "creationPolicy": "Owner"} and not external.get("dataFrom"),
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
        require(expected.get(entry["secretKey"]) == (ref["key"], ref["property"]), "worker secret remapped")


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
            require(volumes[-len(runtime) :] == runtime, "unexpected Argo runtime mounts")
            volumes = volumes[: -len(runtime)]
        if name in ("init", "wait"):
            require(
                volumes
                == [
                    {
                        "name": "exec-sa-token",
                        "readOnly": True,
                        "mountPath": "/var/run/secrets/kubernetes.io/serviceaccount",
                    }
                ],
                "executor mount leak",
            )
            continue
        expected = [{"name": "job", "mountPath": "/job"}]
        if name == "controller":
            expected.append({"name": "exchange", "mountPath": "/var/run/secrets/mctl-api", "readOnly": True})
        elif name == "producer":
            expected = [
                {"name": "job", "mountPath": "/workspace", "subPath": "workspace"},
                {"name": "job", "mountPath": "/source", "subPath": "source", "readOnly": True},
            ]
        require(volumes == expected, f"unexpected {name} mounts")
        ctx = c["securityContext"]
        require(
            ctx
            == {
                "runAsUser": 10002 if name == "producer" else 10001,
                "runAsGroup": 20000,
                "readOnlyRootFilesystem": True,
                "allowPrivilegeEscalation": False,
                "capabilities": {"drop": ["ALL"]},
            },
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
        and spec["activeDeadlineSeconds"] == 1800,
        "retention",
    )
    require(
        spec["securityContext"]
        == {"runAsNonRoot": True, "fsGroup": 20000, "seccompProfile": {"type": "RuntimeDefault"}},
        "pod context",
    )
    require(spec["arguments"] == {"parameters": [{"name": "execution_id"}]}, "job parameters")
    (t,) = spec["templates"]
    require(
        set(t) == {"name", "volumes", "initContainers", "containerSet"}
        and t["name"] == spec["entrypoint"] == "isolated",
        "unexpected step or output",
    )
    require(
        t["volumes"]
        == [
            {"name": "job", "emptyDir": {"medium": "Memory", "sizeLimit": "256Mi"}},
            {"name": "exchange", "projected": {"sources": [{"serviceAccountToken": TOKEN}]}},
        ],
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path)
    parser.add_argument("--pods", type=Path)
    opts = parser.parse_args()
    workers = sorted((ROOT / "platform-gitops/services/admins").glob("mctl-agents-worker*"))
    require(
        [p.name for p in workers]
        == ["mctl-agents-worker", "mctl-agents-worker-exec", "mctl-agents-worker-implement"],
        "review new worker identities",
    )
    for suffix in ("", "-exec", "-implement"):
        name = "mctl-agents-worker" + suffix
        docs = render(
            "platform-gitops/helm-charts/base-service",
            "-f",
            f"platform-gitops/services/admins/{name}/values.yaml",
        )
        worker(docs, name)
        index = next(i for i, d in enumerate(docs) if d["kind"] == "Deployment")
        reject(
            lambda d, name=name: worker(d, name),
            docs,
            (index, "spec", "template", "spec", "volumes"),
            [{"name": "exchange", "projected": {}}],
        )
        external = next(i for i, d in enumerate(docs) if d["kind"] == "ExternalSecret")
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
        require(
            one(selected, "Workflow")
            == {
                "workflowTemplateRef": {"name": name, "clusterScope": True},
                "arguments": {"parameters": [{"name": "execution_id", "value": "we_fixture_shared"}]},
            },
            "unexpected submission",
        )
        for d in selected:
            expected = name if d["kind"] == "ClusterWorkflowTemplate" else name + "-1234abcd"
            require(d["metadata"] == {"name": expected}, "unexpected metadata")
            if opts.export:
                (opts.export / f"{scope}-{d['kind']}.json").write_text(json.dumps(d))
        t = ("templates", 0)
        producer = (*t, "containerSet", "containers", 1)
        for path, value in [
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
            p = json.loads((opts.pods / f"{scope}-pod.json").read_text())["spec"]
            require(
                p["serviceAccountName"] == RUNNER and p["automountServiceAccountToken"] is False, "pod identity"
            )
            mounts(p["initContainers"] + p["containers"], rendered=True)
            require(p["restartPolicy"] == "Never", "pod retry")
            volumes = {v["name"]: v for v in p["volumes"]}
            require(
                len(p["volumes"]) == 5
                and set(volumes) == {"job", "exchange", "var-run-argo", "tmp-dir-argo", "exec-sa-token"},
                "controller volume set",
            )
            for key in ("var-run-argo", "tmp-dir-argo"):
                require(volumes[key] == {"name": key, "emptyDir": {}}, "unexpected Argo runtime volume")
            for v in spec["templates"][0]["volumes"]:
                require(volumes[v["name"]] == v, "changed volume source")
            require(
                volumes["exec-sa-token"]["secret"]["secretName"] == EXECUTOR + ".service-account-token",
                "unexpected executor identity",
            )
            controller = next(c for c in p["containers"] if c["name"] == "controller")
            require(controller["args"] == [scope, "we_fixture_shared"], "execution substitution")
            print(scope, "controller Pod OK")
        print(scope, "template, submission and negative cases OK")


if __name__ == "__main__":
    main()
