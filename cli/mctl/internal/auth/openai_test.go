package auth

import (
	"context"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"testing"
	"time"
)

func TestOpenAICallback(t *testing.T) {
	for _, tc := range []struct {
		name, client, issued string
		wantErr              bool
	}{
		{"register", openAIDynamicClient, "oaiapp_test", false},
		{"missing registration", openAIDynamicClient, "", true},
		{"placeholder", openAIDynamicClient, openAIDynamicClient, true},
		{"returning", "oaiapp_test", "", false},
		{"different registration", "oaiapp_test", "oaiapp_other", true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			listener, err := net.Listen("tcp", "127.0.0.1:0")
			if err != nil {
				t.Fatal(err)
			}
			defer listener.Close()
			ctx, cancel := context.WithTimeout(t.Context(), time.Second)
			defer cancel()
			target := "http://" + listener.Addr().String() + openAICallback
			result, err := awaitOpenAICallback(ctx, listener, "expected", tc.client, func() error {
				r, err := http.Get(target + "?state=incorrect&code=discard")
				if err != nil {
					return err
				}
				r.Body.Close()
				if r.StatusCode != 400 {
					return errors.New("accepted an unrelated callback")
				}
				q := url.Values{"state": {"expected"}, "code": {"code"}, "client_id": {tc.issued}}
				r, err = http.Get(target + "?" + q.Encode())
				if err == nil {
					r.Body.Close()
				}
				return err
			})
			if (err != nil) != tc.wantErr {
				t.Fatalf("unexpected result: %v", err)
			}
			if !tc.wantErr && (result.code != "code" || result.client != "oaiapp_test") {
				t.Fatal("wrong callback values")
			}
		})
	}
}

type openAITestTransport func(*http.Request) (*http.Response, error)

func (f openAITestTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestOpenAIExchange(t *testing.T) {
	old := openAIHTTP
	t.Cleanup(func() { openAIHTTP = old })
	for _, scope := range []string{"openid", openAIScopes} {
		openAIHTTP = &http.Client{Transport: openAITestTransport(func(r *http.Request) (*http.Response, error) {
			if err := r.ParseForm(); err != nil {
				t.Fatal(err)
			}
			if r.PostForm.Get("scope") != "" || r.PostForm.Get("client_id") != "oaiapp_test" ||
				r.PostForm.Get("resource") != openAIResource || r.PostForm.Get("refresh_token") != "old" {
				t.Fatal("wrong refresh request")
			}
			return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(
				`{"access_token":"new-access","refresh_token":"new-refresh","expires_in":3600,"scope":"` + scope + `"}`))}, nil
		})}
		session, err := openAIExchange(t.Context(), "oaiapp_test", url.Values{
			"grant_type": {"refresh_token"}, "refresh_token": {"old"},
		}, openAIScopes)
		if scope == "openid" {
			if err == nil {
				t.Fatal("missing inference permission accepted")
			}
		} else if err != nil || session.Refresh != "new-refresh" || !session.Expiry.After(time.Now()) {
			t.Fatalf("expected a usable replacement, got %v", err)
		}
	}
}

func TestOpenAISmokeStream(t *testing.T) {
	delta := "data: {\"type\":\"response.output_text.delta\",\"delta\":\"OAuth works\"}\n\n"
	done := "event: response.completed\ndata: {\"type\":\"response.completed\",\ndata: \"response\":{\"model\":\"observed\"}}\n\n"
	model, err := checkOpenAISmoke(readOpenAIResponse(strings.NewReader(delta + done)))
	if err != nil || model != "observed" {
		t.Fatalf("expected completed model, got %q, %v", model, err)
	}
	for _, stream := range []string{
		delta, done, delta + "data: invalid\n\n",
		delta + "data: {\"type\":\"response.incomplete\"}\n\n",
		delta + "data: {\"type\":\"response.failed\",\"response\":{\"error\":{\"code\":\"subscription_sharing_usage_limit_exceeded\"}}}\n\n",
	} {
		if _, err := checkOpenAISmoke(readOpenAIResponse(strings.NewReader(stream))); err == nil {
			t.Fatal("accepted invalid or incomplete stream")
		}
	}
}
