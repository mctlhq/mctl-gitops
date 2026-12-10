package review

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"strings"
	"testing"
)

func TestContentDigestVectors(t *testing.T) {
	// Golden vectors from mctl-agents/tests/test_proposal_digest.py.
	for _, tc := range []struct {
		files map[string][]byte
		want  string
	}{
		{map[string][]byte{"requirements.md": []byte("# Requirements\n\n- R1 ünïcode\n"), "design.md": {}, "tasks.md": []byte("- [ ] 1. do\n")}, "1330ca7acd9c5878e4d0ec7ffc530502af358d7a77e82df76b8a502eb0e183c3"},
		{map[string][]byte{"requirements.md": []byte("no trailing newline"), "tasks.md": []byte("x\n")}, "89880e19174c855c2242644ae19398c9f4e74351ff6df171ddbfea11c6489e8f"},
		{map[string][]byte{"requirements.md": []byte("r\n"), "design.md": []byte("d\n"), "tasks.md": []byte("- [ ] 1. t\n"), "proposed-content.md": []byte("# Page\n\nverbatim — body\n")}, "dd25e016dd1087d9f95488f3dcde3cab47a6e7c241255afa26a8734d9ad27da9"},
	} {
		if got := contentDigest(tc.files); got != "sha256:"+tc.want {
			t.Errorf("digest = %s, want sha256:%s", got, tc.want)
		}
	}
	if contentDigest(map[string][]byte{}) == contentDigest(map[string][]byte{"design.md": {}}) {
		t.Fatal("an empty file hashed as absent")
	}
	first := map[string][]byte{"requirements.md": []byte("ab"), "design.md": []byte("c")}
	second := map[string][]byte{"requirements.md": []byte("a"), "design.md": []byte("bc")}
	if contentDigest(first) == contentDigest(second) {
		t.Fatal("moving a byte between files changed no digest")
	}
}

func passingVerdict() verdict {
	result := verdict{Outcome: Pass, Findings: []Finding{}}
	for _, id := range criterionIDs {
		result.Criteria = append(result.Criteria, Criterion{ID: id, Status: "met", Reason: "checked"})
	}
	return result
}

func jsonText(t *testing.T, value any) string {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	return string(data)
}

func TestOutcomeCanOnlyDowngrade(t *testing.T) {
	for _, tc := range []struct {
		name, modelOutcome, status, severity, want string
	}{
		{"pass", Pass, "met", "", Pass},
		{"P0 finding", Pass, "met", "P0", changesRequested},
		{"P1 finding", Pass, "met", "P1", changesRequested},
		{"P2 finding", Pass, "met", "P2", changesRequested},
		{"P3 finding", Pass, "met", "P3", Pass},
		{"unmet", Pass, "unmet", "", changesRequested},
		{"unobserved", Pass, unobserved, "", needsHuman},
		{"unobserved with major finding", Pass, unobserved, "P0", needsHuman},
		{"unobserved with requested changes", changesRequested, unobserved, "", needsHuman},
		{"model requests changes", changesRequested, "met", "", changesRequested},
		{"model requests human", needsHuman, "met", "", needsHuman},
		{"model cannot observe", unobservable, "met", "", unobservable},
	} {
		t.Run(tc.name, func(t *testing.T) {
			answer := passingVerdict()
			answer.Outcome = tc.modelOutcome
			answer.Criteria[0].Status = tc.status
			if tc.severity != "" {
				answer.Findings = append(answer.Findings, Finding{Severity: tc.severity, Message: "fixture"})
			}
			report := (Target{}).Unobservable("")
			report.apply(jsonText(t, answer), nil)
			if report.Outcome != tc.want {
				t.Fatalf("outcome = %s, want %s (%s)", report.Outcome, tc.want, report.Reason)
			}
		})
	}
}

func TestMalformedVerdictIsUnobservable(t *testing.T) {
	valid := jsonText(t, passingVerdict())
	for name, text := range map[string]string{
		"non-JSON":            "PASS",
		"fenced JSON":         "```json\n" + valid + "\n```",
		"truncated":           strings.TrimSuffix(valid, "}"),
		"trailing JSON":       valid + "{}",
		"unknown criterion":   strings.Replace(valid, "scope_bounded", "other", 1),
		"duplicate criterion": strings.Replace(valid, "scope_bounded", matchesIssue, 1),
		"missing criteria":    `{"outcome":"PASS","criteria":[],"findings":[]}`,
		"invalid status":      strings.Replace(valid, `"met"`, `"unknown"`, 1),
		"invalid outcome":     strings.Replace(valid, `"PASS"`, `"OK"`, 1),
		"invalid severity":    strings.Replace(valid, "[]}", `[{"severity":"P4","message":"unknown"}]}`, 1),
		"missing findings":    strings.Replace(valid, ",\"findings\":[]", "", 1),
		"duplicate JSON key":  strings.TrimSuffix(valid, "}") + `,"OUTCOME":"PASS"}`,
		"unknown verdict key": strings.TrimSuffix(valid, "}") + `,"extra":true}`,
		"capitalised key":     strings.Replace(valid, `"findings"`, `"Findings"`, 1),
		"exact duplicate key": strings.TrimSuffix(valid, "}") + `,"findings":[]}`,
		// U+017F folds to "s" in encoding/json, so these overwrite the
		// real value unless the key name is checked exactly.
		"long s findings": strings.Replace(valid, `"findings":[]`,
			`"findings":[{"severity":"P0","message":"x"}],"finding\u017f":[]`, 1),
		"long s status":   strings.Replace(valid, `"status":"met"`, `"status":"unmet","\u017ftatus":"met"`, 1),
		"long s severity": strings.Replace(valid, "[]}", `[{"severity":"P0","\u017feverity":"P3","message":"x"}]}`, 1),
	} {
		t.Run(name, func(t *testing.T) {
			report := (Target{}).Unobservable("")
			report.apply(text, nil)
			if report.Outcome != unobservable || report.Reason == "" {
				t.Fatalf("malformed verdict was accepted: %+v", report)
			}
		})
	}
}

func TestReportStripsTerminalControls(t *testing.T) {
	answer := passingVerdict()
	answer.Criteria[0].Reason = "a\x1b[0m\r\n\u202eb"
	answer.Findings = []Finding{{Severity: "P3", Message: "c\x00\x07\u009bd"}}
	report := (Target{}).Unobservable("")
	report.apply(jsonText(t, answer), nil)
	if report.Criteria[0].Reason != "a[0mb" || report.Findings[0].Message != "cd" {
		t.Fatalf("unexpected rendered text: %+v, %+v", report.Criteria[0], report.Findings)
	}
	for _, asJSON := range []bool{false, true} {
		var output bytes.Buffer
		if err := report.Write(&output, asJSON); err != nil {
			t.Fatal(err)
		}
		for _, want := range []string{Pass, unmeasured, rubric, "Advisory", "a[0mb", "cd"} {
			if !strings.Contains(output.String(), want) {
				t.Errorf("report is missing %q", want)
			}
		}
	}
}

func TestEvidenceHashBindsSanitizedIssueObject(t *testing.T) {
	input, digest, err := encodeEvidence(nil, &issueEvidence{Title: "<Title>", Body: "one\ntwo"})
	if err != nil {
		t.Fatal(err)
	}
	var evidence struct{ Issue json.RawMessage }
	if err := json.Unmarshal([]byte(input), &evidence); err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(evidence.Issue)
	if digest != fmt.Sprintf("sha256:%x", sum) {
		t.Fatalf("hash %s does not bind the issue sent in %s", digest, input)
	}
}
