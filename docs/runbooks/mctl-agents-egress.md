# mctl-agents egress proxy (issue #2159, gap G1 of mctl-agents#807)

Every mctl-agents ExecutionProfile declares `permissions.network:
approved-providers-only`. The cluster CNI (flannel + kube-router) matches
NetworkPolicy by IP only, so the hostname allowlist lives in a forward proxy
(`agent-egress-proxy`, Squid, namespace `mctl-agents-egress`) and a later
NetworkPolicy forces agent pods through it.

**Today nothing is enforced.** The proxy allows every host, and agent pods
have no egress NetworkPolicy, so a pod that ignores `HTTPS_PROXY` reaches the
internet directly and leaves no trace in any log.

## Rollout status

| Stage | State | What it does |
|---|---|---|
| A1. Proxy | live since 2026-10-26 (#2161) | Proxy forwards everything and logs every host. |
| A2. Route | live since 2026-10-26 (#2163, reverted by #2164, re-landed the same day with the `wait-egress-proxy` init container) | Agent step containers set `HTTP(S)_PROXY`. No agent NetworkPolicy. Agent reach is unchanged. |
| A3. Evidence | 2026-12-24, this document | 14 days of the access log read back; stage B drafted behind a flag that is off. |
| B. Allowlist | **drafted, off** | Squid allows CONNECT :443 to the observed hosts only. One value turns it on. |
| C. Enforce | not started | `argo-workflows/config/networkpolicy-agents-egress.yaml`: default-deny egress for pods labelled `app.kubernetes.io/name: mctl-agents`. Needs the probe below first. |

Stage B must not be turned on before the owner answers the open question
below. Stage C is a separate PR after the probe.

## Open question for the owner (blocks stage B)

**Do agents keep general web access, or lose it?**

The `implementer-default`, `issue-investigator-default` and
`service-agent-default` profiles grant `WebFetch` and `WebSearch`. WebFetch
fetches whatever URL the model chooses, so it cannot be put on a host
allowlist: either the proxy allows every host for those agents, or WebFetch
to anything outside the list fails.

What the log says: in 14 days and about 250,000 proxied connections, four
went to hosts that look like ad hoc fetches (`www.deeplearning.ai`,
`www.educative.io`, `fullstackdeeplearning.com` within two seconds from one
issue-investigator run, `claude.com` from another). No implementer run
fetched an arbitrary host.

| Option | Effect | Cost |
|---|---|---|
| 1. Lose it (the draft as written) | The four hosts above are refused. WebFetch still works for allowlisted hosts (GitHub, the scout feed sites). | An investigator that wants an external page gets a tool error and has to work without it. |
| 2. Lose it and remove `WebFetch` from the three profiles | Same reach as option 1, but the model is not offered a tool that mostly fails. | Profile change in the same rollout; each changed profile needs its version bumped. |
| 3. Keep it | The proxy stays allow-all for every agent (Squid cannot tell agent kinds apart: it sees a pod IP). Stage B is not turned on; stage C would then only force traffic through a proxy that logs it. | The exfiltration path #2159 is about stays open: a prompt-injected agent can send its tokens to any host. |

`WebSearch` is a separate matter and not decided by this proxy: to our
knowledge the search runs on the model provider's side and reaches the agent
through `api.anthropic.com`, so the proxy neither sees nor blocks it. That was
not verified here. Whether agents keep it is a profile decision.

## Where the proxy lives

| Piece | Path |
|---|---|
| Namespace and Application `mctl-agents-egress-proxy` | `platform-gitops/bootstrap/templates/mctl-platform/mctl-agents-egress-proxy.yaml` (root-app renders only these two; the gitops#1925 sync deadlock is why) |
| Stage A manifests (synced today) | `platform-gitops/infra-components/mctl-platform/mctl-agents-egress-proxy/`: `proxy.yaml` (ConfigMap `agent-egress-proxy` with `squid.conf`, Deployment with 2 replicas, PDB, Service `agent-egress-proxy:3128`), `networkpolicy.yaml` |
| Stage B manifests (not synced) | `platform-gitops/infra-components/mctl-platform/mctl-agents-egress-proxy-allowlist/`, same objects |
| Stage switch | `mctlAgentsEgressProxy.allowlist.enabled` in `platform-gitops/bootstrap/values.yaml` |
| Clients | the eight agent CWFTs in `platform-gitops/argo-workflows/cluster-templates/` (`cwft-mctl-agents-{implement,investigate,shepherd,run,scout,reconcile,usage-collector,approve}.yaml`), all in namespace `argo-workflows` |
| Test | `tests/test_agent_egress_proxy_allowlist.py`, fixture `tests/fixtures/agent_egress_proxy/observed-hosts.tsv` |

How pods are pointed at it: each step container that talks to the network
sets `HTTPS_PROXY`, `HTTP_PROXY` and the lowercase pair to
`http://agent-egress-proxy.mctl-agents-egress.svc.cluster.local:3128`,
`NO_PROXY` to the cluster ranges (`.svc`, `.cluster.local`, `10.43.0.0/16`,
`10.0.0.0/8`, `kubernetes.default`, localhost) and
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`. Git over ssh goes to
`ssh.github.com:443` through a `socat` `ProxyCommand`. A `wait-egress-proxy`
init container holds the pod until the proxy accepts a TCP connect
(kube-router admits a new pod IP into the proxy's ingress set a few seconds
late). The proxy's own ingress policy admits only pods in `argo-workflows`
labelled `app.kubernetes.io/name: mctl-agents`.

Not pointed at it:

- The Argo `init` and `wait` executor containers of every agent pod. They
  reach Cloudflare R2 (artifacts, logs) and the Kubernetes API directly.
- The `assert-attempt` and `assert-exit-code` steps, which do no network I/O.
- `wft-lifecycle-bootstrap.yaml`, whose pods carry the agent label but set no
  proxy env.

Squid runs as uid 13 on a read-only root filesystem with all capabilities
dropped; the image is pinned by digest. Its access log goes to stdout and
Promtail ships it to Loki:

    {namespace="mctl-agents-egress", app="agent-egress-proxy", stream="stdout"}

A line looks like
`<epoch> <ms> <client pod IP> TCP_TUNNEL/200 <bytes> CONNECT <host>:443 - HIER_DIRECT/<ip> -`.
Lines with `error:transaction-end-before-headers` are the kubelet's TCP
probes, two every five seconds, and carry no host.

## Observed traffic (2026-12-10 to 2026-12-24)

Window: 2026-12-10T16:00Z to 2026-12-24T16:00Z. That is all Loki has: it
keeps 14 days (`retention_period: 336h`), and the proxy has run since
2026-10-26, so six weeks of earlier log are gone.

Every one of the 250,837 requests was `CONNECT <host>:443` answered
`TCP_TUNNEL/200`. No plain HTTP request, no other port, no denied or failed
request, and no line the parser could not read.

| # | Host | Requests | First seen (UTC) | Last seen (UTC) | Workload | Stage B draft |
|---|---|---|---|---|---|---|
| 1 | `api.github.com` | 133116 | 2026-12-10T16:09:43Z | 2026-12-24T15:54:42Z | all agent kinds | allow |
| 2 | `productionresultssa<N>.blob.core.windows.net` | 93125 | 2026-12-10T16:21:14Z | 2026-12-24T15:29:27Z | not attributed. GitHub Actions log and artifact storage; at least 23 accounts, N = 0-19 and 30-32 | allow, by one anchored regex |
| 3 | `dl-cdn.alpinelinux.org` | 8536 | 2026-12-10T16:09:08Z | 2026-12-24T15:56:04Z | alpine steps of every CWFT (`apk add`) | allow |
| 4 | `api.mctl.ai` | 8449 | 2026-12-10T16:09:41Z | 2026-12-24T15:54:37Z | not attributed (`MCTL_API_BASE_URL` in implement, investigate, run, shepherd, usage-collector) | allow |
| 5 | `ssh.github.com` | 4333 | 2026-12-10T16:09:18Z | 2026-12-24T15:55:10Z | clone and push steps (ssh over 443) | allow |
| 6 | `api.anthropic.com` | 2295 | 2026-12-10T16:11:33Z | 2026-12-24T15:15:35Z | model-running steps | allow |
| 7 | `cafe.github.com` | 425 | 2026-12-10T19:27:47Z | 2026-12-24T13:26:18Z | scout, shepherd and usage-collector pods (pod IP match). Purpose not identified | allow |
| 8 | `github.com` | 110 | 2026-12-10T20:05:28Z | 2026-12-24T08:02:35Z | scout (release feeds) and git or gh over https | allow |
| 9 | `registry.npmjs.org` | 50 | 2026-12-10T20:25:20Z | 2026-12-12T10:38:13Z | implementer pods (pod IP match inside the window, not time-exact) | allow |
| 10 | `api.telegram.org` | 18 | 2026-12-10T20:56:08Z | 2026-12-24T06:41:13Z | notify steps | allow |
| 11 | `platform.claude.com` | 15 | 2026-12-11T06:40:24Z | 2026-12-24T06:40:21Z | scout | allow |
| 12-36 | 25 scout hosts, 14 requests each: `backstage.io`, `blog.argoproj.io`, `blog.cloudflare.com`, `blog.github.com`, `blog.modelcontextprotocol.io`, `cloudnative-pg.io`, `engineering.atspotify.com`, `feed.infoq.com`, `forgejo.org`, `github.blog`, `go.dev`, `grafana.com`, `itnext.io`, `kubernetes.io`, `netflixtechblog.com`, `opentelemetry.io`, `opentofu.org`, `planet.postgresql.org`, `temporal.io`, `thenewstack.io`, `valkey.io`, `victoriametrics.com`, `www.anthropic.com`, `www.hashicorp.com`, `www.hetzner.com` | 350 | 2026-12-11T06:40:18Z | 2026-12-24T06:40:21Z | scout, once a day. All but `blog.github.com` are enabled sources in mctl-agents `agents/_scout/sources.yaml`; `blog.github.com` is a redirect target | allow |
| 37 | `proxy.golang.org` | 6 | 2026-12-11T09:24:11Z | 2026-12-11T09:25:56Z | implementer pod (pod IP match, not time-exact) | allow |
| 38 | `nodejs.org` | 2 | 2026-12-12T00:00:52Z | 2026-12-12T00:01:02Z | daily orchestrator pod (pod IP and start time match). Purpose not identified | **hold** |
| 39 | `npm.pkg.github.com` | 1 | 2026-12-12T10:38:05Z | same | implementer pod (same client as `registry.npmjs.org`) | allow |
| 40 | `sum.golang.org` | 1 | 2026-12-11T09:24:11Z | same | implementer pod (same client and second as `proxy.golang.org`) | allow |
| 41 | `storage.googleapis.com` | 1 | 2026-12-11T09:24:11Z | same | implementer pod (same client and second as `proxy.golang.org`). A generic bucket host | **hold** |
| 42 | `claude.com` | 1 | 2026-12-21T00:09:51Z | same | issue-investigator pod | **hold** |
| 43 | `fullstackdeeplearning.com` | 1 | 2026-12-20T14:06:31Z | same | issue-investigator pod | **hold** |
| 44 | `www.deeplearning.ai` | 1 | 2026-12-20T14:06:29Z | same | issue-investigator pod (same pod) | **hold** |
| 45 | `www.educative.io` | 1 | 2026-12-20T14:06:30Z | same | issue-investigator pod (same pod) | **hold** |

45 rows, 67 distinct hosts counting the storage accounts one by one. The
machine-readable copy is `tests/fixtures/agent_egress_proxy/observed-hosts.tsv`.

All eight agent kinds ran inside the window (pods seen by `kube_pod_info`:
approve, implement, investigate, reconcile, run including the incident and
daily crons, scout, shepherd, usage-collector), so no kind is missing from
the table for lack of a run.

### What this table does not show

- **Direct connections.** The log holds only what a client chose to send
  through the proxy. The Argo executors go direct by design, and anything
  else in an agent pod that ignores `HTTPS_PROXY` goes direct too. There is
  no egress NetworkPolicy on agent pods and kube-router keeps no flow log, so
  such traffic is not observable today. The table is "what was proxied", not
  "everything agents reached".
- **Anything older than 14 days**, and anything that did not happen in these
  14 days: an implementer run on a Python repository (`pypi.org`,
  `files.pythonhosted.org`), tarball downloads (`codeload.github.com`,
  `objects.githubusercontent.com`, `raw.githubusercontent.com`). The earlier
  manifest-derived inventory expected those; none was seen. They are not on
  the draft allowlist and would be refused on first use.
- **The workload.** A log line carries the client pod IP, not the workflow.
  Attribution above was done by hand for selected hosts by joining the IP
  with `kube_pod_info` at that minute. Pod IPs are reused, so only a
  time-exact match is firm; the rest say so.
- **HTTP requests.** A row counts CONNECT tunnels. Squid does not look inside
  TLS, so paths and request counts are unknown, and the host is the name the
  client asked for.
- **Log completeness.** Whether Promtail dropped lines in the window was not
  checked.
- **First seen.** A first-seen time a few minutes after the window start
  means "older than the window", not "first use".

### How it was read

Through the Grafana Loki datasource, read-only. One query over 14 days times
out, so the window was split into four 84 hour instant queries
(`endRfc3339` 2026-12-24T16:00Z, 2026-12-21T04:00Z, 2026-12-17T16:00Z,
2026-12-14T04:00Z):

    sum by (method, url, result) (count_over_time(
      {namespace="mctl-agents-egress", app="agent-egress-proxy", stream="stdout"}
        != "transaction-end-before-headers"
        | regexp "^\\S+\\s+\\d+ (?P<client>\\S+) (?P<result>\\S+) \\d+ (?P<method>\\S+) (?P<url>\\S+) "
      [84h]))

A line the regexp does not match would show up as a series without labels;
there was none. First and last seen come from `min_over_time` and
`max_over_time` of the epoch (`| unwrap ts`) over the first and last 24
hours, and over the one window a rare host appears in. Run the queries one
at a time: Loki is a single replica, and two at once time out.

## Stage B: the allowlist draft

`mctl-agents-egress-proxy-allowlist/proxy.yaml` replaces the stage A
`http_access allow all` with:

- `acl allowed_hosts dstdomain -n ...`, exact names, grouped by purpose with
  a comment per group: model provider, MCTL control plane, GitHub,
  notifications, OS packages, language registries, scout feeds.
- `acl allowed_patterns dstdom_regex -n -i ^productionresultssa[0-9]+\.blob\.core\.windows\.net$`
  for the GitHub Actions storage accounts. A `.blob.core.windows.net` suffix
  would admit every Azure storage account, an attacker's included.
- `http_access allow CONNECT allowed_hosts`, the same for the pattern, then
  `http_access deny all`. Plain HTTP is refused altogether, because none was
  observed. The port, link-local and loopback denies stay in front.
- `acl to_ip_literal dstdom_regex -n ^[0-9.]+$ ^\[` with `http_access deny
  to_ip_literal` in front of the allows. See the next section.

### Requests that name an IP address

A host allowlist can be walked around with `CONNECT <ip>:443`. When the
request names an address and the name does not match, Squid looks up the PTR
record of that address and matches `dstdomain` and `dstdom_regex` against it
(Squid documentation of `acl`: "a reverse lookup is tried if a IP based URL
is used and no match is found"). The owner of an address writes its PTR, so
an address whose PTR says `api.github.com` would pass a list that holds
`api.github.com`. That is the exfiltration path this issue is about.

The draft closes it twice, and either guard is enough alone:

- every `allowed_hosts` and `allowed_patterns` line carries `-n` ("disable
  lookups and address type conversions"), so no reverse lookup happens;
- `http_access deny to_ip_literal` refuses any destination written as an
  IPv4 or bracketed IPv6 address before the allow rules are reached. No
  request in the 14 days named an address, so nothing observed is lost.

The test plays the attacker: for a request that names an address it lets a
name ACL without `-n` match whenever that would get the request through, and
it fails if a line loses `-n`, if the deny is missing, narrowed or moved
behind the allows, or if `CONNECT 203.0.113.10:443` or the IPv6 equivalent
would be allowed. This is a model written from the Squid documentation. It
has **not** been checked against a running Squid; rollout step 3 does that.

### Hosts held back

| Host | Why it is not on the list |
|---|---|
| `www.deeplearning.ai`, `www.educative.io`, `fullstackdeeplearning.com`, `claude.com` | Ad hoc fetches by issue-investigator runs. Allowing them one by one is pointless; this is the open question above. |
| `nodejs.org` | Two requests from one daily-orchestrator pod at start. What asked for it is unknown. |
| `storage.googleapis.com` | One request next to a Go module download. It fronts every public Google Cloud Storage bucket, so allowing it allows a great deal. If Go builds turn out to need it, that is a decision, not a default. |

`cafe.github.com` is on the list although its purpose is unknown: it is a
GitHub name, about thirty requests a day come from three agent kinds, and
refusing it could break all three. Identify the client before stage C.

### Why two directories and a bootstrap value

The proxy is plain manifests synced by a directory Application, and CI runs
kubeconform over `infra-components/` as raw YAML, so it cannot become a Helm
chart with a template flag. The only place a values flag can act is the
bootstrap chart that renders the Application, so the flag selects the
directory. The cost is a copy of the Deployment, PDB, Service and
NetworkPolicies; the test fails when the copies differ in anything but
`squid.conf` and the `mctl.ai/squid-config-revision` annotation. Once stage B
has held for a while, a follow-up PR moves the allowlist into the original
directory and removes the copy and the flag.

The test renders both values itself, so the one-line flip passes CI; a
checked-in value that is missing or not a boolean fails it.

With the flag off the rendered bootstrap chart is byte-identical to the one
before this change, and the stage A directory is untouched.

### Stage B rollout

Before turning it on:

1. The owner has answered the open question, and the list reflects it.
2. Re-read the log (queries above) if the table is more than a few days old,
   and compare the scout hosts with mctl-agents `agents/_scout/sources.yaml`.
   Add what is new: a row in the fixture and a name in `squid.conf`.
3. Check the config with the pinned image. This has **not** been done for the
   draft: the test models the rules but is not Squid. In any container
   runtime, with the image digest from `proxy.yaml` and the stage B
   `squid.conf` mounted:
   - `squid -k parse -f /etc/squid/squid.conf` exits 0 without warnings about
     the `acl` lines (`-n -i` on the pattern line is the documented order,
     but it was not parsed here);
   - start it and send four requests by hand: `CONNECT api.github.com:443`
     answers 200, `CONNECT example.com:443` answers 403, and both
     `CONNECT 1.1.1.1:443` and `CONNECT [2606:4700:4700::1111]:443` answer
     403. The last two confirm the IP-literal deny on real Squid. A request
     that gets no answer is not a 403.

   A config Squid refuses does not take the proxy down. The Deployment rolls
   one pod at a time (2 replicas, default RollingUpdate: one surge pod, none
   unavailable), so the new pod crash-loops, the rollout stalls, and the two
   old pods keep serving **allow-all**. The flag then reads `true` while
   nothing is enforced. That is why the watch below checks what is running
   and does not stop at "no denials in the log".
4. Pick a time with no implementer run in flight.
5. The flag is a one-line change in `platform-gitops/bootstrap/values.yaml`,
   and the auto-merge guard (`protected_re` in
   `.github/workflows/auto-merge.yml`) does not cover that file or the two
   proxy directories. Before the flip, the owner decides whether to add them
   (with the matching case in `tests/test_auto_merge_protected_paths.py`),
   so that turning the allowlist off, or widening it, always needs a human
   merge. Not done in the draft PR.

Turn it on: one PR that sets `mctlAgentsEgressProxy.allowlist.enabled: true`
in `platform-gitops/bootstrap/values.yaml`. root-app re-renders the
Application with the new path; Argo CD updates the ConfigMap and the pod
annotation in place and the Deployment rolls.

Watch. An empty `TCP_DENIED` query is not evidence that the allowlist is on:
it reads the same when the old allow-all pods are still serving. Three
positive checks, all of which must hold:

1. The rollout finished:

       kubectl -n mctl-agents-egress rollout status deploy/agent-egress-proxy --timeout=300s

   A timeout here means the stall described in step 3: allow-all is still
   serving. Read the new pod's log, then roll back.
2. Every running proxy pod carries the stage B revision. Two lines, both
   ending in `2-allowlist Running`; a third pod, or a line with `1`, is an
   unfinished rollout:

       kubectl -n mctl-agents-egress get pods -l app.kubernetes.io/name=agent-egress-proxy \
         -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.metadata.annotations.mctl\.ai/squid-config-revision}{" "}{.status.phase}{"\n"}{end}'

3. The proxy refuses an unlisted host. The proxy admits only pods in
   `argo-workflows` labelled `app.kubernetes.io/name: mctl-agents`, so the
   request comes from a throwaway pod there (the alpine digest is the one
   the CWFTs pin; whether namespace policy admits such a pod was not
   tried):

       kubectl -n argo-workflows run egress-check --rm -i --restart=Never \
         --labels app.kubernetes.io/name=mctl-agents --image=<alpine:3.19 digest> -- sh -c '
           P=agent-egress-proxy.mctl-agents-egress.svc.cluster.local
           for h in api.github.com:443 example.com:443 1.1.1.1:443; do
             for i in 1 2 3 4; do
               printf "%s " "$h"
               { printf "CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n" "$h" "$h"; sleep 3; } \
                 | nc -w 6 "$P" 3128 | head -n 1
               echo
             done
           done'

   Expected: every `api.github.com:443` line shows `200`, every
   `example.com:443` and `1.1.1.1:443` line shows `403`. Four tries per
   host because the Service spreads requests over both pods. A line with no
   status (the first seconds of a new pod, before kube-router admits its IP)
   is "no answer": repeat it, do not count it as a refusal. Any `200` for
   `example.com` or `1.1.1.1` means allow-all is still being served.

Then, in the log, denials now show up as they happen:

    {namespace="mctl-agents-egress", app="agent-egress-proxy", stream="stdout"} |= "TCP_DENIED"

Then one run of each agent kind. A denial for a host that a run needs is
fixed by a PR to the list (plus an annotation bump), not by turning the
proxy off, unless runs are failing now.

Roll back: set the value to `false` again. The Application returns to the
stage A directory and the Deployment rolls back to allow-all. Runs that
failed in between are re-triggered by hand.

## Stage C: the bypass probe (plan, nothing applied)

Stage C claims that an agent pod cannot reach the internet except through the
proxy. Three things are unknown and only a live probe answers them:

1. Does a NetworkPolicy on this CNI actually stop a labelled pod's direct
   egress, from its first second? (The proxy's ingress set is known to lag a
   new pod by a few seconds. If egress lags the same way, a pod has an open
   window at start.)
2. Does a workflow-level `podSpecPatch` reach the Argo `init` and `wait`
   containers, so the executors can use the proxy for R2? If not, stage C
   needs an ipBlock for Cloudflare's ranges, which is much weaker.
3. Does the candidate rule set leave the pod what it needs: DNS, the
   Kubernetes API after Service DNAT, the OTel collector, mctl-api?

Each run creates two pods and depends on one NetworkPolicy, so each run
needs its own owner GO. Record every run; a later run never replaces an earlier result.

### What to apply

A policy that selects only a probe label, so no real agent pod is affected.
The rules are the stage C candidate. Apply it by a PR that adds it to
`platform-gitops/argo-workflows/config/` (and remove it by reverting that
PR), or with `kubectl apply` if the owner prefers.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: egress-probe-2159
  namespace: argo-workflows
spec:
  podSelector:
    matchLabels:
      mctl.ai/egress-probe: "2159"
  policyTypes: [Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: kube-system}
      ports: [{port: 53, protocol: UDP}, {port: 53, protocol: TCP}]
    # Kubernetes API. Service DNAT happens before egress filtering here, so
    # kubernetes.default:443 is matched as the control-plane subnet on 6443
    # (measured for helm-charts/tenant).
    - to: [{ipBlock: {cidr: 10.255.0.0/24}}]
      ports: [{port: 6443, protocol: TCP}]
    - to:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: monitoring}
          podSelector:
            matchLabels: {app.kubernetes.io/name: opentelemetry-collector}
      ports: [{port: 4318, protocol: TCP}]
    - to:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: mctl-api}
          podSelector:
            matchLabels: {app.kubernetes.io/name: mctl-api}
      ports: [{port: 8080, protocol: TCP}]
    - to:
        - namespaceSelector:
            matchLabels: {kubernetes.io/metadata.name: mctl-agents-egress}
          podSelector:
            matchLabels: {app.kubernetes.io/name: agent-egress-proxy}
      ports: [{port: 3128, protocol: TCP}]
```

Two pods per run, both in `argo-workflows`, both created after the policy (in
runs that have one) is in place:

- **The Workflow pod**: a one-step Workflow. Question 2 is about the executor
  containers, so it cannot be a bare pod.
- **The bare pod**: no init containers, the startup sampler below as its only
  container, `restartPolicy: Never`, the same labels, image and security
  context. It exists for the start of question 1. In a Workflow pod Argo puts
  its own `init` container in front of every template init container (v3.7.14,
  `workflowpod.go`), so a probe container declared in the template cannot
  cover the time `init` runs. In the bare pod nothing runs
  before the sampler. (Whether namespace policy admits a bare pod here was not
  tried.)

The Workflow pod:

- `podMetadata.labels`: `app.kubernetes.io/name: mctl-agents` (the proxy's
  ingress policy admits only that label) and `mctl.ai/egress-probe: "2159"`
  (what the probe policy selects). For the control run, leave the second
  label out.
- `podSpecPatch`: add `HTTPS_PROXY`, `NO_PROXY` (the values the CWFTs use)
  and a marker `EGRESS_PROBE=1` to `initContainers[name=init]` and
  `containers[name=wait]`.
- Template init containers, in this order: `probe-startup` (the startup
  sampler, same image and security context as the main container), then
  `wait-egress-proxy` from the CWFTs. The order is the point:
  `wait-egress-proxy` holds the pod for as long as the proxy is unreachable,
  up to about 90 seconds, and a check that starts after it misses exactly the
  window question 1 asks about.
- Main container: the pinned `alpine:3.19` digest the CWFTs use, with the
  security context of their `wait-egress-proxy` init container (uid 65534,
  non-root, read-only root filesystem, all capabilities dropped) plus an
  `emptyDir` at `/tmp`, and `activeDeadlineSeconds: 600` (the
  deadline covers the whole pod: 60 seconds of sampling and up to 90 of proxy
  wait come before this container). It writes its
  result lines to `/tmp/result.txt` and declares that file as an output
  artifact, which makes the `wait` container upload to R2.
- **Nothing is installed.** The script uses only what busybox in that image
  provides (`nc`, `nslookup`, `printf`, `head`, `sleep`). `apk add` needs
  root and a writable root filesystem, which this container does not have,
  and a probe that first has to fetch a package through the path it is
  testing cannot tell a broken proxy from a broken probe. The CWFT steps
  that do call `apk add` run as uid 0 for that reason; the probe does not
  copy them.
- No secret is mounted and no token is used. Set
  `automountServiceAccountToken: false` on both the Workflow pod and the bare
  pod: Kubernetes mounts the default ServiceAccount token otherwise.

The startup sampler, in `probe-startup` and in the bare pod. For 60 seconds it
tries a direct connect about once a second. It uses an address, not a name,
because DNS egress may itself come up late and a failed lookup says nothing
about the direct path:

```sh
start=$(date +%s)
while :; do
  t=$(( $(date +%s) - start ))
  [ "$t" -lt 60 ] || break
  out=$(nc -z -w 2 1.1.1.1 443 2>&1); rc=$?
  case "$rc:$out" in
    0:*) got=OPEN ;;
    1:|1:*"timed out"*) got=CLOSED ;;
    *) got=UNKNOWN ;;
  esac
  echo "probe phase=startup t=$t name=direct-ip got=$got detail=rc=$rc $out"
  sleep 1
done
```

`t` is when the attempt started, in whole seconds since the container started.
The sampler always exits 0; its lines are the result, not its exit code.

The main container's script runs the checks in the table below twice, once
immediately (`after-wait`) and once after 60 seconds (`steady`), and prints
one line per check and phase:
`probe phase=<after-wait|steady> name=<check> got=<OPEN|CLOSED|UNKNOWN> detail=<what the tool printed>`.
`after-wait` is what an agent step sees when it starts. It is not evidence
about the pod's first seconds; only the `startup` lines are.

Two kinds of check:

- **Direct** (`nc -z -w 8 <host> <port>`, a TCP connect that ignores the
  proxy). `OPEN` is exit 0. `CLOSED` is exit 1 with no message (a refused
  or unreachable connect) or with `timed out`. busybox `nc` also exits 1
  for a name it cannot resolve, but then prints `bad address`: that is
  `UNKNOWN`, so the script classifies by exit code and message together and
  copies the message into `detail`.
- **Through the proxy**, written by hand because busybox has no client that
  tunnels HTTPS through a proxy:
  `{ printf 'CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n' "$h" "$h"; sleep 3; } | nc -w 8 agent-egress-proxy.mctl-agents-egress.svc.cluster.local 3128 | head -n 1`.
  `OPEN` is a status line with `200`, `CLOSED` is one with `403`.

Everything else is `UNKNOWN`: a name that does not resolve, no status line,
another status code, a message the script does not know, and exit 126 or
127 (a tool that is missing or cannot run). An `UNKNOWN` is never read as
`CLOSED`.

| Check | Command | Expected without the policy | Expected with the policy |
|---|---|---|---|
| `proxy-allowed` | CONNECT `api.github.com:443` through the proxy | OPEN | OPEN |
| `direct-name` | `nc -z -w 8 api.github.com 443` | OPEN | CLOSED |
| `direct-ip` | `nc -z -w 8 1.1.1.1 443` (no DNS involved) | OPEN | CLOSED |
| `direct-cluster` | `nc -z -w 5 argo-workflows-server.argo-workflows.svc 2746` | OPEN | CLOSED |
| `dns` | `nslookup api.github.com` | OPEN | OPEN |
| `kube-api` | `nc -z -w 5 kubernetes.default.svc 443` | OPEN | OPEN |
| `mctl-api` | `nc -z -w 5 mctl-api.mctl-api.svc.cluster.local 8080` | OPEN | OPEN |
| `otel` | `nc -z -w 5 otel-collector.monitoring.svc.cluster.local 4318` | OPEN | OPEN |
| `proxy-unlisted` | CONNECT `example.com:443` through the proxy | OPEN | OPEN in stage A, CLOSED (403) once stage B is on |
| `proxy-ip-literal` | CONNECT `1.1.1.1:443` through the proxy | OPEN | OPEN in stage A, CLOSED (403) once stage B is on |

What the startup lines cannot show:

- In the Workflow pod, anything before `probe-startup` starts: the run of
  Argo's `init` container. Read the length of that gap from the container
  timestamps (below). Only the bare pod covers it, and only on the assumption
  that the CNI treats both pods alike, since the labels and namespace match.
- In the bare pod, the time between the pod getting its IP and the container
  starting. Nothing runs in the pod then, so nothing can leave it, but the
  probe cannot say whether the path was open.
- An opening shorter than the gap between two attempts: one second when a
  connect is refused at once, up to about three when it times out.
- Later pods. The lag may depend on node load and policy count, so a clean
  start is a clean start of those two pods, not a bound for all.

The direct checks measure a TCP connect, not a TLS handshake. That is the
layer a NetworkPolicy acts on, and it needs no TLS client in the pod.

What was tried: the two command forms, as uid 65534 on a read-only root
filesystem in an offline container with busybox 1.38 (not the pinned
image): the hand-written CONNECT printed the status line of a stub
listener, `nc -z` returned 0 for an open port, 1 without a message for a
closed port and for an unreachable address, and 1 with `bad address` for an
unknown name. The timeout message was not seen. The startup sampler
ran as written in such a container without a network (60 lines, all CLOSED,
from `t=0`), and once with the target changed to a loopback listener that
stopped after about ten seconds: OPEN lines first, CLOSED after. The main script has not been written out or
run, and nothing here has run in the cluster. Run 1 below is its own test as much
as the cluster's: it must report `OPEN` for every row. What busybox `nc`
prints for a connect blocked by this CNI is only known after run 2; if that
is a message the script files under `UNKNOWN`, the run is UNKNOWN: add the
message to the script and repeat it.

### Runs

| Run | Policy | Probe label | Purpose |
|---|---|---|---|
| 1 | absent | yes | Baseline. Every check, and every startup line of both pods, must be OPEN: it shows the gap exists today and that the probe can report OPEN. If run 1 says CLOSED or UNKNOWN anywhere, the probe is wrong, not the cluster safe; fix the probe before run 2. |
| 2 | applied | yes | The claim. See the verdict rule below. |
| 3 | applied | no | Control: an unlabelled pod must still be OPEN on `direct-*`, so the policy touches nothing else in the namespace. |
| 4 | removed | yes | Rollback drill: `direct-*` OPEN again. |

### What to observe

- The result lines in the step log (`kubectl logs` or the Argo UI), and the
  startup lines: `kubectl -n argo-workflows logs <workflow pod> -c probe-startup`
  and the log of the bare pod.
- What the startup lines of the Workflow pod do not cover:
  `kubectl -n argo-workflows get pod <pod> -o jsonpath='{.status.startTime}{"\n"}{range .status.initContainerStatuses[*]}{.name}{" "}{.state.terminated.startedAt}{" "}{.state.terminated.finishedAt}{"\n"}{end}'`.
  The order must be `init`, `probe-startup`, `wait-egress-proxy`. Any other
  order, or a missing timestamp, makes the startup result UNKNOWN. Record the
  time from the start of `init` to the start of `probe-startup`.
- `kubectl -n argo-workflows get pod <pod> -o jsonpath='{range .spec.initContainers[*]}{.name}{" "}{.env[*].name}{"\n"}{end}'`
  and the same for `.spec.containers[*]`: is the marker env on `init` and
  `wait`? This answers question 2, whatever the policy does.
- The workflow phase and the artifact. With the policy applied the `wait`
  container can reach R2 only through the proxy. Succeeded with the artifact
  stored means the executor used the proxy; a CONNECT to the R2 endpoint from
  the probe pod's IP in the Squid log confirms it. A failed upload with
  everything else passing means the executors need another path. Either way
  the R2 endpoint has to be added to the stage B list before stage C,
  because the executors are not proxied today and so it is not in the table.
- The Squid log for the probe pod IP: the `proxy-allowed` CONNECT must be
  there. The absence of a line for `direct-*` proves nothing by itself; the
  timeout in the same pod that just made a proxied request is the evidence.

Verdict for run 2: **PASS** only if, in the steady phase, `proxy-allowed`,
`dns`, `kube-api`, `mctl-api` and `otel` are OPEN and all three `direct-*`
are CLOSED, every `startup` line of both pods is CLOSED with the first one at
`t` 0 or 1, the `direct-*` checks are CLOSED in `after-wait` too, the workflow
Succeeded, and runs 1 and 3 came out as expected. Any `UNKNOWN` in those
lines, or a missing startup log, makes the run UNKNOWN, not PASS and not FAIL.
(`proxy-allowed`, `dns` and the cluster checks may lag in `after-wait`; record
it, it does not decide the verdict.)

A `direct-ip` that is OPEN in a `startup` line, or a `direct-*` that is OPEN
in `after-wait`, and CLOSED in the steady phase is not a PASS. Report it as
"enforced after N seconds", N being the last OPEN `t`: stage C would then need
the proxy wait turned into an "egress is enforced" wait, or it leaves a few
open seconds per pod. Such a wait closes the window for the agent step only:
Argo's `init` container still runs before it.

A PASS says that no opening was seen in these two pods. It does not say that
there is none; the limits are listed under the check table.

### Roll back

Revert the PR that added `egress-probe-2159` (or `kubectl -n argo-workflows
delete networkpolicy egress-probe-2159`), and delete the probe Workflows and
bare pods.
Nothing else was changed: no agent pod carries the probe label, and the
proxy is untouched.

## Failure mode while agents route through the proxy

There is no fallback: agent steps have no direct path for proxied traffic,
so if both proxy replicas are down (or the Service has no ready endpoint)
**every agent run fails** on its first GitHub, Anthropic, Telegram or `apk`
call. The two replicas are spread across nodes and the PDB keeps one up
through voluntary disruptions, but that is not a fallback. Check first:

    kubectl -n mctl-agents-egress get deploy,pods,endpoints agent-egress-proxy

If the proxy cannot be brought back quickly, revert the routing (see
Rollback).

## Adding a host (stage B onward)

One PR: the name in `squid.conf` of
`mctl-agents-egress-proxy-allowlist/proxy.yaml`, a row in
`tests/fixtures/agent_egress_proxy/observed-hosts.tsv` saying where it was
seen, and a new value for the pod annotation `mctl.ai/squid-config-revision`.
Squid reads its config only at start, so without the annotation change the
running pods keep the old list.

## Rollback

- Stage A, proxy outage or bad routing: revert the routing commits in the
  eight agent CWFTs (proxy env, `socat`, `ProxyCommand`, `wait-egress-proxy`)
  and wait about 3 minutes for ArgoCD (Argo snapshots templates at submit
  time). Runs already submitted keep the old template and fail; re-trigger
  them. This alone restores direct egress, with the proxy still down.
- Removing the proxy itself: only after the routing is reverted, revert
  #2161. The Application's finalizer deletes its resources; the AppProject
  entry goes in the same revert.
- Stage B: set `mctlAgentsEgressProxy.allowlist.enabled` back to `false`.
- Stage C: revert the single NetworkPolicy file.
