package auth

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"github.com/coreos/go-oidc/v3/oidc"
	"golang.org/x/oauth2"
)

const (
	openAIIssuer        = "https://auth.openai.com"
	openAIResource      = "https://api.openai.com/v1"
	openAIDynamicClient = "dynamic_agent_client"
	openAIScopes        = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
	openAICallback      = "/auth/callback"
)

var openAIHTTP = &http.Client{
	Timeout:       300 * time.Second,
	CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	Transport:     &http.Transport{ForceAttemptHTTP2: true},
}

type openAISession struct {
	ClientID string
	Subject  string
	Access   string `json:"access_token"`
	Refresh  string `json:"refresh_token"`
	ID       string `json:"id_token"`
	Scope    string `json:"scope"`
	Seconds  int    `json:"expires_in"`
	Earliest int64  `json:"earliest_refresh_at"`
	Expiry   time.Time
}

type OpenAIModel struct {
	Slug       string `json:"slug"`
	Name       string `json:"display_name"`
	Visibility string `json:"visibility"`
}

func openAIState() (string, func(), error) {
	dir, err := os.UserConfigDir()
	if err != nil {
		return "", nil, err
	}
	path := filepath.Join(dir, "mctl", "openai-host.json")
	unlock, err := lockTokenFile(path)
	if err != nil {
		return "", nil, err
	}
	var host string
	data, err := os.ReadFile(path)
	switch {
	case err == nil:
		err = json.Unmarshal(data, &host)
		if err == nil && !strings.HasPrefix(host, "urn:uuid:") {
			err = errors.New("invalid OpenAI host ID")
		}
	case errors.Is(err, os.ErrNotExist):
		host = "urn:uuid:" + newOpenAIUUID()
		err = writeOwnerOnly(path, host)
	}
	if err != nil {
		unlock()
		return "", nil, err
	}
	return host, unlock, nil
}

func openAIJSON(ctx context.Context, method, endpoint, token, contentType string, body io.Reader, dst any) error {
	req, err := http.NewRequestWithContext(ctx, method, endpoint, body)
	if err != nil {
		return errors.New("could not construct OpenAI request")
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	res, err := openAIHTTP.Do(req)
	if err != nil {
		return errors.New("OpenAI request failed or timed out")
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return openAIStatusError(res.StatusCode)
	}
	if dst == nil {
		return nil
	}
	if err := json.NewDecoder(io.LimitReader(res.Body, 1<<20)).Decode(dst); err != nil {
		return errors.New("invalid OpenAI response")
	}
	return nil
}

func openAIStatusError(status int) error {
	if status == http.StatusTooManyRequests {
		return errors.New("OpenAI rate or usage limit reached; see https://chatgpt.com/settings/usage")
	}
	return fmt.Errorf("OpenAI returned HTTP %d", status)
}

func openAIExchange(ctx context.Context, client string, form url.Values, previousScope string) (openAISession, error) {
	form.Set("client_id", client)
	form.Set("resource", openAIResource)
	session := openAISession{ClientID: client}
	response := struct {
		*openAISession
		Scope json.RawMessage `json:"scope"`
	}{openAISession: &session}
	err := openAIJSON(ctx, http.MethodPost, openAIIssuer+"/api/accounts/oauth/token", "", "application/x-www-form-urlencoded", strings.NewReader(form.Encode()), &response)
	session.ClientID = client
	if err != nil {
		return session, err
	}
	// RFC 6749 permits omitting scope when the refreshed grant is unchanged.
	// An explicit scope always supersedes the saved grant, even if narrower.
	if response.Scope == nil && form.Get("grant_type") == "refresh_token" {
		session.Scope = previousScope
	} else if response.Scope != nil {
		if err := json.Unmarshal(response.Scope, &session.Scope); err != nil {
			return session, errors.New("invalid OpenAI grant scope")
		}
	}
	scopes := strings.Fields(session.Scope)
	for _, required := range []string{"offline_access", "resource.invoke", "chatgpt.tokens.use.direct"} {
		if !slices.Contains(scopes, required) {
			return session, errors.New("OpenAI did not grant renewable ChatGPT plan usage")
		}
	}
	if session.Access == "" || session.Refresh == "" || session.Seconds <= 0 || session.Seconds > 86400 {
		return session, errors.New("incomplete OpenAI credentials")
	}
	session.Expiry = time.Now().Add(time.Duration(session.Seconds) * time.Second)
	return session, nil
}

func openAIAuthorize(ctx context.Context, out io.Writer, host string, previous openAISession) (openAISession, error) {
	ctx, cancel := context.WithTimeout(ctx, 2*time.Minute)
	defer cancel()
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return openAISession{}, err
	}
	defer ln.Close()
	state, err := randomToken()
	if err != nil {
		return openAISession{}, err
	}
	nonce, err := randomToken()
	if err != nil {
		return openAISession{}, err
	}
	verifier, err := randomToken()
	if err != nil {
		return openAISession{}, err
	}
	redirect := "http://" + ln.Addr().String() + openAICallback
	client := previous.ClientID
	query := url.Values{
		"response_type": {"code"}, "redirect_uri": {redirect}, "scope": {openAIScopes},
		"resource": {openAIResource}, "state": {state}, "nonce": {nonce}, "ext_agent_host_id": {host},
		"code_challenge_method": {"S256"}, "code_challenge": {oauth2.S256ChallengeFromVerifier(verifier)},
	}
	if client == "" {
		client = openAIDynamicClient
		query.Set("agent_name_hint", "mctl")
	}
	query.Set("client_id", client)
	callback, err := awaitOpenAICallback(ctx, ln, state, client, func() error {
		fmt.Fprintln(out, "Continue with ChatGPT in your browser. Select Personal and check plan usage settings at https://chatgpt.com/settings/usage.")
		return launchBrowser(openAIIssuer + "/api/accounts/authorize?" + query.Encode())
	})
	if err != nil {
		return openAISession{}, err
	}
	session, err := openAIExchange(ctx, callback.client, url.Values{
		"grant_type": {"authorization_code"}, "code": {callback.code},
		"code_verifier": {verifier}, "redirect_uri": {redirect},
	}, "")
	if err != nil {
		return session, err
	}
	verifierCtx := oidc.ClientContext(ctx, openAIHTTP)
	provider, err := oidc.NewProvider(verifierCtx, openAIIssuer)
	if err != nil {
		return session, errors.New("OpenAI OpenID discovery failed")
	}
	id, err := provider.Verifier(&oidc.Config{ClientID: callback.client}).Verify(verifierCtx, session.ID)
	if err != nil || id.Nonce != nonce || id.Subject == "" {
		return session, errors.New("OpenAI ID token verification failed")
	}
	if previous.Subject != "" && id.Subject != previous.Subject {
		return session, errors.New("OpenAI returned a different account")
	}
	session.Subject = id.Subject
	return session, nil
}

type openAICallbackResult struct {
	code, client string
	err          error
}

func awaitOpenAICallback(ctx context.Context, ln net.Listener, state, client string, launch func() error) (openAICallbackResult, error) {
	results := make(chan openAICallbackResult, 1)
	mux := http.NewServeMux()
	mux.HandleFunc("GET "+openAICallback, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		q := r.URL.Query()
		parsed := callbackResult(q.Get("state"), state, q.Get("code"), q.Get("error"), "")
		if parsed.foreign {
			http.Error(w, "Unknown sign-in", http.StatusBadRequest)
			return
		}
		result := openAICallbackResult{code: parsed.code, client: client}
		issued := q.Get("client_id")
		switch {
		case parsed.err != nil:
			result.err = errors.New("OpenAI authorization did not complete")
		case client == openAIDynamicClient && (issued == "" || issued == openAIDynamicClient || len(issued) > 256 || strings.ContainsAny(issued, " \t\n\r")):
			result.err = errors.New("OpenAI did not issue a registration")
		case client == openAIDynamicClient:
			result.client = issued
		case issued != "" && issued != client:
			result.err = errors.New("OpenAI returned a different registration")
		}
		select {
		case results <- result:
		default:
		}
		fmt.Fprintln(w, "Return to mctl to see the sign-in result.")
	})
	srv := &http.Server{Handler: mux, ReadHeaderTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second}
	go srv.Serve(ln)
	defer func() {
		shutdownCtx, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		if err := srv.Shutdown(shutdownCtx); err != nil {
			_ = srv.Close()
		}
	}()
	if err := launch(); err != nil {
		return openAICallbackResult{}, errors.New("could not open the browser")
	}
	select {
	case result := <-results:
		return result, result.err
	case <-ctx.Done():
		return openAICallbackResult{}, ctx.Err()
	}
}

func listOpenAIModels(ctx context.Context, token string) ([]OpenAIModel, error) {
	var catalog struct {
		Models []OpenAIModel `json:"models"`
	}
	err := openAIJSON(ctx, http.MethodGet, openAIResource+"/models", token, "", nil, &catalog)
	if err != nil {
		return nil, err
	}
	if catalog.Models == nil {
		return nil, errors.New("OpenAI model catalog is missing")
	}
	var visible []OpenAIModel
	for _, model := range catalog.Models {
		if model.Visibility == "list" && model.Slug != "" {
			visible = append(visible, model)
		}
	}
	return visible, nil
}

func smokeOpenAI(ctx context.Context, token, model string) (string, error) {
	body, err := json.Marshal(map[string]any{
		"model": model, "store": false, "stream": true,
		"input": []map[string]string{{"role": "user", "content": "Reply with exactly: OAuth works"}},
	})
	if err != nil {
		return "", err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, openAIResource+"/responses", strings.NewReader(string(body)))
	if err != nil {
		return "", err
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	resp, err := openAIHTTP.Do(req)
	if err != nil {
		return "", errors.New("OpenAI inference failed or timed out")
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return "", openAIStatusError(resp.StatusCode)
	}
	return readOpenAISmoke(resp.Body)
}

func readOpenAISmoke(body io.Reader) (string, error) {
	scan := bufio.NewScanner(io.LimitReader(body, 2<<20))
	scan.Buffer(make([]byte, 4096), 256<<10)
	var output strings.Builder
	var eventData []string
	for scan.Scan() {
		line := scan.Text()
		if strings.HasPrefix(line, "data:") {
			eventData = append(eventData, strings.TrimPrefix(strings.TrimPrefix(line, "data:"), " "))
		}
		if line != "" || len(eventData) == 0 {
			continue
		}
		var event struct {
			Type     string
			Delta    string
			Response struct {
				Model string
				Error struct{ Code string }
			}
		}
		if err := json.Unmarshal([]byte(strings.Join(eventData, "\n")), &event); err != nil {
			return "", errors.New("invalid OpenAI stream event")
		}
		eventData = nil
		switch event.Type {
		case "response.output_text.delta":
			output.WriteString(event.Delta)
		case "response.completed":
			if strings.TrimSpace(output.String()) != "OAuth works" {
				return "", errors.New("unexpected OpenAI smoke output")
			}
			return event.Response.Model, nil
		case "response.failed", "response.incomplete", "error":
			if strings.HasPrefix(event.Response.Error.Code, "subscription_sharing_usage_") {
				return "", errors.New("ChatGPT plan usage unavailable; see https://chatgpt.com/settings/usage")
			}
			return "", errors.New("OpenAI inference did not complete")
		}
	}
	return "", errors.New("OpenAI stream ended without response.completed")
}
