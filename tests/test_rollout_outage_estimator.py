#!/usr/bin/env python3
"""Offline tests for scripts/rollout-outage (mctlhq/mctl-gitops#2977).

T1-T18 are the cases listed in the proposal's tasks.md. Every record here is
synthetic. The module-level guard makes any attempt to open a socket or
resolve a name fail the test that made it.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "rollout-outage"
FIXTURES = ROOT / "tests" / "fixtures" / "rollout-outage"
sys.path.insert(0, str(SCRIPTS))

import compare  # noqa: E402
import estimate as est  # noqa: E402


class NetworkUsed(AssertionError):
    pass


def refuse(*_args, **_kwargs):
    raise NetworkUsed("this code must not use the network")


_patches = []


def setUpModule():
    for owner, name in (
        (socket, "socket"),
        (socket, "create_connection"),
        (socket, "getaddrinfo"),
        (socket, "gethostbyname"),
    ):
        patch = mock.patch.object(owner, name, refuse)
        patch.start()
        _patches.append(patch)


def tearDownModule():
    while _patches:
        _patches.pop().stop()


SUBJECT = "https://tg-preview.mctl.ai/readyz"
CONTROL = "https://mctl.ai/"


def make(offset, role="subject", vantage="v1", status=200, seq=0, timeout=2.0, rtt=0.2, **extra):
    record = {
        "run_id": "synthetic",
        "target": SUBJECT if role == "subject" else CONTROL,
        "role": role,
        "vantage": vantage,
        "seq": seq,
        "sent_at": compare.stamp(offset),
        "timeout_s": timeout,
    }
    if "transport_error" not in extra:
        record["http_status"] = status
        record["received_at"] = compare.stamp(offset + rtt)
        record["cf_cache_status"] = "DYNAMIC"
    record.update(extra)
    return record


def series(states, vantage="v1", start=0):
    """One subject and one control attempt per second.

    ``states`` holds, per second, an HTTP status, a dict of record fields, or
    None for a sample that was never taken.
    """
    records = []
    for index, state in enumerate(states):
        if state is None:
            continue
        fields = state if isinstance(state, dict) else {"status": state}
        records.append(make(start + index, vantage=vantage, seq=index, **fields))
        records.append(make(start + index, role="control", vantage=vantage, seq=index))
    return records


def meta(length, assume=False, **changes):
    data = compare.meta_for(0, length - 1, 1.0, assume=assume)
    data.update(changes)
    return data


def report(records, data):
    return est.estimate(est.load_attempts(json.dumps(r) for r in records), data)


def vantage(result, name="v1"):
    return result["http_observations"]["vantages"][name]


OUTAGE = [200] * 5 + [503] * 15 + [200] * 5


class Estimator(unittest.TestCase):
    def test_t01_outage_is_measured_but_blackout_needs_an_assumption(self):
        result = report(series(OUTAGE), meta(len(OUTAGE)))
        self.assertEqual(result["http_observations"]["status"], "measured")
        self.assertEqual(vantage(result)["failure_event_envelope"]["seconds"], 14.2)
        self.assertFalse(vantage(result)["failure_event_envelope"]["is_downtime_bound"])
        blackout = result["continuous_blackout"]
        self.assertEqual(blackout["status"], "unknown")
        self.assertEqual(blackout["reason"], "no_continuity_evidence")
        self.assertIsNone(blackout["precision_target_met"])

        blackout = report(series(OUTAGE), meta(len(OUTAGE), assume=True))["continuous_blackout"]
        self.assertEqual(blackout["status"], "conditional")
        # F=5, E=19: (19 - 5.2) - 0.1 and (20.2 - 4) + 0.1.
        self.assertEqual(blackout["conditional_lower_s"], 13.7)
        self.assertEqual(blackout["conditional_upper_s"], 16.3)
        self.assertTrue(blackout["precision_target_met"])

    def test_t02_long_timeouts_lose_the_precision_target(self):
        slow = {"transport_error": "timeout", "timeout": 10.0}
        states = [200] * 5 + [slow] * 15 + [200] * 5
        blackout = report(series(states), meta(len(states), assume=True))["continuous_blackout"]
        self.assertEqual(blackout["status"], "conditional")
        self.assertGreater(blackout["model_half_width_s"], 2.0)
        self.assertFalse(blackout["precision_target_met"])

    def test_t03_all_success_is_no_failed_sample_only(self):
        result = report(series([200] * 20), meta(20, assume=True))
        self.assertEqual(result["http_observations"]["status"], "no_outage_observed")
        self.assertEqual(result["continuous_blackout"]["status"], "unknown")
        self.assertEqual(result["continuous_blackout"]["reason"], "no_failed_sample")
        self.assertIn("not zero downtime", " ".join(result["caveats"]))

    def test_t04_missed_probes_without_failures(self):
        states = [200] * 5 + [None] * 20 + [200] * 5
        result = report(series(states), meta(len(states)))
        self.assertEqual(result["http_observations"]["status"], "unknown")
        self.assertIn("coverage_gap", vantage(result)["reasons"])

    def test_t05_gap_before_first_failure(self):
        states = [200] * 5 + [None] * 5 + [503] * 5 + [200] * 5
        result = report(series(states), meta(len(states), assume=True))
        self.assertIn("coverage_gap", vantage(result)["reasons"])
        self.assertEqual(result["continuous_blackout"]["status"], "unknown")

    def test_t06_edge_and_unattributed_5xx(self):
        for status in (521, 522):
            self.assertEqual(est.classify({"http_status": status}), "edge_52x")
        for status in (502, 503, 504):
            self.assertEqual(est.classify({"http_status": status}), "http_5xx_unattributed")
        self.assertEqual(
            est.classify({"http_status": 503, "origin_evidence": "synthetic"}), "origin_5xx"
        )
        with self.assertRaises(est.InputError):
            est.load_attempts([json.dumps(make(0, status=503, outcome="origin_5xx"))])

    def test_t07_interleaved_colos(self):
        failing = {"status": 503, "colo": "FRA"}
        healthy = {"status": 200, "colo": "DFW"}
        states = [200] * 3 + [failing, healthy] * 4 + [200] * 3
        result = report(series(states), meta(len(states), assume=True))
        self.assertEqual(vantage(result)["pattern"], "intermittent")
        self.assertEqual(vantage(result)["transitions"], 8)
        self.assertEqual(vantage(result)["failure_colos"], ["FRA"])
        self.assertIsNotNone(vantage(result)["failure_event_envelope"])
        self.assertEqual(result["continuous_blackout"]["reason"], "intermittent_success")
        full_ray = make(0, colo="0123456789abcdef-FRA")
        with self.assertRaises(est.InputError):
            est.load_attempts([json.dumps(full_ray)])

    def test_t08_untrusted_clock(self):
        good = meta(len(OUTAGE))["clock"]
        for clock in (None, dict(good, uncertainty_s=None), dict(good, offset_s=3.0),
                      dict(good, evidence="")):
            result = report(series(OUTAGE), meta(len(OUTAGE), assume=True, clock=clock))
            self.assertIn("clock_untrusted", vantage(result)["reasons"])
            self.assertEqual(result["continuous_blackout"]["status"], "unknown")

    def test_t09_missing_bracketing_success(self):
        result = report(series([200] * 5 + [503] * 5), meta(10, assume=True))
        self.assertIn("no_success_after", vantage(result)["reasons"])
        result = report(series([503] * 5 + [200] * 5), meta(10, assume=True))
        self.assertIn("no_success_before", vantage(result)["reasons"])
        self.assertEqual(result["http_observations"]["status"], "unknown")

    def test_t10_probe_self_failure(self):
        for error in ("probe_local_error", "dns_error"):
            records = series(OUTAGE)
            for index in (10, 11):
                records[index] = make(
                    5, role="subject" if index == 10 else "control",
                    seq=5, transport_error=error,
                )
            reasons = vantage(report(records, meta(len(OUTAGE))))["reasons"]
            self.assertIn("control_failed", reasons)
            if error == "probe_local_error":
                self.assertIn("probe_local_error", reasons)

    def test_t10_control_is_required(self):
        records = [r for r in series(OUTAGE) if r["role"] == "subject"]
        self.assertIn("control_missing", vantage(report(records, meta(len(OUTAGE))))["reasons"])

    def test_t11_cache_and_redirect(self):
        cases = (
            ({"status": 200, "cf_cache_status": "HIT"}, "edge_cache_served"),
            ({"status": 200, "cf_cache_status": "MISS"}, "cache_status_ambiguous"),
            ({"status": 200, "redirect_count": 1}, "redirect_followed"),
            ({"status": 301}, "redirect_followed"),
            ({"status": 404}, "unclassified_outcome"),
        )
        for state, reason in cases:
            states = [200] * 3 + [state] + [200] * 3
            result = report(series(states), meta(len(states)))
            self.assertEqual(result["http_observations"]["status"], "unknown", reason)
            self.assertIn(reason, vantage(result)["reasons"])
            if reason == "redirect_followed":
                self.assertNotIn("unclassified_outcome", vantage(result)["reasons"])

    def test_t12_lifecycle_never_becomes_downtime(self):
        lifecycle = {
            "old_pod_shutdown_signal_at": "2000-01-01T12:00:00.000Z",
            "new_pod_listening_at": "2000-01-01T12:00:16.770Z",
        }
        result = report(series([200] * 20), meta(20, lifecycle=lifecycle))
        self.assertEqual(result["http_observations"]["status"], "no_outage_observed")
        self.assertEqual(result["lifecycle"]["shutdown_to_listening_s"], 16.77)
        self.assertFalse(result["lifecycle"]["is_http_downtime"])
        self.assertIsNone(result["continuous_blackout"]["conditional_upper_s"])

    def test_t13_no_network_imports(self):
        forbidden = {"socket", "ssl", "http", "urllib", "requests", "asyncio", "subprocess",
                     "ftplib", "smtplib", "xmlrpc"}
        for path in sorted(SCRIPTS.glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                else:
                    continue
                for name in names:
                    self.assertNotIn(name.split(".")[0], forbidden, f"{path.name}: {name}")

    def test_t14_cli_runs_under_the_socket_guard(self):
        with self.assertRaises(NetworkUsed):
            socket.getaddrinfo("example.invalid", 443)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = est.main([
                str(FIXTURES / "intermittent-t0-t5-t10.jsonl"),
                "--window", str(FIXTURES / "intermittent-t0-t5-t10.meta.json"),
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["run_id"], "synthetic-t15")

    def fixture(self, name):
        data = json.loads((FIXTURES / f"{name}.meta.json").read_text(encoding="utf-8"))
        with (FIXTURES / f"{name}.jsonl").open(encoding="utf-8") as handle:
            return est.estimate(est.load_attempts(handle), data)

    def test_t15_success_between_failures_defeats_the_assumption(self):
        result = self.fixture("intermittent-t0-t5-t10")
        self.assertEqual(vantage(result, "ext")["failure_event_envelope"]["seconds"], 10.2)
        blackout = result["continuous_blackout"]
        self.assertEqual(blackout["status"], "unknown")
        self.assertEqual(blackout["reason"], "intermittent_success")
        self.assertIsNone(blackout["conditional_lower_s"])

    def test_t16_adjacent_failures_prove_no_continuity(self):
        result = self.fixture("adjacent-failures")
        self.assertEqual(result["http_observations"]["status"], "measured")
        self.assertEqual(result["continuous_blackout"]["status"], "unknown")
        hidden = compare.hidden_recovery()
        self.assertEqual(hidden["pattern_seen"], "single_run")
        # The reason the bound is only conditional: here the assumption is false
        # and the "lower bound" exceeds the longest real outage.
        self.assertGreater(
            hidden["conditional_lower_s_under_false_assumption"],
            hidden["true_longest_contiguous_s"],
        )

    def test_t17_edge_denial_is_not_origin_downtime(self):
        for state in ({"status": 403}, {"status": 429},
                      {"status": 403, "cf_mitigated": "challenge"}):
            records = series([200] * 3 + [state] * 3 + [200] * 3, vantage="ext")
            records += series([200] * 9, vantage="trusted")
            data = meta(9, assume=True, vantages={
                "ext": {"kind": "synthetic", "trust": "external"},
                "trusted": {"kind": "synthetic", "asn": 24940, "trust": "trusted_asn"},
            })
            result = report(records, data)
            external = vantage(result, "ext")
            self.assertEqual(external["reasons"], ["edge_denial"])
            self.assertIsNone(external["failure_event_envelope"])
            self.assertNotIn("origin_5xx", external["outcome_counts"])
            self.assertEqual(vantage(result, "trusted")["status"], "no_outage_observed")
            self.assertEqual(vantage(result, "trusted")["vantage"]["trust"], "trusted_asn")
            self.assertEqual(result["http_observations"]["status"], "unknown")
        self.assertEqual(
            est.classify({"http_status": 503, "cf_mitigated": "challenge"}), "edge_challenge"
        )

    def test_t17_success_from_another_vantage_contradicts_a_global_blackout(self):
        records = series(OUTAGE, vantage="a") + series([200] * len(OUTAGE), vantage="b")
        data = meta(len(OUTAGE), assume=True, vantages={"a": {}, "b": {}})
        result = report(records, data)
        self.assertEqual(result["continuous_blackout"]["reason"], "intermittent_success")
        self.assertEqual(result["continuous_blackout"]["per_vantage"]["a"]["status"], "conditional")

    def test_a_declared_vantage_without_subject_records_is_unknown_not_absent(self):
        two = {"a": {}, "b": {}}
        only_control = [r for r in series([200] * len(OUTAGE), vantage="b") if r["role"] == "control"]
        for extra in (only_control, []):
            records = series(OUTAGE, vantage="a") + extra
            result = report(records, meta(len(OUTAGE), assume=True, vantages=two))
            self.assertIn("no_subject_attempts", vantage(result, "b")["reasons"])
            self.assertEqual(result["http_observations"]["status"], "unknown")
            self.assertEqual(result["continuous_blackout"]["status"], "unknown")

    def test_a_vantage_with_unknown_status_does_not_contradict_a_blackout(self):
        cached = [{"status": 200, "cf_cache_status": "HIT"}] * len(OUTAGE)
        records = series(OUTAGE, vantage="a") + series(cached, vantage="b")
        result = report(records, meta(len(OUTAGE), assume=True, vantages={"a": {}, "b": {}}))
        self.assertIn("edge_cache_served", vantage(result, "b")["reasons"])
        self.assertEqual(result["continuous_blackout"]["reason"], "multiple_vantages_not_merged")

    def test_malformed_metadata_is_an_input_error(self):
        query = {
            "requested_start": "2000-01-01T00:00:00Z",
            "earliest_returned_at": "2000-01-01T09:30:00Z",
            "queried_at": "2000-01-01T23:00:00Z",
            "line_limit": 1000,
            "lines_returned": 10,
            "configured_retention_days": 14,
        }
        changes = (
            {"vantages": ["v1"]},
            {"vantages": {"v1": "external"}},
            {"run_id": 7},
            {"clock": "trusted"},
            {"identity": ["image_digest"]},
            {"telemetry": {"loki": "configured"}},
            {"lifecycle": "observed"},
            {"lifecycle": {"loki_query": dict(query, lines_returned="1000")}},
            {"lifecycle": {"loki_query": dict(query, line_limit=True)}},
            {"lifecycle": {"loki_query": dict(query, configured_retention_days="14")}},
            {"lifecycle": {"loki_query": dict(query, configured_retention_days=float("inf"))}},
            {"lifecycle": {"loki_query": dict(query, configured_retention_days=10**9)}},
        )
        for change in changes:
            with self.subTest(change=change), self.assertRaises(est.InputError):
                report(series([200] * 5), meta(5, **change))
        report(series([200] * 5), meta(5, lifecycle={"loki_query": query}))

    def test_t18_unobserved_is_not_absent_and_truncated_is_not_expired(self):
        query = {
            "line_limit": 1000,
            "lines_returned": 1000,
            "requested_start": "2000-01-01T00:00:00Z",
            "earliest_returned_at": "2000-01-01T09:30:00Z",
            "queried_at": "2000-01-01T23:00:00Z",
            "configured_retention_days": 14,
        }
        telemetry = {"traefik_access_log": {"configured": True}}
        result = report(series([200] * 5), meta(
            5, lifecycle={"loki_query": query}, telemetry=telemetry))
        self.assertEqual(result["lifecycle"]["status"], "query_truncated_or_unverified")
        self.assertEqual(
            result["evidence"]["traefik_access_log"],
            {"configured": True, "runtime": "not_observed"},
        )
        old = dict(query, lines_returned=0, queried_at="2000-02-01T00:00:00Z")
        self.assertEqual(est.loki_query_status(old), "outside_configured_retention")
        self.assertEqual(est.loki_query_status(None), "not_observed")


class Guards(unittest.TestCase):
    def test_sensitive_fields_are_refused_without_echoing_them(self):
        record = make(0, client_ip="192.0.2.7")
        with self.assertRaises(est.InputError) as caught:
            est.load_attempts([json.dumps(record)])
        self.assertIn("client_ip", str(caught.exception))
        self.assertNotIn("192.0.2.7", str(caught.exception))

    def test_wrong_types_are_input_errors_not_tracebacks(self):
        cases = (
            {"redirect_count": "1"},
            {"redirect_count": -1},
            {"redirect_count": True},
            {"timeout": 0},
            {"timeout": -2.0},
            {"timeout": "2"},
            {"timeout": True},
            {"timeout": float("nan")},
            {"timeout": float("inf")},
            {"seq": 1.5},
            {"seq": "0"},
            {"seq": True},
            {"seq": -1},
            {"status": "200"},
            {"status": True},
            {"colo": 7},
            {"vantage": ["v1"]},
            {"target": 5},
            {"role": ["subject"]},
        )
        for fields in cases:
            with self.subTest(fields=fields), self.assertRaises(est.InputError):
                est.load_attempts([json.dumps(make(0, **fields))])

    def test_a_null_redirect_count_means_no_redirect(self):
        states = [200] * 3 + [{"status": 200, "redirect_count": None}] + [200] * 3
        result = report(series(states), meta(len(states)))
        self.assertNotIn("redirect_followed", vantage(result)["reasons"])

    def test_probe_settings_must_be_positive_numbers(self):
        for value in (0, -1.0, True, "5", float("nan")):
            data = meta(5)
            data["probe"]["max_gap_s"] = value
            with self.subTest(value=value), self.assertRaises(est.InputError):
                report(series([200] * 5), data)

    def test_query_strings_are_refused(self):
        record = make(0, target="https://tg-preview.mctl.ai/readyz?code=x")
        with self.assertRaises(est.InputError):
            est.load_attempts([json.dumps(record)])

    def test_a_dropped_record_is_a_coverage_gap(self):
        records = series([200] * 6)
        data = meta(6)
        data["probe"]["max_gap_s"] = 5.0
        del records[4]
        self.assertIn("coverage_gap", vantage(report(records, data))["reasons"])

    def test_missing_identity_is_reported(self):
        result = report(series([200] * 5), meta(5))
        self.assertFalse(result["attribution"]["complete"])
        self.assertIn("image_digest", result["attribution"]["missing"])


class Comparison(unittest.TestCase):
    def test_truth_is_bracketed_when_the_assumption_holds(self):
        for name in compare.SAMPLERS:
            row = compare.sweep(name, 16.77, steps=40)
            self.assertEqual(row["runs_with_truth_outside_bounds"], 0, name)
            self.assertGreater(row["conditional_runs"], 0, name)

    def test_sixty_second_sampling_usually_sees_nothing(self):
        row = compare.sweep("60s_fast_503", 16.77)
        self.assertAlmostEqual(row["fraction_of_phases_with_a_failed_sample"], 16.77 / 60, 2)

    def test_two_second_timeout_misses_the_target_when_requests_hang(self):
        fast = compare.sweep("1Hz_fast_503", 16.77, steps=40)
        hang = compare.sweep("1Hz_hang_2s_timeout", 16.77, steps=40)
        short = compare.sweep("1Hz_hang_1s_timeout", 16.77, steps=40)
        self.assertEqual(fast["fraction_of_conditional_runs_within_2s"], 1.0)
        self.assertEqual(hang["fraction_of_conditional_runs_within_2s"], 0.0)
        self.assertEqual(short["fraction_of_conditional_runs_within_2s"], 1.0)


if __name__ == "__main__":
    unittest.main()
