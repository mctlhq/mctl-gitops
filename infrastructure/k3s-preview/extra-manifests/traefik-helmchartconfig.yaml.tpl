apiVersion: helm.cattle.io/v1
kind: HelmChartConfig
metadata:
  name: traefik
  namespace: kube-system
spec:
  valuesContent: |-
    # Traefik Hub CRDs were manually deleted on 2026-05-10.
    # The hub.enabled key is not accepted by the chart schema in Traefik >=v3.x
    # (additional properties not allowed), so it has been removed entirely.

    # #3381: run a patched Traefik on the chart we already have.
    #
    # Chart 42.0.0 (pinned in ../kube.tf, local.traefik_version) defaults the
    # image to its appVersion, v3.7.14. Upstream has published security
    # advisories against v3.7.14 that are fixed in v3.7.15 through v3.7.23.
    # No 42.x chart ships v3.7.23: the last one, 42.4.3, stops at v3.7.20, and
    # 43.x moves to Traefik v3.8, a minor upgrade that is its own decision. So
    # the image is overridden here and the chart stays where it is.
    #
    # The base HelmChart rendered by the kube-hetzner module carries an empty
    # image.tag, which the chart reads as "use appVersion". helm-controller
    # deep-merges this file over it, so this value wins. Rendered against chart
    # 42.0.0 with the live base values: only the image of the Deployment
    # changes. A patch release above the chart's declared maximum
    # (traefik.io/proxy-max-version) only adds a warning to the release notes;
    # the chart fails on a major above it, not on a patch.
    #
    # The chart does not upgrade CRDs, and none of ours need it: the CRD fields
    # added between v3.7.14 and v3.7.23 (TLS fields on ServersTransport and
    # ServersTransportTCP) are optional and nothing here sets them.
    #
    # Bump this for every v3.7.x security release. Drop the override in the
    # same change that moves local.traefik_version to a chart whose appVersion
    # is this version or newer. Left in place after that, it would hold Traefik
    # BELOW the chart's own default, or fail the install on a chart whose
    # minimum is above it. The render job in
    # .github/workflows/cloudflare-origin-allowlist.yml fails when the rendered
    # image is not the tag set here, or when no tag is set here at all, so
    # remove that check together with the override.
    image:
      tag: v3.7.23

    # SOC F11: pin the kube-hetzner Traefik PDB. Live is 3 replicas with
    # maxUnavailable 33% (desiredHealthy 2). Do not set minAvailable here:
    # the chart emits both fields independently, and Kubernetes rejects a
    # PDB that sets both. minAvailable: 1 would also weaken the live budget.
    # Replica count is already 3; do not drop it.
    podDisruptionBudget:
      enabled: true
      maxUnavailable: 33%

    # #1119: refuse anything that did not arrive through Cloudflare.
    #
    # The reference is <namespace>-<name>@kubernetescrd -- namespace traefik,
    # name cloudflare-origin -- and renders as
    #   --entryPoints.websecure.http.middlewares=traefik-cloudflare-origin@kubernetescrd
    # A reference to a Middleware that does not exist takes down EVERY router on
    # this entrypoint, so the object ships in its own manifest, listed before
    # this one in kustomization.yaml and applied in an earlier terraform apply.
    # Break-glass: infrastructure/k3s-preview/README.md.
    #
    # The `http:` level is NOT a typo, even though the sibling keys this file
    # merges over (proxyProtocol, forwardedHeaders) are flat. Rendered against
    # the chart, `ports.websecure.http.middlewares` produces
    # --entryPoints.websecure.http.middlewares=..., while the flat spelling is
    # rejected outright: "ports.websecure: Additional property middlewares is
    # not allowed". The chart ships values.schema.json with
    # additionalProperties: false, so guessing here does not degrade quietly,
    # it fails the HelmChart install. Asked and answered in review on #1141.
    #
    # This MERGES over the base HelmChart's ports.websecure (proxyProtocol and
    # forwardedHeaders trustedIPs) rather than replacing it -- helm-controller
    # deep-merges valuesContent. Verified by rendering the chart with the
    # module's base values and this file together: all four arguments survive
    # (middlewares, websecure proxyProtocol and forwardedHeaders trustedIPs, and
    # the web -> websecure redirect). If trustedIPs were lost, Traefik would see
    # the load balancer's private address as the client and the allowlist would
    # refuse ALL traffic.
    #
    # The `render` job in .github/workflows/cloudflare-origin-allowlist.yml
    # re-runs exactly that check on every pull request touching this file. It
    # exists because the failure mode here is silence: a values path that stops
    # producing the argument leaves the origin open with nothing in any log to
    # say so. Validated by mutation -- the flat spelling and a removed reference
    # both fail it.
    #
    # web deliberately does not get this middleware, for three reasons:
    #   1. It would protect nothing. The http->https redirection is in the
    #      STATIC config (--entryPoints.web.http.redirections.entryPoint.to=:443),
    #      so :80 never reaches a backend -- measured and written down in
    #      platform-gitops/services/labs/mctl-telegram-preview/values.yaml.
    #   2. Whether entrypoint middlewares apply to the internal redirect router
    #      is version-dependent and undocumented. Betting a working global
    #      redirect on it, for no security gain, is a bad trade.
    #   3. It would break ACME HTTP-01 for tenant custom domains
    #      (wft-add-custom-domain.yaml attaches letsencrypt-http01): Let's
    #      Encrypt's validation servers are not in Cloudflare's ranges.
    #
    # Consequence for tenant custom domains, which is real even though nothing
    # exercises it yet (measured: zero non-mctl ingress hosts, zero
    # letsencrypt-http01 certificates). A custom domain must reach the platform
    # THROUGH Cloudflare -- an unproxied CNAME to <team>-<service>.mctl.ai
    # resolves to the edge, which is fine. What no longer works is proving
    # ownership by TXT and then pointing an A record straight at the origin:
    # certificates still issue, because HTTP-01 arrives on `web` and `web`
    # has no middleware, but HTTPS traffic then arrives on websecure from
    # ordinary client addresses and gets 403. The verifier in
    # wft-add-custom-domain.yaml accepts that shape today; making it reject the
    # direct-A case is #1146, which is a change to mctl-api's
    # /api/v1/domains/verify rather than to this file. Raised by Codex on #1141.
    ports:
      websecure:
        http:
          middlewares:
            - traefik-cloudflare-origin@kubernetescrd

    # #1153: stop presenting a self-signed placeholder to Cloudflare.
    #
    # Traefik answers with `CN=TRAEFIK DEFAULT CERT` whenever SNI matches no
    # configured certificate, which was every hostname except the mctl.ai and
    # mctl.ru apexes -- cert-manager only issues for Ingresses that ask for
    # TLS. Cloudflare's SSL mode was therefore pinned at `full`, which encrypts
    # the edge-to-origin hop but validates nothing; `strict` would have
    # answered 526 for platform.mctl.me and every tenant subdomain.
    #
    # traefik-origin-ca is a Cloudflare Origin CA certificate covering all
    # three apexes and all three wildcards, valid to 2041. It is signed by a CA
    # only Cloudflare trusts, so it authenticates this origin to the edge and
    # is worthless anywhere else. The Secret is owned by ArgoCD
    # (platform-gitops/bootstrap/templates/core-infra/traefik-origin-cert.yaml,
    # sourced from Vault platform/traefik/origin-ca) and landed BEFORE this
    # reference: unlike the Middleware above, a missing default certificate
    # fails soft -- Traefik falls back to the placeholder -- so the ordering is
    # about being able to tell the two states apart, not about avoiding an
    # outage.
    #
    # This does NOT displace the cert-manager certificates. A defaultCertificate
    # is only consulted when SNI matches nothing else, so the apexes keep their
    # Let's Encrypt certificate and every future Ingress with its own TLS block
    # keeps whatever cert-manager issues for it.
    #
    # Verified by rendering chart 41.5.0 with the module's base values and this
    # file together: the schema accepts the key (values.schema.json has
    # additionalProperties: false, so a wrong path fails the HelmChart install
    # rather than degrading quietly), a TLSStore named `default` is emitted
    # carrying this secretName, and all four entrypoint invariants above
    # survive the merge. The `render` job in
    # .github/workflows/cloudflare-origin-allowlist.yml re-runs that check on
    # every pull request touching this file.
    tlsStore:
      default:
        defaultCertificate:
          secretName: traefik-origin-ca

    # Give Traefik room for a burst. The values below replace the kube-hetzner
    # module defaults (requests 100m/50Mi, limits 300m/150Mi), which nothing in
    # this repository had ever set.
    #
    # On 2026-10-06 at 03:41 UTC a short inbound burst (about 800 KB/s in
    # total, against a baseline of a few KB/s) took all three replicas down
    # within ten seconds of each other. CPU throttling reached 72% against the
    # 300m limit, /ping stopped answering inside its 2s liveness timeout, and
    # the kubelet restarted the containers; one of them was OOMKilled at 146Mi
    # on the way down. Eight external probes failed for about a minute. The
    # HPA did scale to 10, but only after the original pods were gone.
    #
    # The limits were tight long before that: the 7-day memory peak sat at
    # 140-148Mi on five pods, and Traefik containers restarted nine times in
    # the same week.
    #
    # requests.cpu stays at 100m on purpose. The HPA targets 80% CPU
    # utilisation of the REQUEST, so raising it would make the autoscaler
    # react later, which is the opposite of what the incident calls for.
    # requests.memory moves to the observed steady state so the scheduler
    # reserves what the pods really use: +78Mi per replica, 234Mi for three.
    #
    # The chart derives GOMEMLIMIT and GOMAXPROCS from these limits, so the Go
    # runtime follows the new numbers without further configuration.
    #
    # 2026-10-20: requests.memory 128Mi -> 192Mi. The 7-day peak working set
    # was 202Mi on 2026-10-19, so 128Mi no longer covered the steady state the
    # comment above sized it for. The 512Mi limit still leaves 2.5x headroom.
    resources:
      requests:
        cpu: "100m"
        memory: "192Mi"
      limits:
        cpu: "1000m"
        memory: "512Mi"

    # Access log, errors only. Until 2026-10-29 Traefik ran with --log.level=INFO
    # and nothing else, so a scan against the origin left no request lines
    # anywhere: Loki held the Traefik streams but the 22.10 *.mctl.me sweep
    # (mctl-gitops#2259) could only be reconstructed from the Cloudflare edge,
    # where Free-plan analytics carry no ASN and a short history. The entrypoint
    # counters in VictoriaMetrics say how many 404s arrived, not which host,
    # path or client they came from.
    #
    # statusCodes 400-599 keeps the volume small on purpose. The origin sees
    # about 75k requests a day, of which 15-20k are 4xx/5xx; logging only
    # those is a few MB a day of JSON, well under Loki's 4 MB/s ingestion limit
    # and a few hundred MB over the 14-day retention. A successful request is
    # already visible in the service's own logs and in Tempo; a refused or
    # failed one is what an incident review needs and what nothing else
    # records. retryAttempts adds requests that failed over between backends.
    #
    # headers.defaultMode drop: Authorization, Cookie and the bearer tokens
    # every MCP client sends must never reach Loki. Only the three named
    # headers are kept: User-Agent (crawler spoofing, #2259), Cf-Connecting-Ip
    # (the real client; ClientAddr is the Cloudflare edge) and Cf-Ray (joins a
    # line to the Cloudflare request log).
    #
    # Query strings are dropped too (raised in review on #2260): RequestLine
    # and RequestPath both carry the full URI, and the OAuth callbacks behind
    # this ingress (api.mctl.ai, tg.mctl.ai, ZITADEL) receive `?code=` and
    # `?state=` on exactly the error paths this log keeps. RequestLine is
    # dropped outright; queryParameters.defaultMode (Traefik >= 3.7.3, the
    # image pinned above is newer) strips the query from RequestPath so the
    # path itself stays.
    #
    # The chart key is accessLog, camel case; `logs.access` is rejected by
    # values.schema.json ("Additional property logs is not allowed"). Rendered
    # against chart 42.0.0: the eleven --accesslog.* arguments appear and the
    # entrypoint invariants above survive. The render job in
    # .github/workflows/cloudflare-origin-allowlist.yml asserts the filter
    # argument so a silent drop of the key cannot pass review. Promtail already
    # scrapes the traefik namespace; the lines land in Loki under
    # {namespace="traefik"} as JSON with no further configuration.
    accessLog:
      enabled: true
      format: json
      filters:
        statusCodes: "400-599"
        retryAttempts: true
      fields:
        defaultMode: keep
        names:
          RequestLine: drop
        headers:
          defaultMode: drop
          names:
            User-Agent: keep
            Cf-Connecting-Ip: keep
            Cf-Ray: keep
        queryParameters:
          defaultMode: drop
