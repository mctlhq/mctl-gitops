package cmd

import (
	"bytes"
	"context"
	"encoding/json"
	"testing"

	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/review"
)

func TestOpenAIReviewCommandRejectsInvalidInputBeforeRun(t *testing.T) {
	for _, args := range [][]string{
		{}, {"mctl-gitops"}, {"../proposal"}, {"mctl-gitops/.."}, {"mctl-gitops/.hidden"},
		{"mctl-gitops/a/b"}, {"mctl-gitops/a?q=b"}, {"mctl-gitops/a%2fb"}, {"mctl-gitops/a\\b"},
		{"mctl-gitops/proposal", "--ref", "main"}, {"mctl-gitops/proposal", "--ref="},
		{"mctl-gitops/proposal", "--model", "bad/model"}, {"mctl-gitops/proposal", "--model="},
	} {
		command := newOpenAIReviewCommand(func(context.Context, review.Target) review.Report {
			t.Fatalf("invalid arguments reached review: %q", args)
			return review.Report{}
		})
		command.SetOut(new(bytes.Buffer))
		command.SetErr(new(bytes.Buffer))
		command.SetArgs(args)
		if err := command.Execute(); err == nil {
			t.Errorf("expected invalid input to fail: %q", args)
		}
	}
}

func TestOpenAIReviewCommandPrintsVerdictAndSucceedsOnlyOnPass(t *testing.T) {
	const ref = "0123456789abcdef0123456789abcdef01234567"
	for _, outcome := range []string{review.Pass, "CHANGES_REQUESTED", "NEEDS_HUMAN", "UNOBSERVABLE"} {
		t.Run(outcome, func(t *testing.T) {
			var out bytes.Buffer
			command := newOpenAIReviewCommand(func(_ context.Context, target review.Target) review.Report {
				report := target.Unobservable("")
				if report.Service != ".github" || report.Slug != "issue-123" ||
					report.Commit != ref || report.Requested != "fixture-model" {
					t.Fatalf("review target was not passed to runner: %+v", report)
				}
				report.Outcome = outcome
				return report
			})
			command.SetArgs([]string{".github/issue-123", "--ref", ref, "--model", "fixture-model", "--json"})
			command.SetOut(&out)
			command.SetErr(new(bytes.Buffer))
			command.SilenceUsage = true
			if err := command.Execute(); (err == nil) != (outcome == review.Pass) {
				t.Fatalf("unexpected exit for %s: %v", outcome, err)
			}
			var report review.Report
			if err := json.Unmarshal(out.Bytes(), &report); err != nil || report.Outcome != outcome {
				t.Fatalf("expected JSON verdict, got %s (%v)", out.String(), err)
			}
		})
	}
}
