#!/usr/bin/env python3
"""Offline estimator for client-path observations around a Recreate rollout.

mctlhq/mctl-gitops#2977, research spike. This program reads attempt records
that something else produced and prints one JSON report. It performs no
network I/O and is not a probe.

Two outputs are kept apart on purpose:

* ``http_observations`` says what the sampled requests saw. Its
  ``failure_event_envelope`` describes where failed samples fell. It is not a
  bound on uninterrupted downtime: the service may have recovered between any
  two samples.
* ``continuous_blackout`` stays ``unknown`` unless the caller asserts, with
  evidence this program cannot check, that there was one contiguous blackout.
  The bounds are then conditional on that assertion.

``lifecycle`` (pod shutdown signal to new pod listening) is reported on its
own and never feeds either of them.

See docs/spikes/2977-rollout-client-downtime.md.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta

SCHEMA_VERSION = 1

ROLES = ("subject", "control")
TRANSPORT_ERRORS = (
    "timeout",
    "connect_error",
    "tls_error",
    "dns_error",
    "probe_local_error",
)
EDGE_DENIALS = ("http_403", "http_429", "edge_challenge")
CACHE_SERVED = ("HIT", "STALE", "UPDATING", "REVALIDATED")
CACHE_BYPASSED = ("DYNAMIC", "BYPASS")

# An allowlist, so that a client IP, a full Cf-Ray, a header or a body cannot
# enter a record by accident.
ATTEMPT_KEYS = frozenset(
    {
        "run_id",
        "target",
        "role",
        "vantage",
        "seq",
        "scheduled_at",
        "sent_at",
        "received_at",
        "timeout_s",
        "http_status",
        "transport_error",
        "cf_cache_status",
        "cf_mitigated",
        "redirect_count",
        "origin_evidence",
        "colo",
        "outcome",
    }
)
# Attempt fields that must be strings when present. A list or a number there
# would otherwise reach a regex, a dict lookup or a comparison and end as a
# TypeError traceback instead of an InputError.
TEXT_KEYS = (
    "run_id",
    "target",
    "role",
    "vantage",
    "transport_error",
    "cf_cache_status",
    "cf_mitigated",
    "colo",
    "outcome",
)
TARGET_RE = re.compile(r"^https://[a-z0-9.-]+(/[A-Za-z0-9._/-]*)?$")
COLO_RE = re.compile(r"^[A-Z]{3}$")

IDENTITY_KEYS = (
    "source_tag",
    "source_sha",
    "image_digest",
    "gitops_commit",
    "argo_application",
    "argo_revision",
    "old_pod_uid",
    "new_pod_uid",
)

CAVEATS = [
    "no_outage_observed means no failed sample, not zero downtime between samples",
    "the failure event envelope is descriptive, not a bound on uninterrupted downtime",
    "conditional bounds hold only if the asserted single contiguous blackout is true",
    "one vantage says nothing about other networks, regions or colos",
    "a probe of a health path says nothing about the MCP or OAuth paths",
]


class InputError(ValueError):
    """The input cannot be interpreted. Nothing is estimated."""


def is_int(value):
    # bool is a subclass of int; true and false are not counts.
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def parse_time(value, where):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise InputError(f"{where}: expected a UTC timestamp ending in Z")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise InputError(f"{where}: bad timestamp") from exc


def format_time(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def seconds(later, earlier):
    return round((later - earlier).total_seconds(), 3)


def classify(record):
    """Derive the outcome class from the raw fields of one attempt."""
    error = record.get("transport_error")
    if error is not None:
        if error not in TRANSPORT_ERRORS:
            raise InputError(f"unknown transport_error {error!r}")
        return error
    status = record.get("http_status")
    if not isinstance(status, int):
        raise InputError("an attempt needs http_status or transport_error")
    # A 403 or 503 counts as a challenge only when Cloudflare says it mitigated.
    if record.get("cf_mitigated") == "challenge":
        return "edge_challenge"
    if record.get("redirect_count", 0) > 0:
        return "other"
    if 200 <= status < 300:
        return "ok"
    if status == 403:
        return "http_403"
    if status == 429:
        return "http_429"
    if 520 <= status <= 527:
        return "edge_52x"
    if 500 <= status < 520:
        return "origin_5xx" if record.get("origin_evidence") else "http_5xx_unattributed"
    return "other"


def load_attempts(lines):
    attempts = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        where = f"attempt line {number}"
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise InputError(f"{where}: not JSON") from exc
        if not isinstance(record, dict):
            raise InputError(f"{where}: not an object")
        extra = sorted(set(record) - ATTEMPT_KEYS)
        if extra:
            # Names only: the values may be the sensitive part.
            raise InputError(f"{where}: fields not allowed: {', '.join(extra)}")
        for key in ("run_id", "target", "role", "vantage", "seq", "sent_at", "timeout_s"):
            if record.get(key) is None:
                raise InputError(f"{where}: missing {key}")
        check_types(record, where)
        if record["role"] not in ROLES:
            raise InputError(f"{where}: role must be subject or control")
        if not TARGET_RE.match(record["target"]):
            raise InputError(f"{where}: target must be https without query or userinfo")
        if record.get("colo") is not None and not COLO_RE.match(record["colo"]):
            raise InputError(f"{where}: colo must be the three letter suffix only")
        sent = parse_time(record["sent_at"], where)
        if record.get("received_at") is not None:
            end = parse_time(record["received_at"], where)
            if end < sent:
                raise InputError(f"{where}: received_at is before sent_at")
        else:
            end = sent + timedelta(seconds=record["timeout_s"])
        outcome = classify(record)
        declared = record.get("outcome")
        if declared is not None and declared != outcome:
            raise InputError(f"{where}: declared outcome {declared} but fields say {outcome}")
        attempts.append(dict(record, outcome=outcome, _sent=sent, _end=end))
    return attempts


def check_types(record, where):
    """Refuse values of the wrong type before anything compares them.

    Normalises a null redirect_count to 0, the value an absent one means.
    """
    for key in TEXT_KEYS:
        value = record.get(key)
        if value is not None and not isinstance(value, str):
            raise InputError(f"{where}: {key} must be a string")
    if not is_int(record["seq"]) or record["seq"] < 0:
        raise InputError(f"{where}: seq must be a non-negative integer")
    # A zero or negative timeout would put the end of an unanswered attempt at
    # or before its start and distort the failure envelope and the bounds.
    if not is_number(record["timeout_s"]) or record["timeout_s"] <= 0:
        raise InputError(f"{where}: timeout_s must be a positive number")
    status = record.get("http_status")
    if status is not None and not is_int(status):
        raise InputError(f"{where}: http_status must be an integer")
    redirects = record.get("redirect_count")
    if redirects is None:
        record["redirect_count"] = 0
    elif not is_int(redirects) or redirects < 0:
        raise InputError(f"{where}: redirect_count must be a non-negative integer")


def optional_dict(value, where):
    if value is not None and not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    return value or {}


def check_meta(meta):
    """Refuse metadata of the wrong shape before any report reads it."""
    if not isinstance(meta, dict):
        raise InputError("window metadata must be an object")
    for key in ("window", "probe", "vantages"):
        if not isinstance(meta.get(key), dict):
            raise InputError(f"window metadata: {key} must be an object")
    if not isinstance(meta.get("run_id"), str):
        raise InputError("window metadata: run_id must be a string")
    for name, described in meta["vantages"].items():
        if not isinstance(described, dict):
            raise InputError(f"vantages.{name} must be an object")
    for key in ("clock", "identity", "single_contiguous_blackout_assumption"):
        optional_dict(meta.get(key), key)
    for name, item in optional_dict(meta.get("telemetry"), "telemetry").items():
        optional_dict(item, f"telemetry.{name}")
    lifecycle = optional_dict(meta.get("lifecycle"), "lifecycle")
    query = optional_dict(lifecycle.get("loki_query"), "lifecycle.loki_query")
    for key in ("line_limit", "lines_returned"):
        if key in query and (not is_int(query[key]) or query[key] < 0):
            raise InputError(f"lifecycle.loki_query.{key} must be a non-negative integer")
    days = query.get("configured_retention_days")
    # timedelta() raises OverflowError or ValueError on huge or non-finite days.
    if days is not None and (not is_number(days) or not 0 < days <= 3650):
        raise InputError("lifecycle.loki_query.configured_retention_days must be 0 < days <= 3650")


def coverage_gap(stream, start, end, max_gap):
    """True if the stream cannot be said to cover the window."""
    if not stream:
        return True
    times = [a["_sent"] for a in stream]
    edges = [start] + times + [end]
    if any((b - a).total_seconds() > max_gap for a, b in zip(edges, edges[1:])):
        return True
    numbers = sorted(a["seq"] for a in stream)
    return numbers != list(range(numbers[0], numbers[0] + len(numbers)))


def clock_trusted(clock):
    if not clock or not clock.get("evidence"):
        return False
    values = [clock.get(k) for k in ("offset_s", "uncertainty_s", "max_error_s")]
    if any(not is_number(v) for v in values):
        return False
    offset, uncertainty, limit = values
    return uncertainty >= 0 and abs(offset) + uncertainty <= limit


def sample(attempt):
    if attempt is None:
        return None
    return {
        "sent_at": format_time(attempt["_sent"]),
        "observed_by": format_time(attempt["_end"]),
        "outcome": attempt["outcome"],
    }


def unknown_blackout(reason):
    return {
        "status": "unknown",
        "reason": reason,
        "conditional_lower_s": None,
        "conditional_upper_s": None,
        "precision_target_met": None,
    }


def assumption_supported(assumption):
    if not isinstance(assumption, dict):
        return False
    refs = assumption.get("evidence_refs")
    return bool(assumption.get("justification")) and isinstance(refs, list) and bool(refs)


def observe_vantage(subject, control, meta, start, end):
    probe = meta["probe"]
    reasons = []

    def fail(reason):
        if reason not in reasons:
            reasons.append(reason)

    if not subject:
        fail("no_subject_attempts")
    elif coverage_gap(subject, start, end, probe["max_gap_s"]):
        fail("coverage_gap")
    if not control:
        fail("control_missing")
    else:
        if coverage_gap(control, start, end, probe["max_gap_s"]):
            fail("control_coverage_gap")
        if any(a["outcome"] != "ok" for a in control):
            fail("control_failed")
    if any(a["outcome"] == "probe_local_error" for a in subject + control):
        fail("probe_local_error")
    if not clock_trusted(meta.get("clock")):
        fail("clock_untrusted")
    for a in subject:
        cache = a.get("cf_cache_status")
        if cache in CACHE_SERVED:
            fail("edge_cache_served")
        elif a["outcome"] == "ok" and cache not in CACHE_BYPASSED:
            fail("cache_status_ambiguous")
        status = a.get("http_status")
        redirected = a.get("redirect_count", 0) > 0 or (status is not None and 300 <= status < 400)
        if redirected:
            fail("redirect_followed")
        if a["outcome"] in EDGE_DENIALS:
            fail("edge_denial")
        elif a["outcome"] == "other" and not redirected:
            # A redirect is already named above; "other" adds nothing to it.
            fail("unclassified_outcome")

    counts = {}
    for a in subject:
        counts[a["outcome"]] = counts.get(a["outcome"], 0) + 1

    # A denial by the edge is a statement about this vantage, not evidence that
    # the origin was down, so it takes no part in the failure envelope.
    usable = [a for a in subject if a["outcome"] not in EDGE_DENIALS + ("probe_local_error",)]
    failures = [i for i, a in enumerate(usable) if a["outcome"] != "ok"]
    states = [a["outcome"] == "ok" for a in usable]
    transitions = sum(1 for a, b in zip(states, states[1:]) if a != b)

    last_success = first_error = last_error = next_success = None
    envelope = None
    pattern = "no_failure"
    if failures:
        first, last = failures[0], failures[-1]
        first_error, last_error = usable[first], usable[last]
        last_success = next((a for a in reversed(usable[:first]) if a["outcome"] == "ok"), None)
        next_success = next((a for a in usable[last + 1 :] if a["outcome"] == "ok"), None)
        pattern = "intermittent" if any(states[first : last + 1]) else "single_run"
        latest_end = max(usable[i]["_end"] for i in failures)
        envelope = {
            "from": format_time(first_error["_sent"]),
            "to": format_time(latest_end),
            "seconds": seconds(latest_end, first_error["_sent"]),
            "is_downtime_bound": False,
        }
        if last_success is None:
            fail("no_success_before")
        if next_success is None:
            fail("no_success_after")

    if reasons:
        status = "unknown"
    elif failures:
        status = "measured"
    else:
        status = "no_outage_observed"

    assumption = meta.get("single_contiguous_blackout_assumption")
    if pattern == "intermittent":
        blackout = unknown_blackout("intermittent_success")
    elif status == "unknown":
        blackout = unknown_blackout("observations_unknown")
    elif status == "no_outage_observed":
        blackout = unknown_blackout("no_failed_sample")
    elif assumption is None:
        blackout = unknown_blackout("no_continuity_evidence")
    elif not assumption_supported(assumption):
        blackout = unknown_blackout("unsupported_continuity_assumption")
    else:
        # Every timestamp here comes from one probe clock, so a constant offset
        # cancels out of a difference. Subtracting the uncertainty twice is
        # deliberately conservative.
        margin = 2 * meta["clock"]["uncertainty_s"]
        lower = max(0.0, round(seconds(last_error["_sent"], first_error["_end"]) - margin, 3))
        upper = max(0.0, round(seconds(next_success["_end"], last_success["_sent"]) + margin, 3))
        half = round((upper - lower) / 2, 3)
        blackout = {
            "status": "conditional",
            "reason": "assumption_asserted_by_caller_not_verified",
            "conditional_lower_s": lower,
            "conditional_upper_s": upper,
            "model_half_width_s": half,
            "precision_target_met": half <= probe["precision_target_s"],
        }

    observations = {
        "status": status,
        "reasons": reasons,
        "pattern": pattern,
        "transitions": transitions,
        "subject_attempts": len(subject),
        "control_attempts": len(control),
        "outcome_counts": dict(sorted(counts.items())),
        "failure_colos": sorted({usable[i]["colo"] for i in failures if usable[i].get("colo")}),
        "old_last_success": sample(last_success),
        "first_error": sample(first_error),
        "last_error": sample(last_error),
        "new_first_success": sample(next_success),
        "failure_event_envelope": envelope,
    }
    return observations, blackout, usable, failures


def loki_query_status(query):
    if not query:
        return "not_observed"
    if query.get("event_found"):
        return "observed"
    requested = parse_time(query["requested_start"], "loki_query.requested_start")
    capped = query.get("lines_returned", 0) >= query.get("line_limit", float("inf"))
    if capped and parse_time(query["earliest_returned_at"], "loki_query.earliest") > requested:
        return "query_truncated_or_unverified"
    age = parse_time(query["queried_at"], "loki_query.queried_at") - requested
    if age > timedelta(days=query["configured_retention_days"]):
        return "outside_configured_retention"
    return "not_observed"


def lifecycle_report(meta):
    data = meta.get("lifecycle") or {}
    began = data.get("old_pod_shutdown_signal_at")
    ready = data.get("new_pod_listening_at")
    span = None
    if began and ready:
        span = seconds(parse_time(ready, "lifecycle"), parse_time(began, "lifecycle"))
    try:
        status = "observed" if span is not None else loki_query_status(data.get("loki_query"))
    except KeyError as exc:
        raise InputError(f"lifecycle.loki_query: missing {exc}") from exc
    return {
        "status": status,
        "shutdown_to_listening_s": span,
        "is_http_downtime": False,
    }


def evidence_report(meta):
    report = {}
    for name, item in sorted((meta.get("telemetry") or {}).items()):
        runtime = "observed" if item.get("runtime") == "observed" else "not_observed"
        report[name] = {"configured": item.get("configured"), "runtime": runtime}
    return report


def estimate(attempts, meta):
    check_meta(meta)
    try:
        start = parse_time(meta["window"]["start"], "window.start")
        end = parse_time(meta["window"]["end"], "window.end")
        probe = meta["probe"]
        for key in ("max_gap_s", "precision_target_s"):
            if not is_number(probe[key]) or probe[key] <= 0:
                raise InputError(f"probe.{key} must be a positive number")
        run_id = meta["run_id"]
        vantages = meta["vantages"]
    except (KeyError, TypeError) as exc:
        raise InputError(f"window metadata: missing {exc}") from exc
    if end <= start:
        raise InputError("window.end must be after window.start")
    for a in attempts:
        if a["run_id"] != run_id:
            raise InputError("an attempt belongs to another run_id")
        if a["vantage"] not in vantages:
            raise InputError(f"vantage {a['vantage']!r} is not described in the metadata")
        if not start <= a["_sent"] <= end:
            raise InputError("an attempt was sent outside the window")
    subjects = sorted({a["target"] for a in attempts if a["role"] == "subject"})
    if len(subjects) > 1:
        raise InputError("one report covers one subject target")

    ordered = sorted(attempts, key=lambda a: (a["_sent"], a["seq"]))
    # Every declared vantage is evaluated, also one that recorded no subject
    # attempt: it then reports no_subject_attempts and makes the status unknown,
    # instead of dropping out and leaving the others to speak for the window.
    names = sorted(vantages)
    per_vantage = {}
    blackouts = {}
    traces = {}
    for name in names or [None]:
        mine = [a for a in ordered if a["vantage"] == name]
        observations, blackout, usable, failures = observe_vantage(
            [a for a in mine if a["role"] == "subject"],
            [a for a in mine if a["role"] == "control"],
            meta,
            start,
            end,
        )
        key = name or "none"
        observations["vantage"] = vantages.get(name)
        per_vantage[key] = observations
        blackouts[key] = blackout
        traces[key] = (usable, failures)

    statuses = {v["status"] for v in per_vantage.values()}
    for status in ("unknown", "measured", "no_outage_observed"):
        if status in statuses:
            break

    if len(per_vantage) == 1:
        overall = next(iter(blackouts.values()))
    else:
        contradicted = False
        # A vantage whose own observations are unknown (a cached answer, a gap)
        # cannot contradict another vantage, nor be contradicted.
        known = {k: t for k, t in traces.items() if per_vantage[k]["status"] != "unknown"}
        for key, (usable, failures) in known.items():
            if not failures:
                continue
            first = usable[failures[0]]["_sent"]
            last = usable[failures[-1]]["_sent"]
            for other, (theirs, _) in known.items():
                if other != key and any(
                    a["outcome"] == "ok" and first <= a["_sent"] <= last for a in theirs
                ):
                    contradicted = True
        overall = unknown_blackout(
            "intermittent_success" if contradicted else "multiple_vantages_not_merged"
        )

    identity = meta.get("identity") or {}
    missing = [k for k in IDENTITY_KEYS if not identity.get(k)]
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "target": subjects[0] if subjects else None,
        "attribution": {"complete": not missing, "missing": missing},
        "http_observations": {"status": status, "vantages": per_vantage},
        "continuous_blackout": dict(overall, per_vantage=blackouts),
        "lifecycle": lifecycle_report(meta),
        "evidence": evidence_report(meta),
        "caveats": CAVEATS,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("attempts", help="JSONL file of attempt records")
    parser.add_argument("--window", required=True, help="JSON file of window metadata")
    args = parser.parse_args(argv)
    try:
        with open(args.window, encoding="utf-8") as handle:
            meta = json.load(handle)
        with open(args.attempts, encoding="utf-8") as handle:
            attempts = load_attempts(handle)
        report = estimate(attempts, meta)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        print(f"estimate: {exc}", file=sys.stderr)
        return 2
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
