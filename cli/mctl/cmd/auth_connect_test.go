package cmd

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"testing"
	"time"
)

type syncBuf struct {
	mu sync.Mutex
	b  bytes.Buffer
}

func (s *syncBuf) Write(p []byte) (int, error) { s.mu.Lock(); defer s.mu.Unlock(); return s.b.Write(p) }
func (s *syncBuf) String() string              { s.mu.Lock(); defer s.mu.Unlock(); return s.b.String() }

// connectAS is a minimal local authorization server for the command test.
func connectAS(t *testing.T, access, refresh string) {
	t.Helper()
	var srv *httptest.Server
	chal := ""
	mux := http.NewServeMux()
	mux.HandleFunc("/.well-known/oauth-authorization-server", func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{"issuer": srv.URL, "authorization_endpoint": srv.URL + "/a", "token_endpoint": srv.URL + "/t",
			"registration_endpoint": srv.URL + "/r", "revocation_endpoint": srv.URL + "/v", "code_challenge_methods_supported": []string{"S256"}})
	})
	mux.HandleFunc("/r", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(201)
		_, _ = w.Write([]byte(`{"client_id":"c"}`))
	})
	mux.HandleFunc("/a", func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		chal = q.Get("code_challenge")
		u, _ := url.Parse(q.Get("redirect_uri"))
		uq := u.Query()
		uq.Set("code", "the-code")
		uq.Set("state", q.Get("state"))
		u.RawQuery = uq.Encode()
		http.Redirect(w, r, u.String(), http.StatusFound)
	})
	mux.HandleFunc("/t", func(w http.ResponseWriter, r *http.Request) {
		_ = r.ParseForm()
		sum := sha256.Sum256([]byte(r.Form.Get("code_verifier")))
		if base64.RawURLEncoding.EncodeToString(sum[:]) != chal {
			w.WriteHeader(400)
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"access_token": access, "token_type": "Bearer", "expires_in": 600, "scope": "mctl", "refresh_token": refresh})
	})
	mux.HandleFunc("/v", func(http.ResponseWriter, *http.Request) {})
	srv = httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	prev := apiURL
	apiURL = ""
	t.Cleanup(func() { apiURL = prev })
	t.Setenv("MCTL_API_URL", srv.URL)
}

func jwtFor(aud string) string {
	enc := func(v any) string { b, _ := json.Marshal(v); return base64.RawURLEncoding.EncodeToString(b) }
	return enc(map[string]any{"alg": "HS256"}) + "." + enc(map[string]any{"aud": aud, "exp": time.Now().Add(time.Hour).Unix()}) + ".SIGNATURE"
}

func runConnect(t *testing.T, args ...string) (stdout, stderr string, err error) {
	t.Helper()
	var out, errb syncBuf
	rootCmd.SetOut(&out)
	rootCmd.SetErr(&errb)
	rootCmd.SetArgs(append([]string{"auth", "connect-login"}, args...))
	t.Cleanup(func() {
		rootCmd.SetOut(nil)
		rootCmd.SetErr(nil)
		rootCmd.SetArgs(nil)
		connectTokenFile, connectOverwrite, connectNoBrowser = "", false, false
	})
	// A "browser": follow the printed URL as soon as it appears.
	re := regexp.MustCompile(`http://\S+`)
	done := make(chan struct{})
	go func() {
		for {
			select {
			case <-done:
				return
			default:
			}
			if m := re.FindString(errb.String()); m != "" {
				resp, e := http.Get(m)
				if e == nil {
					resp.Body.Close() //nolint:errcheck
				}
				return
			}
			time.Sleep(20 * time.Millisecond)
		}
	}()
	err = rootCmd.Execute()
	close(done)
	return out.String(), errb.String(), err
}

func TestConnectLoginCommandOutputIsPathAndExpiryOnly(t *testing.T) {
	access := jwtFor("https://connect.mctl.ai/mcp")
	connectAS(t, access, "REFRESH-VALUE")
	p := filepath.Join(t.TempDir(), "connect.token")
	stdout, stderr, err := runConnect(t, "--token-file", p, "--no-browser")
	if err != nil {
		t.Fatalf("err = %v stderr = %q", err, stderr)
	}
	re := regexp.MustCompile(`^Token file: ` + regexp.QuoteMeta(p) + `\nExpires: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\n$`)
	if !re.MatchString(stdout) {
		t.Errorf("stdout = %q", stdout)
	}
	for _, secret := range []string{access, "SIGNATURE", "REFRESH-VALUE", "the-code"} {
		if strings.Contains(stdout+stderr, secret) {
			t.Errorf("a secret %q reached stdout or stderr: %q / %q", secret, stdout, stderr)
		}
	}
	info, _ := os.Stat(p)
	if info.Mode().Perm() != 0o600 {
		t.Errorf("mode %v", info.Mode().Perm())
	}
	if b, _ := os.ReadFile(p); strings.TrimSpace(string(b)) != access {
		t.Error("file does not hold the token")
	}
}

func TestConnectLoginCommandFailureNeverPrintsToken(t *testing.T) {
	access := jwtFor("https://api.mctl.ai") // wrong audience: refused
	connectAS(t, access, "REFRESH-VALUE")
	p := filepath.Join(t.TempDir(), "connect.token")
	stdout, stderr, err := runConnect(t, "--token-file", p, "--no-browser")
	if err == nil {
		t.Fatal("expected an error")
	}
	for _, secret := range []string{access, "SIGNATURE", "REFRESH-VALUE", "the-code"} {
		if strings.Contains(stdout+stderr+err.Error(), secret) {
			t.Errorf("secret %q leaked: %q %q %v", secret, stdout, stderr, err)
		}
	}
	if _, e := os.Stat(p); e == nil {
		t.Error("a file was written for a refused token")
	}
}

func TestConnectLoginCommandRequiresTokenFileAndTakesNoToken(t *testing.T) {
	if f := authConnectLoginCmd.Flags().Lookup("token-file"); f != nil {
		f.Changed = false
	}
	_, _, err := runConnect(t)
	if err == nil || !strings.Contains(err.Error(), "token-file") {
		t.Errorf("--token-file must be required, got %v", err)
	}
	for _, flag := range []string{"--token", "--access-token", "--refresh-token"} {
		if f := authConnectLoginCmd.Flags().Lookup(strings.TrimPrefix(flag, "--")); f != nil {
			t.Errorf("a %s flag would put a token on the command line", flag)
		}
	}
}
