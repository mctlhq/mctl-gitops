#!/usr/bin/env python3
"""Detect a stale tool catalogue on the Cloudflare MCP portal.

The portal serves clients from a snapshot of each upstream's tools --
names, `inputSchema` and `outputSchema` included. For a server in manual OAuth mode that
snapshot is taken once, at the first user authorization, and never
refreshed: `POST servers/{id}/sync` answers `success` and does nothing
(documented under the MCP Portals limitations; measured 2026-09-13,
mctlhq/.github#64). Two things then go wrong silently:

  - a tool added upstream is not in the catalogue, so the allowlist cannot
    enable it and no client ever sees it;
  - a tool whose output schema changed is validated by clients against the
    OLD schema. With `additionalProperties: false` in the snapshot, every
    added field is a failed call (mctlhq/mctl-telegram#637).

Neither is visible to `tofu plan`: `tools` is a computed attribute, and
mcp-portal.tf builds the mapping from the committed allowlists/catalogue.json,
not from the live catalogue. This compares the live snapshot with
the allowlist each owning repository commits on `main` -- that file is
test-enforced there to equal the set of tools the server registers, so it
is the honest statement of which tools the upstream advertises -- and
inspects the stored inputSchema and outputSchema for the closed form.

What it does NOT detect, stated so nobody reads more into a green run: a
schema whose CONTENT changed while its tool kept its name and its snapshot
stayed open, on either side. A retyped property or a newly required
parameter breaks clients against the stale snapshot exactly like a field
added to an output does, and nothing
here can see it, because no authoritative copy of the upstream's schemas is
committed anywhere to compare against -- the allowlist carries names and
decisions, not schemas. Closing that gap means a golden catalogue file in
each owning repository; tracked separately, and the reason this check
reports "names and closedness" rather than "the catalogue is fresh".

Usage:
    tofu show -json | portal-catalogue-drift.py
    portal-catalogue-drift.py --account <id>
    portal-catalogue-drift.py --selftest

The account id comes from `--account`, else `$CLOUDFLARE_ACCOUNT_ID`, else
the `account_id` of the MCP server resources in `tofu show -json` on stdin
-- the same address the registration check reads, so the two cannot check
different accounts.

Exit status, and the split matters because the remedies cost different
things:

    0  in sync (any waived finding is printed, and the run says so)
    1  the catalogue is stale -- re-snapshot per the portal README, which
       takes a server down and makes every portal user re-authorize
    2  a side could not be read, or a server holds no tools at all -- the
       servers that WERE compared are still reported; an unauthorized server
       needs a user to sign in, anything else is a check to fix
    3  a waiver in this file needs attention -- it matches nothing any more,
       or it still names tools that have stopped firing. Delete or narrow it
       here; do NOT re-snapshot for either
    4  an upstream this script expects is not mapped on the portal at all --
       restore the mapping, or retire it from OWNERS
    5  the portal is fine, but the catalogue committed in
       infrastructure/cloudflare/portal/allowlists/catalogue.json no longer
       matches it (a server re-synced) -- update that file in a PR, which is
       what mcp-portal.tf builds updated_tools from. Do NOT re-snapshot
    6  the only finding is a status-5 lag, and for every lagging server an open
       allowlist bump PR (--pending) already names every live tool: the
       update exists and waits on review, so the remedy is merging that PR.
       Lowest priority on purpose: any other finding returns its own status.
       A --pending file that is absent or unreadable covers nothing (status 5)

Every non-zero status is a finding a caller must surface. 6 is the one a
caller may surface without paging -- cloudflare-drift.yml hands it to the land
job, which names the PR -- never one it may drop.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import http.client
import json
import os
import pathlib
import re
import sys
import tempfile
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"
RAW = "https://raw.githubusercontent.com"

# Portal server id -> the repository whose docs/portal-allowlist.json is the
# statement of that upstream's tool set. A server on the portal that is not
# named here is reported as undetermined, not skipped: an unchecked upstream
# is how this class of drift stays invisible.
#
# Every allowlist here except `projects`'s is fetched from
# raw.githubusercontent.com WITHOUT a token, which works because those
# repositories are public -- measured 2026-09-13 for the first three,
# 2026-09-24 for `mctl-alice` and `mctl-coolify-mcp`, `gh repo view --json
# isPrivate` is false for each.
#
# `alice` and `coolify` are both mapped here even though only `coolify` gets a
# Terraform resource in this change (mctlhq/mctl-gitops#1363): `alice` was
# already a live DCR resource in mcp-servers.tf with no OWNERS entry, so
# `expected_missing` could never see it and a mapped-but-forgotten server
# stayed invisible to this check.
OWNERS = {
    "tg": "mctlhq/mctl-telegram",
    "api": "mctlhq/mctl-api",
    "seerrsense": "mctlhq/seerrsense",
    "projects": "mctlhq/projects-mcp",
    "alice": "mctlhq/mctl-alice",
    "coolify": "mctlhq/mctl-coolify-mcp",
}

# `projects-mcp` is the case that comment anticipated: it is private on
# purpose -- it holds the grants, the customers' contact details and the
# deploy keys to other people's documentation repositories -- so the
# unauthenticated raw fetch answers 404 for it and always will. It goes
# through the contents API with a token instead.
#
# Named here rather than probed. A repository that quietly turns private
# should have to change this file; discovering it at runtime would let the
# fetch path change under a check whose whole job is noticing changes.
PRIVATE_OWNERS = {"projects"}

# Upstreams with no owning repository to fetch an allowlist from. `argocd` is a
# third-party server (a fork of the Argo CD MCP server kept free of anything
# specific to this portal), so there is no docs/portal-allowlist.json to
# vendor. Its statement of the tool set is the literal `updated_tools` list in
# mapping.json -- the entry the validator already requires for any server with
# `vendored: false`. Named here rather than inferred from mapping.json, for the
# same reason PRIVATE_OWNERS is: a server should have to be added to this file
# to change how it is checked, and a vendored server must never silently fall
# back to the weaker, in-repo statement.
# `grafana` is the second: the upstream grafana/mcp-grafana image, unmodified.
# `streamline` is the third: the owner's media server at home, whose extension
# lives in a personal repository.
MAPPING_OWNED = {"argocd", "grafana", "streamline"}

# Every upstream this check expects to find on the portal.
KNOWN_SERVERS = set(OWNERS) | MAPPING_OWNED

# Read by the fetch below. `ALLOWLIST_TOKEN` is set by cloudflare-drift.yml
# from a mctl-org-read App token (environment app-org-read) with contents:read;
# GITHUB_TOKEN would not do, being scoped to this repository.
TOKEN_ENV = "ALLOWLIST_TOKEN"
GITHUB_API = "https://api.github.com"
PORTAL = "mcp"

# What mcp-portal.tf builds `servers[].updated_tools` from, because provider
# 5.24 cannot read the catalogue itself (mctlhq/mctl-gitops#1382). Compared
# here with the live catalogue by name only. Order belongs to `tofu plan`: the
# portal keeps its own stored order in updated_tools, new tools last, while the
# server's tool list comes back sorted, so no file can match both (tg, 2026-12-24).
CATALOGUE_FILE = (pathlib.Path(__file__).resolve().parents[1]
                  / "infrastructure/cloudflare/portal/allowlists/catalogue.json")

# The literal list for MAPPING_OWNED servers, next to catalogue.json.
MAPPING_FILE = CATALOGUE_FILE.with_name("mapping.json")


class Undetermined(Exception):
    """The check could not be computed. Distinct from drift; exits 2."""


# GitHub's REST API asks every caller to identify itself, and urllib's
# default `Python-urllib/3.x` identifies nobody. Sent on the Cloudflare calls
# too: one header, and a rate-limit conversation with either provider starts
# from a name rather than from a packet capture.
USER_AGENT = "mctl-gitops-portal-catalogue-drift"


def _get(url: str, token: str | None, what: str, accept: str | None = None) -> dict:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        # The GitHub contents API answers base64 metadata by default and the
        # file itself under this Accept. json.load below wants the file.
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise Undetermined(f"{what}: answered {e.code}: {e.read()[:200]!r}")
    except urllib.error.URLError as e:
        raise Undetermined(f"{what}: unreachable: {e.reason}")
    except json.JSONDecodeError as e:
        raise Undetermined(f"{what}: not JSON: {e}")
    except (OSError, http.client.HTTPException) as e:
        # The headers arrived and the body did not: a read timeout, a reset
        # connection, an IncompleteRead. Uncaught, Python exits 1 -- the code
        # the workflow renders as "TOOL CATALOGUE STALE" with a re-snapshot
        # instruction, for a check that never compared anything. TimeoutError
        # and ConnectionResetError are both OSError subclasses.
        raise Undetermined(f"{what}: connection failed mid-response: {e!r}")


def account_from_state(state: dict) -> str:
    """account_id of the MCP server resources in the root, all agreeing."""
    found: set[str] = set()
    stack = [state.get("values", {}).get("root_module", {})]
    while stack:
        mod = stack.pop()
        for res in mod.get("resources", []) or []:
            if res.get("type") == "cloudflare_zero_trust_access_ai_controls_mcp_server":
                acct = (res.get("values") or {}).get("account_id")
                if acct:
                    found.add(acct)
        stack.extend(mod.get("child_modules", []) or [])
    if len(found) != 1:
        raise Undetermined(f"state names {len(found)} account ids for MCP servers, expected one")
    return found.pop()


def server_ids_from_state(state: dict) -> set[str]:
    """The MCP server ids OpenTofu has actually applied.

    An entry in OWNERS is a statement about a server that exists. Between the
    merge that adds one and the apply that creates it, it exists in neither
    state nor the portal, and comparing OWNERS against the portal alone
    reported that gap as the loudest finding this file has -- a whole upstream
    vanished from production -- every night until somebody clicked apply.

    The cost is small and worth naming: a server removed from state AND from
    the portal out of band goes quiet here. It does not go unnoticed, because
    the plan step this check runs behind then wants to create it back.
    """
    out: set[str] = set()
    stack = [state.get("values", {}).get("root_module", {})]
    while stack:
        mod = stack.pop()
        for res in mod.get("resources", []) or []:
            if res.get("type") == "cloudflare_zero_trust_access_ai_controls_mcp_server":
                sid = (res.get("values") or {}).get("id")
                if sid:
                    out.add(sid)
        stack.extend(mod.get("child_modules", []) or [])
    return out


def portal_servers(account: str, token: str) -> list[str]:
    body = _get(f"{API}/accounts/{account}/access/ai-controls/mcp/portals/{PORTAL}", token, "portal")
    if not body.get("success"):
        raise Undetermined(f"portal: API refused: {body.get('errors')}")
    servers = [s.get("server_id") for s in (body.get("result") or {}).get("servers") or []]
    if not servers:
        raise Undetermined("portal: no servers mapped -- silent success here would be wrong")
    if any(sid is None for sid in servers):
        # Otherwise None is carried into live_snapshot, requests
        # .../servers/None, and the run reports a server called "None" instead
        # of the shape problem -- and, if the nameless entry is one this script
        # expects, ALSO reports that server as missing from the portal.
        raise Undetermined("portal: a server mapping has no server_id; refusing to compare")
    return servers


def live_snapshot(account: str, server: str, token: str) -> dict:
    body = _get(f"{API}/accounts/{account}/access/ai-controls/mcp/servers/{server}", token, server)
    if not body.get("success"):
        raise Undetermined(f"{server}: API refused: {body.get('errors')}")
    return body.get("result") or {}


def allowlist_source(server: str, repo: str, token: str | None) -> tuple[str, str | None, str | None]:
    """(url, token, accept) for this server's allowlist.

    Split out from the fetch so the choice is testable without a network: a
    public repository reached with a token would work and still be wrong, and
    a private one reached without one 404s in the nightly rather than here.
    """
    if server not in PRIVATE_OWNERS:
        return (f"{RAW}/{repo}/main/docs/portal-allowlist.json", None, None)
    if not token:
        raise Undetermined(
            f"{server}: {repo} is private and ${TOKEN_ENV} is not set; "
            "the allowlist cannot be read"
        )
    return (
        f"{GITHUB_API}/repos/{repo}/contents/docs/portal-allowlist.json?ref=main",
        token,
        "application/vnd.github.raw",
    )


def mapping_allowlist(server: str, mapping_doc: object) -> dict:
    """The allowlist of a MAPPING_OWNED server, from mapping.json's literal list.

    Same shape as an owner's file for compare(): {"server", "tools": [{name,
    enabled}]}. Pure (the document is passed in) so selftest() can drive every
    refusal without touching the repository. A vendored entry is refused: its
    statement lives in an owning repo, and reading a literal list that the
    validator does not allow on it would compare against the wrong thing.
    """
    servers = mapping_doc.get("servers") if isinstance(mapping_doc, dict) else None
    entry = servers.get(server) if isinstance(servers, dict) else None
    if not isinstance(entry, dict):
        raise Undetermined(f"{server}: no entry in {MAPPING_FILE.name}; cannot read its tool list")
    if entry.get("vendored") is not False:
        raise Undetermined(f"{server}: is in MAPPING_OWNED but {MAPPING_FILE.name} does not say vendored: false")
    tools = entry.get("updated_tools")
    if not isinstance(tools, list):
        raise Undetermined(f"{server}: {MAPPING_FILE.name} updated_tools is not a list")
    return {"server": server, "tools": tools}


def owner_allowlist(server: str) -> dict:
    if server in MAPPING_OWNED:
        try:
            doc = json.loads(MAPPING_FILE.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001 - the exit code is the point
            raise Undetermined(f"{server}: {MAPPING_FILE.name} could not be read: {e!r}") from e
        return mapping_allowlist(server, doc)
    repo = OWNERS.get(server)
    if not repo:
        raise Undetermined(f"{server}: no owning repository known; add it to OWNERS")
    url, token, accept = allowlist_source(server, repo, os.environ.get(TOKEN_ENV))
    body = _get(url, token, f"{server}: {repo} allowlist", accept)
    if body.get("server") != server:
        raise Undetermined(f"{server}: {repo} allowlist names server {body.get('server')!r}")
    return body


# Where a JSON Schema keeps SUBSCHEMAS. The walk visits these and nothing
# else, because a schema also carries data: `examples: [{"additionalProperties":
# false}]` is a perfectly open schema whose sample happens to spell the closed
# form, and reported as closed it is exit 1 and a re-snapshot that cannot
# clear it. Skipping the data keywords by name instead would be wrong the
# other way -- inside `properties` the keys are names the upstream chose, so a
# parameter called `default` or `enum` would take its whole subtree out of the
# walk and hide a genuinely closed schema.
SUBSCHEMA_MAPS = ("properties", "patternProperties", "$defs", "definitions",
                  "dependentSchemas")
SUBSCHEMA_LISTS = ("allOf", "anyOf", "oneOf", "prefixItems")
SUBSCHEMA_VALUES = ("items", "additionalItems", "contains", "not", "if", "then",
                    "else", "propertyNames", "additionalProperties",
                    "unevaluatedItems", "unevaluatedProperties")


def closed_objects(schema, path: str = "") -> list[str]:
    """JSON-pointer-ish paths of every object with additionalProperties:false."""
    out: list[str] = []
    if not isinstance(schema, dict):
        return out
    if schema.get("additionalProperties") is False:
        out.append(path or "/")
    for k in SUBSCHEMA_MAPS:
        v = schema.get(k)
        if isinstance(v, dict):
            for name, sub in v.items():
                out += closed_objects(sub, f"{path}/{k}/{name}")
    for k in SUBSCHEMA_LISTS:
        v = schema.get(k)
        if isinstance(v, list):
            for i, sub in enumerate(v):
                out += closed_objects(sub, f"{path}/{k}/{i}")
    for k in SUBSCHEMA_VALUES:
        v = schema.get(k)
        if isinstance(v, list):          # draft-4 tuple form of `items`
            for i, sub in enumerate(v):
                out += closed_objects(sub, f"{path}/{k}/{i}")
        else:
            out += closed_objects(v, f"{path}/{k}")
    return out


# Every `kind` compare() can emit. KNOWN_STALE keys are checked against this
# in selftest(), so a waiver naming a kind this file cannot produce fails on a
# pull request instead of at night, where it would arrive as a stale catalogue
# and a destructive instruction that fixes nothing.
def catalogue_file_lag(server: str, snapshot: dict, committed: dict) -> str | None:
    """One line when catalogue.json disagrees with the live catalogue, else None.

    Not a KINDS finding: nothing about the portal is wrong, and a waiver is
    not the remedy -- a one-file PR is. A server whose live side cannot be
    read is left to compare(), which already reports it as undetermined.
    """
    live = [t.get("name") for t in (snapshot.get("tools") or []) if isinstance(t, dict)]
    if not live:
        return None
    want = committed.get(server)
    if want is None:
        return f"{server}: not in catalogue.json; add its {len(live)} tool(s)"
    if sorted(want, key=str) == sorted(live, key=str):
        return None
    added = [n for n in live if n not in want]
    gone = [n for n in want if n not in live]
    if added or gone:
        return (f"{server}: catalogue.json differs from the live catalogue "
                f"(last_synced {snapshot.get('last_synced')}) -- synced but not "
                f"committed: {added or 'none'}; committed but not synced: {gone or 'none'}")
    return f"{server}: catalogue.json and the live catalogue repeat a tool name a different number of times"


def updated_catalogue(committed: list | None, live: list[str]) -> list[str]:
    """The live tools in the order catalogue.json should carry them.

    Kept tools stay where they are and new ones go last, which is how the
    portal stores them. Writing the live (sorted) order instead turned the
    plan red with a reorder that no apply could settle.
    """
    kept = [n for n in dict.fromkeys(committed or []) if n in live]
    return kept + [n for n in dict.fromkeys(live) if n not in kept]


KINDS = ("missing-tool", "extra-tool",
         "closed-output-schemas", "closed-input-schemas")


def compare(server: str, snapshot: dict, allowlist: dict) -> list[dict]:
    """Structured findings: {"server", "kind", "names", "message"}.

    `kind` is what a waiver in KNOWN_STALE names and `names` is what it must
    enumerate, so a waiver excuses the tools someone looked at and nothing
    else.
    """
    out: list[dict] = []
    raw_live, raw_want = snapshot.get("tools"), allowlist.get("tools")
    # `tools: null` is the portal's answer for a server waiting on its first
    # authorization -- the case the `if not live` guard below was written for,
    # with the message that says a user has to sign in. Left as None it trips
    # the type check first and that message becomes unreachable, replaced by
    # one about a broken payload shape. Same exit 2, wrong instruction.
    if raw_live is None:
        raw_live = []

    # Everything below this point is the same argument in four shapes: a side
    # this script cannot read is not drift, and exit 1 is the status that
    # means "stale, go re-snapshot", for a server that may be perfectly fresh.
    if not isinstance(raw_live, list) or not isinstance(raw_want, list):
        raise Undetermined(
            f"{server}: tools is not a list "
            f"(portal {type(raw_live).__name__}, allowlist {type(raw_want).__name__}); "
            "refusing to compare")

    live = {t.get("name"): t for t in raw_live}
    want = {t.get("name") for t in raw_want}

    # A nameless entry would otherwise reach sorted() as a None key and raise
    # TypeError.
    if None in live or None in want:
        raise Undetermined(f"{server}: a tool entry has no name; refusing to compare")

    # An empty side is not an empty catalogue. The portal holds no tools for a
    # server nobody has authorized yet -- `status: waiting`, which is also
    # where the README's own recipe parks a server between step 2 and step 3 --
    # and reported as drift that is every upstream tool `missing-tool`, exit 1,
    # and a re-snapshot instruction for a condition only a user signing in can
    # clear. An empty allowlist is the mirror: the file parsed, so its shape
    # changed upstream, and every stored tool would be called `extra-tool`.
    if not live:
        # The remedy follows the evidence. `tools` is None for two payloads:
        # the waiting server, where a user signing in is the fix, and a result
        # that simply has no `tools` -- a thin or renamed body from an API
        # answering success. Asserting the first while printing `status None`
        # right beside it puts the contradiction in one sentence and leaves the
        # on-call to spot it.
        status = snapshot.get("status")
        remedy = ("a server waiting for its first authorization needs a user "
                  "to sign in, not a re-snapshot" if status == "waiting" else
                  "the portal answered without a tool list; this is the check "
                  "or the API to look at, not the catalogue")
        raise Undetermined(
            f"{server}: the portal holds no tools at all (status "
            f"{status!r}, last_synced {snapshot.get('last_synced')}) -- {remedy}")
    if not want:
        raise Undetermined(
            f"{server}: the allowlist lists no tools -- its shape changed "
            "upstream; refusing to call every stored tool extra")

    def add(kind: str, names: list[str], message: str) -> None:
        out.append({"server": server, "kind": kind, "names": names,
                    "message": f"{server}: {message}"})

    for name in sorted(want - set(live)):
        add(KINDS[0], [name],
            f"{name} is upstream but not in the portal catalogue "
            f"(last_synced {snapshot.get('last_synced')}) -- re-snapshot, or the "
            "release that adds it is merged but not deployed yet, in which case "
            "wait for the rollout first")
    for name in sorted(set(live) - want):
        add(KINDS[1], [name],
            f"{name} is in the portal catalogue but no longer upstream -- "
            "re-snapshot, or the release that removes it is merged but not "
            "deployed yet, in which case wait for the rollout first: "
            "re-snapshotting now would capture the tool again and leave this red")

    # Both schemas. The README states the rule for the whole tool definition,
    # and a stale closed inputSchema rejects a parameter the upstream added
    # exactly as a closed outputSchema rejects a field it started returning.
    # Measured 2026-09-13: every stored inputSchema is open today, so this
    # widens what is watched without widening what is red.
    closed_out = sorted(n for n, t in live.items()
                        if closed_objects(t.get("outputSchema")))
    closed_in = sorted(n for n, t in live.items()
                       if closed_objects(t.get("inputSchema")))
    # One kind per side, not one aggregated finding: the kind is what a waiver
    # names, so aggregating them would let the waiver written for five closed
    # OUTPUT schemas silently also excuse those same five tools going closed on
    # the INPUT side -- same tool names, same `names` list, no new signal. That
    # is the exact path this file's own waiver predicts: seerrsense#70 opens
    # the zod output schemas, the next snapshot brings zod's closed inputs, and
    # the finding that should have died (exit 3, "delete the waiver") stays
    # alive instead.
    for kind, names, side in ((KINDS[2], closed_out, "output"),
                              (KINDS[3], closed_in, "input")):
        if not names:
            continue
        add(kind, names,
            f"{len(names)} stored {side}Schema(s) are closed "
            "(additionalProperties:false) -- a field or parameter added "
            "upstream fails the call" + (
                ", and re-snapshotting before the release that opens them is "
                "deployed just captures them closed again"
                if side == "output" else
                ", and a closed input schema may be deliberate upstream, in "
                "which case a KNOWN_STALE entry is the only way out") +
            ": " + ", ".join(names))
    return out


# Findings that are already tracked, with the date the excuse stops working.
# Without this the nightly run for this root is red from the day it lands, and
# a job that is red every night is one people stop reading -- the same disease
# as a green check nobody can trust, which is the argument cloudflare-drift.yml
# makes about itself.
#
# Three rules keep a waiver from becoming a blind spot: it names one kind of
# finding on one server, it expires on a date, and a waiver whose finding has
# stopped firing is itself an error, so the file cannot quietly accumulate
# excuses for things that were fixed months ago.
KNOWN_STALE = {
    ("tg", "missing-tool"): {
        "until": "2027-03-31",
        # None of these is stale, and re-snapshotting would change nothing:
        # tg is a DCR server (since 2026-09-26), the portal re-syncs it on its
        # own (last_synced moves nightly), and the sync still lacks them.
        # The server filters tools/list by what the caller may use, and the
        # portal's admin sync credential is not that caller.
        #   - prepare_send_message: registered only with MCP_APPS_ENABLED=true
        #     and MCP_APPS_WORKSPACE_ONLY off (the MCP Apps prototype,
        #     mctlhq/mctl-telegram#569), which production does not do.
        #     Disabled in the allowlist. Confirmed after tg moved to DCR:
        #     synced 2026-09-26 07:19, still absent.
        #   - draft_reply, send_reply: offered only to a connection whose OAuth
        #     client is bound to the core-reply tool profile; the shared portal
        #     carries no profile. Disabled in the allowlist.
        #   - list_dashboard_templates, get_dashboard_template,
        #     save_dashboard_template, delete_dashboard_template,
        #     prepare_dashboard_action: the legacy MCP Apps dashboard, which
        #     the server registers only with MCP_APPS_ENABLED=true AND
        #     MCP_APPS_WORKSPACE_ONLY off (legacyAppsEnabled); production sets
        #     both to "true". Disabled in the allowlist. Red since
        #     2026-11-25.
        # The four *_broadcast and two *_pa_principal_* tools were listed here
        # while the sync could not see them. It sees them now (they are in
        # catalogue.json), so they are no longer excused.
        "tools": ["prepare_send_message", "draft_reply", "send_reply",
                  "list_dashboard_templates", "get_dashboard_template",
                  "save_dashboard_template", "delete_dashboard_template",
                  "prepare_dashboard_action"],
        "why": "not registered for the portal's sync: flag-gated "
               "(prepare_send_message and the five dashboard tools, "
               "mctlhq/mctl-telegram#569; production sets "
               "MCP_APPS_WORKSPACE_ONLY) or core-reply profile only "
               "(draft_reply, send_reply); a re-snapshot cannot add them",
    },
    ("alice", "closed-input-schemas"): {
        "until": "2027-03-31",
        # Deliberate upstream: mctlhq/mctl-alice src/tools/definitions.ts
        # declares additionalProperties:false, and the handler refuses any
        # argument besides 'device' and 'query'.
        "tools": ["alice_play_music"],
        "why": "closed on purpose upstream: alice_play_music accepts only "
               "'device' and 'query'",
    },
    ("argocd", "closed-input-schemas"): {
        "until": "2027-03-31",
        # argocd has no owning allowlist repo (a third-party MCP server), and
        # its published input schemas are closed. There is no release of ours
        # that opens them and a re-snapshot captures them closed again.
        "tools": ["get_application", "get_application_events",
                  "get_application_managed_resources",
                  "get_application_resource_tree",
                  "get_application_sync_windows",
                  "get_application_workload_logs", "get_appproject",
                  "get_appproject_sync_windows", "get_resource_actions",
                  "get_resource_events", "get_resources",
                  "list_applications", "list_clusters"],
        "why": "closed upstream in a third-party server; a re-snapshot "
               "captures them closed again",
    },
    ("streamline", "closed-input-schemas"): {
        "until": "2027-03-31",
        # Deliberate upstream: mashkovd/streamline-mcp-ext refuses an unknown
        # argument of any tool (16 measured on the first sync,
        # 2026-12-27; add_magnet of 0.6.0 is closed too). A new argument needs a release there and a re-sync.
        "tools": ["add_movie_to_library", "add_series_to_library",
                  "cancel_download", "control_download",
                  "download_alternatives", "download_queue",
                  "download_status", "get_playback_status",
                  "get_series_details", "replace_download",
                  "search_movie_releases", "search_movie_titles",
                  "search_series_releases", "search_series_titles",
                  "start_movie_download", "start_series_download",
                  "add_magnet"],
        "why": "closed on purpose upstream: the extension refuses unknown "
               "arguments",
    },
    ("grafana", "closed-input-schemas"): {
        "until": "2027-03-31",
        # Same as argocd: grafana/mcp-grafana publishes every input schema
        # closed (all 28 tools, measured on the first sync, 2026-12-23). The
        # image is pinned by digest, so its schemas change only with a bump
        # here, and a bump needs a re-sync anyway.
        "tools": ["alerting_manage_routing", "alerting_rules_read",
                  "alerting_silences_read", "analyze_loki_labels",
                  "check_datasources_health", "generate_deeplink",
                  "get_annotation_tags", "get_annotations", "get_dashboard_by_uid",
                  "get_dashboard_panel_queries", "get_dashboard_property",
                  "get_dashboard_summary", "get_datasource",
                  "list_dashboard_versions", "list_datasources",
                  "list_loki_label_names", "list_loki_label_values",
                  "list_prometheus_label_names", "list_prometheus_label_values",
                  "list_prometheus_metric_metadata", "list_prometheus_metric_names",
                  "query_loki_logs", "query_loki_patterns", "query_loki_stats",
                  "query_prometheus", "query_prometheus_histogram",
                  "search_dashboards", "search_folders"],
        "why": "closed upstream in a third-party server; a re-snapshot "
               "captures them closed again",
    },
}


def apply_waivers(findings: list[dict], today: str, compared: set[str]
                  ) -> tuple[list[str], list[str], list[str]]:
    """Split into (failing, waived, maintenance).

    `maintenance` is kept apart from `failing` because the two need opposite
    actions: a stale catalogue is fixed by the re-snapshot recipe, which takes
    a server down and makes every portal user re-authorize, while a dead
    waiver is fixed by deleting three lines from this file. Reporting both
    under one "re-snapshot" heading would send someone through the former for
    the latter.
    """
    failing: list[str] = []
    waived: list[str] = []
    maintenance: list[str] = []
    used: set[tuple[str, str]] = set()
    # Every tool name waived under a key, ACROSS findings. `missing-tool` and
    # `extra-tool` arrive one finding per tool while the closed-schema kinds
    # arrive aggregated, so judging a waiver's width one finding at a time
    # would call a two-tool waiver too wide twice over, on a night when it is
    # working exactly as written.
    seen: dict[tuple[str, str], set[str]] = {}

    for f in findings:
        key = (f["server"], f["kind"])
        w = KNOWN_STALE.get(key)
        if w is None:
            failing.append(f["message"])
            continue
        used.add(key)
        # Expires the day AFTER `until`, the same boundary everywhere: on the
        # date itself the waiver still holds.
        if today > w["until"]:
            failing.append(f'{f["message"]}\n    (waiver expired {w["until"]}: {w["why"]})')
            continue
        new_names = sorted(set(f.get("names") or []) - set(w.get("tools") or []))
        if new_names:
            failing.append(
                f'{f["message"]}\n    (the waiver until {w["until"]} covers '
                f'{", ".join(w.get("tools") or []) or "nothing"} -- '
                f'NOT {", ".join(new_names)})')
            continue
        waived.append(f'{f["message"]}\n    (known until {w["until"]}: {w["why"]})')
        seen.setdefault(key, set()).update(f.get("names") or [])

    # The waiver covering MORE than what fired is a state worth a word: some of
    # the tools it was reviewed against have stopped firing -- a partial
    # upstream fix -- and the excuse silently keeps covering them, so one of
    # them regressing before the expiry date would be waived by a reason that
    # no longer applies to it. Not failing: nothing is stale. Maintenance, like
    # a waiver that excuses nothing at all, which is this same check at its
    # limit.
    for key, names in sorted(seen.items(), key=repr):
        w = KNOWN_STALE[key]
        gone = sorted(set(w.get("tools") or []) - names)
        if gone:
            maintenance.append(
                f"{key[0]}: the waiver for {key[1]} still names "
                f"{', '.join(gone)}, which no longer fire. Narrow it in "
                f"KNOWN_STALE to what is left, or delete it when nothing is. "
                f"({w['why']})")

    for key, w in sorted(KNOWN_STALE.items(), key=repr):
        # Only a server that was actually compared can prove its waiver dead.
        # One that could not be read produces no findings by construction, and
        # judging it here would tell someone to delete a waiver because
        # raw.githubusercontent.com timed out for a night.
        if key[0] in compared and key not in used:
            maintenance.append(
                f"{key[0]}: the waiver for {key[1]} excuses nothing -- the finding "
                f"it names is gone. Delete it from KNOWN_STALE in this script. "
                f"({w['why']})")
    return failing, waived, maintenance


def waiver_is_wellformed(key, w) -> bool:
    """Both halves of a KNOWN_STALE key have to name something this file emits.

    A predicate rather than four conjuncts inline in selftest(), so the cases
    that matter -- a kind compare() cannot produce, a server not in OWNERS --
    are reachable. The committed table is valid by construction, so without
    them the clause that catches a rename or a singular typo is never seen to
    fire, and the cost of losing it is a nightly that reports a waived finding
    as a stale catalogue and sends someone to re-snapshot for it.
    """
    # Shape first. A three-element key passes an element-wise check and then
    # never matches the (server, kind) tuple apply_waivers() builds, so the
    # waiver is silently absent and its finding arrives at night as fresh
    # drift -- the exact failure this predicate exists to catch at PR time.
    if not isinstance(key, tuple) or len(key) != 2:
        return False
    # `tools` a LIST of names, not merely truthy. Written as a bare string it
    # passes truthiness here and then reaches apply_waivers(), where
    # set("search_media") is a set of eleven characters: the waiver matches no
    # finding it was written for, and the nightly reports it as fresh drift.
    # `w` itself first: a body written as a string or a list answers no
    # `.get`, and an AttributeError here is a traceback where the point of
    # this predicate is a FAIL line naming the bad waiver.
    if not isinstance(w, dict):
        return False
    tools = w.get("tools")
    if not isinstance(tools, list) or not all(isinstance(t, str) and t
                                              for t in tools):
        return False
    # Exactly YYYY-MM-DD, not just what fromisoformat takes: from Python 3.11
    # it also reads `20261231` and `2026-W53-4`, and apply_waivers() compares
    # `until` with today's ISO date AS A STRING, where `20261231` sorts after
    # every `2026-..` date -- a waiver that would never expire.
    until = w.get("until")
    if not isinstance(until, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", until):
        return False
    try:
        _dt.date.fromisoformat(until)
        return (bool(tools) and bool(w.get("why"))
                and key[0] in KNOWN_SERVERS and key[1] in KINDS)
    except (KeyError, ValueError, TypeError):
        return False


def expected_missing(servers, applied: set[str] | None = None) -> list[str]:
    """Upstreams OWNERS expects that the portal does not map at all.

    A function rather than a set expression inline in main() so the loudest
    branch in this file is reachable from selftest() like every other one.

    `applied` is the set of server ids in OpenTofu state. An OWNERS entry for
    a server that has not been applied yet is a plan, not a missing upstream;
    see server_ids_from_state. None means state was not available -- the
    --account path -- and then OWNERS is taken at its word, which is the
    behaviour this check had before.
    """
    expected = set(KNOWN_SERVERS) if applied is None else set(KNOWN_SERVERS) & applied
    return [
        f"{missing}: expected on portal {PORTAL} and not mapped there at all "
        "-- restore the mapping, or drop it from OWNERS in this script if it "
        "was retired on purpose"
        for missing in sorted(expected - set(servers))
    ]


def apply_catalogue_fix(cat_doc: dict, updates: dict[str, list[str]]) -> dict:
    """Apply live portal tools to a catalogue document."""
    servers = cat_doc.setdefault("servers", {})
    for s, tools in updates.items():
        servers[s] = list(tools)
    return cat_doc


def load_pending(path: str | None) -> tuple[dict[str, list[set[str]]], str | None]:
    """The --pending file: {server: [[tool names in one open bump PR], ...]}.

    One list per PR, never a union: two partial PRs together are not a PR
    that carries the lag. Anything other than a readable object of lists of
    string lists covers nothing and says why: a bump PR this run could not
    observe is not one it may assume.
    """
    if not path:
        return {}, None
    try:
        doc = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise ValueError("not an object")
        out: dict[str, list[set[str]]] = {}
        for server, prs in doc.items():
            if not isinstance(prs, list) or not all(
                    isinstance(names, list) and all(isinstance(n, str) for n in names) for names in prs):
                raise ValueError(f"{server!r} is not a list of per-PR tool-name lists")
            out[server] = [set(names) for names in prs]
        return out, None
    except Exception as e:  # noqa: BLE001 - unreadable means no coverage
        return {}, f"{path}: --pending could not be read, so no lag counts as awaiting review: {e!r}"


def split_lag(lag_live: dict[str, list[str]], pending: dict[str, list[set[str]]],
              committed: dict | None = None) -> tuple[set[str], set[str]]:
    """(covered, uncovered) lagging servers.

    Covered only when the lag is additions alone -- every tool committed in
    catalogue.json is still live, since a bump PR adds tools and never
    explains one that left the portal -- and ONE open bump PR for that server
    names every tool the portal now lists. A server with no readable live
    list, or whose committed entry cannot be read as a list, is never covered.
    """
    committed = committed or {}
    covered, uncovered = set(), set()
    for server, live in lag_live.items():
        was = committed.get(server, [])
        only_added = isinstance(was, list) and set(was) <= set(live)
        if live and only_added and any(set(live) <= names for names in pending.get(server, [])):
            covered.add(server)
        else:
            uncovered.add(server)
    return covered, uncovered


def exit_status(vanished, failing, uncovered_lag, undetermined, maintenance, covered_lag) -> int:
    """Ordered by how loud the finding is; a covered lag never hides another."""
    if vanished:
        return 4
    if failing:
        return 1
    if uncovered_lag:
        return 5
    if undetermined:
        return 2
    if maintenance:
        return 3
    if covered_lag:
        return 6
    return 0


def write_lag(path: str, updates: dict[str, list[str]]) -> str | None:
    """The --lag-out file, or why it could not be written."""
    try:
        pathlib.Path(path).write_text(json.dumps(updates), encoding="utf-8")
    except OSError as e:
        return f"{path}: could not write --lag-out: {e!r}"
    return None


def selftest() -> int:
    """A detector never seen to fire is not known to work."""
    def snap(names, closed=False, extra=None, closed_input=False):
        tools = []
        for n in names:
            schema = {"type": "object", "properties": {"a": {"type": "string"}}}
            if closed:
                schema["additionalProperties"] = False
            t = {"name": n, "outputSchema": schema}
            if closed_input:
                t["inputSchema"] = {"type": "object", "additionalProperties": False}
            tools.append(t)
        if extra:
            tools.append(extra)
        return {"tools": tools, "last_synced": "2026-09-10 12:00:00"}

    def allow(names):
        return {"server": "s", "tools": [{"name": n, "enabled": True} for n in names]}

    nested_closed = {"name": "n", "outputSchema": {
        "type": "object", "properties": {"entries": {"type": "array", "items": {
            "type": "object", "additionalProperties": False}}}}}
    cases = [
        ("identical is quiet", snap(["a", "b"]), allow(["a", "b"]), 0),
        ("a tool missing from the catalogue fires", snap(["a"]), allow(["a", "b"]), 1),
        ("a tool gone from upstream fires", snap(["a", "b"]), allow(["a"]), 1),
        ("a closed top-level schema fires", snap(["a"], closed=True), allow(["a"]), 1),
        ("a closed nested schema fires", snap([], extra=nested_closed), allow(["n"]), 1),
        # An open schema carrying an example that spells the closed form is
        # open. Walking into `examples` reads a sample document as a schema.
        # ... and a PARAMETER named like one of those keywords is still
        # walked: inside `properties` the keys are the upstream's names.
        ("a closed schema under a property named default still fires",
         {"tools": [{"name": "a", "outputSchema": {
             "type": "object", "properties": {"default": {
                 "type": "object", "additionalProperties": False}}}}],
          "last_synced": ""}, allow(["a"]), 1),
        # One case per family of subschema location, since the walk names
        # twenty keywords and `properties`/`items` alone would leave the map,
        # list and value branches unexercised.
        ("a closed schema under $defs fires",
         {"tools": [{"name": "a", "outputSchema": {
             "$defs": {"row": {"type": "object", "additionalProperties": False}}}}],
          "last_synced": ""}, allow(["a"]), 1),
        ("a closed schema inside anyOf fires",
         {"tools": [{"name": "a", "outputSchema": {
             "anyOf": [{"type": "null"},
                       {"type": "object", "additionalProperties": False}]}}],
          "last_synced": ""}, allow(["a"]), 1),
        ("a closed schema in the tuple form of items fires",
         {"tools": [{"name": "a", "outputSchema": {
             "type": "array",
             "items": [{"type": "object", "additionalProperties": False}]}}],
          "last_synced": ""}, allow(["a"]), 1),
        ("a closed form inside examples is not a closed schema",
         {"tools": [{"name": "a", "outputSchema": {
             "type": "object", "properties": {"a": {"type": "string"}},
             "examples": [{"additionalProperties": False}]}}],
          "last_synced": ""}, allow(["a"]), 0),
        ("no outputSchema at all is quiet",
         {"tools": [{"name": "a"}], "last_synced": ""}, allow(["a"]), 0),
        ("order does not matter", snap(["b", "a"]), allow(["a", "b"]), 0),
        # The inputSchema half of the closedness check: snap() writes an
        # outputSchema for every tool, so without this case the clause that
        # scans inputSchema could be deleted -- or misspelled input_schema,
        # which t.get() answers None to -- and every other case still passes.
        ("a closed inputSchema fires too",
         snap(["a"], closed_input=True), allow(["a"]), 1),
        # A side this script cannot read is exit 2, never exit 1: the four
        # shapes of that, since exit 1 sends someone through a destructive
        # recipe that fixes none of them.
        ("an unsnapshotted server is undetermined, not total drift",
         {"tools": [], "status": "waiting", "last_synced": ""}, allow(["a"]), "U"),
        ("an allowlist with no tools is undetermined, not total drift",
         snap(["a"]), {"server": "s", "tools": []}, "U"),
        ("a non-list catalogue is undetermined",
         {"tools": "nope", "last_synced": ""}, allow(["a"]), "U"),
        # `tools: null` is the waiting-server shape, not a broken payload:
        # undetermined either way, but it has to reach the guard whose message
        # says a user must sign in.
        ("a result with no tool list at all is undetermined",
         {"status": "ready", "last_synced": ""}, allow(["a"]), "U"),
        ("a null catalogue is the waiting-server message",
         {"tools": None, "status": "waiting", "last_synced": ""}, allow(["a"]), "U"),
        ("a non-list allowlist is undetermined",
         snap(["a"]), {"server": "s", "tools": {"a": True}}, "U"),
    ]
    failures = []
    for name, sn, a, expected in cases:
        try:
            got = 1 if compare("s", sn, a) else 0
        except Undetermined:
            got = "U"
        print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
        if got != expected:
            failures.append(name)

    # A finding carries the kind a waiver addresses and the tools it is about.
    # Asserting the spelling here is what keeps KNOWN_STALE's keys from
    # silently matching nothing.
    got = compare("s", snap(["a"], closed=True), allow(["a", "b"]))
    kinds = {f["kind"] for f in got}
    ok = (kinds == {"missing-tool", "closed-output-schemas"}
          and all(f["names"] for f in got))
    print(f"{'ok  ' if ok else 'FAIL'} findings are labelled by kind and tools ({sorted(kinds)})")
    if not ok:
        failures.append("kinds")

    # The split by side, pinned: one tool closed on both sides is TWO findings,
    # because the kind is what a waiver names and an output-side waiver must
    # not excuse the same tool going closed on the input side.
    got = compare("s", snap(["a"], closed=True, closed_input=True), allow(["a"]))
    kinds = sorted(f["kind"] for f in got)
    ok = kinds == ["closed-input-schemas", "closed-output-schemas"]
    print(f"{'ok  ' if ok else 'FAIL'} a tool closed on both sides is two findings ({kinds})")
    if not ok:
        failures.append("both sides")

    # `tools: null` must reach the guard whose message names the remedy. Both
    # paths are exit 2, so the exit-code cases above cannot tell them apart --
    # the message IS the finding here.
    try:
        compare("s", {"tools": None, "status": "waiting", "last_synced": ""},
                allow(["a"]))
        ok = False
    except Undetermined as e:
        ok = "sign in" in str(e)
    print(f"{'ok  ' if ok else 'FAIL'} a null catalogue says a user must sign in")
    if not ok:
        failures.append("null catalogue message")

    # ... and the same shape with no `status: waiting` behind it must NOT say
    # that: the exit code is identical, so only the message separates "sign
    # in" from "the API answered oddly".
    try:
        compare("s", {"status": "ready", "last_synced": ""}, allow(["a"]))
        ok = False
    except Undetermined as e:
        ok = "sign in" not in str(e) and "without a tool list" in str(e)
    print(f"{'ok  ' if ok else 'FAIL'} a missing tool list does not claim the server is waiting")
    if not ok:
        failures.append("missing tool list message")

    # A nameless entry is a shape this script does not understand, and must
    # exit 2 rather than reach sorted() and die as exit 1, "stale".
    try:
        compare("s", {"tools": [{"name": None}, {"name": "a"}]}, allow(["a"]))
        ok = False
    except Undetermined:
        ok = True
    print(f"{'ok  ' if ok else 'FAIL'} a nameless tool is undetermined, not drift")
    if not ok:
        failures.append("nameless tool")

    # The waiver machinery, against a fixture rather than the live table, so
    # these cases keep testing the logic after the real waivers are removed.
    fixture = dict(KNOWN_STALE)
    try:
        KNOWN_STALE.clear()
        KNOWN_STALE[("s", "closed-output-schemas")] = {
            "until": "2026-10-15", "tools": ["a", "b"], "why": "fixture"}
        finding = [{"server": "s", "kind": "closed-output-schemas", "names": ["a", "b"],
                    "message": "s: closed"}]
        grown = [{"server": "s", "kind": "closed-output-schemas", "names": ["a", "b", "c"],
                  "message": "s: closed"}]
        other = [{"server": "s", "kind": "missing-tool", "names": ["z"],
                  "message": "s: missing"}]
        per_tool = [{"server": "s", "kind": "missing-tool", "names": ["y"],
                     "message": "s: y missing"},
                    {"server": "s", "kind": "missing-tool", "names": ["z"],
                     "message": "s: z missing"}]

        shrunk = [{"server": "s", "kind": "closed-output-schemas", "names": ["a"],
                   "message": "s: a is closed"}]
        wcases = [
            ("a live waiver excuses the tools it names", finding, "2026-09-13", 0, 0),
            ("it still holds on the expiry date itself", finding, "2026-10-15", 0, 0),
            ("it stops excusing the day after", finding, "2026-10-16", 1, 0),
            ("a tool the waiver does not name still fails", grown, "2026-09-13", 1, 0),
            ("a waiver does not excuse another kind", finding + other, "2026-09-13", 1, 0),
            ("an unwaived finding fails and does not excuse the waiver",
             other, "2026-09-13", 1, 1),
            ("a waiver that excuses nothing needs maintenance", [], "2026-09-13", 0, 1),
            # The middle of that range: half the tools fixed. Nothing is
            # stale, so it must not fail -- but the waiver is now wider than
            # what fires, and left silent it would keep covering a tool that
            # closed again before the expiry date.
            ("a waiver wider than its finding needs narrowing",
             shrunk, "2026-09-13", 0, 1),
        ]
        # A server that could not be compared must not make its own waiver
        # look dead: it produces no findings by construction.
        _, _, maint = apply_waivers([], "2026-09-13", set())
        ok = not maint
        print(f"{'ok  ' if ok else 'FAIL'} an uncompared server does not condemn its waiver")
        if not ok:
            failures.append("uncompared server")

        # A per-tool kind: compare() emits one finding PER NAME for
        # missing-tool and extra-tool, so both waived tools arrive as separate
        # findings. Judged one finding at a time, each would look like the
        # other had stopped firing, and a waiver working exactly as written
        # would report itself broken twice a night. Its own table entry,
        # because a second waiver in the fixture would change every case above.
        KNOWN_STALE[("s", "missing-tool")] = {
            "until": "2026-10-15", "tools": ["y", "z"], "why": "fixture"}
        f_, _, m_ = apply_waivers(per_tool, "2026-09-13", {"s"})
        del KNOWN_STALE[("s", "missing-tool")]
        # The other fixture waiver fires nothing here and is swept as dead, so
        # only its own kind's lines are the subject.
        ok = not f_ and not [line for line in m_ if "missing-tool" in line]
        print(f"{'ok  ' if ok else 'FAIL'} a per-tool waiver matched in full is quiet")
        if not ok:
            failures.append("per-tool waiver")

        # And the loud half on the same kind: one of the two tools stopped
        # firing, so the waiver is genuinely wider than the night. `shrunk`
        # above cannot pin this -- it uses a kind that arrives as one
        # aggregated finding, where per-finding and unioned judging are
        # indistinguishable.
        KNOWN_STALE[("s", "missing-tool")] = {
            "until": "2026-10-15", "tools": ["y", "z"], "why": "fixture"}
        f_, _, m_ = apply_waivers(per_tool[:1], "2026-09-13", {"s"})
        del KNOWN_STALE[("s", "missing-tool")]
        narrow = [line for line in m_ if "missing-tool" in line and "z" in line]
        ok = not f_ and len(narrow) == 1
        print(f"{'ok  ' if ok else 'FAIL'} a per-tool waiver half matched needs narrowing")
        if not ok:
            failures.append("per-tool narrowing")

        for name, f, today, want_fail, want_maint in wcases:
            failing, _, maint = apply_waivers(f, today, {"s"})
            got_f, got_m = (1 if failing else 0), (1 if maint else 0)
            ok = (got_f, got_m) == (want_fail, want_maint)
            print(f"{'ok  ' if ok else 'FAIL'} {name}")
            if not ok:
                failures.append(name)
    finally:
        KNOWN_STALE.clear()
        KNOWN_STALE.update(fixture)

    # Every committed waiver must name a date this script can compare and the
    # tools it covers. Deliberately NOT "and the date has not passed": this
    # selftest runs on every pull request in the repository, so asserting
    # freshness here would turn an expiry into a repo-wide red on unrelated
    # PRs. Expiry belongs to apply_waivers, which the nightly run calls.
    # The key too, not just the body. Both halves have to line up with values
    # produced elsewhere in this file -- `kind` with what compare() emits,
    # `server` with OWNERS -- and neither was checked, so a rename here or a
    # singular typo in the next entry was silent until the nightly reported
    # the waived finding as exit 1, with a re-snapshot instruction that
    # re-captures exactly what the waiver was written for.
    for name, key, w, want in [
        ("a well-formed waiver passes", ("tg", "closed-output-schemas"),
         {"until": "2026-10-15", "tools": ["a"], "why": "fixture"}, True),
        ("a kind compare() cannot emit fails", ("tg", "closed-output-schema"),
         {"until": "2026-10-15", "tools": ["a"], "why": "fixture"}, False),
        ("a server not in OWNERS fails", ("nope", "closed-output-schemas"),
         {"until": "2026-10-15", "tools": ["a"], "why": "fixture"}, False),
        ("an undated waiver fails", ("tg", "closed-output-schemas"),
         {"until": "soon", "tools": ["a"], "why": "fixture"}, False),
        ("a basic-form date fails (never expires as a string)", ("tg", "closed-output-schemas"),
         {"until": "20261015", "tools": ["a"], "why": "fixture"}, False),
        ("an ISO week date fails", ("tg", "closed-output-schemas"),
         {"until": "2026-W42-4", "tools": ["a"], "why": "fixture"}, False),
        ("an impossible date fails", ("tg", "closed-output-schemas"),
         {"until": "2026-02-30", "tools": ["a"], "why": "fixture"}, False),
        ("a waiver naming no tools fails", ("tg", "closed-output-schemas"),
         {"until": "2026-10-15", "tools": [], "why": "fixture"}, False),
        ("a key that is not a (server, kind) tuple fails", "seerrsense",
         {"until": "2026-10-15", "tools": ["a"], "why": "fixture"}, False),
        ("a waiver whose body is not a dict fails",
         ("tg", "closed-output-schemas"), "2026-10-15", False),
        ("a waiver whose tools is a bare string fails",
         ("tg", "closed-output-schemas"),
         {"until": "2026-10-15", "tools": "search_media", "why": "fixture"}, False),
        ("a three-element key fails",
         ("tg", "closed-output-schemas", "typo"),
         {"until": "2026-10-15", "tools": ["a"], "why": "fixture"}, False),
    ]:
        got = waiver_is_wellformed(key, w)
        print(f"{'ok  ' if got == want else 'FAIL'} {name}")
        if got != want:
            failures.append(name)

    # key=repr: a key written as a bare string instead of a 2-tuple is the
    # other easy typo here, and a plain sorted() compares str with tuple and
    # dies with a TypeError -- a traceback in place of the FAIL line that
    # names the offending key, which is the whole point of checking at PR time.
    for key, w in sorted(KNOWN_STALE.items(), key=repr):
        valid = waiver_is_wellformed(key, w)
        print(f"{'ok  ' if valid else 'FAIL'} committed waiver {key} names a known "
              "server and kind, is dated and names its tools")
        if not valid:
            failures.append(f"waiver {key}")
        if valid and w["until"] < _dt.date.today().isoformat():
            print(f"     note: waiver {key} expired on {w['until']}; the nightly run reports it")

    # The loudest branch in the file, and until it moved out of main() the only
    # decision here with no case: an upstream OWNERS expects and the portal
    # does not map at all.
    for name, servers, want in [
        ("every expected upstream mapped is quiet", set(KNOWN_SERVERS), 0),
        ("an upstream missing from the portal fires", set(KNOWN_SERVERS) - {"tg"}, 1),
        ("a mapping-owned upstream missing from the portal fires",
         set(KNOWN_SERVERS) - MAPPING_OWNED, 1),
        ("a server the portal maps and OWNERS does not is not missing",
         set(KNOWN_SERVERS) | {"unknown"}, 0),
    ]:
        got = 1 if expected_missing(servers) else 0
        print(f"{'ok  ' if got == want else 'FAIL'} {name}")
        if got != want:
            failures.append(name)

    # The same branch once state has a say. Between a merge that adds an
    # OWNERS entry and the apply that creates the server, "not on the portal"
    # is the expected state of the world and not a production outage.
    for name, servers, applied, want in [
        ("an OWNERS entry not applied yet is not missing",
         set(KNOWN_SERVERS) - {"projects"}, set(KNOWN_SERVERS) - {"projects"}, 0),
        ("an applied entry missing from the portal still fires",
         set(KNOWN_SERVERS) - {"projects"}, set(KNOWN_SERVERS), 1),
        ("state is not consulted when it was not piped in",
         set(KNOWN_SERVERS) - {"projects"}, None, 1),
    ]:
        got = 1 if expected_missing(servers, applied) else 0
        print(f"{'ok  ' if got == want else 'FAIL'} {name}")
        if got != want:
            failures.append(name)

    # server_ids_from_state reads the same shape account_from_state does, and
    # a typo in the attribute name would silently return an empty set --
    # which reads as "nothing is applied" and disables the branch above.
    ids = server_ids_from_state({"values": {"root_module": {
        "resources": [
            {"type": "cloudflare_zero_trust_access_ai_controls_mcp_server",
             "values": {"id": "tg"}},
            {"type": "cloudflare_dns_record", "values": {"id": "not-a-server"}},
        ],
        "child_modules": [{"resources": [
            {"type": "cloudflare_zero_trust_access_ai_controls_mcp_server",
             "values": {"id": "projects"}}]}],
    }}})
    ok = ids == {"tg", "projects"}
    print(f"{'ok  ' if ok else 'FAIL'} state ids are read from every module and nothing else")
    if not ok:
        failures.append("state ids")

    # Which host an allowlist is fetched from. A public repository reached
    # with a token would work and still be wrong; a private one reached
    # without one 404s in the nightly, hours later, as "could not run".
    url, tok, accept = allowlist_source("tg", OWNERS["tg"], "t")
    ok = url.startswith(RAW) and tok is None and accept is None
    print(f"{'ok  ' if ok else 'FAIL'} a public allowlist is fetched raw, with no token")
    if not ok:
        failures.append("public fetch")

    url, tok, accept = allowlist_source("projects", OWNERS["projects"], "t")
    ok = url.startswith(GITHUB_API) and tok == "t" and accept == "application/vnd.github.raw"
    print(f"{'ok  ' if ok else 'FAIL'} a private allowlist goes through the contents API with the token")
    if not ok:
        failures.append("private fetch")

    try:
        allowlist_source("projects", OWNERS["projects"], None)
        ok = False
    except Undetermined:
        ok = True
    print(f"{'ok  ' if ok else 'FAIL'} a private allowlist with no token is undetermined, not a 404 later")
    if not ok:
        failures.append("private fetch no token")

    # catalogue.json against the live catalogue: quiet when equal, and each
    # way it can disagree is named -- a list attribute diffs on order alone.
    live3 = snap(["a", "b", "c"])
    for label, committed_cat, server, want_fire in (
        ("an identical committed catalogue is quiet", {"s": ["a", "b", "c"]}, "s", False),
        ("a tool synced but not committed fires", {"s": ["a", "b"]}, "s", True),
        ("a tool committed but no longer synced fires", {"s": ["a", "b", "c", "d"]}, "s", True),
        ("the same tools in another order are quiet, the plan owns order", {"s": ["c", "b", "a"]}, "s", False),
        ("a repeated name in the committed catalogue fires", {"s": ["a", "b", "c", "c"]}, "s", True),
        ("a server absent from the file fires", {}, "s", True),
    ):
        ok = (catalogue_file_lag(server, live3, committed_cat) is not None) == want_fire
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)
    for label, before, live_names, after in (
        ("an update keeps the committed order and appends new tools", ["c", "a"], ["a", "b", "c"], ["c", "a", "b"]),
        ("an update drops tools that are gone", ["c", "x", "a"], ["a", "c"], ["c", "a"]),
        ("an update of a server absent from the file takes the live list", None, ["a", "b"], ["a", "b"]),
    ):
        ok = updated_catalogue(before, live_names) == after
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)
    ok = catalogue_file_lag("s", {"tools": None}, {}) is None
    print(f"{'ok  ' if ok else 'FAIL'} a server with no readable catalogue is left to compare()")
    if not ok:
        failures.append("lag unreadable")
    # mapping_allowlist(): the literal list is the statement for a MAPPING_OWNED
    # server, and every shape that is not that is refused, not guessed at.
    lit = {"servers": {"s": {"vendored": False, "updated_tools": [{"name": "a", "enabled": True}]}}}
    ok = mapping_allowlist("s", lit) == {"server": "s", "tools": [{"name": "a", "enabled": True}]}
    print(f"{'ok  ' if ok else 'FAIL'} a mapping-owned server's literal list is its allowlist")
    if not ok:
        failures.append("mapping allowlist literal")
    for label, doc in (
        ("a server absent from mapping.json", {"servers": {}}),
        ("a vendored entry", {"servers": {"s": {"vendored": True, "updated_tools": []}}}),
        ("an entry without a vendored flag", {"servers": {"s": {"updated_tools": []}}}),
        ("a non-list updated_tools", {"servers": {"s": {"vendored": False, "updated_tools": None}}}),
        ("a document that is not an object", []),
    ):
        try:
            mapping_allowlist("s", doc)
            ok = False
        except Undetermined:
            ok = True
        print(f"{'ok  ' if ok else 'FAIL'} mapping_allowlist refuses {label}")
        if not ok:
            failures.append(f"mapping allowlist refuses {label}")
    for sid in sorted(MAPPING_OWNED):
        try:
            got = {t.get("name") for t in owner_allowlist(sid)["tools"]}
            want_names = set(json.loads(CATALOGUE_FILE.read_text(encoding="utf-8"))["servers"][sid])
            ok = got == want_names
        except Exception:  # noqa: BLE001 - a FAIL line is the point
            ok = False
        print(f"{'ok  ' if ok else 'FAIL'} the committed mapping.json literal list matches catalogue.json for {sid}")
        if not ok:
            failures.append(f"mapping literal vs catalogue {sid}")
    real = json.loads(CATALOGUE_FILE.read_text(encoding="utf-8")).get("servers")
    ok = isinstance(real, dict) and set(real) == KNOWN_SERVERS
    print(f"{'ok  ' if ok else 'FAIL'} the committed catalogue.json names exactly the OWNERS and MAPPING_OWNED servers")
    if not ok:
        failures.append("catalogue owners")

    sample_cat = {"servers": {"a": ["old"]}}
    updated_cat = apply_catalogue_fix(sample_cat, {"a": ["new1", "new2"], "b": ["tool_b"]})
    ok = updated_cat.get("servers", {}).get("a") == ["new1", "new2"] and updated_cat.get("servers", {}).get("b") == ["tool_b"]
    print(f"{'ok  ' if ok else 'FAIL'} apply_catalogue_fix updates servers in catalogue doc")
    if not ok:
        failures.append("apply_catalogue_fix")

    with tempfile.TemporaryDirectory() as d:
        lag_file = pathlib.Path(d) / "lag.json"
        ok = write_lag(str(lag_file), {"a": ["t"]}) is None and json.loads(lag_file.read_text()) == {"a": ["t"]}
        print(f"{'ok  ' if ok else 'FAIL'} --lag-out writes the lagging servers")
        if not ok:
            failures.append("lag-out write")
        ok = bool(write_lag(str(pathlib.Path(d) / "missing" / "lag.json"), {}))
        print(f"{'ok  ' if ok else 'FAIL'} an unwritable --lag-out is reported, not swallowed")
        if not ok:
            failures.append("lag-out failure")

    # A lag counts as awaiting review only when an open bump PR names every
    # live tool -- and even then it never hides another finding.
    for label, lag_live, pending, want in (
        ("a lag whose bump PR names every live tool is covered", {"s": ["a", "b"]}, {"s": [{"a", "b", "c"}]}, ({"s"}, set())),
        ("a lag with a live tool its bump PR lacks is not covered", {"s": ["a", "b"]}, {"s": [{"a"}]}, (set(), {"s"})),
        ("two partial bump PRs together do not cover a lag", {"s": ["a", "b"]}, {"s": [{"a"}, {"b"}]}, (set(), {"s"})),
        ("one full bump PR next to a partial one covers it", {"s": ["a", "b"]}, {"s": [{"a"}, {"a", "b"}]}, ({"s"}, set())),
        ("a lag with no bump PR is not covered", {"s": ["a"]}, {}, (set(), {"s"})),
        ("a lag with no readable live list is not covered", {"s": []}, {"s": [{"a"}]}, (set(), {"s"})),
    ):
        ok = split_lag(lag_live, pending) == want
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)
    # A tool that left the portal is never explained by a bump PR, even one
    # that still names it alongside every live tool.
    for label, committed_cat, want in (
        ("a lag that only adds tools is covered", {"s": ["a"]}, ({"s"}, set())),
        ("a lag where a committed tool left the portal is not covered", {"s": ["a", "gone"]}, (set(), {"s"})),
        ("a lag with an unreadable committed entry is not covered", {"s": "a"}, (set(), {"s"})),
    ):
        ok = split_lag({"s": ["a", "b"]}, {"s": [{"a", "b", "gone"}]}, committed_cat) == want
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)
    for label, args_, want in (
        ("a covered lag alone exits 6", ([], [], [], [], [], ["c"]), 6),
        ("an uncovered lag next to a covered one exits 5", ([], [], ["u"], [], [], ["c"]), 5),
        ("a covered lag does not hide an undetermined server", ([], [], [], ["x"], [], ["c"]), 2),
        ("a covered lag does not hide a waiver to fix", ([], [], [], [], ["m"], ["c"]), 3),
        ("a covered lag does not hide a stale catalogue", ([], ["f"], [], [], [], ["c"]), 1),
        ("nothing at all exits 0", ([], [], [], [], [], []), 0),
    ):
        ok = exit_status(*args_) == want
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)
    with tempfile.TemporaryDirectory() as d:
        good = pathlib.Path(d) / "p.json"
        good.write_text(json.dumps({"s": [["a"], ["b"]]}))
        ok = load_pending(str(good)) == ({"s": [{"a"}, {"b"}]}, None)
        print(f"{'ok  ' if ok else 'FAIL'} --pending is read as one tool-name set per PR")
        if not ok:
            failures.append("pending read")
        for name, body in (("missing.json", None), ("list.json", "[]"), ("bad.json", '{"s": "a"}'), ("flat.json", '{"s": ["a"]}'), ("junk.json", "{")):
            f = pathlib.Path(d) / name
            if body is not None:
                f.write_text(body)
            got, problem = load_pending(str(f))
            ok = got == {} and bool(problem)
            print(f"{'ok  ' if ok else 'FAIL'} an unusable --pending ({name}) covers nothing and says so")
            if not ok:
                failures.append(f"pending {name}")

    if failures:
        print(f"\n{len(failures)} failing: {', '.join(map(str, failures))}")
        return 1
    print("\nall ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--account", help="Cloudflare account id (default: $CLOUDFLARE_ACCOUNT_ID)")
    ap.add_argument("--fix", action="store_true", help="update allowlists/catalogue.json when committed catalogue lags the live portal")
    ap.add_argument("--lag-out", help="write {server: [live tool names]} of the lagging servers here, for portal-catalogue-land.py")
    ap.add_argument("--pending", help="JSON {server: [[tool names], ...]}, one list per open allowlist bump PR; a lag one PR fully names exits 6, not 5")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()

    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        print("[2] CLOUDFLARE_API_TOKEN is not set", file=sys.stderr)
        return 2
    account = args.account or os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    applied: set[str] | None = None
    # State is read whenever it is piped in, not only when the account id has
    # to come out of it. Those are two different questions, and reading it for
    # one of them only means setting CLOUDFLARE_ACCOUNT_ID -- which looks like
    # a harmless speed-up -- would silently stop `applied` being computed and
    # take the not-applied-yet allowance in expected_missing() with it.
    if not sys.stdin.isatty():
        # Broad on purpose, like the server loop below: state that parses as
        # JSON but is not the shape account_from_state walks raises
        # AttributeError or TypeError, and an uncaught one exits 1 -- the
        # status that sends someone through the re-snapshot recipe.
        try:
            state = json.load(sys.stdin)
            if not account:
                account = account_from_state(state)
            applied = server_ids_from_state(state)
        except Undetermined as e:
            print(f"[2] {e}", file=sys.stderr)
            return 2
        except Exception as e:  # noqa: BLE001 - the exit code is the point
            print(f"[2] stdin is not usable `tofu show -json` output: {e!r}", file=sys.stderr)
            return 2
    if not account:
        print("[2] no account id: pass --account, set CLOUDFLARE_ACCOUNT_ID, or pipe `tofu show -json`", file=sys.stderr)
        return 2

    findings: list[dict] = []
    checked: list[str] = []
    undetermined: list[str] = []
    try:
        servers = portal_servers(account, token)
    except Undetermined as e:
        print(f"[2] {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001 - the exit code is the point
        print(f"[2] the portal could not be read: {e!r}", file=sys.stderr)
        return 2

    # An upstream OWNERS expects and the portal no longer maps is the loudest
    # thing that can happen here, and iterating what the portal returns would
    # miss it completely: the loop below simply never visits it, every other
    # catalogue is healthy, and the run exits 0 while a whole server has
    # vanished from production.
    # Its own list and its own exit status. Folded into `undetermined` it was
    # announced as "the catalogue check could not run", which is the triage
    # bucket people reach for last -- for the one finding here that means a
    # whole upstream has disappeared from production.
    vanished = expected_missing(servers, applied)

    # Per server, so one unreachable upstream does not discard the drift
    # already found on the others. A read timeout on the last repository used
    # to cost the whole night's comparison: the run was red either way, but
    # the real finding waited until someone opened the raw step log.
    compared: set[str] = set()
    lagging: list[str] = []
    committed_doc: dict | None = None
    committed: dict | None = None
    try:
        committed_doc = json.loads(CATALOGUE_FILE.read_text(encoding="utf-8"))
        committed = committed_doc["servers"]
        if not isinstance(committed, dict):
            raise ValueError("'servers' is not an object")
    except Exception as e:  # noqa: BLE001 - the exit code is the point
        undetermined.append(f"{CATALOGUE_FILE.name}: could not be read, so it was not compared: {e!r}")
    fix_updates: dict[str, list[str]] = {}
    lag_live: dict[str, list[str]] = {}
    for server in servers:
        try:
            snapshot = live_snapshot(account, server, token)
            # Before the owner's allowlist is fetched: the lag check needs only
            # the portal and the committed file, so a GitHub read failure for
            # this server must not hide it.
            if committed is not None:
                lag = catalogue_file_lag(server, snapshot, committed)
                if lag:
                    lagging.append(lag)
                    lag_live[server] = []
                    # Every live tool, committed order first, new tools last: see updated_catalogue().
                    # An empty or non-array tool list is left to compare() to report as undetermined.
                    live_tools = [t.get("name") for t in (snapshot.get("tools") or []) if isinstance(t, dict) and t.get("name")]
                    if live_tools:
                        live_tools = updated_catalogue(committed.get(server), live_tools)
                        fix_updates[server] = live_tools
                        lag_live[server] = live_tools
            allowlist = owner_allowlist(server)
            findings += compare(server, snapshot, allowlist)
            checked.append(f"{server}={len(snapshot.get('tools') or [])}@{snapshot.get('last_synced')}")
            compared.add(server)
        except Undetermined as e:
            undetermined.append(str(e))
        except Exception as e:  # noqa: BLE001 - the exit code is the point
            undetermined.append(f"{server}: the check failed before it could compare: {e!r}")

    if args.lag_out:
        problem = write_lag(args.lag_out, fix_updates)
        if problem:
            undetermined.append(problem)

    if args.fix and fix_updates and committed_doc is not None:
        try:
            apply_catalogue_fix(committed_doc, fix_updates)
            CATALOGUE_FILE.write_text(json.dumps(committed_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            for s, tools in fix_updates.items():
                print(f"[fix] updated {s} in {CATALOGUE_FILE.name} ({len(tools)} tools)")
            # Retain any lag findings that were not fixed by this run; clear only the fixed servers.
            lagging = [lag for lag in lagging if not any(lag.startswith(f"{s}:") for s in fix_updates)]
            for s in fix_updates:
                lag_live.pop(s, None)
        except Exception as e:  # noqa: BLE001 - record write failure as undetermined
            undetermined.append(f"{CATALOGUE_FILE.name}: could not write --fix update: {e!r}")

    failing, waived, maintenance = apply_waivers(
        findings, _dt.date.today().isoformat(), compared)

    pending, pending_problem = load_pending(args.pending)
    if pending_problem:
        print(pending_problem, file=sys.stderr)
    covered, uncovered = split_lag(lag_live, pending, committed)
    covered_lines = [lag for lag in lagging if lag.split(":", 1)[0] in covered]
    lagging = [lag for lag in lagging if lag.split(":", 1)[0] not in covered]

    # Waived findings print on stdout even on a clean run. They are the
    # difference between "nothing is stale" and "nothing is stale that we have
    # not already written down", and the run says which.
    for line in waived:
        print(f"known stale: {line}")

    if vanished:
        print(f"an upstream is missing from portal {PORTAL} entirely:", file=sys.stderr)
        for line in vanished:
            print(f"  {line}", file=sys.stderr)
        # One exit code cannot carry two states, and exit 4 outranks exit 1 on
        # purpose. Say here that the quieter one also fired, so the heading and
        # the alert -- which are what get read first -- do not imply the
        # catalogues are otherwise in sync.
        others = len(failing) + len(lagging) + len(undetermined) + len(maintenance)
        if others:
            print(f"  (and {others} other finding(s) below -- stale catalogues, "
                  "a committed catalogue.json that lags the portal, servers "
                  "that could not be compared, waivers to fix -- which "
                  "this exit status does not name)", file=sys.stderr)
    if undetermined:
        print("these servers were not compared:", file=sys.stderr)
        for line in undetermined:
            print(f"  {line}", file=sys.stderr)
    if failing:
        print("the portal's tool catalogue no longer matches its upstreams "
              "(re-snapshot per infrastructure/cloudflare/portal/README.md):", file=sys.stderr)
        for line in failing:
            print(f"  {line}", file=sys.stderr)
    if lagging:
        # Its own heading and exit status: the portal is fine, and the remedy
        # is a PR to one committed file, not the re-snapshot recipe.
        print("the committed catalogue no longer matches the portal (update "
              "infrastructure/cloudflare/portal/allowlists/catalogue.json; do "
              "NOT re-snapshot):", file=sys.stderr)
        for line in lagging:
            print(f"  {line}", file=sys.stderr)
        # Exit 5 outranks 2 and 3, so say when they also fired -- the same
        # line exit 4 prints, and the same phrase cloudflare-drift.yml greps.
        quieter = len(undetermined) + len(maintenance)
        if quieter and not (vanished or failing):
            print(f"  (and {quieter} other finding(s) in this output -- servers that could "
                  "not be compared, waivers to fix -- which this exit status "
                  "does not name)", file=sys.stderr)
    if covered_lines:
        print("the committed catalogue lags the portal, and an open allowlist "
              "bump PR already names every live tool of each server below "
              "(awaiting review -- merge that PR; do NOT re-snapshot):", file=sys.stderr)
        for line in covered_lines:
            print(f"  {line}", file=sys.stderr)
    if maintenance:
        # Its own heading and its own exit status: this one is fixed in this
        # file, not on the portal.
        print("a waiver in this script needs attention -- it matches nothing, "
              "or it is wider than what fires (do NOT re-snapshot for either):",
              file=sys.stderr)
        for line in maintenance:
            print(f"  {line}", file=sys.stderr)

    # Printed for every outcome that has one, not only the clean run: this
    # line carries each snapshot's last_synced and tool count, and the person
    # reading a red summary is the one who most needs to know when the
    # catalogue was taken.
    if checked:
        print(f"compared: {', '.join(checked)}")

    # Ordered by how loud the finding is, not by exit number: a whole upstream
    # gone outranks a stale catalogue, which outranks a committed catalogue
    # that lags the portal (the nightly plan is red for the same reason, and
    # this names it), which outranks a server that could not be read, which
    # outranks a waiver needing a delete.
    return exit_status(vanished, failing, lagging, undetermined, maintenance, covered_lines)


if __name__ == "__main__":
    sys.exit(main())
