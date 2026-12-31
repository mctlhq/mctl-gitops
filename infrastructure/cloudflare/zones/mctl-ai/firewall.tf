# The `seerr` rule: Super Bot Fight Mode is skipped for the platform's own
# server-to-server calls, which arrive from Hetzner (AS24940) and were being
# classified as bot traffic.
#
# It was an ASN-wide bypass across the whole zone until #1089 item 8 narrowed
# it to the hostnames that actually need it. The host list is not decoration —
# `../../README.md` records where it came from and what happens when an entry
# is missing, which is a 403 inside whichever service made the call rather than
# an error at the edge.

# Page insights (`site_insights_sharing`) stays on for the zone, for the public
# websites only. Cloudflare leaves a page out when its `Cloudflare-Verifier`
# user agent is blocked by a WAF custom rule:
# https://developers.cloudflare.com/agent-readiness/features/page-insights/
#
# This is an ALLOWLIST: the rule below blocks the verifier everywhere except the
# pages listed here, so wildcard, tenant and future hosts are excluded without
# being named. A new public website or a new public page has to be added here.
# Hosts that mix a landing page with MCP, OAuth or API paths list their public
# pages only. `www` is not listed: it is redirected to the apex before custom
# rules run.
locals {
  page_insights_public = [
    # Landing site; /api/* is the landing form's submit and provisioning API.
    "(http.host eq \"mctl.ai\" and not starts_with(http.request.uri.path, \"/api/\"))",
    # Static documentation site.
    "http.host eq \"docs.mctl.ai\"",
    "(http.host eq \"academy.mctl.ai\" and (http.request.uri.path in {\"/\" \"/practice\" \"/mcp-guide\" \"/privacy\" \"/support\" \"/terms\" \"/robots.txt\" \"/sitemap.xml\"} or starts_with(http.request.uri.path, \"/courses/\")))",
    "(http.host eq \"tg.mctl.ai\" and (http.request.uri.path in {\"/\" \"/platforms\" \"/assistants\" \"/demo\" \"/examples\" \"/security\" \"/limits\" \"/privacy\" \"/terms\" \"/docs\" \"/robots.txt\" \"/sitemap.xml\"} or starts_with(http.request.uri.path, \"/docs/\")))",
    "(http.host eq \"alice.mctl.ai\" and http.request.uri.path in {\"/\" \"/setup\" \"/ru/setup\" \"/about\" \"/security\" \"/privacy\" \"/terms\" \"/en/\" \"/en/setup\" \"/en/about\" \"/en/security\" \"/en/privacy\" \"/en/terms\" \"/robots.txt\" \"/sitemap.xml\"})",
    "(http.host eq \"seerrsense.mctl.ai\" and http.request.uri.path in {\"/\" \"/setup\" \"/support\" \"/privacy\" \"/terms\" \"/robots.txt\" \"/sitemap.xml\"})",
    "(http.host in {\"coolify.mctl.ai\" \"rewards.mctl.ai\"} and http.request.uri.path in {\"/\" \"/privacy\" \"/terms\" \"/robots.txt\" \"/sitemap.xml\"})",
    # Single public page each; the rest is sign-in, MCP and linking.
    "(http.host in {\"jf.mctl.ai\" \"gm.mctl.ai\" \"glovo.mctl.ai\"} and http.request.uri.path in {\"/\" \"/robots.txt\"})",
  ]

  # Zone-wide secret-file probes. Free plan custom rules have no regex, so
  # each fragment is a starts_with / contains / ends_with / equality check.
  # `/.git/` is matched with a leading slash so Forgejo clone URLs such as
  # `/owner/repo.git/info/refs` stay reachable. Archive extensions stay on
  # the apex: git.mctl.ai and tenant apps serve those files.
  #
  # Live check 2026-12-31: `/.env` and `/.git/config` currently 404 or SPA
  # fallback HTML on every probed host; none of them serve the file.
  # `.env` is matched as a path segment, not a substring: `/.envoy` is not
  # a probe, and git.mctl.ai serves repository files such as
  # `/owner/repo/src/branch/main/.env.example` (HTTP 200 on 2026-12-31).
  # On git.mctl.ai only the root probes `/.env` and `/.env.*` are blocked.
  secret_probe = join(" or ", [
    "(http.host ne \"git.mctl.ai\" and (lower(http.request.uri.path) eq \"/.env\" or starts_with(lower(http.request.uri.path), \"/.env.\") or ends_with(lower(http.request.uri.path), \"/.env\") or lower(http.request.uri.path) contains \"/.env.\" or lower(http.request.uri.path) contains \"/.env/\"))",
    "(http.host eq \"git.mctl.ai\" and (lower(http.request.uri.path) eq \"/.env\" or starts_with(lower(http.request.uri.path), \"/.env.\")))",
    "lower(http.request.uri.path) eq \"/.git\"",
    "starts_with(lower(http.request.uri.path), \"/.git/\")",
    "(http.host ne \"git.mctl.ai\" and lower(http.request.uri.path) contains \"/.git/\")",
    "lower(http.request.uri.path) eq \"/.svn\"",
    "starts_with(lower(http.request.uri.path), \"/.svn/\")",
    "(http.host ne \"git.mctl.ai\" and lower(http.request.uri.path) contains \"/.svn/\")",
    "lower(http.request.uri.path) eq \"/.hg\"",
    "starts_with(lower(http.request.uri.path), \"/.hg/\")",
    "(http.host ne \"git.mctl.ai\" and lower(http.request.uri.path) contains \"/.hg/\")",
    "starts_with(lower(http.request.uri.path), \"/.aws/\")",
    "(http.host ne \"git.mctl.ai\" and lower(http.request.uri.path) contains \"/.aws/\")",
    "(http.host ne \"git.mctl.ai\" and lower(http.request.uri.path) contains \"/.ssh/\")",
    "(http.host eq \"git.mctl.ai\" and (starts_with(lower(http.request.uri.path), \"/.ssh/\") or lower(http.request.uri.path) eq \"/.ssh\"))",
    "(http.host ne \"git.mctl.ai\" and (ends_with(lower(http.request.uri.path), \"/id_rsa\") or ends_with(lower(http.request.uri.path), \"/id_ed25519\") or ends_with(lower(http.request.uri.path), \"/wp-config.php\") or ends_with(lower(http.request.uri.path), \"/wp-config.php.bak\") or ends_with(lower(http.request.uri.path), \"/phpinfo.php\") or ends_with(lower(http.request.uri.path), \"/terraform.tfstate\") or ends_with(lower(http.request.uri.path), \"/credentials.json\") or ends_with(lower(http.request.uri.path), \"/secrets.json\") or ends_with(lower(http.request.uri.path), \"/.ds_store\")))",
    "(http.host eq \"git.mctl.ai\" and (lower(http.request.uri.path) in {\"/id_rsa\" \"/id_ed25519\" \"/wp-config.php\" \"/wp-config.php.bak\" \"/phpinfo.php\" \"/terraform.tfstate\" \"/credentials.json\" \"/secrets.json\" \"/.ds_store\"}))",
  ])

  # AS53587 is AZURE TECHNOLOGY CO., LIMITED (Singapore hosting), not
  # Microsoft Azure. Legitimate MCP clients (Cursor, Claude, Grok, ChatGPT,
  # Glama) do not register or authorize from that ASN. Path-scoped so a
  # neighbour of the already-blocked 168.235.253.156 cannot retry DCR or
  # authorize on api/auth while the rest of the zone stays reachable.
  as53587_oauth = join(" and ", [
    "ip.src.asnum eq 53587",
    "http.host in {\"api.mctl.ai\" \"auth.mctl.ai\"}",
    "(http.request.uri.path eq \"/oauth/register\" or starts_with(http.request.uri.path, \"/oauth/register/\") or http.request.uri.path eq \"/oauth/authorize\" or starts_with(http.request.uri.path, \"/oauth/authorize/\"))",
  ])
}

resource "cloudflare_ruleset" "firewall_custom" {
  description = ""
  kind        = "zone"
  name        = "default"
  phase       = "http_request_firewall_custom"
  rules = [
    {
      action = "skip"
      action_parameters = {
        phases   = ["http_request_sbfm"]
        products = ["bic"]
      }
      description = "seerr — skip SBFM/BIC for in-cluster server-to-server calls (gitops#1089 item 8)"
      enabled     = true
      expression  = "(ip.src.asnum eq 24940 and http.host in {\"secrets.mctl.ai\" \"ops.mctl.ai\" \"app.mctl.ai\" \"api.mctl.ai\" \"media.mctl.ai\" \"tg.mctl.ai\" \"tg-preview.mctl.ai\" \"workflows.mctl.ai\"})"
      logging = {
        enabled = true
      }
      ref = "1493169d2b0947769321b3375a153715"
    },
    # Backup-file scanners request thousands of invented archive names
    # (/dumps.zip, /known_hosts.zip, ...) in a burst. The landing site serves no
    # archives, HTML is never cached at the edge, so every one of those requests
    # reached Traefik: on 2026-10-06 03:40 UTC one client sent 3,223 of them in
    # a minute and all three Traefik replicas restarted. Blocking at the edge
    # keeps that traffic out of the cluster.
    #
    # Archive extensions stay scoped to the apex host on purpose. Other hosts
    # in this zone serve these extensions legitimately -- git.mctl.ai
    # repository archives, tenant downloads -- and must not be caught by it.
    #
    # The same rule also blocks secret-file probes (`/.env`, `/.git/`, ...) on
    # every host, and AS53587 on `/oauth/register` and `/oauth/authorize` at
    # api.mctl.ai and auth.mctl.ai. The Free plan allows five custom rules and
    # all five slots are already used, so these checks share this block rule
    # rather than adding a sixth. Rate limiting is unused: the Free plan's
    # single rate-limit rule can match Path only, counts a 10-second window,
    # and cannot name a host or an ASN.
    {
      action      = "block"
      description = "mctl.ai: block archive probes on the apex, secret-file probes zone-wide, and AS53587 OAuth register/authorize"
      enabled     = true
      expression  = "((http.host eq \"mctl.ai\" and http.request.uri.path.extension in {\"7z\" \"bak\" \"bz2\" \"dump\" \"gz\" \"rar\" \"sql\" \"tar\" \"tgz\" \"xz\" \"zip\" \"zst\"}) or (${local.secret_probe}) or (${local.as53587_oauth}))"
      ref         = "block_archive_probes_apex"
    },
    # The scanner that worked through *.mctl.me on 2026-10-22 (see
    # ../../modules/spoofed-crawlers) is redirected here by the worker, label
    # for label, so this zone gets the same rule. Verified crawlers are not
    # affected: the check is on Cloudflare's verification, not on the name.
    # The public Academy privacy notice also has to be readable by directory
    # validators whose crawler User-Agent may not be verified by Cloudflare.
    {
      action      = "block"
      description = "mctl.ai: ${module.spoofed_crawlers.description}"
      enabled     = true
      expression  = "(${module.spoofed_crawlers.expression} and not (http.host eq \"academy.mctl.ai\" and http.request.uri.path eq \"/privacy\" and http.request.method in {\"GET\" \"HEAD\"}))"
      ref         = "block_spoofed_crawlers"
    },
    # RedLoop Stage 3 emergency kill-switch / security drill rule (#2388).
    # Scoped strictly to staging-redloop.mctl.ai to allow immediate edge-level
    # isolation without affecting any production hostname in this zone.
    # Disabled by default; toggled only during authorized drill or incident.
    {
      action      = "block"
      description = "staging-redloop: emergency kill switch / drill block"
      enabled     = false
      expression  = "(http.host eq \"staging-redloop.mctl.ai\")"
      ref         = "block_staging_redloop_emergency"
    },
    # Keep service hosts and non-page paths out of shared page insights. See
    # local.page_insights_public above. This is the fifth and last custom rule
    # the Free plan allows.
    {
      action      = "block"
      description = "mctl.ai: page insights verifier sees public website pages only"
      enabled     = true
      expression  = "(lower(http.user_agent) contains \"cloudflare-verifier\" and not (${join(" or ", local.page_insights_public)}))"
      ref         = "block_page_insights_verifier"
    },
  ]
  zone_id = local.zone_id
}

module "spoofed_crawlers" {
  source = "../../modules/spoofed-crawlers"
}
