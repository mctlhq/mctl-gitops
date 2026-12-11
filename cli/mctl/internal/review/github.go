package review

import (
	"bytes"
	"context"
	"crypto/sha1"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
	"unicode/utf8"

	"go.yaml.in/yaml/v3"
)

const (
	gitHubAPI        = "https://api.github.com"
	gitOpsRepo       = "/repos/mctlhq/mctl-gitops"
	maxGitHubBody    = 1 << 20
	maxEvidenceBytes = 256 << 10
	directoryLimit   = 1000
	statusFile       = ".status.yaml"
)

var (
	digestFiles         = [...]string{"requirements.md", "design.md", "tasks.md", "proposed-content.md"}
	errEvidenceTooLarge = errors.New("review evidence exceeds 256 KiB")
	githubHTTP          = &http.Client{
		Timeout:       20 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		Transport:     &http.Transport{ForceAttemptHTTP2: true},
	}
)

type githubReader struct{ client *http.Client }

type directoryEntry struct {
	Name string `json:"name"`
	Type string `json:"type"`
	SHA  string `json:"sha"`
	Size *int   `json:"size"`
}

func (g githubReader) get(ctx context.Context, path string, dst any) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, gitHubAPI+path, nil)
	if err != nil {
		return errors.New("could not construct GitHub request")
	}
	req.Header.Set("Accept", "application/vnd.github+json")
	res, err := g.client.Do(req)
	if err != nil {
		return errors.New("anonymous GitHub request failed or timed out")
	}
	defer res.Body.Close()
	if res.StatusCode == http.StatusTooManyRequests ||
		(res.StatusCode == http.StatusForbidden && (res.Header.Get("X-RateLimit-Remaining") == "0" || res.Header.Get("Retry-After") != "")) {
		return errors.New("anonymous GitHub rate limit reached")
	}
	if res.StatusCode != http.StatusOK {
		return fmt.Errorf("anonymous GitHub returned HTTP %d", res.StatusCode)
	}
	if res.Header.Get("Link") != "" || res.Header.Get("Content-Range") != "" {
		return errors.New("incomplete GitHub response")
	}
	raw, err := io.ReadAll(io.LimitReader(res.Body, maxGitHubBody+1))
	if err != nil {
		return errors.New("could not read complete GitHub response")
	}
	if len(raw) > maxGitHubBody {
		return fmt.Errorf("%w: GitHub response exceeds 1 MiB", errEvidenceTooLarge)
	}
	if !utf8.Valid(raw) || json.Unmarshal(raw, dst) != nil {
		return errors.New("invalid GitHub response")
	}
	return nil
}

func (g githubReader) commit(ctx context.Context, ref string) (string, error) {
	if ref != "" {
		return ref, nil
	}
	var result struct{ SHA string }
	if err := g.get(ctx, gitOpsRepo+"/commits/main", &result); err != nil {
		return "", fmt.Errorf("resolve mctl-gitops main: %w", err)
	}
	if !fullSHA.MatchString(result.SHA) {
		return "", errors.New("GitHub did not return a full commit SHA for main")
	}
	return strings.ToLower(result.SHA), nil
}

func (g githubReader) proposal(ctx context.Context, target Target, commit string) (map[string][]byte, error) {
	path := "/contents/platform-gitops/agents-state/" + target.service + "/proposals/" + target.slug
	var entries []directoryEntry
	if err := g.get(ctx, gitOpsRepo+path+"?ref="+commit, &entries); err != nil {
		return nil, fmt.Errorf("list proposal at %s: %w", commit, err)
	}
	if len(entries) == 0 || len(entries) >= directoryLimit {
		return nil, errors.New("missing or incomplete proposal directory listing")
	}
	listed := make(map[string]directoryEntry, len(entries))
	for _, entry := range entries {
		if entry.Name == "" || entry.Type == "" || !fullSHA.MatchString(entry.SHA) || listed[entry.Name].Name != "" {
			return nil, errors.New("invalid proposal directory listing")
		}
		listed[entry.Name] = entry
	}
	files := make(map[string][]byte)
	remaining := maxEvidenceBytes
	for _, name := range append([]string{statusFile}, digestFiles[:]...) {
		entry, exists := listed[name]
		if !exists {
			continue
		}
		if entry.Type != "file" || entry.Size == nil || *entry.Size < 0 {
			return nil, fmt.Errorf("invalid proposal file %s", name)
		}
		if *entry.Size > remaining {
			return nil, errEvidenceTooLarge
		}
		data, err := g.blob(ctx, entry)
		if err != nil {
			return nil, fmt.Errorf("read proposal file %s: %w", name, err)
		}
		files[name] = data
		remaining -= len(data)
	}
	return files, nil
}

func (g githubReader) blob(ctx context.Context, entry directoryEntry) ([]byte, error) {
	var blob struct {
		Encoding string
		Content  *string
	}
	if err := g.get(ctx, gitOpsRepo+"/git/blobs/"+entry.SHA, &blob); err != nil {
		return nil, err
	}
	if blob.Encoding != "base64" || blob.Content == nil {
		return nil, errors.New("missing GitHub blob content")
	}
	data, err := base64.StdEncoding.DecodeString(*blob.Content)
	if err != nil || len(data) != *entry.Size {
		return nil, errors.New("incomplete or invalid GitHub blob")
	}
	// GitHub's 40-hex object IDs use Git's SHA-1 blob framing.
	hash := sha1.New()
	fmt.Fprintf(hash, "blob %d\x00", len(data))
	hash.Write(data)
	if !strings.EqualFold(fmt.Sprintf("%x", hash.Sum(nil)), entry.SHA) {
		return nil, errors.New("GitHub blob does not match the pinned directory")
	}
	return data, nil
}

func contentDigest(files map[string][]byte) string {
	hash := sha256.New()
	for _, name := range digestFiles {
		if data, present := files[name]; present {
			fmt.Fprintf(hash, "%s\n%d\n", name, len(data))
			hash.Write(data)
		} else {
			fmt.Fprintf(hash, "%s\n-\n", name)
		}
	}
	return fmt.Sprintf("sha256:%x", hash.Sum(nil))
}

func sourceIssue(status []byte) (string, error) {
	var meta struct {
		Source struct {
			Type  string
			Repo  string
			Issue int
		}
	}
	decoder := yaml.NewDecoder(bytes.NewReader(status))
	if err := decoder.Decode(&meta); err != nil {
		return "", errors.New("missing or invalid proposal source in .status.yaml")
	}
	if err := decoder.Decode(new(any)); err != io.EOF {
		return "", errors.New("invalid multi-document .status.yaml")
	}
	org, repo, ok := strings.Cut(meta.Source.Repo, "/")
	if meta.Source.Type != "github_issue" || !ok || !strings.EqualFold(org, "mctlhq") || !validService(repo) || meta.Source.Issue <= 0 {
		return "", errors.New("proposal source must identify a GitHub issue in mctlhq")
	}
	return fmt.Sprintf("/repos/mctlhq/%s/issues/%d", repo, meta.Source.Issue), nil
}

type issueEvidence struct {
	Title string `json:"title"`
	Body  string `json:"body"`
}

func (g githubReader) issue(ctx context.Context, status []byte) (*issueEvidence, error) {
	path, err := sourceIssue(status)
	if err != nil {
		return nil, err
	}
	var issue struct {
		Title       *string
		Body        *string
		PullRequest json.RawMessage `json:"pull_request"`
	}
	if err := g.get(ctx, path, &issue); err != nil {
		return nil, fmt.Errorf("read source issue: %w", err)
	}
	if issue.Title == nil || issue.Body == nil || issue.PullRequest != nil {
		return nil, errors.New("GitHub did not return a source issue title and body")
	}
	if len(*issue.Title)+len(*issue.Body) > maxEvidenceBytes {
		return nil, errEvidenceTooLarge
	}
	// Preserve Markdown line breaks in the evidence. Issue text is never printed.
	body := strings.ReplaceAll(*issue.Body, "\r\n", "\n")
	return &issueEvidence{cleanText(*issue.Title), cleanText(body, '\n')}, nil
}
