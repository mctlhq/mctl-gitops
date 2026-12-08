package auth

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

func newOpenAIUUID() string {
	var id [16]byte
	// crypto/rand.Read always fills the buffer or terminates the process.
	rand.Read(id[:])
	id[6] = (id[6] & 0x0f) | 0x40
	id[8] = (id[8] & 0x3f) | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", id[:4], id[4:6], id[6:8], id[8:10], id[10:])
}

// Replaceable in tests so session flows exercise the real file lock without
// reading or modifying the user's Keychain.
var (
	readOpenAISessionItem  = readOpenAIKeychain
	writeOpenAISessionItem = writeOpenAIKeychain
)

func loadOpenAISession() (openAISession, error) {
	var session openAISession
	raw, err := readOpenAISessionItem()
	if err != nil || raw == nil {
		return session, err
	}
	if err := json.Unmarshal(raw, &session); err != nil {
		return session, errors.New("invalid OpenAI Keychain record")
	}
	return session, nil
}

func saveOpenAISession(session openAISession) error {
	data, err := json.Marshal(session)
	if err != nil {
		return err
	}
	return writeOpenAISessionItem(data)
}

func revokeOpenAI(session openAISession) error {
	if session.Refresh == "" {
		return nil
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	var doc struct {
		Revocation string `json:"revocation_endpoint"`
	}
	err := openAIJSON(ctx, http.MethodGet, openAIIssuer+"/.well-known/openid-configuration", "", "", nil, &doc)
	if err != nil {
		return err
	}
	endpoint, err := url.Parse(doc.Revocation)
	if err != nil || endpoint.Scheme != "https" || endpoint.Host != "auth.openai.com" || endpoint.User != nil {
		return errors.New("OpenAI revocation endpoint is unavailable")
	}
	form := url.Values{"client_id": {session.ClientID}, "token": {session.Refresh}, "token_type_hint": {"refresh_token"}}
	return openAIJSON(ctx, http.MethodPost, endpoint.String(), "", "application/x-www-form-urlencoded", strings.NewReader(form.Encode()), nil)
}

func OpenAILogin(ctx context.Context, out io.Writer) error {
	host, unlock, err := openAIState()
	if err != nil {
		return err
	}
	defer unlock()
	old, err := loadOpenAISession()
	if err != nil {
		return err
	}
	if old.Refresh != "" {
		return errors.New("already signed in; run mctl auth openai logout before signing in again")
	}
	session, err := openAIAuthorize(ctx, out, host, old)
	if err == nil {
		err = saveOpenAISession(session)
	}
	if err != nil {
		return errors.Join(err, revokeOpenAI(session))
	}
	return nil
}

var errOpenAIRefreshAttempted = errors.New("OpenAI refresh was already attempted; run mctl auth openai logout, then mctl auth openai login")

func OpenAIStatus() (time.Time, error) {
	session, err := loadOpenAISession()
	if err != nil {
		return time.Time{}, err
	}
	if session.Refresh == "" {
		return time.Time{}, errors.New("no saved OpenAI session")
	}
	if session.RefreshAttempted {
		return time.Time{}, errOpenAIRefreshAttempted
	}
	return session.Expiry, nil
}

func OpenAILogout(forgetClient bool) error {
	_, unlock, err := openAIState()
	if err != nil {
		return err
	}
	defer unlock()
	old, err := loadOpenAISession()
	if err != nil || (old.Refresh == "" && (!forgetClient || old.ClientID == "" && old.Subject == "")) {
		return err
	}
	revokeErr := revokeOpenAI(old)
	if revokeErr != nil {
		revokeErr = errors.New("remote revocation could not be confirmed; disconnect mctl in ChatGPT settings")
	}
	var kept openAISession
	if !forgetClient {
		kept.ClientID, kept.Subject = old.ClientID, old.Subject
	}
	return errors.Join(revokeErr, saveOpenAISession(kept))
}

func OpenAIModels(ctx context.Context) ([]OpenAIModel, error) {
	session, err := usableOpenAISession(ctx)
	if err != nil {
		return nil, err
	}
	return listOpenAIModels(ctx, session.Access)
}

func usableOpenAISession(ctx context.Context) (openAISession, error) {
	_, unlock, err := openAIState()
	if err != nil {
		return openAISession{}, err
	}
	defer unlock()
	old, err := loadOpenAISession()
	if err != nil {
		return old, err
	}
	if old.Refresh == "" {
		return old, errors.New("run mctl auth openai login first")
	}
	if old.RefreshAttempted {
		return openAISession{}, errOpenAIRefreshAttempted
	}
	now := time.Now()
	if now.Before(old.Expiry.Add(-time.Minute)) ||
		(now.Before(old.Expiry) && now.Unix() < old.Earliest) {
		return old, nil
	}
	if err := ctx.Err(); err != nil {
		return openAISession{}, err
	}
	// Record the attempt under the lock before sending the token. A crash,
	// lost response, or failed replacement write leaves this fence in Keychain.
	old.RefreshAttempted = true
	if err := saveOpenAISession(old); err != nil {
		return openAISession{}, fmt.Errorf("could not record OpenAI refresh attempt in Keychain: %w; restore Keychain access before retrying", err)
	}
	ctx, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	fresh, err := openAIExchange(ctx, old.ClientID, url.Values{
		"grant_type": {"refresh_token"}, "refresh_token": {old.Refresh},
	}, old.Scope)
	if err != nil {
		return openAISession{}, errors.Join(
			fmt.Errorf("OpenAI refresh failed: %w; if the session cannot be renewed, run mctl auth openai logout, then mctl auth openai login", err),
			revokeOpenAI(fresh))
	}
	if fresh.Refresh == old.Refresh {
		return openAISession{}, errors.Join(errors.New("OpenAI did not rotate the refresh token"), errOpenAIRefreshAttempted)
	}
	fresh.RefreshAttempted = false
	fresh.Subject = old.Subject
	// Retain the verified identity token. Refresh does not perform a new
	// browser sign-in, and the refreshed ID token is not needed here.
	fresh.ID = old.ID
	if err := saveOpenAISession(fresh); err != nil {
		return openAISession{}, errors.Join(
			fmt.Errorf("OpenAI rotated the session but the replacement could not be saved in Keychain: %w; restore Keychain access, then run mctl auth openai logout and mctl auth openai login", err),
			revokeOpenAI(fresh))
	}
	return fresh, nil
}

func OpenAISmoke(ctx context.Context, out io.Writer, model string) (returned string, err error) {
	host, unlock, err := openAIState()
	if err != nil {
		return "", err
	}
	session, err := openAIAuthorize(ctx, out, host, openAISession{})
	unlock()
	defer func() {
		if revokeOpenAI(session) != nil {
			err = errors.Join(err, errors.New("smoke session revocation could not be confirmed; disconnect mctl in ChatGPT settings"))
		}
	}()
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(ctx, 300*time.Second)
	defer cancel()
	models, err := listOpenAIModels(ctx, session.Access)
	if err != nil {
		return "", err
	}
	for _, entry := range models {
		if entry.Slug == model {
			return smokeOpenAI(ctx, session.Access, model)
		}
	}
	return "", fmt.Errorf("model %q is unavailable in the selected OpenAI catalog", model)
}
