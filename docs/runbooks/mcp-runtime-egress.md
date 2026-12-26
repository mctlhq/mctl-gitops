# Egress boundary of the MCP runtime

The shared MCP runtime calls hosts that tenants choose. This boundary makes its
egress proxy the only way out (mctlhq/.github#450, "Controlled egress"). The
runtime itself is not deployed yet, and no tenant target is enabled.

| What | Where |
|---|---|
| Namespaces and Applications | `platform-gitops/bootstrap/templates/mctl-platform/mctl-mcp-runtime-egress.yaml` |
| Runtime side: policies, ServiceAccount, signing key | `platform-gitops/infra-components/mctl-platform/mctl-mcp-runtime/` |
| Proxy side: policies, config, Deployment | `platform-gitops/infra-components/mctl-platform/mctl-mcp-egress/` |
| Vault policy | `vault-config/vault-policy-mcp-runtime-egress-signer.hcl` |
| Test | `tests/test_mcp_runtime_egress.py` |
| Proxy source | `cmd/egress-proxy` in mctlhq/mctl-mcp-runtime (private) |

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
applies policies to a new pod late. The runtime must not serve before that.

If the script was killed, its namespace `mctl-mcp-egress-control` and the pods
with the label `mctl.ai/purpose=egress-proof` in `mctl-mcp-runtime` are left
over and can be deleted.

## Changes

- **Config.** The proxy reads it at start. The ConfigMap is immutable and
  named after the hash of its content. After an edit, change its name in both
  places in `proxy.yaml`; the test prints it.
- **A new node or load balancer.** Add its public address to
  `networkpolicy.yaml` and to `refuse` in `proxy.yaml`. The test compares both
  with the node list of the tenant chart.
- **Key rotation.** `scripts/mcp-runtime-egress-key.sh <current version>` writes
  the next version. Add the new public key next to the old one and roll out the
  proxy. Then raise `version` in `mctl-mcp-runtime/identity.yaml` and wait for
  the Secret: `kubectl get externalsecret egress-signer -n mctl-mcp-runtime`
  must be Ready, with a `status.syncedResourceVersion` that starts with the new
  `metadata.generation`. Restart the runtime only after that, or it loads the
  old key. Remove the old public key last, when every runtime pod is younger
  than `status.refreshTime` and the proof is green.
- **Leaked key.** Remove its public key from `keys` first: the proxy then
  refuses every assertion made with it, and the runtime loses its egress until
  the rotation is complete.

## Rollback

Disable network targets first, and wait until no replica reports them enabled
and no call is in flight. Only then remove or relax the policies. Deleting the
Applications does not delete their resources.
