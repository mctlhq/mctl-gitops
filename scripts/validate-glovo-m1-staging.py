#!/usr/bin/env python3
"""Validate the inert Glovo M1 staging package (mctlhq/mctl-gitops#2470, P0).

  validate-glovo-m1-staging.py            check the repository tree
  validate-glovo-m1-staging.py --selftest prove each refusal fires

Exit 0 = pass, 6 = refused, 7 = could not observe. Anything unreadable is a
refusal or an unknown, never a pass.

Two independent halves:
  1. The staged package under deploy/staged/glovo-m1 must render, stay private
     where it must, and keep the fail-closed defaults.
  2. A leak guard: no Glovo host, workload, image or assistant namespace may
     appear in reconciled paths (platform-gitops/**, excluding agents-state/
     and the lines of the CI-only listings in LISTING_FILES),
     except an exact line listed for its exact file in ALLOWED_LINES. Each
     activation PR adds only its own lines there, as its first commit, and
     the reviewer reads that diff first (runbook "Leak guard at activation").
     A matching path name, a matching line not in the set, or a match in a
     file not in the map still refuses; a provenance image never passes.
     gate.yaml is informational and is NEVER consulted as an unlock: a PR
     author can edit it, so it proves nothing.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
STAGED = "deploy/staged/glovo-m1"
RECONCILED = "platform-gitops"
REFUSED = 6
UNKNOWN = 7
HOST = "glovo.mctl.ai"
METADATA_PATH = "/.well-known/oauth-protected-resource"
LEAK = re.compile(r"glovo|mctl-assistants", re.IGNORECASE)
VALUES = {
    "facade": "facade/values.yaml",
    "provider": "provider-worker/values.yaml",
    "control": "control-worker/values.yaml",
}
TENANT = "provider-tenant/values.yaml"
SECRET_SHAPED = re.compile(r"(ghp_|github_pat_|hvs\.|AKIA|-----BEGIN)")

# Exact lines (whitespace included) that may match LEAK in one reconciled file,
# keyed by the path relative to the repository root. Empty until the first
# activation PR; each activation PR adds only its own lines, removal PRs delete
# them. Only lines that match LEAK are judged, so only those are listed: a
# neighbouring line without a Glovo or assistants reference (an ingress
# `paths:` entry such as `- /mcp`) needs no entry, and listing one would be a
# dead entry. The self-test pins this both ways.
# Only a line that matches LEAK needs an entry (see leak_guard below): lines of
# a listed file that do not name the connector pass without one, so an entry
# set is normally much smaller than the diff that introduced it.
ALLOWED_LINES: dict[str, frozenset[str]] = {
    # Step D1: the Basket canary managed roles (mctlhq/mctl-api#1006).
    "platform-gitops/infra-components/data/cnpg/shared/cluster.yaml": frozenset({
        "      - host mctl-api glovo_runtime all scram-sha-256",
        "      - host mctl-api glovo_migrator all scram-sha-256",
        "      - name: glovo_runtime",
        "          name: glovo-runtime-db-creds",
        "      - name: glovo_migrator",
        "          name: glovo-migrator-db-creds",
        # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
        "      - host mctl-glovo glovo_c2_runtime all scram-sha-256",
        "      - host mctl-glovo glovo_c2_migrator all scram-sha-256",
        "      - name: glovo_c2_runtime",
        "          name: glovo-c2-runtime-db-creds",
        "      - name: glovo_c2_migrator",
        "          name: glovo-c2-migrator-db-creds",
    }),
    "platform-gitops/infra-components/data/cnpg/shared/secrets.yaml": frozenset({
        "  name: glovo-runtime-db-creds",
        "    name: glovo-runtime-db-creds",
        "        key: platform/mctl-api/glovo-runtime-database",
        "  name: glovo-migrator-db-creds",
        "    name: glovo-migrator-db-creds",
        "        key: platform/mctl-api/glovo-migrator-database",
        # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
        "  name: glovo-c2-runtime-db-creds",
        "    name: glovo-c2-runtime-db-creds",
        "        key: platform/mctl-glovo/database-runtime",
        "  name: glovo-c2-migrator-db-creds",
        "    name: glovo-c2-migrator-db-creds",
        "        key: platform/mctl-glovo/database-migrator",
        # Their namespaced store in platform-db (mctlhq/mctl-gitops#2759).
        "    name: glovo-db-creds",
    }),
    "platform-gitops/infra-components/data/cnpg/shared/secretstore.yaml": frozenset({
        "  name: glovo-db-creds",
        '          role: "glovo-db-creds"',
        "            name: glovo-db-creds",
    }),
    # Step Z: the approval page client in zitadel-iac.
    "platform-gitops/helm-charts/zitadel-iac/iac/mctl-api.tf": frozenset({
        '    # The Glovo basket approval page client (mctl-api#1006). Nothing reads',
        '    # stays unmounted unless GLOVO_BASKET_UI_ENABLED is "true" (it is unset).',
        '    GLOVO_BASKET_UI_CLIENT_ID     = zitadel_application_oidc.mctl_api_glovo_basket.client_id',
        '    GLOVO_BASKET_UI_CLIENT_SECRET = zitadel_application_oidc.mctl_api_glovo_basket.client_secret',
        '  name       = "mctl-api-glovo-basket"',
        '  redirect_uris               = ["https://api.mctl.ai/glovo/basket/approvals/callback"]',
        # The access decision page callback on the release approval client
        # (mctl-api 4.176.0).
        '    "https://api.mctl.ai/glovo/access-approvals/callback",',
        '# The Glovo basket approval page (mctl-api#1006): an MCP client shows the',
        '# basket owner a link to api.mctl.ai/glovo/basket/approvals/{id}, and the',
        'resource "zitadel_application_oidc" "mctl_api_glovo_basket" {',
        # The self-service access page client.
        '  name       = "mctl-api-glovo-access"',
        '  redirect_uris               = ["https://api.mctl.ai/glovo/access/callback"]',
        '    GLOVO_ACCESS_SELF_UI_CLIENT_ID     = zitadel_application_oidc.mctl_api_access_self.client_id',
        '    GLOVO_ACCESS_SELF_UI_CLIENT_SECRET = zitadel_application_oidc.mctl_api_access_self.client_secret',
    }),
    "platform-gitops/helm-charts/zitadel-iac/iac/tests/mctl_api.tftest.hcl": frozenset({
        '      "GLOVO_BASKET_UI_CLIENT_ID",',
        '      "GLOVO_BASKET_UI_CLIENT_SECRET",',
        '    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_BASKET_UI_CLIENT_ID"]) == "glovo-basket-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_BASKET_UI_CLIENT_SECRET"]) == "glovo-basket-client-secret"',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.access_token_type == "OIDC_TOKEN_TYPE_BEARER"',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.app_type == "OIDC_APP_TYPE_WEB" && zitadel_application_oidc.mctl_api_glovo_basket.auth_method_type == "OIDC_AUTH_METHOD_TYPE_BASIC"',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.dev_mode == false',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.grant_types == tolist(["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]) && zitadel_application_oidc.mctl_api_glovo_basket.response_types == tolist(["OIDC_RESPONSE_TYPE_CODE"])',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.id_token_userinfo_assertion == true',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.name == "mctl-api-glovo-basket"',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.project_id == "mctl-api-project" && zitadel_application_oidc.mctl_api_glovo_basket.org_id == "100000000000000001"',
        '    condition     = zitadel_application_oidc.mctl_api_glovo_basket.redirect_uris == tolist(["https://api.mctl.ai/glovo/basket/approvals/callback"])',
        '    condition     = zitadel_application_oidc.mctl_api_release_approval.redirect_uris == tolist(["https://api.mctl.ai/release/approvals/callback", "https://api.mctl.ai/release/window-approvals/callback", "https://api.mctl.ai/release/cloudflare-apply-approvals/callback", "https://api.mctl.ai/glovo/access-approvals/callback"])',
        '    error_message = "The Glovo basket keys must carry the mctl-api-glovo-basket client\'s credentials, never another flow\'s."',
        '    error_message = "The client is named mctl-api-glovo-basket."',
        '    error_message = "The only redirect URI must be https://api.mctl.ai/glovo/basket/approvals/callback."',
        '    target = [zitadel_application_oidc.mctl_api_glovo_basket]',
        '    target = zitadel_application_oidc.mctl_api_glovo_basket',
        '    values = { client_id = "glovo-basket-client-id", client_secret = "glovo-basket-client-secret" }',
        '# The client of the Glovo basket approval page (mctl-api#1006). The same',
        'run "glovo_basket_client_is_a_confidential_pkce_web_client" {',
        # The self-service access page client.
        '    condition     = zitadel_application_oidc.mctl_api_access_self.name == "mctl-api-glovo-access"',
        '    condition     = zitadel_application_oidc.mctl_api_access_self.redirect_uris == tolist(["https://api.mctl.ai/glovo/access/callback"])',
        '      "GLOVO_ACCESS_SELF_UI_CLIENT_ID",',
        '      "GLOVO_ACCESS_SELF_UI_CLIENT_SECRET",',
        '    condition     = nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_ACCESS_SELF_UI_CLIENT_ID"]) == "access-self-client-id" && nonsensitive(kubernetes_secret_v1_data.mctl_api_oidc.data["GLOVO_ACCESS_SELF_UI_CLIENT_SECRET"]) == "access-self-client-secret"',
    }),
    "platform-gitops/helm-charts/zitadel-iac/values.yaml": frozenset({
        '#   Glovo basket approval page, in the MCTL API project): no new action; a',
        '#   mctl-api#1006 (mctl-api.tf: the mctl-api-glovo-basket web client of the',
    }),
    # Step W1: inert runtime DB env and the mctl-api ExternalSecrets.
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml": frozenset({
        # The repository name on the orchestrator DevLoop allow-list
        # (mctlhq/mctl-api#963). A name only: it enables nothing in the product.
        '              mctlhq/mctl-glovo,',
        '            - mctl-api-glovo-runtime-db',
        '            GLOVO_DB_MIGRATION_ROLE: glovo_migrator',
        '            GLOVO_DB_RUNTIME_ROLE: glovo_runtime',
        '            GLOVO_DB_URL: "postgresql://$(GLOVO_DB_USER):$(GLOVO_DB_PASSWORD)@shared-pg-rw.platform-db.svc:5432/mctl-api?sslmode=require"',
        # Step B1: the basket MCP flags (mctl-api#1006).
        '            GLOVO_ENABLED: "true"',
        '            GLOVO_MCP_RESOURCE: https://glovo.mctl.ai/mcp',
        '            GLOVO_BASKET_MCP_ENABLED: "true"',
        # Step B2: the approval page flag, its route and its chart slot.
        '              - /glovo',
        '            GLOVO_BASKET_UI_ENABLED: "true"',
        '          glovoBasketUISecret: mctl-api-oidc-zitadel',
        # C2 kill switch caller (mctlhq/mctl-glovo#11): the dark env of the
        # control-caller credential wiring, gated by apiC2Control.
        '            GLOVO_C2_CONTROL_URL: "http://mctl-glovo.mctl-glovo.svc:8080"',
        '            GLOVO_C2_CONTROL_TOKEN_FILE: "/var/run/secrets/c2-control/token"',
        '            GLOVO_C2_KILLSWITCH_ENABLED: "true"',
        # C2 link step: the product host joins the CIMD allowlist, so the link
        # helper's client document is accepted (no per-owner registration).
        # mcp.mctl.ai is the MCP portal's CIMD client; the line stays pinned whole.
        '            OAUTH_CIMD_ALLOWED_HOSTS: "antigravity.google,chatgpt.com,claude.ai,mcp.mctl.ai,vscode.dev,glovo.mctl.ai"',
        # C2 owner-only cutover wiring (mctlhq/mctl-gitops#2777): mctl-api's
        # consent routes and the shared cohort size, behind apiConsent.
        '            {{- if .Values.mctlGlovo.apiConsent }}',
        '            GLOVO_CONSENT_ENABLED: "true"',
        # The self-service access page: its switch and its chart slot.
        '            GLOVO_ACCESS_SELF_UI_ENABLED: "true"',
        '          glovoAccessSelfUISecret: mctl-api-oidc-zitadel',
        '            GLOVO_C2_CAPACITY: "{{ int .Values.mctlGlovo.capacity }}"',
        '            GLOVO_ACCESS_REQUIRED: "true"',
        '            GLOVO_ACCESS_NOTIFY_ENABLED: "true"',
        '            GLOVO_GOOGLE_ONLY_MODE: enforce',
        '            - mctl-api-glovo-consent',
        # The link resource of the account-link token (this PR), behind linkLogin.
        '            {{- if .Values.mctlGlovo.linkLogin }}',
        '            GLOVO_LINK_RESOURCE: "https://{{ .Values.mctlGlovo.host }}/link"',
    }),
    # The host is reserved with the product's own namespace as the only owner
    # (the ingress switch needs it); every other namespace stays refused.
    # C2 kill switch caller: the refresher image repository (the tag is a
    # separate line and never matches).
    "platform-gitops/bootstrap/values.yaml": frozenset({
        '  glovo.mctl.ai: [mctl-glovo]',
        '    repository: ghcr.io/mctlhq/mctl-glovo',
        # C2 owner-only cutover wiring (mctlhq/mctl-gitops#2777): the public host
        # of the route (an owner decision) behind the ingress switch.
        '  host: glovo.mctl.ai',
        # C2 cluster service, part 2: namespace, workload, switches (mctlhq/mctl-glovo#11)
        "mctlGlovo:",
    }),
    # C2 kill switch caller: the ExternalSecret of the control-caller key.
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-c2-control.yaml": frozenset({
        '        key: platform/mctl-glovo/control-caller',
    }),
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-secrets.yaml": frozenset({
        '        GLOVO_DB_PASSWORD: "{{ `{{ .password }}` }}"',
        '        GLOVO_DB_USER: "{{ `{{ .username }}` }}"',
        '        key: platform/mctl-api/glovo-runtime-database',
        '    name: mctl-api-glovo-runtime-db',
        '  name: mctl-api-glovo-runtime-db',
    }),
    # C2 owner-only cutover wiring (mctlhq/mctl-gitops#2777): the consent
    # reader identity of mctl-api, behind apiConsent.
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-c2-consent.yaml": frozenset({
        '{{- if .Values.mctlGlovo.apiConsent }}',
        '  name: mctl-api-glovo-consent',
        '    name: mctl-api-glovo-consent',
        '        GLOVO_CONSENT_SERVICE_PROVIDER: "{{ `{{ .service_provider }}` }}"',
        '        GLOVO_CONSENT_SERVICE_SUBJECT: "{{ `{{ .service_subject }}` }}"',
        '        key: platform/mctl-api/glovo-consent',
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/argo-workflows/config/image-names.txt": frozenset({
        "grant admins mctl-glovo",
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/bootstrap/templates/core-infra/vault-netpol.yaml": frozenset({
        "              kubernetes.io/metadata.name: mctl-glovo",
        "              app.kubernetes.io/name: mctl-glovo",
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml": frozenset({
        "              kubernetes.io/metadata.name: mctl-glovo",
        "              app.kubernetes.io/name: mctl-glovo",
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/infra-components/data/cnpg/shared/databases.yaml": frozenset({
        "  name: mctl-glovo-db",
        '  name: "mctl-glovo"',
        '  owner: "glovo_c2_migrator"',
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/infra-components/data/cnpg/shared/networkpolicy.yaml": frozenset({
        "              kubernetes.io/metadata.name: mctl-glovo",
        "              app.kubernetes.io/name: mctl-glovo",
    }),
    # C2 cluster service, part 1 (mctlhq/mctl-glovo#11)
    "platform-gitops/release-bindings.yaml": frozenset({
        "  ghcr.io/mctlhq/mctl-glovo: mctlhq/mctl-glovo",
    }),
    # C2 cluster service, part 2: namespace, workload, switches (mctlhq/mctl-glovo#11)
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yaml": frozenset({
        "This file is the ONLY path the leak guard (scripts/validate-glovo-m1-staging.py,",
        '{{- $app := "mctl-glovo" }}',
        "{{- $v := .Values.mctlGlovo }}",
        '{{- $rt := "glovo_c2_runtime" }}',
        '{{- $tsTag := "tag:glovo-egress" }}',
        "  repository: ghcr.io/mctlhq/mctl-glovo",
        '        GLOVO_MIGRATE_DATABASE_URL: "postgresql://{{ `{{ .username | urlquery }}:{{ .password | urlquery }}@{{ .host }}:{{ .port }}/{{ .database }}` }}?sslmode=require"',
        '        GLOVO_DATABASE_URL: "postgresql://{{ `{{ .username | urlquery }}:{{ .password | urlquery }}@{{ .host }}:{{ .port }}/{{ .database }}` }}?sslmode=require"',
        '        GLOVO_C2_AUDIT_KEY: "{{ `{{ .audit_key }}` }}"',
        '        GLOVO_C2_ALLOWED_PRINCIPALS: "{{ `{{ .allowed_principals }}` }}"',
        '        GLOVO_C2_CONTROL_SUBJECTS: "{{ `{{ .subjects }}` }}"',
        '        GLOVO_C2_CONTROL_AUDIENCE: "{{ `{{ .audience }}` }}"',
        '          command: ["glovo-migrate"]',
        '            - {name: GLOVO_C2_ENABLED, value: "true"}',
        '            - {name: GLOVO_C2_CAPACITY, value: {{ $capacity | quote }}}',
        '            - {name: GLOVO_C2_CAP_LINK_ATTEMPTS_GLOBAL_HOUR, value: {{ $linkAttempts | quote }}}',
        '            - {name: GLOVO_C2_KEEPALIVE_INTERVAL, value: {{ $keepalive | quote }}}',
        '            - {name: GLOVO_LINK_TRUSTED_PROXIES, value: {{ $v.trustedProxies | quote }}}',
        '            - {name: GLOVO_LINK_RESOURCE, value: {{ printf "https://%s/link" $v.host | quote }}}',
        '            - {name: GLOVO_LINK_MAX_AUTH_AGE, value: {{ toString $v.linkMaxAuthAge | quote }}}',
        '            - {name: GLOVO_VAULT_ADDR, value: "http://vault-active.vault.svc.cluster.local:8200"}',
        "            - {name: GLOVO_VAULT_ROLE, value: {{ $app | quote }}}",
        '            - {name: GLOVO_EGRESS_PROXY, value: "http://127.0.0.1:3128"}',
        '            - {name: GLOVO_CONSENT_API_URL, value: "http://mctl-api.mctl-api.svc:8080"}',
        '            - {name: GLOVO_CONSENT_TOKEN_FILE, value: "/var/run/secrets/mctl-api/token"}',
        '            - {name: GLOVO_C2_REQUIRE_ACCESS, value: "true"}',
        '            - {name: GLOVO_C2_CONTROL_ISSUER, value: "https://auth.mctl.ai"}',
        '            - {name: GLOVO_C2_CONTROL_JWKS_URL, value: "https://auth.mctl.ai/oauth/v2/keys"}',
    }),
    # C2 cluster service, part 2: namespace, workload, switches (mctlhq/mctl-glovo#11)
    "platform-gitops/bootstrap/templates/projects/project-default.yaml": frozenset({
        '      "mctl-glovo"',
    }),
}

# Exact files whose PATH may match LEAK (the name check only). This is not an
# unlock for their content: every line that matches LEAK in such a file still
# needs its own exact entry in ALLOWED_LINES, and the provenance-image check
# still applies. Exact relative paths only: no directory prefix and no
# wildcard, so a sibling file, another directory or a renamed copy is refused.
# C2-2: the bootstrap-owned namespace template of the cluster mctl-glovo
# service (mctlhq/mctl-glovo#11). The service PR adds the file and its lines.
ALLOWED_PATHS: frozenset[str] = frozenset({
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yaml",
})

# CI-only listings under platform-gitops/ that no Argo CD Application
# reconciles. Their lines are not leak-checked, because they must name the
# configuration they reconcile (#3284: the public-endpoint allowlist lists
# every rendered env var on a public MCTL host, GLOVO_* included). Exact
# paths only. The path-name and provenance-image checks still apply to them,
# and any sibling file in the same directory is fully checked.
LISTING_FILES: frozenset[str] = frozenset({
    "platform-gitops/governance/public-endpoint-dependencies.yaml",
})


# Files whose ALLOWED_LINES entries belong to the mctl-api control-caller
# wiring (the C2 kill switch client), so the self-test can prove each of them.
C2_API_CONTROL_FILES: tuple[str, ...] = (
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml",
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-c2-control.yaml",
    "platform-gitops/bootstrap/values.yaml",
)

# Files whose ALLOWED_LINES entries belong to the C2 cluster service, so the
# self-test can prove each of them (mctlhq/mctl-glovo#11). Part 1: the
# database, the peer policies and the release wiring.
C2_SERVICE_FILES: tuple[str, ...] = (
    "platform-gitops/infra-components/data/cnpg/shared/cluster.yaml",
    "platform-gitops/infra-components/data/cnpg/shared/databases.yaml",
    "platform-gitops/infra-components/data/cnpg/shared/secrets.yaml",
    "platform-gitops/infra-components/data/cnpg/shared/secretstore.yaml",
    "platform-gitops/infra-components/data/cnpg/shared/networkpolicy.yaml",
    "platform-gitops/bootstrap/templates/core-infra/vault-netpol.yaml",
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-api-netpol.yaml",
    "platform-gitops/argo-workflows/config/image-names.txt",
    "platform-gitops/release-bindings.yaml",
    # Part 2: the namespace template, its AppProject destination and switches.
    "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yaml",
    "platform-gitops/bootstrap/templates/projects/project-default.yaml",
    "platform-gitops/bootstrap/values.yaml",
)


class Refused(Exception):
    pass


class Unknown(Exception):
    pass


def _load(path: Path) -> dict:
    """Every staged document is a mapping. An empty file (safe_load gives
    None) or a list is unreadable, not an empty mapping: it is reported as
    UNKNOWN instead of being read as "nothing set"."""
    try:
        doc = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as e:
        raise Unknown(f"cannot read {path}: {e}") from e
    if not isinstance(doc, dict):
        raise Unknown(f"{path}: expected a mapping, got {type(doc).__name__}")
    return doc


def _need(cond: bool, msg: str) -> None:
    if not cond:
        raise Refused(msg)


def check_staged_values(root: Path) -> None:
    """Pure checks on the staged values files, no helm needed."""
    base = root / STAGED
    tp = _load(base / "target-paths.yaml")
    listed = set((tp or {}).get("files", {}))
    for p in sorted(base.glob("*/values.yaml")) + sorted(base.glob("netpol/*.yaml")):
        rel = str(p.relative_to(base))
        _need(rel in listed, f"{rel} is not listed in target-paths.yaml")

    # gate.yaml must be readable, but its content is never an unlock.
    gate = _load(base / "gate.yaml")
    _need(isinstance(gate, dict) and "phases" in gate, "gate.yaml malformed")

    facade = _load(base / VALUES["facade"])
    ing = facade.get("ingress", {})
    _need(ing.get("enabled") is False, "facade ingress.enabled must be false in P0")
    _need(ing.get("hosts") == [HOST], f"facade ingress.hosts must be exactly [{HOST}]")
    _need(ing.get("path") == "/mcp", "facade ingress.path must be /mcp")
    paths = [e.get("path") for e in facade.get("extraIngresses", [])]
    _need(paths == [METADATA_PATH], f"facade extra ingress paths must be exactly [{METADATA_PATH}]")
    for e in facade.get("extraIngresses", []):
        _need(e.get("hosts") == [HOST], "extra ingress host must be exactly the Glovo host")
    env = facade.get("env", {})
    _need(env.get("AUTH_REQUIRED") == "true", "facade AUTH_REQUIRED must be \"true\"")
    _need(env.get("GLOVO_ENABLED") == "false", "facade kill switch GLOVO_ENABLED must be \"false\"")
    _need(env.get("GLOVO_ALLOWLIST") == "", "facade GLOVO_ALLOWLIST must be empty")
    _need(env.get("GLOVO_TEAM_FALLBACK") == "false", "facade GLOVO_TEAM_FALLBACK must be \"false\"")
    _need(env.get("OAUTH_RESOURCE") == f"https://{HOST}/mcp", "facade OAUTH_RESOURCE must be the MCP URL")
    csc = facade.get("containerSecurityContext", {})
    _need(csc.get("runAsNonRoot") is True and csc.get("readOnlyRootFilesystem") is True,
          "facade must keep the hardened security context")

    for name in ("provider", "control"):
        v = _load(base / VALUES[name])
        _need(not v.get("ingress", {}).get("enabled"), f"{name} must have no Ingress")
        _need(not v.get("extraIngresses"), f"{name} must have no extra Ingress")
        _need(v.get("service", {}).get("type", "ClusterIP") == "ClusterIP",
              f"{name} Service must be ClusterIP (no NodePort/LoadBalancer)")
    prov = _load(base / VALUES["provider"])
    _need(prov.get("env", {}).get("TEMPORAL_NAMESPACE") == "mctl-assistants-provider-glovo",
          "provider Temporal identity must be mctl-assistants-provider-glovo")
    _need(bool(prov.get("extraExternalSecrets")), "provider credentials must come from an ExternalSecret")
    ctl = _load(base / VALUES["control"])
    _need(ctl.get("env", {}).get("TEMPORAL_NAMESPACE") == "mctl-assistants",
          "control Temporal identity must be mctl-assistants")

    ten = _load(base / TENANT)
    _need(ten.get("tenant", {}).get("networking", {}).get("allowInternetEgress") is False,
          "provider tenant must set allowInternetEgress: false")
    _need(ten.get("tenant", {}).get("networking", {}).get("allowClusterEgress") is False,
          "provider tenant must set allowClusterEgress: false")

    for p in base.rglob("*"):
        if p.is_file() and p.suffix in {".yaml", ".md"}:
            _need(not SECRET_SHAPED.search(p.read_text()), f"secret-shaped value in {p.relative_to(root)}")


def check_provenance(root: Path) -> None:
    """P0 validates staged provenance shape only. No digest is demanded here."""
    prov = _load(root / STAGED / "provenance.yaml")
    images = (prov or {}).get("images")
    _need(isinstance(images, dict) and set(images) == {"facade", "provider", "control"},
          "provenance.yaml needs exactly facade, provider, control")
    for name, img in images.items():
        for key in ("repository", "digest", "sourceRepo", "commit", "sbom", "buildRun"):
            _need(bool(img.get(key)), f"provenance {name}.{key} missing")


def leak_guard(root: Path, allowed_lines: dict[str, frozenset[str]] | None = None,
               allowed_paths: frozenset[str] | None = None) -> None:
    """Deny unless the exact line is listed for the exact file. A path whose
    name matches is refused unless it is exactly in ALLOWED_PATHS, which
    exempts only the name, never the lines. Ignores gate.yaml and every local
    marker on purpose."""
    if allowed_lines is None:
        allowed_lines = ALLOWED_LINES
    if allowed_paths is None:
        allowed_paths = ALLOWED_PATHS
    repos = []
    try:
        images = _load(root / STAGED / "provenance.yaml").get("images", {})
        repos = [i["repository"] for i in images.values() if i.get("repository")]
    except Unknown:
        raise
    except (AttributeError, KeyError) as e:
        raise Unknown(f"provenance unreadable: {e}") from e
    top = root / RECONCILED
    _need(top.is_dir(), f"{RECONCILED} missing")
    for p in sorted(top.rglob("*")):
        if not p.is_file() or "agents-state" in p.relative_to(top).parts:
            continue
        try:
            text = p.read_text()
        except (OSError, UnicodeDecodeError):
            continue  # binary content cannot carry a values file
        rel = str(p.relative_to(root))
        name_leak = LEAK.search(str(p.relative_to(top))) and rel not in allowed_paths
        if name_leak or any(r in text for r in repos):
            raise Refused(f"Glovo/assistants reference in reconciled path {rel}")
        if rel in LISTING_FILES:
            continue
        allowed = allowed_lines.get(rel, frozenset())
        for line in text.splitlines():
            if LEAK.search(line) and line not in allowed:
                raise Refused(f"Glovo/assistants reference in reconciled path {rel}")


def _run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def render_checks(root: Path) -> None:
    for tool in ("helm", "kubeconform"):
        if shutil.which(tool) is None:
            raise Unknown(f"{tool} not installed")
    base = root / STAGED
    # Set by validate-manifests.yml; without it only built-in kinds resolve.
    schema = ["-schema-location", os.environ.get("SCHEMA_LOCATION") or "default"]
    jobs = []
    for name in ("facade", "provider", "control"):
        for flag in ("false", "true"):
            jobs.append((name, ["helm", "template", "t", str(root / "platform-gitops/helm-charts/base-service"),
                                "-f", str(base / VALUES[name]), "--set", f"ingress.enabled={flag}"
                                + (",ingress.hosts[0]=" + HOST if flag == "true" and name != "facade" else "")]))
    jobs.append(("tenant", ["helm", "template", "t", str(root / "platform-gitops/helm-charts/tenant"),
                            "-f", str(base / TENANT)]))
    for name, cmd in jobs:
        r = _run(cmd)
        _need(r.returncode == 0, f"helm template failed for {name}: {r.stderr.strip()[:300]}")
        docs = [d for d in yaml.safe_load_all(r.stdout) if d]
        kinds = [d.get("kind") for d in docs]
        if name in ("provider", "control") and "--set" in cmd and "ingress.enabled=true" in cmd[-1]:
            continue  # shape probe only: the Ingress guard below judges the real render
        if name in ("provider", "control"):
            _need("Ingress" not in kinds, f"{name} render contains an Ingress")
        for d in docs:
            if d.get("kind") == "Service":
                _need(d.get("spec", {}).get("type", "ClusterIP") == "ClusterIP",
                      f"{name} Service is not ClusterIP")
        k = _run(["kubeconform", "-strict", "-summary", *schema, "-"], input=r.stdout)
        _need(k.returncode == 0, f"kubeconform failed for {name}: {(k.stdout + k.stderr).strip()[:300]}")
    for p in sorted((base / "netpol").glob("*.yaml")):
        k = _run(["kubeconform", "-strict", "-summary", *schema, str(p)])
        _need(k.returncode == 0, f"kubeconform failed for {p.name}")


def run(root: Path, render: bool = True, allowed: dict[str, frozenset[str]] | None = None,
        allowed_paths: frozenset[str] | None = None) -> int:
    try:
        check_staged_values(root)
        check_provenance(root)
        leak_guard(root, allowed, allowed_paths)
        if render:
            render_checks(root)
    except Refused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return REFUSED
    except (Unknown, OSError) as e:
        print(f"UNKNOWN: {e}", file=sys.stderr)
        return UNKNOWN
    except (AttributeError, TypeError, KeyError) as e:
        # A nested key of the wrong shape (`env: null`, `ingress: []`) cannot
        # be judged either way, so it is UNKNOWN, never a traceback or a pass.
        print(f"UNKNOWN: staged document has an unexpected shape: {e!r}", file=sys.stderr)
        return UNKNOWN
    print("glovo-m1: ok")
    return 0


def _fixture(dst: Path) -> None:
    shutil.copytree(ROOT / STAGED, dst / STAGED)
    (dst / RECONCILED / "services/labs/x").mkdir(parents=True)
    (dst / RECONCILED / "services/labs/x/values.yaml").write_text("image:\n  repository: x\n")


def _edit(root: Path, rel: str, fn: Any) -> None:
    p = root / STAGED / rel
    doc = yaml.safe_load(p.read_text())
    fn(doc)
    p.write_text(yaml.safe_dump(doc))


def selftest() -> int:
    cases: list[tuple[str, int, Any, Any]] = []

    def add(name: str, want: int, mutate: Any, allowed: Any = None, paths: Any = None) -> None:
        cases.append((name, want, mutate, allowed, paths))

    add("baseline passes", 0, lambda r: None)
    add("T2 host in reconciled labs values", REFUSED,
        lambda r: (r / RECONCILED / "services/labs/x/values.yaml").write_text(f"ingress:\n  host: {HOST}\n"))
    add("assistants namespace in reconciled path", REFUSED,
        lambda r: (r / RECONCILED / "services/labs/x/values.yaml").write_text("ns: mctl-assistants\n"))
    add("provenance image in reconciled path", REFUSED,
        lambda r: (r / RECONCILED / "services/labs/x/values.yaml").write_text(
            "image:\n  repository: ghcr.io/mctlhq/glovo-provider-worker\n"))

    def listing(rel: str, text: str) -> Any:
        def write(r: Path) -> None:
            p = r / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        return write
    (listing_file,) = LISTING_FILES
    add("CI-only listing may name a Glovo variable", 0,
        listing(listing_file, "- variable: values.env.GLOVO_LINK_RESOURCE\n"))
    add("a sibling of the CI-only listing naming Glovo refuses", REFUSED,
        listing("platform-gitops/governance/other.yaml", "- variable: values.env.GLOVO_LINK_RESOURCE\n"))
    add("provenance image in the CI-only listing refuses", REFUSED,
        listing(listing_file, "image: ghcr.io/mctlhq/glovo-provider-worker\n"))

    def forged(r: Path) -> None:
        # A1/A2/A3: forged approvals plus a valid reconciled provider Deployment.
        _edit(r, "gate.yaml", lambda d: d["phases"].update(
            p1={"state": "approved", "approval": "https://github.com/x/y/issues/1"},
            p2={"state": "approved", "approval": "https://github.com/x/y/issues/2"}))
        d = r / RECONCILED / "services/mctl-assistants-provider-glovo/provider-worker"
        d.mkdir(parents=True)
        (d / "values.yaml").write_text(
            "image:\n  repository: ghcr.io/mctlhq/glovo-provider-worker\n  tag: 1.0.0\n")
    add("A2 forged gate.yaml approvals with reconciled provider", REFUSED, forged)
    add("T3 provider with Ingress", REFUSED,
        lambda r: _edit(r, VALUES["provider"], lambda d: d.__setitem__("ingress", {"enabled": True})))
    add("T3 provider NodePort", REFUSED,
        lambda r: _edit(r, VALUES["provider"], lambda d: d["service"].__setitem__("type", "NodePort")))
    add("T4 kill switch on", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["env"].__setitem__("GLOVO_ENABLED", "true")))
    add("T4 non-empty allowlist", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["env"].__setitem__("GLOVO_ALLOWLIST", "u1")))
    add("T4 team fallback on", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["env"].__setitem__("GLOVO_TEAM_FALLBACK", "true")))
    add("facade ingress enabled in P0", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["ingress"].__setitem__("enabled", True)))
    add("facade extra host", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["ingress"].__setitem__("hosts", [HOST, "x.mctl.ai"])))
    add("facade extra path", REFUSED,
        lambda r: _edit(r, VALUES["facade"], lambda d: d["extraIngresses"].append(
            {"hosts": [HOST], "path": "/admin"})))
    add("tenant internet egress", REFUSED,
        lambda r: _edit(r, TENANT, lambda d: d["tenant"]["networking"].__setitem__("allowInternetEgress", True)))
    add("tenant cluster egress", REFUSED,
        lambda r: _edit(r, TENANT, lambda d: d["tenant"]["networking"].__setitem__("allowClusterEgress", True)))
    add("unlisted staged file", REFUSED,
        lambda r: (r / STAGED / "netpol/new.yaml").write_text("a: 1\n"))
    add("secret-shaped value", REFUSED,
        lambda r: (r / STAGED / "secrets-map.md").write_text("token ghp_abcdef\n"))
    add("T5 provenance incomplete", REFUSED,
        lambda r: _edit(r, "provenance.yaml", lambda d: d["images"]["facade"].pop("sbom")))
    add("T6 gate.yaml missing", UNKNOWN, lambda r: (r / STAGED / "gate.yaml").unlink())
    add("T6 gate.yaml unparseable", UNKNOWN, lambda r: (r / STAGED / "gate.yaml").write_text(": : :\n- ["))
    for rel in (VALUES["facade"], VALUES["provider"], VALUES["control"], TENANT,
                "provenance.yaml", "target-paths.yaml", "gate.yaml"):
        add(f"empty {rel}", UNKNOWN, lambda r, rel=rel: (r / STAGED / rel).write_text(""))
    add("provenance.yaml is a list", UNKNOWN, lambda r: (r / STAGED / "provenance.yaml").write_text("- a\n"))
    add("facade env: null", UNKNOWN,
        lambda r: _edit(r, VALUES["facade"], lambda d: d.__setitem__("env", None)))
    add("provider ingress is a list", UNKNOWN,
        lambda r: _edit(r, VALUES["provider"], lambda d: d.__setitem__("ingress", [])))

    # Exact-line allowlist (runbook "Leak guard at activation").
    a_file = f"{RECONCILED}/services/labs/x/values.yaml"
    a_line = "  - name: glovo_runtime"
    allow = {a_file: frozenset({a_line})}
    add("allowlist: listed line in listed file passes", 0,
        lambda r: (r / a_file).write_text(f"roles:\n{a_line}\n"), allow)
    # Host block shape of activation step C: only the host line matches LEAK.
    h_line = "      - host: glovo.mctl.ai"
    h_block = f"hosts:\n{h_line}\n        paths:\n          - /mcp\n          - /.well-known/oauth-protected-resource\n"
    add("allowlist: non-matching path lines under an allowed host need no entry", 0,
        lambda r: (r / a_file).write_text(h_block), {a_file: frozenset({h_line})})
    add("allowlist: the host line itself is still required", REFUSED,
        lambda r: (r / a_file).write_text(h_block), {a_file: frozenset()})
    add("allowlist: same line in another file refuses", REFUSED,
        lambda r: (r / RECONCILED / "services/labs/y.yaml").write_text(f"roles:\n{a_line}\n"), allow)
    add("allowlist: extra Glovo line next to an allowed one refuses", REFUSED,
        lambda r: (r / a_file).write_text(f"roles:\n{a_line}\n  - name: glovo_extra\n"), allow)
    add("allowlist: changed whitespace refuses", REFUSED,
        lambda r: (r / a_file).write_text(f"roles:\n {a_line}\n"), allow)
    add("allowlist: Glovo path name refuses even with allowed lines", REFUSED,
        lambda r: (r / RECONCILED / "services/labs/glovo.yaml").write_text(f"{a_line}\n"),
        {f"{RECONCILED}/services/labs/glovo.yaml": frozenset({a_line})})
    add("allowlist: provenance image refuses even on an allowed line", REFUSED,
        lambda r: (r / a_file).write_text("  repository: ghcr.io/mctlhq/glovo-provider-worker\n"),
        {a_file: frozenset({"  repository: ghcr.io/mctlhq/glovo-provider-worker"})})
    add("allowlist: forged gate.yaml unlocks nothing", REFUSED,
        lambda r: (_edit(r, "gate.yaml", lambda d: d["phases"].update(
            p1={"state": "approved", "approval": "https://github.com/x/y/issues/1"})),
            (r / a_file).write_text("ns: mctl-assistants\n")), allow)
    add("allowlist: real ALLOWED_LINES on an untouched tree passes", 0, lambda r: None)

    # Exact-path allowlist (C2-2). The real constant is pinned first, then the
    # behaviour is proven with it injected so the cases do not depend on it.
    svc = "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yaml"
    s_line = "  name: mctl-glovo"
    s_allow = {svc: frozenset({s_line})}
    s_paths = frozenset({svc})

    def put(rel: str, text: str) -> Any:
        def w(r: Path) -> None:
            (r / rel).parent.mkdir(parents=True, exist_ok=True)
            (r / rel).write_text(text)
        return w

    add("paths: allowed file with an allowed line passes", 0, put(svc, f"metadata:\n{s_line}\n"),
        s_allow, s_paths)
    add("paths: allowed path alone does not unlock its lines", REFUSED, put(svc, f"metadata:\n{s_line}\n"),
        None, s_paths)
    add("paths: allowed file with an extra Glovo line refuses", REFUSED,
        put(svc, f"{s_line}\n  name: mctl-glovo-extra\n"), s_allow, s_paths)
    add("paths: allowed file with changed whitespace refuses", REFUSED,
        put(svc, f" {s_line}\n"), s_allow, s_paths)
    add("paths: allowed file carrying a provenance image refuses", REFUSED,
        put(svc, "  image: ghcr.io/mctlhq/glovo-provider-worker\n"), s_allow, s_paths)
    add("paths: allowed file carrying the assistants namespace refuses", REFUSED,
        put(svc, "  ns: mctl-assistants\n"), s_allow, s_paths)
    for near in (
        "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo-secrets.yaml",
        "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yml",
        "platform-gitops/bootstrap/templates/mctl-platform/Mctl-Glovo.yaml",
        "platform-gitops/bootstrap/templates/mctl-platform/sub/mctl-glovo.yaml",
        "platform-gitops/bootstrap/templates/mctl-glovo.yaml",
        "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yaml.bak",
        "platform-gitops/services/admins/mctl-glovo/values.yaml",
        "platform-gitops/bootstrap/templates/mctl-glovo/mctl-glovo.yaml",
    ):
        add(f"paths: near-miss {near} refuses", REFUSED, put(near, "x: 1\n"),
            {near: frozenset()}, s_paths)
    add("paths: near-miss with the allowed file's line entry still refuses", REFUSED,
        put("platform-gitops/services/admins/mctl-glovo/values.yaml", f"{s_line}\n"),
        {"platform-gitops/services/admins/mctl-glovo/values.yaml": frozenset({s_line})}, s_paths)
    add("paths: a Glovo directory with an innocuous file name refuses", REFUSED,
        put("platform-gitops/bootstrap/templates/mctl-glovo/other.yaml", "x: 1\n"), None, s_paths)
    add("paths: an empty path set refuses the service template", REFUSED,
        put(svc, "x: 1\n"), s_allow, frozenset())
    add("paths: forged gate.yaml unlocks nothing for a near-miss path", REFUSED,
        lambda r: (_edit(r, "gate.yaml", lambda d: d["phases"].update(
            p1={"state": "approved", "approval": "https://github.com/x/y/issues/1"})),
            put("platform-gitops/services/admins/mctl-glovo/values.yaml", "x: 1\n")(r)),
        None, s_paths)

    # Real default constants (no injection): widening or breaking the shipped
    # ALLOWED_PATHS / ALLOWED_LINES must fail here, not only the injected cases.
    add("real defaults: the allowed service template with innocuous content passes", 0,
        put(svc, "x: 1\n"))
    add("real defaults: the allowed service template with an unlisted Glovo line refuses", REFUSED,
        put(svc, f"{s_line}-unlisted\n"))
    for near in (
        "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo-secrets.yaml",
        "platform-gitops/bootstrap/templates/mctl-platform/mctl-glovo.yml",
        "platform-gitops/bootstrap/templates/mctl-platform/sub/mctl-glovo.yaml",
        "platform-gitops/bootstrap/templates/mctl-glovo.yaml",
        "platform-gitops/bootstrap/templates/mctl-glovo/other.yaml",
        "platform-gitops/services/admins/mctl-glovo/values.yaml",
    ):
        add(f"real defaults: near-miss {near} refuses", REFUSED, put(near, "x: 1\n"))

    # The control-caller entries, proven on the real ALLOWED_LINES one file at
    # a time and both ways (listed line passes in its own file only; an
    # unlisted sibling, a whitespace change and the same line elsewhere refuse).
    unlisted_api_files: list[str] = []
    for rel in C2_API_CONTROL_FILES:
        listed = sorted(x for x in ALLOWED_LINES.get(rel, frozenset()) if LEAK.search(x))
        if not listed:
            unlisted_api_files.append(rel)
            continue
        for one in listed:
            add(f"api control entries: {rel}: {one.strip()[:40]}: a listed line passes", 0,
                put(rel, f"x: 1\n{one}\n"))
            add(f"api control entries: {rel}: {one.strip()[:40]}: an unlisted sibling refuses", REFUSED,
                put(rel, f"{one}\n  glovo_unlisted_sibling: 1\n"))
            add(f"api control entries: {rel}: {one.strip()[:40]}: changed whitespace refuses", REFUSED,
                put(rel, f" {one}\n"))
            add(f"api control entries: {rel}: {one.strip()[:40]}: the same line in another file refuses", REFUSED,
                put("platform-gitops/services/labs/y.yaml", f"{one}\n"))

    # The exact lines the wiring needs are pinned, so dropping one (or the
    # whole entry) fails here and not only on the real tree.
    api_pins = (
        ("platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml",
         '            GLOVO_C2_KILLSWITCH_ENABLED: "true"'),
        ("platform-gitops/bootstrap/templates/mctl-platform/mctl-api.yaml",
         '            GLOVO_C2_CONTROL_TOKEN_FILE: "/var/run/secrets/c2-control/token"'),
        ("platform-gitops/bootstrap/templates/mctl-platform/mctl-api-c2-control.yaml",
         '        key: platform/mctl-glovo/control-caller'),
    )
    missing_pins = [(f, ln) for f, ln in api_pins if ln not in ALLOWED_LINES.get(f, frozenset())]
    for f, ln in missing_pins:
        print(f"FAIL api control pin: {f}: {ln.strip()} is not in ALLOWED_LINES", file=sys.stderr)
    failed = len(unlisted_api_files) + len(missing_pins)
    for rel in unlisted_api_files:
        print(f"FAIL api control entries: {rel} has no listed lines in ALLOWED_LINES", file=sys.stderr)
    # The C2 cluster service entries (mctlhq/mctl-glovo#11), proven on the real
    # ALLOWED_LINES, one file at a time and both ways: the listed line passes
    # in its own file only, and an unlisted sibling, a whitespace change and
    # the same line in another file all refuse.
    unlisted_c2_files: list[str] = []
    for rel in C2_SERVICE_FILES:
        listed = sorted(ALLOWED_LINES.get(rel, frozenset()))
        if not listed:
            unlisted_c2_files.append(rel)
            continue
        one = next((x for x in listed if LEAK.search(x)), listed[0])
        add(f"c2 entries: {rel}: a listed line passes", 0, put(rel, f"x: 1\n{one}\n"))
        add(f"c2 entries: {rel}: an unlisted sibling line refuses", REFUSED,
            put(rel, f"{one}\n  - name: glovo_unlisted_sibling\n"))
        add(f"c2 entries: {rel}: changed whitespace refuses", REFUSED, put(rel, f" {one}\n"))
        add(f"c2 entries: {rel}: the same line in another file refuses", REFUSED,
            put("platform-gitops/services/labs/y.yaml", f"{one}\n"))

    failed += len(unlisted_c2_files)
    for rel in unlisted_c2_files:
        print(f"FAIL c2 entries: {rel} has no listed lines in ALLOWED_LINES", file=sys.stderr)
    listing_pinned = LISTING_FILES == {"platform-gitops/governance/public-endpoint-dependencies.yaml"}
    failed += not listing_pinned
    print(f"{'ok  ' if listing_pinned else 'FAIL'} listings: LISTING_FILES is exactly the #3284 allowlist",
          file=sys.stderr)
    pinned = ALLOWED_PATHS == {svc}
    failed += not pinned
    print(f"{'ok  ' if pinned else 'FAIL'} paths: ALLOWED_PATHS is exactly the one service template",
          file=sys.stderr)
    for name, want, mutate, allowed, paths in cases:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            _fixture(root)
            mutate(root)
            got = run(root, render=False, allowed=allowed, allowed_paths=paths)
        ok = got == want
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {got}, want {want}", file=sys.stderr)
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        return selftest()
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    return run(ROOT)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
