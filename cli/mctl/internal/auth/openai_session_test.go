package auth

import (
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"
)

type openAISessionFixture struct {
	mu                  sync.Mutex
	item                []byte
	writeErr            error
	replacementWriteErr error
	tokenBody           string
	tokenErr            error
	tokenDelay          time.Duration
	revokeStatus        int
	refreshes           int
	revoked             []string
}

func newOpenAISessionFixture(t *testing.T) *openAISessionFixture {
	t.Helper()
	dir := t.TempDir()
	t.Setenv("HOME", dir)
	t.Setenv("XDG_CONFIG_HOME", dir)
	t.Setenv("APPDATA", dir)

	originalRead, originalWrite, originalHTTP := readOpenAISessionItem, writeOpenAISessionItem, openAIHTTP
	t.Cleanup(func() {
		readOpenAISessionItem, writeOpenAISessionItem, openAIHTTP = originalRead, originalWrite, originalHTTP
	})
	item, err := json.Marshal(openAISession{
		ClientID: "oaiapp_test", Subject: "test-subject", ID: "old-id",
		Access: "old-access", Refresh: "old-refresh", Scope: openAIScopes,
		Expiry: time.Now().Add(-time.Minute),
	})
	if err != nil {
		t.Fatal(err)
	}
	f := &openAISessionFixture{item: item, revokeStatus: http.StatusOK, tokenBody: `{"access_token":"new-access","refresh_token":"new-refresh","expires_in":3600}`}
	readOpenAISessionItem = func() ([]byte, error) {
		f.mu.Lock()
		defer f.mu.Unlock()
		return slices.Clone(f.item), nil
	}
	writeOpenAISessionItem = func(item []byte) error {
		f.mu.Lock()
		defer f.mu.Unlock()
		if f.writeErr != nil {
			return f.writeErr
		}
		if f.refreshes > 0 && f.replacementWriteErr != nil {
			return f.replacementWriteErr
		}
		f.item = slices.Clone(item)
		return nil
	}
	openAIHTTP = &http.Client{Transport: openAITestTransport(f.roundTrip)}
	return f
}

func (f *openAISessionFixture) roundTrip(r *http.Request) (*http.Response, error) {
	if r.URL.Path == "/api/accounts/oauth/token" {
		time.Sleep(f.tokenDelay)
	}
	f.mu.Lock()
	defer f.mu.Unlock()
	status, body := http.StatusOK, ""
	switch r.Method + " " + r.URL.String() {
	case "POST " + openAIIssuer + "/api/accounts/oauth/token":
		if err := r.ParseForm(); err != nil {
			return nil, err
		}
		if r.Form.Get("client_id") != "oaiapp_test" || r.Form.Get("refresh_token") != "old-refresh" ||
			r.Form.Get("grant_type") != "refresh_token" || r.Form.Has("scope") {
			return nil, errors.New("unexpected token request")
		}
		f.refreshes++
		if f.tokenErr != nil {
			return nil, f.tokenErr
		}
		body = f.tokenBody
	case "GET " + openAIIssuer + "/.well-known/openid-configuration":
		body = `{"revocation_endpoint":"https://auth.openai.com/api/accounts/oauth/revoke"}`
	case "POST " + openAIIssuer + "/api/accounts/oauth/revoke":
		if err := r.ParseForm(); err != nil {
			return nil, err
		}
		if r.Form.Get("client_id") != "oaiapp_test" || r.Form.Get("token_type_hint") != "refresh_token" {
			return nil, errors.New("unexpected revocation request")
		}
		f.revoked = append(f.revoked, r.Form.Get("token"))
		status = f.revokeStatus
	default:
		return nil, errors.New("unexpected provider request")
	}
	return &http.Response{StatusCode: status, Body: io.NopCloser(strings.NewReader(body))}, nil
}

func assertRotatedSession(t *testing.T, session openAISession) {
	t.Helper()
	if session.Access != "new-access" || session.Refresh != "new-refresh" ||
		session.ClientID != "oaiapp_test" || session.Subject != "test-subject" ||
		session.ID != "old-id" || session.RefreshAttempted || session.Scope != openAIScopes || !session.Expiry.After(time.Now()) {
		t.Fatal("expected a complete rotated session with unchanged identity and scopes")
	}
}

func TestOpenAIRefreshOmittedScope(t *testing.T) {
	f := newOpenAISessionFixture(t)
	session, err := usableOpenAISession(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	assertRotatedSession(t, session)
	saved, err := loadOpenAISession()
	if err != nil {
		t.Fatal(err)
	}
	assertRotatedSession(t, saved)
	if len(f.revoked) != 0 {
		t.Fatal("a successful refresh must not be revoked")
	}
}

func TestOpenAIRefreshRejectsExplicitScopeReduction(t *testing.T) {
	for _, scope := range []string{`"openid"`, `""`, `null`} {
		t.Run(scope, func(t *testing.T) {
			f := newOpenAISessionFixture(t)
			f.tokenBody = strings.TrimSuffix(f.tokenBody, "}") + `,"scope":` + scope + "}"
			session, err := usableOpenAISession(t.Context())
			if err == nil || session.Access != "" || !slices.Equal(f.revoked, []string{"new-refresh"}) {
				t.Fatal("expected rejection and revocation for explicit scope reduction")
			}
		})
	}
}

func TestOpenAIConcurrentRefresh(t *testing.T) {
	f := newOpenAISessionFixture(t)
	// Hold the first request well past the lock poll interval (100ms), so a
	// caller that gets the lock too early is observed refreshing again.
	f.tokenDelay = 600 * time.Millisecond
	// Explicit scope isolates serialization from the omitted-scope rule.
	f.tokenBody = strings.TrimSuffix(f.tokenBody, "}") + `,"scope":"` + openAIScopes + `"}`
	const count = 8
	start := make(chan struct{})
	results := make(chan error, count)
	for range count {
		go func() {
			<-start
			session, err := usableOpenAISession(t.Context())
			if err == nil && session.Refresh != "new-refresh" {
				err = errors.New("caller did not receive the saved replacement")
			}
			results <- err
		}()
	}
	close(start)
	for range count {
		if err := <-results; err != nil {
			t.Error(err)
		}
	}
	if f.refreshes != 1 || len(f.revoked) != 0 {
		t.Fatalf("expected exactly one successful refresh, got %d refreshes and %d revocations", f.refreshes, len(f.revoked))
	}
}

func TestOpenAIRefreshFailureRecovery(t *testing.T) {
	for _, failure := range []string{"Keychain write", "lost response"} {
		t.Run(failure, func(t *testing.T) {
			f := newOpenAISessionFixture(t)
			f.tokenBody = strings.TrimSuffix(f.tokenBody, "}") + `,"scope":"` + openAIScopes + `"}`
			var wantRevoked []string
			if failure == "Keychain write" {
				f.replacementWriteErr = errors.New("test replacement write error")
				wantRevoked = []string{"new-refresh"}
			} else {
				f.tokenErr = errors.New("test lost response")
			}
			session, err := usableOpenAISession(t.Context())
			if err == nil || session.Access != "" ||
				!strings.Contains(err.Error(), "mctl auth openai logout") ||
				!strings.Contains(err.Error(), "mctl auth openai login") {
				t.Fatalf("expected a failure with actionable recovery, got %v", err)
			}
			if f.refreshes != 1 || !slices.Equal(f.revoked, wantRevoked) {
				t.Fatal("unexpected refresh replay or cleanup")
			}
			f.replacementWriteErr = nil
			assertRefreshFenced(t, f, 1)
			if err := OpenAILogout(false); err != nil {
				t.Fatal(err)
			}
			saved, err := loadOpenAISession()
			if err != nil || saved.Refresh != "" || saved.Access != "" || saved.ClientID != "oaiapp_test" {
				t.Fatal("logout did not clear stale credentials for reauthorization")
			}
		})
	}
}

func assertRefreshFenced(t *testing.T, f *openAISessionFixture, wantRequests int) {
	t.Helper()
	// Each invocation reads its credential anew, just like another CLI process.
	if _, err := OpenAIStatus(); !errors.Is(err, errOpenAIRefreshAttempted) {
		t.Fatalf("expected status to require sign-in after an attempted refresh, got %v", err)
	}
	if _, err := usableOpenAISession(t.Context()); !errors.Is(err, errOpenAIRefreshAttempted) {
		t.Fatalf("expected next invocation to refuse the attempted refresh, got %v", err)
	}
	if f.refreshes != wantRequests {
		t.Fatalf("got %d refresh requests, want %d", f.refreshes, wantRequests)
	}
}

func TestOpenAIRefreshAttemptWriteFailureStopsRequest(t *testing.T) {
	f := newOpenAISessionFixture(t)
	f.writeErr = errors.New("test attempt write error")
	if _, err := usableOpenAISession(t.Context()); !errors.Is(err, f.writeErr) || f.refreshes != 0 {
		t.Fatalf("expected failed attempt write to stop the request, got %v and %d requests", err, f.refreshes)
	}
	f.writeErr = nil
	session, err := usableOpenAISession(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	assertRotatedSession(t, session)
}

func TestOpenAIRefreshAttemptSurvivesInterruption(t *testing.T) {
	f := newOpenAISessionFixture(t)
	provider := openAIHTTP.Transport
	openAIHTTP.Transport = openAITestTransport(func(r *http.Request) (*http.Response, error) {
		saved, err := loadOpenAISession()
		if err != nil || !saved.RefreshAttempted {
			t.Fatal("refresh attempt must be recorded before sending credentials")
		}
		// Interrupt immediately before transmission, bypassing all recovery in
		// usableOpenAISession. No network outcome is available on restart.
		panic("test interruption")
	})
	func() {
		defer func() {
			if recover() != "test interruption" {
				t.Fatal("expected process interruption at the refresh request")
			}
		}()
		_, _ = usableOpenAISession(t.Context())
	}()
	openAIHTTP.Transport = provider
	assertRefreshFenced(t, f, 0)
}

func TestOpenAIRefreshRefusesUnchangedToken(t *testing.T) {
	f := newOpenAISessionFixture(t)
	f.tokenBody = strings.Replace(f.tokenBody, "new-refresh", "old-refresh", 1)
	if _, err := usableOpenAISession(t.Context()); !errors.Is(err, errOpenAIRefreshAttempted) {
		t.Fatalf("expected the unchanged token to remain fenced, got %v", err)
	}
	assertRefreshFenced(t, f, 1)
}

func TestOpenAILogoutAndForgetClient(t *testing.T) {
	for _, tc := range []struct {
		name              string
		forgetImmediately bool
	}{{"after logout", false}, {"while signed in", true}} {
		t.Run(tc.name, func(t *testing.T) {
			f := newOpenAISessionFixture(t)
			if err := OpenAILogout(tc.forgetImmediately); err != nil {
				t.Fatal(err)
			}
			if !slices.Equal(f.revoked, []string{"old-refresh"}) {
				t.Fatal("logout did not revoke the saved refresh token")
			}
			after, err := loadOpenAISession()
			if err != nil || after.Refresh != "" || after.Access != "" || after.ID != "" {
				t.Fatal("logout did not clear local credentials")
			}
			if !tc.forgetImmediately {
				if after.ClientID != "oaiapp_test" || after.Subject != "test-subject" {
					t.Fatal("ordinary logout lost registration")
				}
				if err := OpenAILogout(true); err != nil {
					t.Fatal(err)
				}
				after, err = loadOpenAISession()
			}
			if err != nil || after.ClientID != "" || after.Subject != "" || len(f.revoked) != 1 {
				t.Fatal("forget-client did not clear registration without a duplicate revocation")
			}
		})
	}
}

func TestOpenAILogoutUnconfirmedRevocation(t *testing.T) {
	f := newOpenAISessionFixture(t)
	f.revokeStatus = http.StatusServiceUnavailable
	err := OpenAILogout(true)
	if err == nil || !strings.Contains(err.Error(), "remote revocation could not be confirmed") ||
		!slices.Equal(f.revoked, []string{"old-refresh"}) {
		t.Fatalf("expected an explicit unconfirmed revocation, got %v", err)
	}
	after, err := loadOpenAISession()
	if err != nil || after != (openAISession{}) {
		t.Fatal("failed revocation left local credentials or registration")
	}
}
