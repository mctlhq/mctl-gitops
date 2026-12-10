package auth

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

const (
	testAccess  = "ACCESS"
	testRefresh = "REFRESH-SECRET-VALUE"
)

// fakeConnectAS is a local authorization server shaped like the mctl API's:
// discovery, registration of a loopback client, authorize (PKCE S256 and the
// resource required), token and revocation. It records what it was asked.
type fakeConnectAS struct {
	t   *testing.T
	srv *httptest.Server

	mu          sync.Mutex
	resource    string // the one resource it admits
	authQueries []url.Values
	tokenForms  []url.Values
	regBodies   []map[string]any
	revoked     []string
	challenge   map[string]string // code -> challenge
	redirect    map[string]string // code -> redirect_uri
	n           int

	// knobs
	aud          any // access token aud; nil = the resource
	expiresIn    any // nil = 3600
	scope        string
	tokenType    string
	rawToken     func(w http.ResponseWriter) // replaces the token answer
	tokenHTTP    int
	noRefresh    bool
	revokeStatus int
}

func b64(v any) string {
	b, _ := json.Marshal(v)
	return base64.RawURLEncoding.EncodeToString(b)
}

func newFakeConnectAS(t *testing.T) *fakeConnectAS {
	t.Helper()
	f := &fakeConnectAS{t: t, resource: ConnectResource, challenge: map[string]string{}, redirect: map[string]string{}, scope: "mctl", tokenType: "Bearer"}
	mux := http.NewServeMux()
	mux.HandleFunc("/.well-known/oauth-authorization-server", func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{
			"issuer": f.srv.URL, "authorization_endpoint": f.srv.URL + "/oauth/authorize",
			"token_endpoint": f.srv.URL + "/oauth/token", "registration_endpoint": f.srv.URL + "/oauth/register",
			"revocation_endpoint": f.srv.URL + "/oauth/revoke", "code_challenge_methods_supported": []string{"S256"},
		})
	})
	mux.HandleFunc("/oauth/register", func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		f.mu.Lock()
		f.regBodies = append(f.regBodies, body)
		f.mu.Unlock()
		w.WriteHeader(http.StatusCreated)
		_ = json.NewEncoder(w).Encode(map[string]any{"client_id": "cid-1"})
	})
	mux.HandleFunc("/oauth/authorize", f.authorize)
	mux.HandleFunc("/oauth/token", f.token)
	mux.HandleFunc("/oauth/revoke", func(w http.ResponseWriter, r *http.Request) {
		_ = r.ParseForm()
		f.mu.Lock()
		f.revoked = append(f.revoked, r.Form.Get("token"))
		st := f.revokeStatus
		f.mu.Unlock()
		if st != 0 {
			w.WriteHeader(st)
		}
	})
	f.srv = httptest.NewServer(mux)
	t.Cleanup(f.srv.Close)
	t.Setenv("MCTL_API_URL", f.srv.URL)
	return f
}

func (f *fakeConnectAS) authorize(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	f.mu.Lock()
	defer f.mu.Unlock()
	f.authQueries = append(f.authQueries, q)
	if q.Get("response_type") != "code" || q.Get("code_challenge_method") != "S256" || q.Get("code_challenge") == "" ||
		q.Get("state") == "" || q["resource"] == nil || len(q["resource"]) != 1 || q.Get("resource") != f.resource {
		http.Error(w, "invalid", http.StatusBadRequest)
		return
	}
	f.n++
	code := fmt.Sprintf("code-%d", f.n)
	f.challenge[code] = q.Get("code_challenge")
	f.redirect[code] = q.Get("redirect_uri")
	u, _ := url.Parse(q.Get("redirect_uri"))
	uq := u.Query()
	uq.Set("code", code)
	uq.Set("state", q.Get("state"))
	u.RawQuery = uq.Encode()
	http.Redirect(w, r, u.String(), http.StatusFound)
}

func (f *fakeConnectAS) jwt(aud any, exp int64) string {
	return b64(map[string]any{"alg": "HS256"}) + "." + b64(map[string]any{"aud": aud, "exp": exp}) + ".sig"
}

func (f *fakeConnectAS) token(w http.ResponseWriter, r *http.Request) {
	_ = r.ParseForm()
	f.mu.Lock()
	defer f.mu.Unlock()
	f.tokenForms = append(f.tokenForms, r.Form)
	w.Header().Set("Content-Type", "application/json")
	if f.tokenHTTP != 0 {
		w.WriteHeader(f.tokenHTTP)
		_, _ = w.Write([]byte(`{"error":"invalid_grant","error_description":"leaks ` + testRefresh + `"}`))
		return
	}
	code := r.Form.Get("code")
	sum := sha256.Sum256([]byte(r.Form.Get("code_verifier")))
	if f.challenge[code] == "" || base64.RawURLEncoding.EncodeToString(sum[:]) != f.challenge[code] ||
		f.redirect[code] != r.Form.Get("redirect_uri") || r.Form.Get("resource") != f.resource {
		w.WriteHeader(http.StatusBadRequest)
		_, _ = w.Write([]byte(`{"error":"invalid_grant"}`))
		return
	}
	if f.rawToken != nil {
		f.rawToken(w)
		return
	}
	aud := f.aud
	if aud == nil {
		aud = f.resource
	}
	exp := time.Now().Add(time.Hour).Unix()
	resp := map[string]any{"access_token": f.jwt(aud, exp), "token_type": f.tokenType, "scope": f.scope}
	if f.expiresIn == nil {
		resp["expires_in"] = 3600
	} else if f.expiresIn != "omit" {
		resp["expires_in"] = f.expiresIn
	}
	if !f.noRefresh {
		resp["refresh_token"] = testRefresh
	}
	_ = json.NewEncoder(w).Encode(resp)
}

// browser follows the sign-in URL the way a browser would.
func cBrowser(t *testing.T) func(string) error {
	return func(u string) error {
		go func() {
			resp, err := http.Get(u)
			if err == nil {
				_, _ = io.Copy(io.Discard, resp.Body)
				resp.Body.Close() //nolint:errcheck
			}
		}()
		return nil
	}
}

func cLogin(t *testing.T, f *fakeConnectAS, mod func(*ConnectLoginOptions)) (ConnectLoginResult, string, error) {
	t.Helper()
	dir := t.TempDir()
	var prompt bytes.Buffer
	opts := ConnectLoginOptions{TokenFile: filepath.Join(dir, "tok"), Prompt: &prompt, Open: cBrowser(t), Timeout: 10 * time.Second}
	if mod != nil {
		mod(&opts)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	res, err := ConnectLogin(ctx, opts)
	return res, prompt.String(), err
}

func tokenFromFile(t *testing.T, p string) string {
	t.Helper()
	b, err := os.ReadFile(p)
	if err != nil {
		t.Fatal(err)
	}
	return strings.TrimSuffix(string(b), "\n")
}

func TestConnectLoginEndToEnd(t *testing.T) {
	f := newFakeConnectAS(t)
	res, prompt, err := cLogin(t, f, nil)
	if err != nil {
		t.Fatal(err)
	}
	// The file: 0600, one bare line, an access token for exactly Connect.
	info, err := os.Stat(res.Path)
	if err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("mode = %v err = %v, want 0600", info.Mode().Perm(), err)
	}
	tok := tokenFromFile(t, res.Path)
	aud, _, err := jwtClaims(tok)
	if err != nil || len(aud) != 1 || aud[0] != ConnectResource {
		t.Fatalf("aud = %v err = %v", aud, err)
	}
	b, _ := os.ReadFile(res.Path)
	if strings.Contains(string(b), testRefresh) || strings.Count(string(b), "\n") != 1 {
		t.Errorf("the file must hold one access token line and no refresh token: %q", b)
	}
	// Expiry is about an hour away.
	if d := time.Until(res.Expiry); d < 55*time.Minute || d > 61*time.Minute {
		t.Errorf("expiry in %v", d)
	}
	// PKCE S256, the resource, and no scope, at authorize and at the token endpoint.
	q := f.authQueries[0]
	if q.Get("code_challenge_method") != "S256" || q.Get("code_challenge") == "" {
		t.Errorf("PKCE S256 missing: %v", q)
	}
	if q["resource"][0] != ConnectResource || len(q["resource"]) != 1 {
		t.Errorf("resource = %v", q["resource"])
	}
	if _, ok := q["scope"]; ok {
		t.Errorf("authorize carried a scope: %v", q)
	}
	if got := f.tokenForms[0]["resource"]; len(got) != 1 || got[0] != ConnectResource {
		t.Errorf("token resource = %v", got)
	}
	if _, ok := f.tokenForms[0]["scope"]; ok {
		t.Errorf("token request carried a scope")
	}
	// The redirect is the loopback literal.
	ru, _ := url.Parse(q.Get("redirect_uri"))
	if ru.Hostname() != "127.0.0.1" {
		t.Errorf("redirect host %q", ru.Hostname())
	}
	// Registration asks for the authorization code grant only.
	if g := fmt.Sprint(f.regBodies[0]["grant_types"]); g != "[authorization_code]" {
		t.Errorf("grant_types = %s", g)
	}
	// The refresh token was revoked at the server and is nowhere else.
	if len(f.revoked) != 1 || f.revoked[0] != testRefresh {
		t.Errorf("revoked = %v", f.revoked)
	}
	// Nothing secret in the prompt.
	for _, s := range []string{tok, testRefresh, "code-1"} {
		if strings.Contains(prompt, s) {
			t.Errorf("prompt contains a secret: %q", prompt)
		}
	}
}

func TestConnectLoginRefusesBadTokenAnswers(t *testing.T) {
	jw := func(f *fakeConnectAS, aud any, exp int64) string { return f.jwt(aud, exp) }
	cases := map[string]func(f *fakeConnectAS){
		"http 500": func(f *fakeConnectAS) { f.tokenHTTP = 500 },
		"not json": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) { _, _ = w.Write([]byte("access_token=" + testRefresh)) }
		},
		"empty object": func(f *fakeConnectAS) { f.rawToken = func(w http.ResponseWriter) { _, _ = w.Write([]byte("{}")) } },
		"empty access token": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) {
				_, _ = w.Write([]byte(`{"access_token":"","token_type":"Bearer","expires_in":60}`))
			}
		},
		"missing expires_in": func(f *fakeConnectAS) { f.expiresIn = "omit" },
		"zero expires_in":    func(f *fakeConnectAS) { f.expiresIn = 0 },
		"lifetime over 24h":  func(f *fakeConnectAS) { f.expiresIn = 90000 },
		"lifetime overflow":  func(f *fakeConnectAS) { f.expiresIn = 1e300 },
		"token_type mac":     func(f *fakeConnectAS) { f.tokenType = "MAC" },
		"other scope":        func(f *fakeConnectAS) { f.scope = "mctl admin" },
		"default audience":   func(f *fakeConnectAS) { f.aud = "https://api.mctl.ai" },
		"mixed audience":     func(f *fakeConnectAS) { f.aud = []string{ConnectResource, "https://api.mctl.ai"} },
		"not a jwt": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) {
				_, _ = w.Write([]byte(`{"access_token":"opaque","token_type":"Bearer","expires_in":60}`))
			}
		},
		"jwt with whitespace in signature": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) {
				_ = json.NewEncoder(w).Encode(map[string]any{"access_token": f.jwt(ConnectResource, time.Now().Add(time.Hour).Unix()) + " x", "token_type": "Bearer", "expires_in": 60})
			}
		},
		"token with whitespace": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) {
				_ = json.NewEncoder(w).Encode(map[string]any{"access_token": "a b", "token_type": "Bearer", "expires_in": 60})
			}
		},
		"already expired jwt": func(f *fakeConnectAS) {
			f.rawToken = func(w http.ResponseWriter) {
				_ = json.NewEncoder(w).Encode(map[string]any{"access_token": jw(f, ConnectResource, time.Now().Add(-time.Hour).Unix()), "token_type": "Bearer", "expires_in": 60, "refresh_token": testRefresh})
			}
		},
	}
	for name, mod := range cases {
		t.Run(name, func(t *testing.T) {
			f := newFakeConnectAS(t)
			mod(f)
			var dir string
			_, prompt, err := cLogin(t, f, func(o *ConnectLoginOptions) { dir = filepath.Dir(o.TokenFile) })
			if err == nil {
				t.Fatal("expected an error")
			}
			if ents, _ := os.ReadDir(dir); len(ents) != 0 {
				t.Errorf("a file was left behind: %v", ents)
			}
			for _, s := range []string{testRefresh, "opaque", "access_token"} {
				if strings.Contains(err.Error(), s) || strings.Contains(prompt, s) {
					t.Errorf("secret %q in error %q or prompt %q", s, err, prompt)
				}
			}
		})
	}
}

func TestConnectLoginErrorsCarryNoToken(t *testing.T) {
	// A refused answer that still held a token: the error and prompt hold neither it nor the refresh token.
	f := newFakeConnectAS(t)
	f.aud = "https://api.mctl.ai"
	_, prompt, err := cLogin(t, f, nil)
	if err == nil {
		t.Fatal("expected an error")
	}
	tokenText := f.jwt("https://api.mctl.ai", 0)
	for _, s := range []string{testRefresh, tokenText[:20]} {
		if strings.Contains(err.Error()+prompt, s) {
			t.Errorf("error or prompt contains %q", s)
		}
	}
	// The refresh token issued with the refused answer is revoked too.
	if len(f.revoked) != 1 {
		t.Errorf("revoked = %v", f.revoked)
	}
}

func TestConnectLoginTokenEndpointErrorDropsDescription(t *testing.T) {
	f := newFakeConnectAS(t)
	f.tokenHTTP = 400
	_, _, err := cLogin(t, f, nil)
	if err == nil || !strings.Contains(err.Error(), "invalid_grant") || strings.Contains(err.Error(), testRefresh) {
		t.Errorf("err = %v", err)
	}
}

func TestConnectLoginFileSafety(t *testing.T) {
	t.Run("existing file refused and kept", func(t *testing.T) {
		f := newFakeConnectAS(t)
		dir := t.TempDir()
		p := filepath.Join(dir, "tok")
		if err := os.WriteFile(p, []byte("keep"), 0o644); err != nil {
			t.Fatal(err)
		}
		_, _, err := cLogin(t, f, func(o *ConnectLoginOptions) { o.TokenFile = p })
		if err == nil {
			t.Fatal("expected a refusal")
		}
		if b, _ := os.ReadFile(p); string(b) != "keep" {
			t.Errorf("file was changed: %q", b)
		}
		if len(f.authQueries) != 0 {
			t.Error("the flow ran although the target was unusable")
		}
	})
	t.Run("overwrite replaces and sets 0600", func(t *testing.T) {
		f := newFakeConnectAS(t)
		p := filepath.Join(t.TempDir(), "tok")
		if err := os.WriteFile(p, []byte("old"), 0o644); err != nil {
			t.Fatal(err)
		}
		res, _, err := cLogin(t, f, func(o *ConnectLoginOptions) { o.TokenFile = p; o.Overwrite = true })
		if err != nil {
			t.Fatal(err)
		}
		info, _ := os.Stat(res.Path)
		if info.Mode().Perm() != 0o600 || strings.HasPrefix(tokenFromFile(t, p), "old") {
			t.Errorf("mode %v content %q", info.Mode().Perm(), tokenFromFile(t, p))
		}
		if ents, _ := os.ReadDir(filepath.Dir(p)); len(ents) != 1 {
			t.Errorf("temp file left: %v", ents)
		}
	})
	t.Run("symlink refused even with overwrite", func(t *testing.T) {
		f := newFakeConnectAS(t)
		dir := t.TempDir()
		victim := filepath.Join(dir, "victim")
		if err := os.WriteFile(victim, []byte("victim"), 0o600); err != nil {
			t.Fatal(err)
		}
		link := filepath.Join(dir, "link")
		if err := os.Symlink(victim, link); err != nil {
			t.Fatal(err)
		}
		for _, ow := range []bool{false, true} {
			_, _, err := cLogin(t, f, func(o *ConnectLoginOptions) { o.TokenFile = link; o.Overwrite = ow })
			if err == nil {
				t.Fatalf("overwrite=%v: expected a refusal", ow)
			}
		}
		if b, _ := os.ReadFile(victim); string(b) != "victim" {
			t.Errorf("the symlink target was written: %q", b)
		}
	})
	t.Run("missing directory is not created", func(t *testing.T) {
		f := newFakeConnectAS(t)
		p := filepath.Join(t.TempDir(), "nope", "tok")
		_, _, err := cLogin(t, f, func(o *ConnectLoginOptions) { o.TokenFile = p })
		if err == nil {
			t.Fatal("expected an error")
		}
		if _, err := os.Stat(filepath.Dir(p)); err == nil {
			t.Error("the directory was created")
		}
	})
	t.Run("empty path", func(t *testing.T) {
		if _, err := checkTokenTarget("", false); err == nil {
			t.Error("expected an error")
		}
	})
}

func TestWriteTokenFileRacesAreExclusive(t *testing.T) {
	// Without overwrite, a file appearing between the check and the write is not replaced.
	p := filepath.Join(t.TempDir(), "tok")
	if err := os.WriteFile(p, []byte("raced"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := writeTokenFile(p, "T", false); err == nil {
		t.Fatal("expected EEXIST")
	}
	if b, _ := os.ReadFile(p); string(b) != "raced" {
		t.Errorf("file replaced: %q", b)
	}
	// A dangling symlink is not followed either.
	d := t.TempDir()
	link := filepath.Join(d, "l")
	target := filepath.Join(d, "t")
	if err := os.Symlink(target, link); err != nil {
		t.Fatal(err)
	}
	if err := writeTokenFile(link, "T", false); err == nil {
		t.Fatal("expected a refusal")
	}
	if _, err := os.Stat(target); err == nil {
		t.Error("the symlink was followed")
	}
}

func TestConnectLoginListenerIsLoopbackOnly(t *testing.T) {
	ln, err := listenLoopback()
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close() //nolint:errcheck
	addr := ln.Addr().(*net.TCPAddr)
	if !addr.IP.Equal(net.IPv4(127, 0, 0, 1)) {
		t.Errorf("bound to %v", addr)
	}
}

// callbackRig runs awaitConnectCallback on its own listener.
func callbackRig(t *testing.T, timeout time.Duration) (addr string, result chan struct {
	code string
	err  error
}, ln net.Listener) {
	t.Helper()
	ln, err := listenLoopback()
	if err != nil {
		t.Fatal(err)
	}
	result = make(chan struct {
		code string
		err  error
	}, 1)
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	t.Cleanup(cancel)
	go func() {
		c, err := awaitConnectCallback(ctx, ln, "STATE", io.Discard, "http://x", nil)
		result <- struct {
			code string
			err  error
		}{c, err}
	}()
	return ln.Addr().String(), result, ln
}

func get(t *testing.T, u string) int {
	t.Helper()
	resp, err := http.Get(u)
	if err != nil {
		return -1
	}
	defer resp.Body.Close() //nolint:errcheck
	_, _ = io.Copy(io.Discard, resp.Body)
	return resp.StatusCode
}

func TestConnectCallbackValidatesStateAndAcceptsOne(t *testing.T) {
	addr, result, _ := callbackRig(t, 10*time.Second)
	base := "http://" + addr + "/callback"
	// Wrong and missing state: refused, the wait goes on.
	if c := get(t, base+"?state=WRONG&code=evil"); c != 400 {
		t.Errorf("wrong state = %d", c)
	}
	if c := get(t, base+"?code=evil"); c != 400 {
		t.Errorf("no state = %d", c)
	}
	select {
	case r := <-result:
		t.Fatalf("a callback with the wrong state ended the wait: %+v", r)
	case <-time.After(100 * time.Millisecond):
	}
	// Wrong path and method are refused.
	if c := get(t, "http://"+addr+"/other?state=STATE&code=c"); c != 404 {
		t.Errorf("other path = %d", c)
	}
	if c := get(t, base+"?state=STATE&code=good"); c != 200 {
		t.Errorf("valid callback = %d", c)
	}
	r := <-result
	if r.err != nil || r.code != "good" {
		t.Fatalf("result %+v", r)
	}
	// Shut down: a second callback cannot connect.
	if c := get(t, base+"?state=STATE&code=second"); c != -1 {
		t.Errorf("the listener still answers: %d", c)
	}
}

func TestConnectCallbackHandlerAcceptsExactlyOne(t *testing.T) {
	results := make(chan connectCallbackOutcome, 1)
	h := connectCallbackHandler("STATE", "127.0.0.1:1", results)
	call := func(code string) int {
		req := httptest.NewRequest(http.MethodGet, "/callback?state=STATE&code="+code, nil)
		req.Host = "127.0.0.1:1"
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		return rec.Code
	}
	if c := call("first"); c != 200 {
		t.Fatalf("first = %d", c)
	}
	if c := call("second"); c != 400 {
		t.Errorf("second = %d, want 400", c)
	}
	if len(results) != 1 || (<-results).code != "first" {
		t.Error("the first callback must be the one delivered, once")
	}
}

func TestConnectCallbackRefusesForeignHost(t *testing.T) {
	addr, result, _ := callbackRig(t, 10*time.Second)
	req, _ := http.NewRequest(http.MethodGet, "http://"+addr+"/callback?state=STATE&code=c", nil)
	req.Host = "rebind.example:80"
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	resp.Body.Close() //nolint:errcheck
	if resp.StatusCode != 400 {
		t.Errorf("foreign Host = %d", resp.StatusCode)
	}
	select {
	case r := <-result:
		t.Fatalf("ended: %+v", r)
	case <-time.After(100 * time.Millisecond):
	}
}

func TestConnectCallbackReportsRefusalWithoutEchoingIt(t *testing.T) {
	addr, result, _ := callbackRig(t, 10*time.Second)
	get(t, "http://"+addr+"/callback?state=STATE&error=access_denied&error_description=SECRET-TEXT")
	r := <-result
	if r.err == nil || !strings.Contains(r.err.Error(), "access_denied") || strings.Contains(r.err.Error(), "SECRET-TEXT") {
		t.Errorf("err = %v", r.err)
	}
}

func TestConnectLoginTimesOut(t *testing.T) {
	f := newFakeConnectAS(t)
	start := time.Now()
	_, _, err := cLogin(t, f, func(o *ConnectLoginOptions) { o.Open = nil; o.Timeout = 300 * time.Millisecond })
	if !errors.Is(err, ErrConnectLoginTimeout) {
		t.Fatalf("err = %v, want the timeout", err)
	}
	if time.Since(start) > 5*time.Second {
		t.Error("too slow")
	}
}

func TestConnectLoginPKCEIsChecked(t *testing.T) {
	// The fake redeems only a verifier that hashes to the challenge: a login
	// that succeeds proves S256, and a plain challenge could not.
	f := newFakeConnectAS(t)
	if _, _, err := cLogin(t, f, nil); err != nil {
		t.Fatal(err)
	}
	if m := f.authQueries[0].Get("code_challenge_method"); m != "S256" {
		t.Errorf("method %q", m)
	}
	if v := f.tokenForms[0].Get("code_verifier"); v == "" || v == f.authQueries[0].Get("code_challenge") {
		t.Errorf("verifier %q must differ from the challenge", v)
	}
}

func TestConnectLoginDiscoveryWithoutS256Refused(t *testing.T) {
	mux := http.NewServeMux()
	var srv *httptest.Server
	mux.HandleFunc("/.well-known/oauth-authorization-server", func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{"issuer": srv.URL, "authorization_endpoint": srv.URL + "/a", "token_endpoint": srv.URL + "/t",
			"registration_endpoint": srv.URL + "/r", "code_challenge_methods_supported": []string{"plain"}})
	})
	srv = httptest.NewServer(mux)
	defer srv.Close()
	t.Setenv("MCTL_API_URL", srv.URL)
	_, err := ConnectLogin(context.Background(), ConnectLoginOptions{TokenFile: filepath.Join(t.TempDir(), "t")})
	if err == nil || !strings.Contains(err.Error(), "S256") {
		t.Errorf("err = %v", err)
	}
}

func TestConnectLoginRevokeFailureIsAWarningNotAToken(t *testing.T) {
	f := newFakeConnectAS(t)
	f.revokeStatus = 500
	res, prompt, err := cLogin(t, f, nil)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(prompt, "did not confirm") || strings.Contains(prompt, testRefresh) {
		t.Errorf("prompt = %q", prompt)
	}
	if strings.Contains(tokenFromFile(t, res.Path), testRefresh) {
		t.Error("refresh token in the file")
	}
}

func TestConnectLoginCancelIsNotATimeout(t *testing.T) {
	f := newFakeConnectAS(t)
	ctx, cancel := context.WithCancel(context.Background())
	var prompt bytes.Buffer
	done := make(chan error, 1)
	go func() {
		_, err := ConnectLogin(ctx, ConnectLoginOptions{TokenFile: filepath.Join(t.TempDir(), "t"), Prompt: &prompt, Timeout: time.Minute})
		done <- err
	}()
	time.Sleep(300 * time.Millisecond)
	cancel()
	err := <-done
	if err == nil || errors.Is(err, ErrConnectLoginTimeout) {
		t.Errorf("err = %v", err)
	}
	_ = f
}
