package auth

import (
	"context"
	"crypto/subtle"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync/atomic"
	"time"

	"golang.org/x/oauth2"
)

// Connect token login (mctlhq/mctl-api#1281). An operator script that calls
// the Connect endpoint (archive-collab-project.sh, smoke-agent-connect.sh)
// needs one access token whose audience is exactly the Connect resource.
// MCP clients keep theirs to themselves and `mctl auth login` asks for no
// resource, so this flow exists for that one purpose.
//
// What it does, and what it deliberately does not:
//
//   - It is the same public-client flow as APILogin (RFC 8414 discovery, RFC
//     7591 registration of a loopback redirect, authorization code with PKCE
//     S256), but asks for the Connect resource (RFC 8707) at authorize and at
//     the token endpoint, and for no scope. The authorization server has one
//     scope and ignores the parameter; the audience is what confines the
//     token to the collaboration tools.
//   - It writes the access token, one bare line, to a file the caller names.
//     The refresh token is never written: it is revoked at the server and
//     dropped. The token lives only as long as the server's OAUTH_TOKEN_TTL.
//   - The token is never a command-line argument, never printed, and never in
//     an error: every message here is built from fixed text and from values
//     that cannot hold it.

// ConnectResource is the RFC 8707 resource of the Connect MCP endpoint, the
// audience of the token this flow asks for.
const ConnectResource = "https://connect.mctl.ai/mcp"

const (
	connectClientName   = "mctl CLI (Connect token)"
	connectCallbackPath = "/callback"
	// ConnectLoginTimeout bounds the wait for the browser.
	ConnectLoginTimeout = 5 * time.Minute
	// connectMaxLifetime is the ceiling the server itself puts on
	// OAUTH_TOKEN_TTL (24h). A longer lifetime is not "short-lived" and is
	// refused rather than written.
	connectMaxLifetime = 24 * time.Hour
	// connectMaxTokenLen bounds what is accepted into the file.
	connectMaxTokenLen = 8192
	connectServerScope = "mctl"
)

// ErrConnectLoginTimeout: the browser sign-in did not come back in time.
var ErrConnectLoginTimeout = errors.New("timed out waiting for the browser sign-in")

// connectTokenRE is what the operator scripts accept from a token file: one
// bare token. A token outside it would be refused by them, so it is refused
// here, before anything is written.
var connectTokenRE = regexp.MustCompile(`^[A-Za-z0-9._~+/=-]+$`)

// oauthErrorRE bounds the one server-supplied string that may appear in an
// error text: an OAuth error code such as invalid_grant.
var oauthErrorRE = regexp.MustCompile(`^[a-z_]{1,64}$`)

// ConnectLoginOptions configures ConnectLogin.
type ConnectLoginOptions struct {
	// TokenFile is the file to create. Its directory must already exist.
	TokenFile string
	// Overwrite lets the flow replace an existing regular file. A symlink is
	// refused either way.
	Overwrite bool
	// Resource is the audience to request. Empty means ConnectResource; only
	// tests set it.
	Resource string
	// Timeout bounds the whole flow. Zero means ConnectLoginTimeout.
	Timeout time.Duration
	// Prompt receives the sign-in URL and warnings. It never receives a token.
	Prompt io.Writer
	// Open is called with the sign-in URL; nil prints the URL only.
	Open func(url string) error
	// Now is the clock; nil means time.Now.
	Now func() time.Time
}

// ConnectLoginResult says where the token file is and when its token ends.
type ConnectLoginResult struct {
	Path   string
	Expiry time.Time
}

// ConnectLogin runs the authorization flow for the Connect resource and
// writes the access token to opts.TokenFile with mode 0600.
func ConnectLogin(ctx context.Context, opts ConnectLoginOptions) (ConnectLoginResult, error) {
	now := opts.Now
	if now == nil {
		now = time.Now
	}
	prompt := opts.Prompt
	if prompt == nil {
		prompt = io.Discard
	}
	resource := opts.Resource
	if resource == "" {
		resource = ConnectResource
	}
	timeout := opts.Timeout
	if timeout <= 0 {
		timeout = ConnectLoginTimeout
	}

	// Refuse an unusable target before the person signs in, not after.
	path, err := checkTokenTarget(opts.TokenFile, opts.Overwrite)
	if err != nil {
		return ConnectLoginResult{}, err
	}

	parent := ctx
	ctx, cancel := context.WithTimeout(parent, timeout)
	defer cancel()
	ctx = context.WithValue(ctx, oauth2.HTTPClient, apiHTTPClient())
	// A deadline of our own is a timeout; a cancelled caller is not.
	flowErr := func(err error) error {
		if err != nil && parent.Err() == nil && errors.Is(ctx.Err(), context.DeadlineExceeded) {
			return ErrConnectLoginTimeout
		}
		return err
	}

	base := APIBaseURL()
	meta, err := discoverAPI(ctx, base)
	if err != nil {
		return ConnectLoginResult{}, flowErr(err)
	}

	ln, err := listenLoopback()
	if err != nil {
		return ConnectLoginResult{}, err
	}
	defer ln.Close() //nolint:errcheck
	redirectURI := fmt.Sprintf("http://%s%s", ln.Addr().String(), connectCallbackPath)

	// Only the authorization code grant: no refresh token is wanted.
	clientID, err := registerClientAs(ctx, meta, redirectURI, connectClientName, []string{"authorization_code"})
	if err != nil {
		return ConnectLoginResult{}, flowErr(err)
	}

	state, err := randomToken()
	if err != nil {
		return ConnectLoginResult{}, err
	}
	verifier := oauth2.GenerateVerifier()
	authURL, err := connectAuthURL(meta.AuthorizationEndpoint, clientID, redirectURI, state, verifier, resource)
	if err != nil {
		return ConnectLoginResult{}, err
	}

	code, err := awaitConnectCallback(ctx, ln, state, prompt, authURL, opts.Open)
	if err != nil {
		return ConnectLoginResult{}, flowErr(err)
	}

	tr, err := exchangeConnectCode(ctx, meta.TokenEndpoint, clientID, redirectURI, code, verifier, resource)
	if err != nil {
		return ConnectLoginResult{}, flowErr(err)
	}
	expiry, err := checkConnectToken(tr, resource, now())
	if err != nil {
		// The server issued a refresh token even so; do not leave it live.
		revokeConnectRefresh(ctx, prompt, meta, base, clientID, tr.RefreshToken)
		return ConnectLoginResult{}, err
	}
	// The refresh token is never stored. Revoking it as well means the
	// session is gone at the server, not merely unreachable from here.
	revokeConnectRefresh(ctx, prompt, meta, base, clientID, tr.RefreshToken)

	if err := writeTokenFile(path, tr.AccessToken, opts.Overwrite); err != nil {
		return ConnectLoginResult{}, err
	}
	return ConnectLoginResult{Path: path, Expiry: expiry}, nil
}

// revokeConnectRefresh revokes the refresh token the server issued, if any.
// A failure is a warning, never an error that hides the written token: the
// token was not stored, so it cannot be used from this machine either way.
func revokeConnectRefresh(ctx context.Context, prompt io.Writer, meta *apiOAuthMeta, base, clientID, refresh string) {
	if refresh == "" {
		return
	}
	// A fresh bounded context: the flow context may be spent on the browser
	// wait, and the token is already written or refused by now.
	rctx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 10*time.Second)
	defer cancel()
	if err := revokeRefreshToken(rctx, meta, base, clientID, refresh); err != nil {
		fmt.Fprintf(prompt, "Warning: the refresh token was not stored, but the API did not confirm its revocation: %v\n", err)
	}
}

// listenLoopback binds the callback listener to the IPv4 loopback address
// only (RFC 8252 section 8.3: an IP literal, not a name a resolver decides).
func listenLoopback() (net.Listener, error) {
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return nil, fmt.Errorf("opening the loopback listener: %w", err)
	}
	return ln, nil
}

// connectAuthURL builds the authorization request: PKCE S256, the resource,
// and no scope.
func connectAuthURL(endpoint, clientID, redirectURI, state, verifier, resource string) (string, error) {
	u, err := url.Parse(endpoint)
	if err != nil {
		return "", fmt.Errorf("authorization endpoint: %w", err)
	}
	q := u.Query()
	q.Set("response_type", "code")
	q.Set("client_id", clientID)
	q.Set("redirect_uri", redirectURI)
	q.Set("state", state)
	q.Set("code_challenge", oauth2.S256ChallengeFromVerifier(verifier))
	q.Set("code_challenge_method", "S256")
	q.Set("resource", resource)
	u.RawQuery = q.Encode()
	return u.String(), nil
}

type connectCallbackOutcome struct {
	code string
	err  error
}

// connectCallbackHandler answers the loopback callback. Only the first
// request with the right state is accepted; it is delivered on results (which
// must have room for one). Everything else is refused.
func connectCallbackHandler(state, wantHost string, results chan<- connectCallbackOutcome) http.Handler {
	var used atomic.Bool

	mux := http.NewServeMux()
	mux.HandleFunc(connectCallbackPath, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Referrer-Policy", "no-referrer")
		// The Host must be the literal listener address: a page that
		// rebound a name to this port is refused.
		if r.Method != http.MethodGet || r.Host != wantHost {
			http.Error(w, "mctl: not a sign-in callback", http.StatusBadRequest)
			return
		}
		q := r.URL.Query()
		if subtle.ConstantTimeCompare([]byte(q.Get("state")), []byte(state)) != 1 {
			// Not this sign-in's redirect: refused, and the wait goes on.
			http.Error(w, "mctl: unknown sign-in", http.StatusBadRequest)
			return
		}
		if !used.CompareAndSwap(false, true) {
			http.Error(w, "mctl: this sign-in was already used", http.StatusBadRequest)
			return
		}
		switch {
		case q.Get("error") != "":
			code := q.Get("error")
			if !oauthErrorRE.MatchString(code) {
				code = "invalid"
			}
			http.Error(w, "mctl: sign-in failed", http.StatusBadRequest)
			results <- connectCallbackOutcome{err: fmt.Errorf("the sign-in was refused: %s", code)}
		case q.Get("code") == "":
			http.Error(w, "mctl: sign-in failed", http.StatusBadRequest)
			results <- connectCallbackOutcome{err: errors.New("the callback carried no authorization code")}
		default:
			fmt.Fprintln(w, "mctl: signed in. You can close this window.")
			results <- connectCallbackOutcome{code: q.Get("code")}
		}
	})
	return mux
}

// awaitConnectCallback serves the loopback callback until one valid callback
// arrives, the context ends, or the sign-in is refused. It accepts exactly one
// callback (the first with the right state) and the listener is shut down
// before it returns.
func awaitConnectCallback(ctx context.Context, ln net.Listener, state string, prompt io.Writer, authURL string, open func(string) error) (string, error) {
	results := make(chan connectCallbackOutcome, 1)
	handler := connectCallbackHandler(state, ln.Addr().String(), results)
	srv := &http.Server{Handler: handler, ReadHeaderTimeout: 10 * time.Second}
	go srv.Serve(ln) //nolint:errcheck
	defer func() {
		// Shutdown lets the page answering the browser finish, then closes
		// the listener: no second callback can arrive.
		sctx, scancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer scancel()
		_ = srv.Shutdown(sctx)
	}()

	fmt.Fprintf(prompt, "Sign in to authorize a Connect token. If no browser opens, visit:\n\n  %s\n\n", authURL)
	if open != nil {
		_ = open(authURL)
	}

	select {
	case res := <-results:
		return res.code, res.err
	case <-ctx.Done():
		return "", ctx.Err()
	}
}

// connectTokenResponse is the part of the token answer that is read.
type connectTokenResponse struct {
	AccessToken  string          `json:"access_token"`
	TokenType    string          `json:"token_type"`
	ExpiresIn    json.RawMessage `json:"expires_in"`
	Scope        string          `json:"scope"`
	RefreshToken string          `json:"refresh_token"`
	Error        string          `json:"error"`
}

// exchangeConnectCode redeems the code. Its errors carry the HTTP status and,
// at most, a bounded OAuth error code: never the body, which on a success
// holds the token.
func exchangeConnectCode(ctx context.Context, tokenEndpoint, clientID, redirectURI, code, verifier, resource string) (*connectTokenResponse, error) {
	form := url.Values{
		"grant_type":    {"authorization_code"},
		"code":          {code},
		"redirect_uri":  {redirectURI},
		"client_id":     {clientID},
		"code_verifier": {verifier},
		"resource":      {resource},
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, tokenEndpoint, strings.NewReader(form.Encode()))
	if err != nil {
		return nil, errors.New("exchanging the authorization code: could not build the request")
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	req.Header.Set("Accept", "application/json")
	resp, err := apiHTTPClient().Do(req)
	if err != nil {
		// A transport error names the URL and the cause; the form is in the
		// body and is not part of it. The context error is kept for flowErr.
		if ctxErr := ctx.Err(); ctxErr != nil {
			return nil, ctxErr
		}
		return nil, errors.New("exchanging the authorization code: the token endpoint could not be reached")
	}
	defer resp.Body.Close() //nolint:errcheck
	body, err := io.ReadAll(io.LimitReader(resp.Body, apiMaxBody))
	if err != nil {
		return nil, errors.New("exchanging the authorization code: the answer could not be read")
	}
	var tr connectTokenResponse
	parseErr := json.Unmarshal(body, &tr)
	if resp.StatusCode != http.StatusOK {
		if parseErr == nil && oauthErrorRE.MatchString(tr.Error) {
			return nil, fmt.Errorf("exchanging the authorization code: HTTP %d: %s", resp.StatusCode, tr.Error)
		}
		return nil, fmt.Errorf("exchanging the authorization code: HTTP %d", resp.StatusCode)
	}
	if parseErr != nil {
		return nil, errors.New("exchanging the authorization code: the answer is not valid JSON; nothing was written")
	}
	return &tr, nil
}

// checkConnectToken validates a token answer and returns the instant the
// access token ends. Anything missing or off is an error: a token with no
// stated lifetime is not guessed at, and the file is never written for it.
func checkConnectToken(tr *connectTokenResponse, resource string, now time.Time) (time.Time, error) {
	fail := func(why string) (time.Time, error) {
		return time.Time{}, fmt.Errorf("the token answer was refused (%s); nothing was written", why)
	}
	if !strings.EqualFold(tr.TokenType, "Bearer") {
		return fail("token_type is not Bearer")
	}
	tok := tr.AccessToken
	if tok == "" || len(tok) > connectMaxTokenLen || !connectTokenRE.MatchString(tok) {
		return fail("the access token is missing or not one bare token")
	}
	// An absent scope is accepted; a present one must be the server's only
	// scope, so a token that carries more is never written.
	if tr.Scope != "" && tr.Scope != connectServerScope {
		return fail("the answer grants an unexpected scope")
	}
	var secs float64
	if len(tr.ExpiresIn) == 0 || json.Unmarshal(tr.ExpiresIn, &secs) != nil || secs < 1 {
		return fail("expires_in is missing or not positive")
	}
	// Compared as seconds first: a huge value would overflow the Duration
	// conversion and come out negative.
	if secs > connectMaxLifetime.Seconds() {
		return fail("the lifetime is longer than 24h")
	}
	life := time.Duration(secs * float64(time.Second))
	expiry := now.Add(life)

	aud, exp, err := jwtClaims(tok)
	if err != nil {
		return fail("the access token is not a readable JWT")
	}
	if len(aud) != 1 || aud[0] != resource {
		return fail("the access token is not for exactly the Connect resource")
	}
	if !exp.IsZero() {
		if !exp.After(now) {
			return fail("the access token has already expired")
		}
		if exp.Before(expiry) {
			expiry = exp
		}
	}
	return expiry.UTC().Truncate(time.Second), nil
}

// jwtClaims reads the audience and expiry of a JWT without verifying it: the
// token came straight from the authorization server over TLS, and the check
// is that the server minted what was asked for.
func jwtClaims(tok string) (aud []string, exp time.Time, err error) {
	parts := strings.Split(tok, ".")
	if len(parts) != 3 {
		return nil, time.Time{}, errors.New("not a JWT")
	}
	raw, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return nil, time.Time{}, errors.New("not a JWT")
	}
	var c struct {
		Aud json.RawMessage `json:"aud"`
		Exp *float64        `json:"exp"`
	}
	if err := json.Unmarshal(raw, &c); err != nil {
		return nil, time.Time{}, errors.New("not a JWT")
	}
	var one string
	var many []string
	switch {
	case json.Unmarshal(c.Aud, &one) == nil:
		aud = []string{one}
	case json.Unmarshal(c.Aud, &many) == nil:
		aud = many
	default:
		return nil, time.Time{}, errors.New("no audience")
	}
	if c.Exp != nil {
		exp = time.Unix(int64(*c.Exp), 0)
	}
	return aud, exp, nil
}

// checkTokenTarget validates the file the token will be written to and
// returns its absolute path. The directory must already exist: nothing is
// created on the way. A symlink is never accepted, and an existing file only
// with overwrite.
func checkTokenTarget(p string, overwrite bool) (string, error) {
	if strings.TrimSpace(p) == "" {
		return "", errors.New("a token file path is required")
	}
	abs, err := filepath.Abs(p)
	if err != nil {
		return "", fmt.Errorf("token file %q: %w", p, err)
	}
	dir := filepath.Dir(abs)
	di, err := os.Stat(dir)
	if err != nil {
		return "", fmt.Errorf("token file: the directory %s must exist: %w", dir, err)
	}
	if !di.IsDir() {
		return "", fmt.Errorf("token file: %s is not a directory", dir)
	}
	li, err := os.Lstat(abs)
	switch {
	case errors.Is(err, os.ErrNotExist):
		return abs, nil
	case err != nil:
		return "", fmt.Errorf("token file %s: %w", abs, err)
	case li.Mode()&os.ModeSymlink != 0:
		return "", fmt.Errorf("token file %s is a symlink; it is not followed", abs)
	case !li.Mode().IsRegular():
		return "", fmt.Errorf("token file %s exists and is not a regular file", abs)
	case !overwrite:
		return "", fmt.Errorf("token file %s already exists; remove it or pass --overwrite", abs)
	}
	return abs, nil
}

// writeTokenFile writes the token as one line with mode 0600, created in one
// step. Without overwrite the file is created with O_EXCL at its final path,
// so it cannot replace or follow anything. With overwrite the new file is
// created O_EXCL beside it and renamed over the old one, so the old content is
// replaced whole and a symlink is replaced, not followed. A failed write
// removes what this call created.
func writeTokenFile(path, token string, overwrite bool) error {
	target := path
	if overwrite {
		suffix, err := randomToken()
		if err != nil {
			return err
		}
		target = filepath.Join(filepath.Dir(path), "."+filepath.Base(path)+"."+suffix[:12]+".tmp")
	}
	f, err := os.OpenFile(target, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return fmt.Errorf("creating the token file %s: %w", path, err)
	}
	fail := func(what string, err error) error {
		f.Close()         //nolint:errcheck
		os.Remove(target) //nolint:errcheck
		return fmt.Errorf("%s the token file %s: %w", what, path, err)
	}
	// The mode is set outright, not left to the umask.
	if err := f.Chmod(0o600); err != nil {
		return fail("securing", err)
	}
	if _, err := f.WriteString(token + "\n"); err != nil {
		return fail("writing", err)
	}
	if err := f.Sync(); err != nil {
		return fail("syncing", err)
	}
	if err := f.Close(); err != nil {
		os.Remove(target) //nolint:errcheck
		return fmt.Errorf("closing the token file %s: %w", path, err)
	}
	if overwrite {
		if li, err := os.Lstat(path); err == nil && li.Mode()&os.ModeSymlink != 0 {
			os.Remove(target) //nolint:errcheck
			return fmt.Errorf("token file %s is a symlink; it is not followed", path)
		}
		if err := os.Rename(target, path); err != nil {
			os.Remove(target) //nolint:errcheck
			return fmt.Errorf("replacing the token file %s: %w", path, err)
		}
	}
	return nil
}
