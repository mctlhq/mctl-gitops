#!/usr/bin/env python3
"""Detect drift in the one Cloudflare field OpenTofu cannot see.

`auth_credentials` on an MCP server is write-only: the API accepts it and
never returns it, exposing only the read-only `auth_config_summary`
projection. The provider therefore keeps whatever was last applied in state
and a refresh cannot correct it -- measured on 2026-09-12 against a throwaway
server: after an out-of-band PUT changed the live scope, `tofu plan` stayed
`no-op` while the live value read `probe:TAMPERED`.

That is the whole reason this exists. Everything else about the server is
plan-visible and belongs to OpenTofu; this compares the live projection
against what state says was applied, so an edit made in the dashboard or
through the API is not invisible.

There is no second source of truth: the desired value is read from the
OpenTofu state, not from a file next to it. A field this script does not
know about is reported rather than ignored, so a registration that grows a
key stops being silently unchecked.

Usage:
    tofu show -json | portal-auth-credentials-drift.py --account <id>
    portal-auth-credentials-drift.py --selftest

Exit status: 0 in sync, 1 drifted, 2 could not be determined.
"""
from __future__ import annotations

import argparse
import http.client
import io
import json
import os
import sys
import traceback
import urllib.error
import urllib.request

RESOURCE_TYPE = "cloudflare_zero_trust_access_ai_controls_mcp_server"
API = "https://api.cloudflare.com/client/v4"

# Servers registered by Dynamic Client Registration. They carry no
# `auth_credentials` at all -- supplying one is what opts a server into manual
# mode -- so there is no applied blob for this script to compare. The check
# for them is that absence in state, and a live auth_config_summary that is
# either empty or says auth_mode "dcr" (a dashboard switch
# back to "Manual credentials" would otherwise be invisible to plan and to
# this script alike, since every server is now DCR).
#
# They are named here rather than detected, because in state "registered by
# DCR" and "applied by something that did not record it" are the same empty
# field. Detecting it would turn the second case, which the Undetermined below
# exists to catch, into a silent skip for every server at once.
#
# `alice` was already a DCR resource in mcp-servers.tf before this line named
# it: every empty-blob server not in this set raises Undetermined from inside
# the resource loop, so it was aborting the whole nightly scan for `tg` too
# (mctlhq/mctl-gitops#1363). `coolify` is added the same way it is created --
# DCR, no blob, no client_secret. `seerrsense` joined on 2026-09-25, in the
# same change that adopted it into mcp-servers.tf after its move to DCR:
# without it here, its empty blob would abort the scan. `api` and `tg`, the
# last two manual servers, joined on 2026-09-26 in the change that moved them
# (mctlhq/mctl-gitops#1363). With them there is no manual registration left,
# so a scan now compares nothing but the DCR mode -- which is still a check,
# and is reported as one rather than as "no resources". `argocd` is the seventh,
# registered by DCR from the start (mcp-servers.tf, no auth_credentials, no
# client_secret); in state before it was named here, it would abort the scan
# the same way `alice` once did. `grafana` is the eighth, registered the same way,
# and `streamline` the ninth. `umami` is the tenth, by DCR like `grafana`.
DCR_SERVERS = {"projects", "alice", "coolify", "seerrsense", "api", "tg", "argocd",
               "grafana", "streamline", "umami"}


class Undetermined(Exception):
    """The check could not be computed. Distinct from drift, and it exits 2.

    `raise SystemExit("...")` would have exited 1 -- the same status as
    "drifted" -- so an unreachable API would have read as a scope that
    changed. Caught by the script's own end-to-end run before it shipped.
    """


def desired_from_state(state: dict) -> dict[str, dict]:
    """server id -> {"blob", "summary", "account_id"} as state records them,
    or {"dcr": True, "account_id"} for a server on DCR_SERVERS.

    "blob" is the auth_credentials that was applied -- the desired value.
    "summary" is the auth_config_summary the API returned at that moment: it
    is the only record of the two secret-bookkeeping fields, which the blob
    deliberately never carries, so it is what those are compared against.
    "account_id" is read here rather than passed in, because the docstring's
    claim that there is no second source of truth has to hold for the address
    as much as for the value.
    """
    out: dict[str, dict] = {}
    stack = [state.get("values", {}).get("root_module", {})]
    while stack:
        mod = stack.pop()
        for res in mod.get("resources", []) or []:
            if res.get("type") != RESOURCE_TYPE:
                continue
            values = res.get("values") or {}
            raw = values.get("auth_credentials")
            sid = values.get("id")
            if not sid:
                continue
            if sid in DCR_SERVERS:
                if raw:
                    # It was registered by DCR and now holds a blob, so either
                    # the registration changed mode or DCR_SERVERS is wrong.
                    # Undetermined, not drift: there is no recorded desired
                    # value to have drifted FROM, and comparing against one
                    # this script invented is how a wrong answer gets a number.
                    raise Undetermined(
                        f"{sid}: registered by DCR but state holds "
                        "auth_credentials; it is no longer the server this "
                        "check was told it is"
                    )
                out[sid] = {"dcr": True, "account_id": values.get("account_id")}
                continue
            if not raw:
                # Applied by something that did not record it, or never
                # applied. Either way there is nothing to compare against,
                # and saying "in sync" would be a lie.
                raise Undetermined(
                    f"{sid}: state holds no auth_credentials; "
                    "apply the root before checking it"
                )
            try:
                out[sid] = {
                    "blob": json.loads(raw),
                    "summary": values.get("auth_config_summary") or {},
                    "account_id": values.get("account_id"),
                }
            except json.JSONDecodeError as e:
                # Exits 2, not 1. An unparseable state value is not a changed
                # scope, and letting the ValueError escape would have reported
                # it as one -- the same confusion the Undetermined class exists
                # to prevent.
                raise Undetermined(f"{sid}: auth_credentials in state is not JSON: {e}")
        stack.extend(mod.get("child_modules", []) or [])
    return out


def live_summary(account: str, server: str, token: str, opener=None) -> dict:
    """The live auth_config_summary, or Undetermined when there is no answer.

    Only a well-formed success body is an answer. A timeout while reading the
    body, a reset connection, a body that is not JSON or not the documented
    envelope used to escape as an uncaught exception, which Python exits with
    status 1 -- "drifted" -- so the scheduled workflow announced "someone
    changed it outside Git" for a Cloudflare hiccup (gitops bug report
    ch. 18). `opener` is for the selftest.
    """
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(
        f"{API}/accounts/{account}/access/ai-controls/mcp/servers/{server}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        with opener(req, timeout=30) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:  # noqa: PERF203 - one call, one error
        try:
            detail = e.read()[:200]
        except (OSError, http.client.HTTPException):
            detail = b"<body unreadable>"
        raise Undetermined(f"{server}: API answered {e.code}: {detail!r}")
    except urllib.error.URLError as e:
        raise Undetermined(f"{server}: cannot reach the API: {e.reason}")
    except (OSError, http.client.HTTPException) as e:
        # TimeoutError and ConnectionResetError are OSError subclasses that
        # urlopen does not wrap once the body is being read.
        raise Undetermined(f"{server}: no complete API answer: {type(e).__name__}: {e}")
    except ValueError as e:
        # json.JSONDecodeError and UnicodeDecodeError: an answer we cannot read.
        raise Undetermined(f"{server}: API answer is not JSON: {e}")
    if not isinstance(body, dict):
        raise Undetermined(f"{server}: API answer is not an object: {type(body).__name__}")
    if body.get("success") is not True:
        raise Undetermined(f"{server}: API refused: {body.get('errors')}")
    result = body.get("result")
    if not isinstance(result, dict):
        # A success without a server object says nothing about the server.
        # Reading it as {} would make every DCR server "quiet" (an empty
        # projection is the DCR state) without anything having been seen.
        raise Undetermined(f"{server}: API answer has no result object")
    summary = result.get("auth_config_summary")
    if summary is None:
        # Absent was the DCR state until December 2026; see compare_dcr().
        return {}
    if not isinstance(summary, dict):
        raise Undetermined(f"{server}: auth_config_summary is not an object")
    return summary


# Keys the live projection may carry that the applied blob never names. They
# are server-populated, so an "unknown live key" report on them would be a
# false alarm rather than a tamper. Everything NOT listed here is still
# reported: an unchecked field is how this class of drift stayed invisible.
SERVER_POPULATED = {("config", "resource")}


# The projection's top-level bookkeeping. Not in the applied blob by design --
# client_secret is a separate write-only field and must never be committed --
# so these are compared against what the API returned at apply time, recorded
# in state. A secret that vanished, or a version that moved without an apply,
# is exactly the kind of change this check exists to surface.
SECRET_BOOKKEEPING = ("has_client_secret", "client_secret_version")

# Top-level keys compare() knows how to judge. Any other top-level key, on
# either side, is reported: the docstring promises that a field this script
# does not know about is reported rather than ignored, and before this only
# the two sections below were walked, so a new top-level key was invisible
# (gitops bug report ch. 17).
KNOWN_TOP_LEVEL = {"auth_mode", "config", "registration_info", *SECRET_BOOKKEEPING}


def compare(server: str, want: dict, live: dict, applied_summary: dict | None = None) -> list[str]:
    """One line per difference. Scope as a set: the API stores it
    space-separated and the order it comes back in is not measured."""
    diffs: list[str] = []

    if want.get("auth_mode") != live.get("auth_mode"):
        diffs.append(
            f"{server}: auth_mode live={live.get('auth_mode')!r} "
            f"applied={want.get('auth_mode')!r}"
        )

    for key in SECRET_BOOKKEEPING:
        if applied_summary is None or key not in applied_summary:
            continue
        if applied_summary.get(key) != live.get(key):
            diffs.append(
                f"{server}: {key} live={json.dumps(live.get(key))} "
                f"applied={json.dumps(applied_summary.get(key))}"
            )

    for key in sorted((set(want) | set(live)) - KNOWN_TOP_LEVEL):
        if want.get(key) != live.get(key):
            diffs.append(
                f"{server}: unknown top-level key {key} live={json.dumps(live.get(key))} "
                f"applied={json.dumps(want.get(key))}"
            )

    for section in ("config", "registration_info"):
        w = want.get(section) or {}
        l = live.get(section) or {}
        for key in sorted(set(w) | set(l)):
            if (section, key) in SERVER_POPULATED and key not in w:
                continue
            wv, lv = w.get(key), l.get(key)
            if key == "scope":
                wv = sorted((wv or "").split())
                lv = sorted((lv or "").split())
            if isinstance(wv, list) and isinstance(lv, list):
                wv, lv = sorted(wv), sorted(lv)
            if wv != lv:
                diffs.append(
                    f"{server}: {section}.{key} live={json.dumps(lv)} "
                    f"applied={json.dumps(wv)}"
                )
    return diffs


# Where Cloudflare publishes the client ID metadata documents of its portals.
CIMD_PREFIX = "https://config-production.agw.ai.cfdata.org/oauth/client-metadata/"


def is_cimd(server: str, live: dict) -> bool:
    """The other automatic registration, since 2026-12-15: the client ID is the
    address of Cloudflare's own metadata document for this very server, and the
    summary holds nothing else -- no auth_mode, no secret (measured on
    streamline, 2026-12-27). Anything more is not this state."""
    info = live.get("registration_info")
    if set(live) != {"registration_info"} or not isinstance(info, dict) or set(info) != {"client_id"}:
        return False
    client = info["client_id"]
    return (isinstance(client, str) and client.startswith(CIMD_PREFIX)
            and client.endswith(f"/{server}/shared"))


def compare_dcr(server: str, live: dict) -> list[str]:
    """A DCR server has no registration of ours to compare; what can drift is
    that a manual one appears. Two projections are the DCR state: an empty one
    (measured on api and tg on 2026-09-26) and one with auth_mode "dcr" (seen on
    all eight servers on 2026-12-24; Cloudflare's API schema now says the summary
    includes the saved public client ID for DCR). The client ID is not compared:
    Cloudflare registers it, so Git has no value for it. A server that Cloudflare
    re-authenticates may move to its metadata document (is_cimd), which is as
    automatic as DCR and is quiet too. Any other mode, a missing one, or a key this script does not know is reported."""
    if not live or is_cimd(server, live):
        return []
    if live.get("auth_mode") == "dcr":
        return [
            f"{server}: unknown top-level key {key} live={json.dumps(live[key])}"
            for key in sorted(set(live) - KNOWN_TOP_LEVEL)
        ]
    return [
        f"{server}: registered by DCR, but live holds another registration "
        f"(auth_mode={live.get('auth_mode')!r}, "
        f"client_id={(live.get('registration_info') or {}).get('client_id')!r})"
    ]


def selftest() -> int:
    """A detector never seen to fire is not known to work."""
    base = {
        "auth_mode": "manual",
        "config": {"issuer": "https://example.test"},
        "registration_info": {
            "client_id": "c",
            "redirect_uris": ["https://a.test/cb"],
            "token_endpoint_auth_method": "none",
            "scope": "a:read b:read",
        },
    }

    def live_with(**over):
        out = json.loads(json.dumps(base))
        for path, value in over.items():
            section, key = path.split(".", 1)
            out[section][key] = value
        return out

    cases = [
        ("identical is quiet", live_with(), 0),
        ("reordered scope is not drift",
         live_with(**{"registration_info.scope": "b:read a:read"}), 0),
        ("a narrowed scope fires",
         live_with(**{"registration_info.scope": "a:read"}), 1),
        ("a widened scope fires",
         live_with(**{"registration_info.scope": "a:read b:read c:write"}), 1),
        ("a changed endpoint fires",
         live_with(**{"config.issuer": "https://evil.test"}), 1),
        ("a changed client fires",
         live_with(**{"registration_info.client_id": "other"}), 1),
        ("reordered redirect_uris is not drift",
         live_with(**{"registration_info.redirect_uris": ["https://a.test/cb"]}), 0),
    ]

    # A manual registration silently becoming DCR is the loudest thing that
    # could happen to this field, and the branch that catches it had no case.
    dcr = json.loads(json.dumps(base))
    dcr["auth_mode"] = "dcr"
    cases.append(("a switch to dcr fires", dcr, 1))

    # Cloudflare populating a server-side key it owns is not a tamper.
    populated = live_with()
    populated["config"]["resource"] = "https://example.test/mcp"
    cases.append(("a server-populated key is not drift", populated, 0))
    failures = []
    for name, live, expected in cases:
        got = 1 if compare("s", base, live) else 0
        print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
        if got != expected:
            failures.append(name)

    # The bookkeeping pair, which has no desired value in the blob and is
    # compared against what state recorded at apply time.
    summary = {"has_client_secret": True, "client_secret_version": 1}

    def live_book(**over):
        out = live_with()
        out.update(summary)
        out.update(over)
        return out

    got = compare("s", base, live_book(), summary)
    ok = not got
    print(f"{'ok  ' if ok else 'FAIL'} matching secret bookkeeping is quiet")
    if not ok:
        failures.append("bookkeeping quiet")

    gone = live_book(has_client_secret=False)
    got = compare("s", base, gone, summary)
    ok = any("has_client_secret" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} a vanished client_secret fires")
    if not ok:
        failures.append("vanished secret")

    rotated = live_book(client_secret_version=2)
    got = compare("s", base, rotated, summary)
    ok = any("client_secret_version" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} a rotated client_secret version fires")
    if not ok:
        failures.append("rotated secret")

    # Without a recorded summary there is nothing to compare against, and
    # inventing a expectation would be worse than saying nothing.
    got = compare("s", base, gone, None)
    ok = not any("has_client_secret" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} no recorded summary means no claim")
    if not ok:
        failures.append("unrecorded summary")

    # A key the live side grew but the applied blob does not name must be
    # reported, not skipped: an unchecked field is how this class of drift
    # became invisible in the first place.
    extra = live_with()
    extra["registration_info"]["surprise"] = "x"
    got = compare("s", base, extra)
    ok = any("surprise" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} an unknown live key is reported")
    if not ok:
        failures.append("unknown key")

    # `desired_from_state` decides which servers this check has anything to
    # say about, and the three answers it can give -- compare it, skip it,
    # refuse to run -- had no cases. The skip is the one that matters: before
    # it existed, one DCR server in state aborted the scan for every server,
    # so a check that still reported "in sync" for `tg` yesterday reported
    # "could not run" today with nothing about `tg` having changed.
    def state_with(*resources):
        return {"values": {"root_module": {"resources": [
            {"type": RESOURCE_TYPE, "values": v} for v in resources
        ]}}}

    # Server ids here are made up on purpose: every real server is on
    # DCR_SERVERS now, and a selftest that borrowed a real id would break the
    # day that server's mode changed (it did, twice).
    manual = {"id": "legacy", "auth_credentials": json.dumps(base), "account_id": "a"}
    dcr_res = {"id": "projects", "account_id": "a"}

    want = desired_from_state(state_with(manual, dcr_res))
    ok = (set(want) == {"legacy", "projects"} and want["projects"].get("dcr") is True
          and "blob" in want["legacy"])
    print(f"{'ok  ' if ok else 'FAIL'} a DCR server is marked DCR and the rest still compared")
    if not ok:
        failures.append("dcr marked")

    ok = not compare_dcr("projects", {})
    print(f"{'ok  ' if ok else 'FAIL'} a DCR server with no live registration is quiet")
    if not ok:
        failures.append("dcr quiet")

    ok = bool(compare_dcr("projects", base))
    print(f"{'ok  ' if ok else 'FAIL'} a DCR server that went back to manual fires")
    if not ok:
        failures.append("dcr to manual")

    dcr_live = {"auth_mode": "dcr", "registration_info": {"client_id": "c"}}
    no_mode = {"registration_info": {"client_id": "c"}}
    doc = CIMD_PREFIX + "acc/1/projects/shared"
    cimd = {"registration_info": {"client_id": doc}}
    for label, live, want_fire in (
        ("a DCR server whose summary says dcr is quiet", dcr_live, False),
        ("a DCR server whose summary has no auth_mode fires", no_mode, True),
        ("a DCR server with an unknown auth_mode fires", dict(dcr_live, auth_mode="cimd"), True),
        ("a DCR server with an unknown top-level key fires", dict(dcr_live, new_policy=1), True),
        ("a server on Cloudflare's metadata document is quiet", cimd, False),
        ("the metadata document of another server fires",
         {"registration_info": {"client_id": CIMD_PREFIX + "acc/1/tg/shared"}}, True),
        ("a metadata document on another host fires",
         {"registration_info": {"client_id": doc.replace("cfdata.org", "cfdata.org.evil.test")}}, True),
        ("a metadata document in manual mode fires", dict(cimd, auth_mode="manual"), True),
        ("a metadata document with a secret fires", dict(cimd, has_client_secret=True), True),
    ):
        ok = bool(compare_dcr("projects", live)) == want_fire
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
        if not ok:
            failures.append(label)

    try:
        desired_from_state(state_with({"id": "unapplied", "account_id": "a"}))
        ok = False
    except Undetermined:
        ok = True
    print(f"{'ok  ' if ok else 'FAIL'} a non-DCR server with no credentials is still undetermined")
    if not ok:
        failures.append("unapplied undetermined")

    try:
        desired_from_state(state_with(
            {"id": "projects", "auth_credentials": json.dumps(base), "account_id": "a"}))
        ok = False
    except Undetermined:
        ok = True
    print(f"{'ok  ' if ok else 'FAIL'} a DCR server that grew credentials is undetermined")
    if not ok:
        failures.append("dcr with credentials")

    # gitops bug report ch. 17: a top-level key the live side grew, or one
    # the applied blob names and the live side lost, is reported.
    top = live_with()
    top["new_policy"] = {"x": 1}
    got = compare("s", base, top)
    ok = any("new_policy" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} an unknown live top-level key is reported")
    if not ok:
        failures.append("unknown top-level key")
    want_top = json.loads(json.dumps(base))
    want_top["pinned"] = True
    got = compare("s", want_top, live_with())
    ok = any("pinned" in d for d in got)
    print(f"{'ok  ' if ok else 'FAIL'} an applied top-level key missing live is reported")
    if not ok:
        failures.append("missing top-level key")
    ok = not compare("s", want_top, dict(live_with(), pinned=True))
    print(f"{'ok  ' if ok else 'FAIL'} an equal unknown top-level key is quiet")
    if not ok:
        failures.append("equal top-level key")

    # gitops bug report ch. 18: every way of not getting an answer is
    # Undetermined (exit 2), never a crash (exit 1, read as drift).
    def opener_returning(raw: bytes):
        def opener(req, timeout):
            return io.BytesIO(raw)
        return opener

    def opener_raising(exc: BaseException):
        def opener(req, timeout):
            raise exc
        return opener

    class SlowBody(io.BytesIO):
        def read(self, *a):
            raise TimeoutError("The read operation timed out")

    no_answer = [
        ("a timeout while connecting", opener_raising(TimeoutError("timed out"))),
        ("a timeout while reading the body", lambda req, timeout: SlowBody()),
        ("a reset connection", opener_raising(ConnectionResetError(104, "reset"))),
        ("a truncated body", opener_raising(http.client.IncompleteRead(b"{"))),
        ("an HTML error page", opener_returning(b"<html>502 Bad Gateway</html>")),
        ("a non-UTF-8 body", opener_returning(b"\xff\xfe")),
        ("a JSON list", opener_returning(b"[]")),
        ("success false", opener_returning(b'{"success": false, "errors": ["x"]}')),
        ("success without a result", opener_returning(b'{"success": true, "result": null}')),
        ("a summary that is not an object",
         opener_returning(b'{"success": true, "result": {"auth_config_summary": "x"}}')),
        ("an unreachable host", opener_raising(urllib.error.URLError("no route"))),
    ]
    for name, opener in no_answer:
        try:
            live_summary("a", "s", "t", opener=opener)
            ok = False
        except Undetermined:
            ok = True
        except Exception as e:  # noqa: BLE001 - this is what the case checks
            ok = False
            name += f" (escaped as {type(e).__name__})"
        print(f"{'ok  ' if ok else 'FAIL'} {name} is undetermined")
        if not ok:
            failures.append(name)

    got = live_summary("a", "s", "t", opener=opener_returning(
        b'{"success": true, "result": {"auth_config_summary": {"auth_mode": "manual"}}}'))
    ok = got == {"auth_mode": "manual"}
    print(f"{'ok  ' if ok else 'FAIL'} a well-formed answer is read")
    if not ok:
        failures.append("well-formed answer")
    got = live_summary("a", "s", "t", opener=opener_returning(b'{"success": true, "result": {"id": "s"}}'))
    ok = got == {}
    print(f"{'ok  ' if ok else 'FAIL'} an absent summary is the DCR state")
    if not ok:
        failures.append("absent summary")

    if failures:
        print(f"\n{len(failures)} failing: {', '.join(failures)}")
        return 1
    print("\nall ok")
    return 0


def main() -> int:
    """Exit 2 on any failure this script did not classify.

    An uncaught exception exits 1, which callers read as "drifted"; a crash
    is not a finding, so it is reported as "could not be determined".
    """
    try:
        return _main()
    except Exception:  # noqa: BLE001 - see docstring
        traceback.print_exc()
        print("[2] the check crashed; nothing was determined", file=sys.stderr)
        return 2


def _main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--account", help="Cloudflare account id (default: from state)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        print("[2] CLOUDFLARE_API_TOKEN is not set", file=sys.stderr)
        return 2

    try:
        state = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"[2] stdin is not `tofu show -json` output: {e}", file=sys.stderr)
        return 2

    try:
        want = desired_from_state(state)
    except Undetermined as e:
        print(f"[2] {e}", file=sys.stderr)
        return 2
    if not want:
        # Nothing of this type in the root. Silent success here would make the
        # check pass for the wrong reason on a root that lost its resource.
        print("[2] state holds no MCP server resources", file=sys.stderr)
        return 2

    drifted = []
    for server, rec in sorted(want.items()):
        account = args.account or rec.get("account_id")
        if not account:
            print(f"[2] {server}: no account_id in state and none given", file=sys.stderr)
            return 2
        try:
            live = live_summary(account, server, token)
        except Undetermined as e:
            print(f"[2] {e}", file=sys.stderr)
            return 2
        if rec.get("dcr"):
            drifted += compare_dcr(server, live)
        else:
            drifted += compare(server, rec["blob"], live, rec.get("summary"))

    if drifted:
        print("auth_credentials has drifted from what was applied:", file=sys.stderr)
        for line in drifted:
            print(f"  {line}", file=sys.stderr)
        return 1

    print(f"in sync: {', '.join(sorted(want))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
