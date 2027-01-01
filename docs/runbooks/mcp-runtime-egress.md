# Egress boundary of the MCP runtime

The shared MCP runtime calls hosts that tenants choose. This boundary makes its
egress proxy the only way out (mctlhq/.github#450, "Controlled egress").
The runtime serves one endpoint of our own, `admins/assistants`, at
`https://mctl.ai/assistants/mcp`.

| What | Where |
|---|---|
| Namespaces and Applications | `platform-gitops/bootstrap/templates/mctl-platform/mctl-mcp-runtime-egress.yaml` |
| Runtime side: policies, ServiceAccount, signing key | `platform-gitops/infra-components/mctl-platform/mctl-mcp-runtime/` |
| Runtime: config, Deployment, Service | `platform-gitops/infra-components/mctl-platform/mctl-mcp-runtime/runtime.yaml` |
| Public addresses of the endpoints | `platform-gitops/infra-components/mctl-platform/mctl-mcp-runtime/ingress.yaml` |
| Proxy side: policies, config, Deployment | `platform-gitops/infra-components/mctl-platform/mctl-mcp-egress/` |
| Publisher, store access and its secrets | `mctl-mcp-runtime/publisher.yaml` and `store.yaml` |
| Store database and roles | `platform-gitops/infra-components/data/cnpg/shared/`, database `mcpdecl` |
| Vault policies | `vault-config/vault-policy-mcp-runtime-egress-signer.hcl`, `vault-policy-mcp-runtime-grant-signer.hcl`, `vault-policy-mcp-runtime-store.hcl` |
| Test | `tests/test_mcp_runtime_egress.py` |
| Source | `cmd/runtime`, `cmd/publisher`, `endpoints/` and `cmd/egress-proxy` in mctlhq/mctl-mcp-runtime (private) |

A runtime pod reaches cluster DNS and the proxy on port 3128. Every request to
the proxy carries an assertion, signed with the runtime's Ed25519 key, that
names tenant, endpoint, target and host. The proxy holds only the public half.
It refuses a host that is not the one of the asserted target, resolves the name
itself, and refuses private addresses and this cluster's own public ones.

DNS stays a side channel: a pod can encode data in the names it looks up.

## First deployment

1. The owner logs in to Vault and creates the key. The script applies the Vault
   policy and role as well, and prints only the version and the public key.

   ```bash
   VAULT_ADDR=https://secrets.mctl.ai vault login -no-print -method=oidc -path=mctl
   ```

   ```bash
   VAULT_ADDR=https://secrets.mctl.ai scripts/mcp-runtime-egress-key.sh
   ```

2. The public key goes into `keys` in `mctl-mcp-egress/proxy.yaml`. Merge.
3. Run the proof below. Only when it is green may a separate change enable
   network targets.

## Bypass proof

```bash
scripts/mcp-runtime-egress-proof.py
```

It needs a kubeconfig that may create namespaces and pods, and takes a few
minutes. Run it again after any change to the policies, the proxy, the CNI or
the nodes. It compares the cluster with this checkout first, so run it from an
up-to-date main after Argo CD has synced. The script's header describes its four phases. A `note` line in the
output says how long an address was still open after a pod started: kube-router
applies policies to a new pod late. The runtime does not serve before that: it
dials the Kubernetes API and the metrics port of CoreDNS itself and answers 503
until both are closed. It goes on checking, so without its policies it leaves the
Service (`/readyz` is 503, and the log says `mcpdecl.direct_egress_open`, or
`_unknown` if the proxy does not answer).

If the script was killed, its namespace `mctl-mcp-egress-control` and, in
`mctl-mcp-runtime`, the pods and ConfigMaps with the label
`mctl.ai/purpose=egress-proof` are left over and can be deleted.

## Publishing without a release

The operator publishes an API that needs no credentials through
`mcp-publisher`. The request format and the API are described in
`docs/proposals/self-service.md` of mctlhq/mctl-mcp-runtime. The publisher has
no login and no Service; the port-forward, with the operator's cluster rights,
is the only way in. Do not add a Service, an Ingress or a probe that connects to
it.

```bash
kubectl -n mctl-mcp-runtime port-forward deploy/mcp-publisher 8099:8080
```

An endpoint is served at `https://mctl.ai/servers/<tenant>/<endpoint>/mcp` as
soon as it is published. It needs no entry in `proxy.yaml`: the publisher signs
a grant for its host, and the proxy accepts grants for the tenants in
`grants.tenants`.

The Secrets behind it are made once, after a Vault login:

```bash
VAULT_ADDR=https://secrets.mctl.ai scripts/mcp-runtime-self-service-secrets.sh
```

To take a published endpoint offline, withdraw it with
`DELETE /endpoints/<tenant>/<endpoint>`. A grant does not expire: a runtime that
is taken over can still reach every host that was ever granted. To end all
grants, write the next version of the grant key in Vault, add an ExternalSecret
`grant-signer-2` in `store.yaml`, point the volume of `publisher.yaml` at it,
and replace the key in `grants.keys` of `proxy.yaml` and add it to
`GRANT_KEYS` in `tests/test_mcp_runtime_egress.py` under its version. The script prints the public key of the
version given as its argument. Then publish each endpoint
again.

## Changes

- **Config.** The proxy reads it at start. The ConfigMap is immutable and
  named after the hash of its content. After an edit, change its name in both
  places in `proxy.yaml`; the test prints it. The same holds for the runtime's
  ConfigMap in `runtime.yaml`.
- **An endpoint.** Its definition is in the runtime's image and its digest in
  `runtime.yaml`. Each host it calls is one entry of `targets` in `proxy.yaml`.
  Its public address is an Ingress in `ingress.yaml` with its own Middleware,
  which names the tenant and the endpoint. The test holds the list of all three.
  Enable the target before the endpoint, or its tools fail until the proxy has
  rolled out, and the endpoint before its address.
- **A new node or load balancer.** Add its public address to
  `networkpolicy.yaml` and to `refuse` in `proxy.yaml`. The test compares both
  with the node list of the tenant chart.
- **Key rotation.** `scripts/mcp-runtime-egress-key.sh <current version>` writes
  the next version. Add the new public key next to the old one and roll out the
  proxy. Then add an ExternalSecret `egress-signer-<version>` next to the old one
  in `mctl-mcp-runtime/identity.yaml`, and run the proof: it signs with the
  newest version. Then let the runtime mount the new Secret. The Secrets are
  immutable, so a pod signs with the version that its spec names. Remove the old
  ExternalSecret and the old public key last, when no runtime pod names the old
  Secret.
- **Leaked key.** Write the next version of the key and *replace* the old public
  key in `keys` with the new one, in one change. Do not empty the list: the
  proxy refuses to start without a key, so the old pods would stay and accept
  the leaked one. An old pod accepts it until the rollout has replaced it; check
  that with `kubectl rollout status deployment/mcp-egress-proxy -n mctl-mcp-egress`.
  The runtime has no egress until it signs with the new version.

## Rollback

To take one endpoint offline, remove its Ingress, or withdraw it if it was
published without a release.

For the whole runtime, remove the Ingresses, then scale it to zero in
`runtime.yaml` (and remove its PodDisruptionBudget), and wait until its pods are
gone. Only then remove or relax the policies. Deleting the Applications does not
delete their resources.
