# ADR 0005: Edge Independence

**Status:** Accepted 2026-12-06 by the org owner, as the outcome of #3144
("GO with amendments"). Merging this ADR changes no runtime, route or alert.
The work that brings the platform into line is tracked in the epic
mctlhq/.github#462 (manifest `roadmap/epics/edge-independence.yaml`).

## Context

Since 2026-11-09, blackbox probes in this cluster recurrently failed or slowed
on several targets at once, mostly between 14:00 and 20:00 UTC. #3144 traced
these episodes to Cloudflare, not to a node or to Hetzner. At peak load, Cloudflare's
Traffic Manager moves Free-plan traffic, which is the plan the `mctl.ai` zone
is on, from FRA to distant data centers (GRU, SIN, HKG and others). The request
is then decrypted and processed there, and the connection to our origin in
Hetzner FSN1 crosses the public internet. On 2026-12-01 at 18:01–18:07 UTC, the
TCP connect from the cluster to the edge rose from about 6 ms to about 170 ms. The
edge-to-origin handshake reached 0.3–5.4 s.

The users hit hardest were not external. In the week to 2026-12-05,
Cloudflare's sampled counts show more than 200k requests from the cluster to its
own public hostnames, such as `ops`, `api`, `tg`, `alice`, `secrets` and
`auth` under `mctl.ai`. Every one of those internal calls went out through
Cloudflare and back through the Hetzner LB and Traefik, so it inherited every
edge failure. Over 30 days, only about a hundred external European requests
were served in GRU.

A paid Cloudflare plan does not remove this. Free traffic is moved first, then
Pro, then Business, so steering becomes rarer but remains possible. Even with no
steering at all, an internal call routed through the public edge still depends
on the edge being up.

## Decision

**Invariant.** The internal data plane and control plane of MCTL do not depend
on the availability of the public ingress (Cloudflare, Hetzner LB, Traefik)
without an explicit, justified exception.

What follows from it:

1. **In-cluster calls use internal addresses.** A workload calling another
   workload in this cluster uses its Service URL
   (`http://<svc>.<ns>.svc.cluster.local`). That URL comes from a dedicated
   values variable, for example `<DEP>_INTERNAL_URL`. It is never hard-coded and
   never derived from the public URL.
2. **Exceptions are explicit.** A public MCTL hostname inside a workload's
   configuration is allowed only if it is on the allowlist introduced by #3284,
   with a reason. The expected classes are:
   - the OIDC issuer string;
   - URLs used to generate links (`APP_BASE_URL` and similar);
   - OAuth redirect URIs;
   - outside-in probes.

   CI rejects any new entry without a reason.
3. **Identity keeps its public issuer.** The OIDC issuer stays
   `https://auth.mctl.ai` in tokens, discovery documents and validator
   configuration, because issuer matching is exact. Only server-side fetches,
   such as JWKS and introspection, may move to internal routes, and only where
   the client library separates the fetch URL from the issuer (#3282).
   Browser-facing flows stay public.
4. **The perimeter does not weaken.** Origin mTLS (`TLSOption default`) and the
   external protective perimeter stay as they are. If an internal Traefik
   entrypoint is ever needed, it is ClusterIP only, with no LB or hostPort
   exposure, and a NetworkPolicy limits who may reach it. "Internal" never
   replaces service authentication.
5. **External dependencies are their own failure domain.** A service that can
   keep serving without a dependency such as R2 must not fail readiness when
   that dependency is down. It degrades explicitly: affected operations fail
   fast and clearly, and the dependency's state is exported as a metric
   (mctlhq/mctl-rules#7).
6. **Monitoring names the failure domain and never hides a public outage.**
   Alerts distinguish five domains:
   - edge degradation;
   - public access outage;
   - service outage;
   - external dependency outage;
   - unknown (a missing signal).

   An edge-steering signal may classify slowness. It never suppresses,
   inhibits or downgrades `PublicEndpointDown` or any other alert on failing
   public requests (#3280).

## Consequences

- New services and new integrations must configure internal URLs for in-cluster
  dependencies from the start, or add an allowlist entry with a reason. Reviews
  check this; after #3284 lands, CI enforces it.
- Outside-in probes stay. They are the only view of what external users see.
  Origin-direct probes are added next to them, not in their place.
- Cloudflare Pro or Business and Argo Smart Routing are deferred, and Cloudflare
  Tunnel is parked. Revisit them only after the epic's required items land, by
  measuring the remaining external impact with the #3144 Cloudflare query.
- Resilience is proven with a contained test first (#3283). Fault injection in
  production requires a separate owner approval and an announced window.

## Alternatives considered

- **Upgrade the zone to Pro or Business.** This reduces how often steering
  happens but keeps the internal dependency on the edge. Rejected as the fix,
  deferred as a later option.
- **Argo Smart Routing.** It speeds up the remote edge-to-origin leg, but it is
  billed per GB on all proxied traffic and keeps the internal dependency.
  Deferred.
- **Cloudflare Tunnel.** It removes the public-internet origin leg, but it
  replaces the Hetzner LB, origin mTLS and PROXY protocol setup, and internal
  calls would still go through the edge. Parked.
- **Rewrite `*.mctl.ai` to Traefik in CoreDNS.** It is cheap, but `TLSOption
  default` requires Cloudflare's client certificate on every router, so in-cluster
  clients would fail the handshake. Weakening mTLS to allow this would break
  decision 4. Rejected.
- **DNS-only (grey cloud) records.** This removes the protective perimeter for
  external users. Rejected.

## References

- #3144: incident, root cause and completion criteria.
- mctlhq/.github#462: the epic. Work items #3279, #3280, #3282, #3283, #3284
  and mctlhq/mctl-rules#7.
- Cloudflare, "Meet Traffic Manager" (2024): Free-plan traffic is moved first
  under load, and Plurimog forwards a connection to another data center for
  processing.
