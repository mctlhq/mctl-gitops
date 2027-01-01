"""Egress boundary of the shared MCP runtime (mctlhq/.github#450).

The runtime may reach cluster DNS, its egress proxy and the database; the proxy
may reach DNS and public port 443, never this cluster's own addresses. The keys
that sign for the proxy are read through their own Vault roles, and nothing can
connect to the publisher. Each check also runs against the
MUTANTS below and must fail on every one.

Run: python3 tests/test_mcp_runtime_egress.py
"""
import base64
import copy
import hashlib
import ipaddress
import json
import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = ROOT / "platform-gitops/infra-components/mctl-platform"
RUNTIME, PROXY = "mctl-mcp-runtime", "mctl-mcp-egress"
DB_SECRETS = ROOT / "platform-gitops/infra-components/data/cnpg/shared/secrets.yaml"


KINDS = {"ConfigMap", "Deployment", "ExternalSecret", "Ingress", "Middleware", "NetworkPolicy", "PodDisruptionBudget", "SecretStore", "Service",
         "ServiceAccount"}


def load():
    objects = {}
    for ns in (RUNTIME, PROXY):
        files = sorted((BASE / ns).iterdir())
        assert files, f"no manifests for {ns}"
        # Argo CD also deploys .yml and .json, which nothing here would read.
        assert all(f.is_file() and f.suffix == ".yaml" for f in files), f"{ns}: something else than .yaml files"
        for f in files:
            for o in yaml.safe_load_all(f.read_text()):
                assert o["metadata"]["namespace"] == ns, f"{f}: wrong namespace"
                key = (ns, o["kind"], o["metadata"]["name"])
                assert key not in objects, f"duplicate {key}"
                assert o["kind"] in KINDS, f"{f}: this test knows nothing about a {o['kind']}"
                objects[key] = o
    # The store's side in the database's namespace, which holds much else.
    for o in yaml.safe_load_all(DB_SECRETS.read_text()):
        if o and o["metadata"]["name"].startswith(("mcp-", "mcpdecl-")):
            assert o["metadata"].get("namespace", "platform-db") == "platform-db", f"{DB_SECRETS}: wrong namespace"
            key = ("platform-db", o["kind"], o["metadata"]["name"])
            assert key not in objects, f"duplicate {key}"
            objects[key] = o
    return objects


def peer(ns, **labels):
    return {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": ns}},
            "podSelector": {"matchLabels": {k.replace("__", "/"): v for k, v in labels.items()}}}


def name(value):
    return {"app.kubernetes.io__name": value}


DNS = {"to": [peer("kube-system", **{"k8s-app": "kube-dns"})],
       "ports": [{"port": 53, "protocol": "UDP"}, {"port": 53, "protocol": "TCP"}]}
TO_PROXY = {"to": [peer(PROXY, **name("mcp-egress-proxy"))], "ports": [{"port": 3128, "protocol": "TCP"}]}


TO_STORE = {"to": [peer("platform-db", **{"cnpg.io__cluster": "shared-pg"})], "ports": [{"port": 5432, "protocol": "TCP"}]}
# The public key of each version of secret/mcp-runtime/grant-signer.
GRANT_KEYS = {1: "UttjnWY2tQyz/drg2vQB8WBC0Kx/1jfBsyAEtH7xZaA="}


def nodes(values=None):
    values = values or yaml.safe_load((ROOT / "platform-gitops/helm-charts/tenant/values.yaml").read_text())
    found = []

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                found.extend(x) if k == "nodePublicCIDRs" else walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(values)
    assert found, "no nodePublicCIDRs"
    return found


def origin_ip(terraform):
    """The assigned value, not one in a comment."""
    # One pass from left to right, so that a comment cannot open a heredoc, nor
    # a string or a heredoc a comment. Only the strings stay.
    code = re.sub(r'("(?:\\.|[^"\\\n])*")|(?:#|//)[^\n]*|/\*.*?\*/|<<-?(\w+)\n.*?^\s*\2$',
                  lambda m: m[1] or "", terraform, flags=re.S | re.M)
    found = re.findall(r'^\s*origin_ip\s*=\s*"([0-9.]+)"[ \t]*$', code, re.M)
    assert len(found) == 1, f"{len(found)} assignments of origin_ip"
    return found[0]


def load_balancer():
    return origin_ip((ROOT / "infrastructure/cloudflare/zones/mctl-ai/dns.tf").read_text()) + "/32"


def load_balancer_ipv6():
    """The whole /64: the provider assigns that to one machine."""
    f = ROOT / "infrastructure/k3s-preview/extra-manifests/cloudflare-origin-allowlist.yaml.tpl"
    found = set(re.findall(r"public IPv6 \(([0-9a-f:]+)\)", f.read_text()))
    assert len(found) == 1, f"{len(found)} IPv6 addresses of the load balancer"
    return ipaddress.ip_network(found.pop() + "/64", strict=False)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def check(objects):
    policies = {k: o["spec"] for k, o in objects.items() if k[1] == "NetworkPolicy"}
    assert set(policies) == {(RUNTIME, "NetworkPolicy", n) for n in ("default-deny", "runtime-ingress", "runtime-egress", "publisher-egress")} | {
        (PROXY, "NetworkPolicy", n) for n in ("default-deny", "proxy")}, "unexpected set of policies"
    for ns in (RUNTIME, PROXY):
        assert policies[ns, "NetworkPolicy", "default-deny"] == {
            "podSelector": {}, "policyTypes": ["Ingress", "Egress"]}, f"{ns}: no default-deny"
    for ns, n, app, types in ((RUNTIME, "runtime-ingress", "mcp-runtime", ["Ingress"]),
                              (RUNTIME, "runtime-egress", "mcp-runtime", ["Egress"]),
                              (RUNTIME, "publisher-egress", "mcp-publisher", ["Egress"]),
                              (PROXY, "proxy", "mcp-egress-proxy", ["Ingress", "Egress"])):
        spec_ = policies[ns, "NetworkPolicy", n]
        assert spec_["podSelector"] == {"matchLabels": {"app.kubernetes.io/name": app}}, f"{n} applies to other pods"
        assert spec_["policyTypes"] == types, f"{n}: wrong policyTypes"
        assert set(spec_) == {"podSelector", "policyTypes"} | {t.lower() for t in types}, f"{n}: unexpected field"
    egress = policies[RUNTIME, "NetworkPolicy", "runtime-egress"]
    assert egress["egress"] == [DNS, TO_PROXY, TO_STORE], "the runtime has another way out"
    assert policies[RUNTIME, "NetworkPolicy", "publisher-egress"]["egress"] == [DNS, TO_STORE], "another way out of the publisher"
    ingress = policies[RUNTIME, "NetworkPolicy", "runtime-ingress"]
    assert ingress["ingress"] == [{"from": [peer("traefik", **name("traefik"))],
                                   "ports": [{"port": 8080, "protocol": "TCP"}]}], "another way into the runtime"

    proxy = policies[PROXY, "NetworkPolicy", "proxy"]
    assert proxy["ingress"] == [{"from": [peer(RUNTIME, **name("mcp-runtime"))],
                                 "ports": [{"port": 3128, "protocol": "TCP"}]}], "another client of the proxy"
    assert proxy["egress"][0] == DNS and len(proxy["egress"]) == 2
    public = proxy["egress"][1]
    # The whole rule, so that nothing can stand next to the address block.
    excepted = public["to"][0]["ipBlock"]["except"]
    assert public == {"to": [{"ipBlock": {"cidr": "0.0.0.0/0", "except": excepted}}],
                      "ports": [{"port": 443, "protocol": "TCP"}]}, "another way out of the proxy"
    own = nodes() + [load_balancer()]
    closed = [ipaddress.ip_network(c) for c in excepted]
    for c in own + ["0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
                    "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4"]:
        assert any(ipaddress.ip_network(c).subnet_of(n) for n in closed), f"the policy lets the proxy reach {c}"

    (config_map_name,) = [k[2] for k in objects if k[:2] == (PROXY, "ConfigMap")]
    config_map = objects[PROXY, "ConfigMap", config_map_name]
    volumes = objects[PROXY, "Deployment", "mcp-egress-proxy"]["spec"]["template"]["spec"]["volumes"]
    want = "mcp-egress-proxy-" + digest(config_map["data"]["config.json"])
    assert config_map_name == want and volumes == [{"name": "config", "configMap": {"name": want}}], f"name the ConfigMap {want}"
    assert config_map.get("immutable") is True, "the config can change under a running proxy"
    raw = objects[PROXY, "ConfigMap", config_map_name]["data"]["config.json"]
    config = json.loads(raw)
    refuse = [ipaddress.ip_network(c) for c in config["refuse"]]
    for c in own:
        assert any(n.version == 4 and ipaddress.ip_network(c).subnet_of(n) for n in refuse), f"the proxy does not refuse {c}"
    v6 = load_balancer_ipv6()
    assert any(n.version == 6 and v6.subnet_of(n) for n in refuse), f"the proxy does not refuse {v6}"
    assert config["keys"] and all(len(base64.b64decode(k, validate=True)) == 32 for k in config["keys"]), "bad public key"
    # Every host that the runtime can reach is named here as well, so that a new
    # one is a decision and not a side effect.
    assert config["targets"] == [
        {"tenant": tenant, "endpoint": "probe", "target": target, "host": host} for tenant, target, host in (
            ("proof-a", "one", "example.com"), ("proof-a", "two", "www.example.com"), ("proof-b", "one", "www.example.org"))
    ] + [{"tenant": "admins", "endpoint": "assistants", "target": "mctl-api", "host": "api.mctl.ai"}], "another target"

    # A granted host needs no entry above, so who can grant is as much the policy.
    assert set(config["grants"]) == {"keys", "tenants"} and config["grants"]["tenants"] == ["admins"], \
        "others can grant a host"
    assert not set(config["grants"]["keys"]) & set(config["keys"]), "the runtime can grant"
    assert set(config) == {"keys", "refuse", "maxPending", "maxPerTenant", "targets", "grants"}

    pod = objects[PROXY, "Deployment", "mcp-egress-proxy"]["spec"]["template"]
    assert pod["metadata"]["labels"]["app.kubernetes.io/name"] == "mcp-egress-proxy"
    image = pod["spec"]["containers"][0]["image"]
    assert re.fullmatch(r"ghcr\.io/mctlhq/mctl-mcp-runtime:egress-proxy-[0-9a-f]{12}@sha256:[0-9a-f]{64}", image), image
    assert pod["spec"]["terminationGracePeriodSeconds"] > 35

    container = pod["spec"]["containers"][0]
    assert len(pod["spec"]["containers"]) == 1 and "initContainers" not in pod["spec"]
    assert "command" not in container and "args" not in container, "the proxy is started in another way"
    assert container["env"] == [{"name": "EGRESS_CONFIG", "value": "/config/config.json"},
                                {"name": "LISTEN_ADDR", "value": ":3128"}], "the proxy has other settings"

    assert spec(objects, RUNTIME, "SecretStore", "egress-signer") == {"provider": {"vault": {
        "server": "http://vault.vault.svc.cluster.local:8200", "path": "secret", "version": "v2",
        "auth": {"kubernetes": {"mountPath": "kubernetes", "role": "mcp-runtime-egress-signer",
                                "serviceAccountRef": {"name": "egress-signer-eso"}}}}}}, "the key's store has another identity"
    assert sorted(k for k in objects if k[1] in ("SecretStore", "ClusterSecretStore")) == [
        (RUNTIME, "SecretStore", "egress-signer"), (RUNTIME, "SecretStore", "grant-signer"),
        (RUNTIME, "SecretStore", "mcp-store"), ("platform-db", "SecretStore", "mcp-store")]
    # The same identity in Vault: the role's name, account and namespace, and
    # a policy for this one path.
    script = (ROOT / "scripts/mcp-runtime-egress-key.sh").read_text()
    for part in ("auth/kubernetes/role/mcp-runtime-egress-signer ", "bound_service_account_names=egress-signer-eso ",
                 f"bound_service_account_namespaces={RUNTIME} ", "policies=mcp-runtime-egress-signer "):
        assert part in script, f"the key script does not set {part}"
    for account in ("mcp-runtime", "egress-signer-eso"):
        assert objects[RUNTIME, "ServiceAccount", account]["automountServiceAccountToken"] is False
    signers = [k for k in objects if k[0] != "platform-db" and k[1] == "ExternalSecret" and k[2] != "ghcr-credentials"
               and k[2] not in STORE_SECRETS and not k[2].startswith("grant-signer-")]
    assert signers, "no signing key"
    for k in signers:
        version = k[2].removeprefix("egress-signer-")
        assert k[0] == RUNTIME and version.isdigit() and int(version) > 0, f"{k}: not a version of the key"
        assert objects[k]["spec"] == signing_key(k[2], "egress-signer", version), f"{k}: wrong spec"
    for ns in (RUNTIME, PROXY):
        assert "mcp-runtime/" not in json.dumps(objects[ns, "ExternalSecret", "ghcr-credentials"]["spec"])
    check_store(objects)
    check_runtime(objects)
    check_routes(objects)


def signing_key(target, store, version):
    """The ExternalSecret of one version of a signing key."""
    return {"refreshInterval": "1h", "secretStoreRef": {"kind": "SecretStore", "name": store},
            "target": {"name": target, "immutable": True, "creationPolicy": "Owner", "deletionPolicy": "Retain"},
            "data": [{"secretKey": "key.pem", "remoteRef": {
                "key": f"mcp-runtime/{store}", "property": "private_key", "version": version,
                "conversionStrategy": "Default", "decodingStrategy": "None", "metadataPolicy": "None"}}]}


def newest_grant_key(objects):
    return max((k[2] for k in objects if k[:2] == (RUNTIME, "ExternalSecret") and k[2].startswith("grant-signer-")),
               key=lambda n: int(n.rsplit("-", 1)[1]))


def rotated_grant_key(objects):
    """What the runbook makes of the objects to rotate the grant key."""
    old = newest_grant_key(objects)
    version = str(int(old.rsplit("-", 1)[1]) + 1)
    new = copy.deepcopy(objects[RUNTIME, "ExternalSecret", old])
    new["metadata"]["name"] = new["spec"]["target"]["name"] = f"grant-signer-{version}"
    new["spec"]["data"][0]["remoteRef"]["version"] = version
    objects[RUNTIME, "ExternalSecret", f"grant-signer-{version}"] = new
    publisher_pod(objects)["volumes"][0]["secret"]["secretName"] = f"grant-signer-{version}"
    # A stand-in where the key of that version is not known yet.
    key = GRANT_KEYS.setdefault(int(version), base64.b64encode(bytes([int(version)]) * 32).decode())
    edit_config(objects, lambda c: c["grants"].update(keys=[key]))
    return objects


SERVER = {"app.kubernetes.io/name": "mcp-runtime", "app.kubernetes.io/component": "server"}


# name: (database user, property in Vault)
STORE_SECRETS = {"mcp-store-runtime": ("mcp-runtime", "runtime-password"),
                 "mcp-store-publisher": ("mcp-publisher", "publisher-password"),
                 "mcp-store-owner": ("mcpdecl-owner", "owner-password")}
# The same passwords, for CloudNativePG.
DB_CREDS = {"mcp-runtime-db-creds": "runtime-password", "mcp-publisher-db-creds": "publisher-password",
            "mcpdecl-owner-db-creds": "owner-password"}
OWN_STORE = {"kind": "SecretStore", "name": "mcp-store"}


def password(prop):
    return [{"secretKey": "password", "remoteRef": {"key": "mcp-runtime/database", "property": prop}}]


def secret_env(n, **more):
    return {"name": "STORE_DSN", "valueFrom": {"secretKeyRef": {"name": n, "key": "dsn"} | more}}


def check_store(objects):
    """The database users, the grant key and the publisher that holds it."""
    for n, (user, prop) in STORE_SECRETS.items():
        s = spec(objects, RUNTIME, "ExternalSecret", n)
        assert s["secretStoreRef"] == OWN_STORE, "every namespace can read the shared store"
        assert s["data"] == password(prop)
        assert s["target"]["template"]["data"]["dsn"].startswith(
            f"postgres://{user}:{{{{ .password }}}}@shared-pg-rw.platform-db.svc.cluster.local:5432/mcpdecl?sslmode=require")
    for n, prop in DB_CREDS.items():
        s = spec(objects, "platform-db", "ExternalSecret", n)
        assert s["secretStoreRef"] == OWN_STORE, "every namespace can read the shared store"
        assert s["data"] == password(prop)
    for ns in (RUNTIME, "platform-db"):
        assert spec(objects, ns, "SecretStore", "mcp-store")["provider"]["vault"]["auth"] == {"kubernetes": {
            "mountPath": "kubernetes", "role": "mcp-runtime-store", "serviceAccountRef": {"name": "mcp-store-eso"}}}
        assert objects[ns, "ServiceAccount", "mcp-store-eso"]["automountServiceAccountToken"] is False
    assert spec(objects, RUNTIME, "SecretStore", "grant-signer")["provider"]["vault"]["auth"] == {"kubernetes": {
        "mountPath": "kubernetes", "role": "mcp-runtime-grant-signer", "serviceAccountRef": {"name": "grant-signer-eso"}}}
    grant_keys = [k[2] for k in objects if k[:2] == (RUNTIME, "ExternalSecret") and k[2].startswith("grant-signer-")]
    assert grant_keys, "no grant key"
    for n in grant_keys:
        version = n.removeprefix("grant-signer-")
        assert version.isdigit() and int(version) > 0, f"{n}: not a version of the key"
        assert spec(objects, RUNTIME, "ExternalSecret", n) == signing_key(n, "grant-signer", version), f"{n}: wrong spec"
    newest = newest_grant_key(objects)
    # The proxy must hold the public half of the key that the publisher signs with.
    proxy = json.loads(objects[config_name(objects)]["data"]["config.json"])
    version = int(newest.rsplit("-", 1)[1])
    assert version in GRANT_KEYS, f"add the public key of {newest} to GRANT_KEYS"
    assert proxy["grants"]["keys"] == [GRANT_KEYS[version]], "the proxy expects another grant key"
    script = (ROOT / "scripts/mcp-runtime-self-service-secrets.sh").read_text()
    for part in ("auth/kubernetes/role/mcp-runtime-grant-signer ", "bound_service_account_names=grant-signer-eso ",
                 f"bound_service_account_namespaces={RUNTIME} ", "policies=mcp-runtime-grant-signer ",
                 "auth/kubernetes/role/mcp-runtime-store ", "bound_service_account_names=mcp-store-eso ",
                 f"bound_service_account_namespaces={RUNTIME},platform-db ", "policies=mcp-runtime-store "):
        assert part in script, f"the secrets script does not set {part}"
    for account in ("mcp-publisher", "grant-signer-eso"):
        assert objects[RUNTIME, "ServiceAccount", account]["automountServiceAccountToken"] is False

    assert (RUNTIME, "Service", "mcp-publisher") not in objects
    pod = spec(objects, RUNTIME, "Deployment", "mcp-publisher")["template"]
    assert pod["metadata"]["labels"] == {"app.kubernetes.io/name": "mcp-publisher"}, "other policies apply to it"
    pod = pod["spec"]
    assert pod["serviceAccountName"] == "mcp-publisher" and pod["automountServiceAccountToken"] is False
    assert "hostNetwork" not in pod
    (container,), (init,) = pod["containers"], pod["initContainers"]
    image = spec(objects, RUNTIME, "Deployment", "mcp-runtime")["template"]["spec"]["containers"][0]["image"]
    assert container["image"] == init["image"] == image, "the publisher and the runtime parse differently"
    assert init["command"] == ["/publisher", "migrate"] and container["command"] == ["/publisher"]
    assert "args" not in container and "args" not in init
    assert "ports" not in container, "the publisher is meant to be reached"
    assert init["env"] == [secret_env("mcp-store-owner")]
    assert container["env"] == [
        secret_env("mcp-store-publisher"), {"name": "GRANT_KEY_FILE", "value": "/grant/key.pem"},
        {"name": "PUBLIC_BASE_URL", "value": "https://mctl.ai/servers"}, {"name": "TENANTS", "value": "admins"}], \
        "the publisher has other settings"
    assert pod["volumes"] == [{"name": "grant-signer", "secret": {"secretName": newest, "defaultMode": 0o440}}]


def check_runtime(objects):
    assert sorted(k[2] for k in objects if k[0] == RUNTIME and k[1] == "Deployment") == [
        "mcp-publisher", "mcp-runtime"], "another workload"
    ((config_map_name, config_map),) = [(k[2], o) for k, o in objects.items() if k[:2] == (RUNTIME, "ConfigMap")]
    raw = config_map["data"]["config.json"]
    want = "mcp-runtime-" + digest(raw)
    assert config_map_name == want, f"name the ConfigMap {want}"
    assert config_map.get("immutable") is True, "the config can change under a running runtime"
    config = json.loads(raw)
    digests = [e.pop("digest") for e in config["endpoints"]]
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in digests), "an endpoint without a pinned revision"
    assert config == {"proxy": f"http://mcp-egress-proxy.{PROXY}.svc.cluster.local:3128", "keyFile": "/egress/key.pem",
                      "mustBeClosed": ["10.43.0.10:9153"],
                      "endpoints": [{"tenant": "admins", "endpoint": "assistants"}]}, "another proxy, key or endpoint"

    deployment = spec(objects, RUNTIME, "Deployment", "mcp-runtime")
    # The probe pods carry the name too. Without the second label the Service
    # would send requests to them.
    assert deployment["selector"] == {"matchLabels": SERVER} and deployment["template"]["metadata"]["labels"] == SERVER
    assert spec(objects, RUNTIME, "Service", "mcp-runtime")["selector"] == SERVER, "the Service selects other pods"
    assert spec(objects, RUNTIME, "PodDisruptionBudget", "mcp-runtime")["selector"] == {"matchLabels": SERVER}
    pod = deployment["template"]["spec"]
    # The guard dials the address in KUBERNETES_SERVICE_HOST, so nothing may set
    # it, and a pod on the host's network has no policy.
    assert set(pod) == {"serviceAccountName", "automountServiceAccountToken", "enableServiceLinks", "imagePullSecrets",
                        "terminationGracePeriodSeconds", "topologySpreadConstraints", "securityContext", "containers",
                        "volumes"}, "unexpected field in the runtime's pod"
    assert pod["serviceAccountName"] == "mcp-runtime" and pod["automountServiceAccountToken"] is False
    assert pod["terminationGracePeriodSeconds"] > 40
    assert len(pod["containers"]) == 1, "another container"
    container = pod["containers"][0]
    assert set(container) == {"name", "image", "env", "ports", "securityContext", "readinessProbe", "livenessProbe",
                              "resources", "volumeMounts"}, "unexpected field in the runtime's container"
    assert re.fullmatch(r"ghcr\.io/mctlhq/mctl-mcp-runtime:runtime-[0-9a-f]{12}@sha256:[0-9a-f]{64}",
                        container["image"]), container["image"]
    assert container["env"] == [{"name": "RUNTIME_CONFIG", "value": "/config/config.json"},
                                {"name": "GOMEMLIMIT", "value": "300MiB"},
                                secret_env("mcp-store-runtime")], "the runtime has other settings"
    assert container["readinessProbe"]["httpGet"]["path"] == "/readyz", "a pod with a way out stays in the Service"
    assert container["volumeMounts"] == [{"name": "config", "mountPath": "/config", "readOnly": True},
                                         {"name": "signer", "mountPath": "/egress", "readOnly": True}]
    secret = pod["volumes"][1].get("secret", {}).get("secretName")
    assert pod["volumes"] == [{"name": "config", "configMap": {"name": want}},
                              {"name": "signer", "secret": {"secretName": secret, "defaultMode": 0o440}}], "other volumes"
    assert (RUNTIME, "ExternalSecret", secret) in objects and secret.startswith("egress-signer-"), "no such signing key"


# Public address of each endpoint: tenant, endpoint, host, path.
ROUTES = [("admins", "assistants", "mctl.ai", "/assistants/mcp")]


def check_routes(objects):
    """The runtime trusts the header, so each address must bind to its own endpoint."""
    names = {f"{tenant}-{endpoint}" for tenant, endpoint, _, _ in ROUTES}
    assert {k for k in objects if k[1] in ("Ingress", "Middleware")} == {
        (RUNTIME, "Ingress", n) for n in names | {"published"}} | {(RUNTIME, "Middleware", n) for n in names | {"ratelimit", "published"}}, "another route"
    assert spec(objects, RUNTIME, "Middleware", "ratelimit") == {"rateLimit": {
        "average": 10, "period": "1s", "burst": 20,
        "sourceCriterion": {"requestHeaderName": "CF-Connecting-IP"}}}, "another rate limit"
    for tenant, endpoint, host, path in ROUTES:
        n = f"{tenant}-{endpoint}"
        assert spec(objects, RUNTIME, "Middleware", n) == {"headers": {"customRequestHeaders": {
            "Mctl-Mcp-Endpoint": f"{tenant}/{endpoint}"}}}, f"{n}: bound to another endpoint"
        # A missing middleware would let the client name the endpoint.
        assert objects[RUNTIME, "Ingress", n]["metadata"].get("annotations") == {
            "traefik.ingress.kubernetes.io/router.middlewares":
                f"{RUNTIME}-ratelimit@kubernetescrd,{RUNTIME}-{n}@kubernetescrd"}, f"{n}: other middlewares"
        assert spec(objects, RUNTIME, "Ingress", n) == {
            "ingressClassName": "traefik", "tls": [{"hosts": [host]}],
            "rules": [{"host": host, "http": {"paths": [{"path": path, "pathType": "Exact", "backend": {
                "service": {"name": "mcp-runtime", "port": {"name": "http"}}}}]}}]}, f"{n}: another address"
        # The Ingress has no wave of its own (annotations above), so it is in 0.
    # The runtime drops the client's header under this prefix, but a pod of an
    # older release would trust it, so the route removes it too.
    assert spec(objects, RUNTIME, "Middleware", "published") == {"headers": {"customRequestHeaders": {
        "Mctl-Mcp-Endpoint": ""}}}, "the published route keeps or sets the client's header"
    assert objects[RUNTIME, "Ingress", "published"]["metadata"].get("annotations") == {
        "traefik.ingress.kubernetes.io/router.middlewares":
            f"{RUNTIME}-ratelimit@kubernetescrd,{RUNTIME}-published@kubernetescrd"}
    assert spec(objects, RUNTIME, "Ingress", "published") == {
        "ingressClassName": "traefik", "tls": [{"hosts": ["mctl.ai"]}],
        "rules": [{"host": "mctl.ai", "http": {"paths": [{"path": "/servers/", "pathType": "Prefix", "backend": {
            "service": {"name": "mcp-runtime", "port": {"name": "http"}}}}]}}]}, "another published address"
    for n in names | {"ratelimit", "published"}:
        annotations = objects[RUNTIME, "Middleware", n]["metadata"].get("annotations", {})
        assert int(annotations.get("argocd.argoproj.io/sync-wave", 0)) < 0, "a route is there before its middleware"


def route(objects):
    return spec(objects, RUNTIME, "Ingress", "admins-assistants")


def middleware(objects, n="admins-assistants"):
    return spec(objects, RUNTIME, "Middleware", n)


def spec(objects, ns, kind, n):
    return objects[ns, kind, n]["spec"]


def config_name(objects):
    return next(k for k in objects if k[:2] == (PROXY, "ConfigMap"))


def edit_config(objects, change):
    config_map = objects.pop(config_name(objects))
    config = json.loads(config_map["data"]["config.json"])
    change(config)
    raw = config_map["data"]["config.json"] = json.dumps(config)
    # Keep the name right, or it would hide what the mutant is about.
    name_ = "mcp-egress-proxy-" + digest(raw)
    objects[PROXY, "ConfigMap", name_] = config_map
    spec(objects, PROXY, "Deployment", "mcp-egress-proxy")["template"]["spec"]["volumes"][0]["configMap"]["name"] = name_


def edit_runtime(objects, change):
    (key,) = [k for k in objects if k[:2] == (RUNTIME, "ConfigMap")]
    config_map = objects.pop(key)
    config = json.loads(config_map["data"]["config.json"])
    change(config)
    raw = config_map["data"]["config.json"] = json.dumps(config)
    name_ = "mcp-runtime-" + digest(raw)
    objects[RUNTIME, "ConfigMap", name_] = config_map
    runtime_pod(objects)["volumes"][0]["configMap"]["name"] = name_


def runtime_pod(objects):
    return spec(objects, RUNTIME, "Deployment", "mcp-runtime")["template"]["spec"]


def signer(objects):
    """The newest version, whatever its number is."""
    names = [k[2] for k in objects if k[:2] == (RUNTIME, "ExternalSecret") and k[2].startswith("egress-signer-")]
    return spec(objects, RUNTIME, "ExternalSecret", max(names, key=lambda n: int(n.rsplit("-", 1)[1])))


def kubernetes_auth(objects):
    return spec(objects, RUNTIME, "SecretStore", "egress-signer")["provider"]["vault"]["auth"]["kubernetes"]


def publisher_pod(objects):
    return spec(objects, RUNTIME, "Deployment", "mcp-publisher")["template"]["spec"]


def publisher_on(objects, secret, rotate=False):
    if rotate:
        rotated_grant_key(objects)
    publisher_pod(objects)["volumes"][0]["secret"]["secretName"] = secret


ANY = {"namespaceSelector": {}}
MUTANTS = {
    "publisher with a port": lambda o: publisher_pod(o)["containers"][0].update(ports=[{"containerPort": 8080}]),
    "publisher of another tenant": lambda o: publisher_pod(o)["containers"][0]["env"][3].update(value="admins,labs"),
    "a way into the publisher": lambda o: spec(o, RUNTIME, "NetworkPolicy", "publisher-egress").update(
        policyTypes=["Ingress", "Egress"], ingress=[{}]),
    "publisher may go anywhere": lambda o: spec(o, RUNTIME, "NetworkPolicy", "publisher-egress")["egress"].append({}),
    "any database": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress")["egress"][2]["to"][0].pop("podSelector"),
    "another may grant": lambda o: edit_config(o, lambda c: c["grants"]["keys"].append(c["keys"][0])),
    "grants for every tenant": lambda o: edit_config(o, lambda c: c["grants"]["tenants"].append("labs")),
    "grant key from the shared store": lambda o: spec(o, RUNTIME, "ExternalSecret", newest_grant_key(o))["secretStoreRef"].update(
        kind="ClusterSecretStore", name="vault-backend"),
    "owner of the database in the publisher": lambda o: publisher_pod(o)["containers"][0]["env"][0]["valueFrom"]["secretKeyRef"].update(
        name="mcp-store-owner"),
    "database password from the shared store": lambda o: spec(o, "platform-db", "ExternalSecret", "mcp-publisher-db-creds")[
        "secretStoreRef"].update(kind="ClusterSecretStore", name="vault-backend"),
    "connection string from the shared store": lambda o: spec(o, RUNTIME, "ExternalSecret", "mcp-store-owner")[
        "secretStoreRef"].update(kind="ClusterSecretStore", name="vault-backend"),
    "a runtime may start without its store": lambda o: runtime_pod(o)["containers"][0]["env"][2]["valueFrom"][
        "secretKeyRef"].update(optional=True),
    "publisher still on the old grant key": lambda o: publisher_on(o, newest_grant_key(o), rotate=True),
    "proxy still on the old grant key": lambda o: edit_config(
        rotated_grant_key(o), lambda c: c["grants"].update(keys=[GRANT_KEYS[1]])),
    "grant key of an unrecorded version": lambda o: (publisher_on(o, "grant-signer-9", rotate=True), o.update(
        {(RUNTIME, "ExternalSecret", "grant-signer-9"): {"spec": signing_key("grant-signer-9", "grant-signer", "9")}}),
        edit_config(o, lambda c: c["grants"].update(keys=[None]))),
    "grant key version not pinned": lambda o: spec(o, RUNTIME, "ExternalSecret", newest_grant_key(o))["data"][0][
        "remoteRef"].pop("version"),
    "published route keeps the client's header": lambda o: o[RUNTIME, "Ingress", "published"]["metadata"]["annotations"].update(
        {"traefik.ingress.kubernetes.io/router.middlewares": f"{RUNTIME}-ratelimit@kubernetescrd"}),
    "published route names an endpoint": lambda o: middleware(o, "published")["headers"]["customRequestHeaders"].update(
        {"Mctl-Mcp-Endpoint": "admins/assistants"}),
    "published paths elsewhere": lambda o: spec(o, RUNTIME, "Ingress", "published")["rules"][0]["http"]["paths"][0].update(path="/"),
    "runtime default-deny gone": lambda o: o.pop((RUNTIME, "NetworkPolicy", "default-deny")),
    "runtime default-deny without egress": lambda o: spec(o, RUNTIME, "NetworkPolicy", "default-deny").update(policyTypes=["Ingress"]),
    "additional policy": lambda o: o.update({(RUNTIME, "NetworkPolicy", "x"): {"spec": {"podSelector": {}, "egress": [{}]}}}),
    "runtime may go anywhere": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress")["egress"].append({}),
    "any pod of the proxy namespace": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress")["egress"][1]["to"][0].pop("podSelector"),
    "every port of the proxy": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress")["egress"][1].pop("ports"),
    "any DNS server": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress")["egress"][0].pop("to"),
    "anyone into the runtime": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-ingress")["ingress"][0]["from"].append(ANY),
    "anyone into the proxy": lambda o: spec(o, PROXY, "NetworkPolicy", "proxy")["ingress"][0]["from"].append(ANY),
    "proxy to every port": lambda o: spec(o, PROXY, "NetworkPolicy", "proxy")["egress"][1].pop("ports"),
    "selector next to the address block": lambda o: spec(o, PROXY, "NetworkPolicy", "proxy")["egress"][1]["to"][0].update(podSelector={}),
    "unknown field in a policy": lambda o: spec(o, RUNTIME, "NetworkPolicy", "runtime-egress").update(ingress=[{}]),
    "config edited under its old name": lambda o: o[config_name(o)]["data"].update(
        {"config.json": o[config_name(o)]["data"]["config.json"] + " "}),
    "config not immutable": lambda o: o[config_name(o)].pop("immutable"),
    "proxy with another config": lambda o: spec(o, PROXY, "Deployment", "mcp-egress-proxy")["template"]["spec"][
        "volumes"][0]["configMap"].update(name="mcp-egress-proxy"),
    "another target of a synthetic tenant": lambda o: edit_config(o, lambda c: c["targets"].append(
        {"tenant": "proof-a", "endpoint": "probe", "target": "three", "host": "example.net"})),
    "target of a tenant": lambda o: edit_config(o, lambda c: c["targets"].append({"tenant": "labs"})),
    "no key": lambda o: edit_config(o, lambda c: c.update(keys=[])),
    "refuse without IPv6": lambda o: edit_config(o, lambda c: c.update(refuse=[r for r in c["refuse"] if ":" not in r])),
    "refuse another IPv6 network": lambda o: edit_config(o, lambda c: c.update(
        refuse=[r if ":" not in r else "2001:db8::/64" for r in c["refuse"]])),
    "key from the shared store": lambda o: signer(o).update(
        secretStoreRef={"kind": "ClusterSecretStore", "name": "vault-backend"}),
    "key version not pinned": lambda o: signer(o)["data"][0]["remoteRef"].pop("version"),
    "another version than the name says": lambda o: signer(o)["data"][0]["remoteRef"].update(version="99"),
    "key not immutable": lambda o: signer(o)["target"].pop("immutable"),
    "store with another role": lambda o: kubernetes_auth(o).update(role="external-secrets"),
    "store with another account": lambda o: kubernetes_auth(o)["serviceAccountRef"].update(name="mcp-runtime"),
    "another store": lambda o: o.update({(RUNTIME, "SecretStore", "x"): {"spec": {}}}),
    "proxy with other arguments": lambda o: spec(o, PROXY, "Deployment", "mcp-egress-proxy")["template"]["spec"]["containers"][0].update(args=["x"]),
    "another endpoint": lambda o: edit_runtime(o, lambda c: c["endpoints"].append(dict(c["endpoints"][0], endpoint="x"))),
    "endpoint without a digest": lambda o: edit_runtime(o, lambda c: c["endpoints"][0].update(digest="")),
    "one address for the guard": lambda o: edit_runtime(o, lambda c: c.pop("mustBeClosed")),
    "route bound to another endpoint": lambda o: middleware(o)["headers"]["customRequestHeaders"].update(
        {"Mctl-Mcp-Endpoint": "admins/x"}),
    "route without the binding": lambda o: o[RUNTIME, "Ingress", "admins-assistants"]["metadata"]["annotations"].update(
        {"traefik.ingress.kubernetes.io/router.middlewares": f"{RUNTIME}-ratelimit@kubernetescrd"}),
    "route without a middleware": lambda o: o[RUNTIME, "Ingress", "admins-assistants"]["metadata"].pop("annotations"),
    "binding gone": lambda o: o.pop((RUNTIME, "Middleware", "admins-assistants")),
    "binding after the route": lambda o: o[RUNTIME, "Middleware", "admins-assistants"]["metadata"].pop("annotations"),
    "rate limit after the route": lambda o: o[RUNTIME, "Middleware", "ratelimit"]["metadata"].pop("annotations"),
    "no rate limit": lambda o: middleware(o, "ratelimit")["rateLimit"].update(average=0),
    "route for every path": lambda o: route(o)["rules"][0]["http"]["paths"][0].update(pathType="Prefix"),
    "route on another host": lambda o: route(o)["rules"][0].update(host="api.mctl.ai"),
    "route for every host": lambda o: route(o).update(defaultBackend={"service": {"name": "mcp-runtime", "port": {"name": "http"}}}),
    "second route": lambda o: o.update({(RUNTIME, "Ingress", "x"): copy.deepcopy(o[RUNTIME, "Ingress", "admins-assistants"])}),
    "another proxy": lambda o: edit_runtime(o, lambda c: c.update(proxy="http://example.com:3128")),
    "runtime config not immutable": lambda o: [v for k, v in o.items() if k[:2] == (RUNTIME, "ConfigMap")][0].pop("immutable"),
    "runtime with another config": lambda o: runtime_pod(o)["volumes"][0]["configMap"].update(name="x"),
    "runtime with a key that does not exist": lambda o: runtime_pod(o)["volumes"][1]["secret"].update(secretName="egress-signer-99"),
    "runtime with the registry's credentials as key": lambda o: runtime_pod(o)["volumes"][1]["secret"].update(
        secretName="ghcr-credentials"),
    "runtime on the host's network": lambda o: runtime_pod(o).update(hostNetwork=True),
    "runtime with another account": lambda o: runtime_pod(o).update(serviceAccountName="egress-signer-eso"),
    "guard looks elsewhere": lambda o: runtime_pod(o)["containers"][0]["env"].append(
        {"name": "KUBERNETES_SERVICE_HOST", "value": "192.0.2.1"}),
    "guard looks elsewhere, from a Secret": lambda o: runtime_pod(o)["containers"][0].update(envFrom=[{}]),
    "second container": lambda o: runtime_pod(o)["containers"].append({}),
    "runtime with other arguments": lambda o: runtime_pod(o)["containers"][0].update(args=["x"]),
    "runtime image without digest": lambda o: runtime_pod(o)["containers"][0].update(
        image="ghcr.io/mctlhq/mctl-mcp-runtime:latest"),
    "always ready": lambda o: runtime_pod(o)["containers"][0]["readinessProbe"]["httpGet"].update(path="/healthz"),
    "Service selects the probe pods": lambda o: spec(o, RUNTIME, "Service", "mcp-runtime")["selector"].pop(
        "app.kubernetes.io/component"),
    "second workload": lambda o: o.update({(RUNTIME, "Deployment", "x"): {"spec": {}}}),
    "image without digest": lambda o: spec(o, PROXY, "Deployment", "mcp-egress-proxy")["template"]["spec"]["containers"][0].update(
        image="ghcr.io/mctlhq/mctl-mcp-runtime:latest"),
}


def without(i):
    return lambda o: spec(o, PROXY, "NetworkPolicy", "proxy")["egress"][1]["to"][0]["ipBlock"]["except"].pop(i)


def main():
    objects = load()
    check(objects)
    # A rotation as the runbook describes it must pass, and the one after it.
    rotated = rotated_grant_key(copy.deepcopy(objects))
    check(rotated)
    check(rotated_grant_key(rotated))
    mutants = dict(MUTANTS)
    for i, c in enumerate(spec(objects, PROXY, "NetworkPolicy", "proxy")["egress"][1]["to"][0]["ipBlock"]["except"]):
        mutants[f"proxy may reach {c}"] = without(i)
    for ns, n in ((RUNTIME, "runtime-ingress"), (RUNTIME, "runtime-egress"), (PROXY, "proxy")):
        mutants[f"{n} for every pod"] = lambda o, ns=ns, n=n: spec(o, ns, "NetworkPolicy", n).update(podSelector={})
        mutants[f"{n} without policyTypes"] = lambda o, ns=ns, n=n: spec(o, ns, "NetworkPolicy", n).update(policyTypes=[])
    for own in nodes() + [load_balancer()]:
        mutants[f"proxy does not refuse {own}"] = lambda o, own=own: edit_config(o, lambda c: c.update(
            refuse=[r for r in c["refuse"] if ":" in r or not ipaddress.ip_network(own).subnet_of(ipaddress.ip_network(r))]))
    old, new = 'origin_ip = "192.0.2.1"', 'origin_ip = "192.0.2.2"'
    for comment in (f"# {old}", f"// {old}", f"/*\n{old}\n*/", f"x = <<-EOT\n  {old}\n  EOT"):
        assert origin_ip(f"{comment}\n  {new}\n") == "192.0.2.2", f"read from a comment: {comment}"
    for opener in ("# <<EOT", "// <<EOT", 'x = "<<EOT"', "# /*", 'x = "/*"', 'x = "https://y"'):
        assert origin_ip(f"{opener}\n{new}\nx = <<EOT\n*/\nEOT\n") == "192.0.2.2", f"skipped after: {opener}"
    assert nodes({"a": [{"nodePublicCIDRs": ["192.0.2.3/32"]}]}) == ["192.0.2.3/32"], "nodes() skips lists"
    try:
        origin_ip(f'{old} == "" ? "192.0.2.2" : "192.0.2.1"\n')
    except AssertionError:
        pass
    else:
        raise SystemExit("read an address from an expression")
    for label, change in mutants.items():
        mutant = copy.deepcopy(objects)
        change(mutant)
        try:
            check(mutant)
        except AssertionError:
            continue
        raise SystemExit(f"mutant not noticed: {label}")
    print(f"ok, {len(mutants)} mutants noticed")


if __name__ == "__main__":
    main()
