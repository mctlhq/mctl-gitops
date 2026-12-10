#!/usr/bin/env python3
"""Compare the candidate designs of mctlhq/mctl-gitops#2977 on synthetic truth.

Every outage here is invented. A sampled design is simulated against a known
set of down intervals and fed to estimate.py, sweeping the phase of the
sampler across one interval, so the table shows what the design can see rather
than what one lucky alignment saw. The error-log design is not sampled; its
miss probability is the closed form for Poisson arrivals.

No network I/O. The result describes the model, not tg.mctl.ai.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estimate as est  # noqa: E402

BASE = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
RTT_S = 0.2
CLOCK_UNCERTAINTY_S = 0.05
# Chosen to match the sizes of the pod lifecycle gaps quoted in the issue.
# They are not measured client outages.
DURATIONS_S = (12.85, 16.77, 18.74)
# name: (interval, timeout, how a request fails while down)
SAMPLERS = {
    "1Hz_fast_503": (1.0, 2.0, "503"),
    "1Hz_hang_1s_timeout": (1.0, 1.0, "hang"),
    "1Hz_hang_2s_timeout": (1.0, 2.0, "hang"),
    "1Hz_hang_10s_timeout": (1.0, 10.0, "hang"),
    "5s_fast_503": (5.0, 2.0, "503"),
    "60s_fast_503": (60.0, 10.0, "503"),
}
ARRIVAL_RATES_PER_S = (0.01, 0.1, 0.5, 2.0)


def stamp(offset):
    return est.format_time(BASE + timedelta(seconds=offset))


def meta_for(start, end, interval, assume=True):
    meta = {
        "run_id": "synthetic",
        "window": {"start": stamp(start), "end": stamp(end)},
        "probe": {"max_gap_s": interval + 0.5, "precision_target_s": 2.0},
        "clock": {
            "offset_s": 0.0,
            "uncertainty_s": CLOCK_UNCERTAINTY_S,
            "max_error_s": 0.5,
            "evidence": "synthetic",
        },
        "vantages": {"v1": {"kind": "synthetic", "trust": "external"}},
    }
    if assume:
        meta["single_contiguous_blackout_assumption"] = {
            "justification": "the synthetic truth has exactly one down interval",
            "evidence_refs": ["synthetic"],
        }
    return meta


def attempt(role, seq, offset, timeout, down, mode):
    record = {
        "run_id": "synthetic",
        "target": "https://tg-preview.mctl.ai/readyz" if role == "subject" else "https://mctl.ai/",
        "role": role,
        "vantage": "v1",
        "seq": seq,
        "sent_at": stamp(offset),
        "timeout_s": timeout,
    }
    # The server state is read in the middle of the round trip.
    instant = offset + RTT_S / 2
    failed = role == "subject" and any(a <= instant < b for a, b in down)
    if failed and mode == "hang":
        record["transport_error"] = "timeout"
    else:
        record["received_at"] = stamp(offset + RTT_S)
        record["http_status"] = 503 if failed else 200
        record["cf_cache_status"] = "DYNAMIC"
    return record


def run(down, interval, timeout, mode, phase, start=-130.0, end=190.0):
    records = []
    seq = 0
    offset = start + phase
    while offset <= end:
        records.append(attempt("subject", seq, offset, timeout, down, mode))
        records.append(attempt("control", seq, offset, timeout, down, mode))
        seq += 1
        offset = start + phase + seq * interval
    attempts = est.load_attempts(json.dumps(r) for r in records)
    return est.estimate(attempts, meta_for(start, end, interval))


def sweep(name, duration, steps=200):
    interval, timeout, mode = SAMPLERS[name]
    seen = 0
    lowers, uppers, halves = [], [], []
    outside = met = 0
    for step in range(steps):
        phase = interval * (step + 0.5) / steps
        report = run([(0.0, duration)], interval, timeout, mode, phase)
        observations = report["http_observations"]["vantages"]["v1"]
        if observations["first_error"] is None:
            continue
        seen += 1
        blackout = report["continuous_blackout"]
        if blackout["status"] != "conditional":
            continue
        low, high = blackout["conditional_lower_s"], blackout["conditional_upper_s"]
        lowers.append(low)
        uppers.append(high)
        halves.append(blackout["model_half_width_s"])
        met += blackout["precision_target_met"]
        if not low <= duration <= high:
            outside += 1
    return {
        "design": name,
        "true_outage_s": duration,
        "fraction_of_phases_with_a_failed_sample": round(seen / steps, 3),
        "conditional_runs": len(lowers),
        "lower_s_min_max": [min(lowers), max(lowers)] if lowers else None,
        "upper_s_min_max": [min(uppers), max(uppers)] if uppers else None,
        "half_width_s_min_max": [min(halves), max(halves)] if halves else None,
        "fraction_of_conditional_runs_within_2s": round(met / len(halves), 3) if halves else None,
        "runs_with_truth_outside_bounds": outside,
    }


def hidden_recovery():
    """Two outages with a recovery too short for the sampler to catch."""
    down = [(0.0, 7.2), (7.5, 15.0)]
    report = run(down, 1.0, 2.0, "503", phase=0.0)
    blackout = report["continuous_blackout"]
    return {
        "true_down_intervals_s": down,
        "true_longest_contiguous_s": round(max(b - a for a, b in down), 3),
        "true_total_down_s": round(sum(b - a for a, b in down), 3),
        "pattern_seen": report["http_observations"]["vantages"]["v1"]["pattern"],
        "conditional_lower_s_under_false_assumption": blackout["conditional_lower_s"],
    }


def error_log_only():
    """Design B: only 4xx and 5xx requests that reach the proxy leave a line."""
    rows = []
    for duration in DURATIONS_S:
        for rate in ARRIVAL_RATES_PER_S:
            mean = rate * duration
            rows.append(
                {
                    "true_outage_s": duration,
                    "arrivals_per_s": rate,
                    "p_no_error_line": round(math.exp(-mean), 3),
                    "p_fewer_than_two_error_lines": round(math.exp(-mean) * (1 + mean), 3),
                }
            )
    return rows


def compare():
    return {
        "synthetic": True,
        "sampled_designs": [sweep(n, d) for n in SAMPLERS for d in DURATIONS_S],
        "error_log_only": error_log_only(),
        "hidden_recovery": hidden_recovery(),
    }


if __name__ == "__main__":
    json.dump(compare(), sys.stdout, indent=1)
    sys.stdout.write("\n")
