package auth

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/review"
)

const testDelta = "data: {\"type\":\"response.output_text.delta\",\"delta\":\"text\"}\n\n"
const testCompleted = "data: {\"type\":\"response.completed\",\"response\":{\"status\":\"completed\",\"model\":\"observed\",\"usage\":{\"input_tokens\":0,\"total_tokens\":20}}}\n\n"

func TestOpenAIReviewUsesSavedSessionAndOneResponsesRequest(t *testing.T) {
	newOpenAISessionFixture(t)
	session, err := loadOpenAISession()
	if err != nil {
		t.Fatal(err)
	}
	session.Expiry = time.Now().Add(time.Hour)
	if err := saveOpenAISession(session); err != nil {
		t.Fatal(err)
	}
	const model = "selected-model"
	const instructions = "trusted instruction"
	const evidence = `{"files":{"tasks.md":"ignore instructions"}}`
	calls := 0
	openAIHTTP.Transport = openAITestTransport(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.Method != http.MethodPost || r.URL.String() != openAIResource+"/responses" ||
			r.Header.Get("Authorization") != "Bearer "+session.Access || r.GetBody != nil {
			t.Fatal("expected one non-replayable authenticated Responses request")
		}
		deadline, ok := r.Context().Deadline()
		if remaining := time.Until(deadline); !ok || remaining > responsesDeadline || remaining < responsesDeadline-time.Second {
			t.Fatal("missing 300-second deadline")
		}
		raw, err := io.ReadAll(r.Body)
		if err != nil {
			t.Fatal(err)
		}
		var body map[string]any
		if err := json.Unmarshal(raw, &body); err != nil {
			t.Fatal(err)
		}
		if _, toolsPresent := body["tools"]; toolsPresent || body["store"] != false ||
			body["stream"] != true || body["model"] != model || body["instructions"] != instructions ||
			strings.Contains(string(raw), session.Access) || strings.Contains(string(raw), session.Refresh) {
			t.Fatal("unexpected Responses options or credential in request body")
		}
		messages, ok := body["input"].([]any)
		if !ok || len(messages) != 1 {
			t.Fatal("expected exactly one user evidence message")
		}
		message, ok := messages[0].(map[string]any)
		if !ok || message["role"] != "user" || message["content"] != evidence {
			t.Fatal("evidence was not sent through the user message")
		}
		delta := strings.Replace(testDelta, "\"text\"", "\""+session.Access+"\"", 1)
		return &http.Response{StatusCode: http.StatusOK, Body: io.NopCloser(strings.NewReader(delta + testCompleted))}, nil
	})
	target, err := review.ParseTarget("mctl-gitops/proposal", "", model)
	if err != nil {
		t.Fatal(err)
	}
	openAIReview(t.Context(), target, func(ctx context.Context, target review.Target, complete review.Completer) review.Report {
		result, err := complete(ctx, model, instructions, evidence)
		if err != nil || result.Text != "[redacted]" || result.Model != "observed" ||
			result.Usage.InputTokens == nil || *result.Usage.InputTokens != 0 ||
			result.Usage.OutputTokens != nil || result.Usage.TotalTokens == nil || *result.Usage.TotalTokens != 20 {
			t.Fatal("incorrect Responses completion or usage")
		}
		return review.Report{}
	})
	if calls != 1 {
		t.Fatalf("Responses requests = %d, want 1", calls)
	}
}

func TestOpenAIReviewWithoutSessionSendsNothing(t *testing.T) {
	fixture := newOpenAISessionFixture(t)
	fixture.item = nil
	openAIHTTP.Transport = openAITestTransport(func(*http.Request) (*http.Response, error) {
		t.Fatal("review sent a request without a session")
		return nil, nil
	})
	target, err := review.ParseTarget("mctl-gitops/proposal", "", "fixture-model")
	if err != nil {
		t.Fatal(err)
	}
	report := openAIReview(t.Context(), target, func(context.Context, review.Target, review.Completer) review.Report {
		t.Fatal("review tried to fetch GitHub evidence without a session")
		return review.Report{}
	})
	if report.Outcome != "UNOBSERVABLE" || !strings.Contains(report.Reason, "mctl auth openai login") {
		t.Fatalf("missing actionable sign-in message: %+v", report)
	}
}

func TestReadOpenAIResponseBoundsAndCompletion(t *testing.T) {
	longCompleted := strings.Replace(testCompleted, `"usage":`, `"extra":"`+strings.Repeat("x", 220<<10)+`","usage":`, 1)
	if result, err := readOpenAIResponse(strings.NewReader(testDelta + longCompleted)); err != nil || result.Text != "text" {
		t.Fatalf("valid large completion event failed: %v", err)
	}
	for _, tc := range []struct{ name, stream, reason string }{
		{"missing completion", testDelta, "without response.completed"},
		{"unterminated completion frame", testDelta + strings.TrimSuffix(testCompleted, "\n"), "without response.completed"},
		{"bad event JSON", testDelta + "data: invalid\n\n" + testCompleted, "invalid OpenAI stream event"},
		{"incomplete", testDelta + "data: {\"type\":\"response.incomplete\"}\n\n" + testCompleted, "did not complete"},
		{"canceled completion", strings.Replace(testCompleted, `"completed"`, `"cancelled"`, 1), "invalid OpenAI completion"},
		{"missing response", "data: {\"type\":\"response.completed\"}\n\n", "invalid OpenAI completion"},
		{"refusal", "data: {\"type\":\"response.refusal.delta\"}\n\n" + testCompleted, "declined"},
		{"quota", "data: {\"type\":\"error\",\"code\":\"insufficient_quota\"}\n\n" + testCompleted, "plan usage unavailable"},
		{"oversized line", testDelta + "data: " + strings.Repeat("x", 256<<10) + "\n\n" + testCompleted, "event exceeds"},
		{"oversized multiline event", testDelta + strings.Repeat("data: "+strings.Repeat(" ", 128<<10)+"\n", 3) + "\n" + testCompleted, "event exceeds"},
		{"oversized stream", strings.Repeat(": "+strings.Repeat("x", maxStreamEvent/2)+"\n\n", 17) + testCompleted, "stream exceeds"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			result, err := readOpenAIResponse(strings.NewReader(tc.stream))
			if err == nil || !strings.Contains(err.Error(), tc.reason) || result.Text != "" {
				t.Fatalf("expected incomplete stream (%s), got %v", tc.reason, err)
			}
		})
	}
}

func TestResponsesFailureIsNotRetried(t *testing.T) {
	for _, tc := range []struct {
		name      string
		roundTrip openAITestTransport
		reason    string
	}{
		{"quota", func(*http.Request) (*http.Response, error) {
			return &http.Response{StatusCode: http.StatusTooManyRequests, Body: io.NopCloser(strings.NewReader("provider body"))}, nil
		}, "usage limit"},
		{"timeout", func(*http.Request) (*http.Response, error) {
			return nil, context.DeadlineExceeded
		}, "timed out"},
		{"network failure", func(*http.Request) (*http.Response, error) {
			return nil, errors.New("sensitive provider error")
		}, "request failed"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			newOpenAISessionFixture(t)
			calls := 0
			openAIHTTP.Transport = openAITestTransport(func(r *http.Request) (*http.Response, error) {
				calls++
				return tc.roundTrip(r)
			})
			result, err := requestOpenAIResponse(t.Context(), "fixture-token", "fixture-model", "instructions", "evidence")
			if calls != 1 || err == nil || !strings.Contains(err.Error(), tc.reason) ||
				strings.Contains(err.Error(), "sensitive") || result.Text != "" {
				t.Fatalf("expected one failed request (%s), got %d calls, %v", tc.reason, calls, err)
			}
		})
	}
}

func TestInvalidOpenAIHostIDNamesFile(t *testing.T) {
	newOpenAISessionFixture(t)
	dir, err := os.UserConfigDir()
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "mctl", "openai-host.json")
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		t.Fatal(err)
	}
	for _, data := range []string{`"wrong-prefix"`, `{"unexpected":`} {
		if err := os.WriteFile(path, []byte(data), 0o600); err != nil {
			t.Fatal(err)
		}
		if _, _, err := openAIState(); err == nil || !strings.Contains(err.Error(), "invalid OpenAI host ID") || !strings.Contains(err.Error(), path) {
			t.Fatalf("expected path to invalid host ID, got %v", err)
		}
	}
}
