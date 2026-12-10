package auth

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"strings"
	"time"

	"github.com/mctlhq/mctl-gitops/cli/mctl/internal/review"
)

const (
	responsesDeadline = 300 * time.Second
	maxStreamEvent    = 256 << 10
	maxStreamBytes    = 2 << 20
)

type responsesRequest struct {
	Model        string             `json:"model"`
	Store        bool               `json:"store"`
	Stream       bool               `json:"stream"`
	Instructions string             `json:"instructions,omitempty"`
	Input        []responsesMessage `json:"input"`
}

type responsesMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

func OpenAIReview(ctx context.Context, target review.Target) review.Report {
	return openAIReview(ctx, target, review.Run)
}

func openAIReview(ctx context.Context, target review.Target, run func(context.Context, review.Target, review.Completer) review.Report) review.Report {
	session, err := usableOpenAISession(ctx)
	if err != nil {
		return target.Unobservable(err.Error())
	}
	if session.Access == "" {
		return target.Unobservable("saved OpenAI access token is missing; run mctl auth openai logout, then mctl auth openai login")
	}
	return run(ctx, target, func(ctx context.Context, model, instructions, evidence string) (review.Completion, error) {
		result, err := requestOpenAIResponse(ctx, session.Access, model, instructions, evidence)
		// Avoid rendering the credential even if the provider echoes it in output.
		result.Text = strings.ReplaceAll(result.Text, session.Access, "[redacted]")
		result.Model = strings.ReplaceAll(result.Model, session.Access, "[redacted]")
		return result, err
	})
}

func requestOpenAIResponse(ctx context.Context, token, model, instructions, input string) (review.Completion, error) {
	ctx, cancel := context.WithTimeout(ctx, responsesDeadline)
	defer cancel()
	body, err := json.Marshal(responsesRequest{
		Model: model, Store: false, Stream: true, Instructions: instructions,
		Input: []responsesMessage{{Role: "user", Content: input}},
	})
	if err != nil {
		return review.Completion{}, errors.New("could not encode OpenAI request")
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, openAIResource+"/responses", strings.NewReader(string(body)))
	if err != nil {
		return review.Completion{}, errors.New("could not construct OpenAI request")
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "text/event-stream")
	// The request is intentionally not replayable.
	req.GetBody = nil
	resp, err := openAIHTTP.Do(req)
	if err != nil {
		return review.Completion{}, responsesError(ctx, err, "OpenAI inference request failed")
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return review.Completion{}, openAIStatusError(resp.StatusCode)
	}
	result, err := readOpenAIResponse(resp.Body)
	if err != nil {
		return review.Completion{}, responsesError(ctx, err, err.Error())
	}
	return result, nil
}

func responsesError(ctx context.Context, err error, message string) error {
	var netErr net.Error
	switch {
	case ctx.Err() == context.DeadlineExceeded || errors.Is(err, context.DeadlineExceeded) || (errors.As(err, &netErr) && netErr.Timeout()):
		return errors.New("OpenAI inference timed out")
	case ctx.Err() == context.Canceled:
		return errors.New("OpenAI inference canceled")
	default:
		return errors.New(message)
	}
}

func smokeOpenAI(ctx context.Context, token, model string) (string, error) {
	result, err := requestOpenAIResponse(ctx, token, model, "", "Reply with exactly: OAuth works")
	return checkOpenAISmoke(result, err)
}

func checkOpenAISmoke(result review.Completion, err error) (string, error) {
	if err != nil {
		return "", err
	}
	if strings.TrimSpace(result.Text) != "OAuth works" {
		return "", errors.New("unexpected OpenAI smoke output")
	}
	return result.Model, nil
}

type responsesEvent struct {
	Type     string
	Delta    *string
	Code     string
	Response *struct {
		Model  string
		Status string
		Usage  review.Usage
		Error  *struct{ Code string }
	}
}

func readOpenAIResponse(body io.Reader) (review.Completion, error) {
	limited := &io.LimitedReader{R: body, N: maxStreamBytes + 1}
	scan := bufio.NewScanner(limited)
	scan.Buffer(make([]byte, 4096), maxStreamEvent)
	var output, data strings.Builder
	for scan.Scan() {
		line := scan.Text()
		if value, ok := strings.CutPrefix(line, "data:"); ok || line == "data" {
			value = strings.TrimPrefix(value, " ")
			if data.Len()+len(value)+1 > maxStreamEvent {
				return review.Completion{}, errors.New("OpenAI stream event exceeds 256 KiB")
			}
			data.WriteString(value)
			data.WriteByte('\n')
		}
		if line != "" || data.Len() == 0 {
			continue
		}
		var event responsesEvent
		if json.Unmarshal([]byte(data.String()), &event) != nil || event.Type == "" {
			return review.Completion{}, errors.New("invalid OpenAI stream event")
		}
		data.Reset()
		switch event.Type {
		case "response.output_text.delta":
			if event.Delta == nil || output.Len()+len(*event.Delta) > maxStreamEvent {
				return review.Completion{}, errors.New("invalid or oversized OpenAI output text")
			}
			output.WriteString(*event.Delta)
		case "response.completed":
			if limited.N == 0 {
				return review.Completion{}, errors.New("OpenAI stream exceeds 2 MiB")
			}
			if event.Response == nil || event.Response.Error != nil ||
				(event.Response.Status != "" && event.Response.Status != "completed") {
				return review.Completion{}, errors.New("invalid OpenAI completion event")
			}
			return review.Completion{Text: output.String(), Model: event.Response.Model, Usage: event.Response.Usage}, nil
		case "response.failed", "response.incomplete", "error":
			code := event.Code
			if event.Response != nil && event.Response.Error != nil {
				code = event.Response.Error.Code
			}
			if strings.HasPrefix(code, "subscription_sharing_usage_") || code == "insufficient_quota" || code == "rate_limit_exceeded" {
				return review.Completion{}, errors.New("ChatGPT plan usage unavailable; see https://chatgpt.com/settings/usage")
			}
			return review.Completion{}, errors.New("OpenAI inference did not complete")
		case "response.refusal.delta", "response.refusal.done":
			return review.Completion{}, errors.New("OpenAI declined the request")
		}
	}
	if limited.N == 0 {
		return review.Completion{}, errors.New("OpenAI stream exceeds 2 MiB")
	}
	if errors.Is(scan.Err(), bufio.ErrTooLong) {
		return review.Completion{}, errors.New("OpenAI stream event exceeds 256 KiB")
	}
	if err := scan.Err(); err != nil {
		return review.Completion{}, responsesError(context.Background(), err, "could not read complete OpenAI stream")
	}
	return review.Completion{}, errors.New("OpenAI stream ended without response.completed")
}
