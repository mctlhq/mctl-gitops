# mctl — CLI for the mctl.ai platform

Command-line tool for deploying, managing, and deleting services on the mctl.ai platform.
Same operations as the Backstage UI, but from your terminal.

## Prerequisites

- A browser on this machine for `mctl auth login`. The [gh CLI](https://cli.github.com/)
  is only needed for the deprecated `MCTL_AUTH=github` path.
- Go 1.26.9+ (for building from source). The `go` directive in `go.mod` is a
  minimum, not a pin, so a newer toolchain always satisfies it. The floor is
  1.26.9 because it closes the reachable `net/http`, `net/textproto` and
  `crypto/tls` advisories (GO-2026-6603..6617) that the 1.25 line never got a
  fix for (verified with `govulncheck`: 9 reachable under
  `GOTOOLCHAIN=go1.25.13`, clean under go1.26.9). Being "above the floor" is
  not the same as being patched: check a newer minor line with `govulncheck`
  too.

## Install

```bash
cd cli/mctl
make install
```

Or build locally:

```bash
make build
./mctl --help
```

## Signing in

```bash
mctl auth login      # browser sign-in with your MCTL account
mctl auth status     # shows the sign-in and asks the API who you are
mctl auth logout     # revokes the sign-in and removes it from this machine
```

`mctl auth login` signs you in through the mctl API's own OAuth server, the
same one MCP clients use: the CLI registers itself as a public client,
opens the browser, and receives the result on a loopback port
(authorization code with PKCE). The API sends you to auth.mctl.ai and then
issues its own token, which carries the tenant and admin access of your
linked account. If the sign-in ends with no access, link your account once
at `https://api.mctl.ai/identity/link/zitadel`.

The sign-in is stored in `<user config dir>/mctl/api-token.json` (mode 600
on Unix; override with `MCTL_API_TOKEN_FILE`) and refreshed automatically.
It is bound to the API it was issued by: with another `MCTL_API_URL` it is
not sent, and you sign in again.

Which credential a command sends, first match wins:

1. `MCTL_TOKEN`, when set.
2. What `MCTL_AUTH` selects: `zitadel` for a raw ZITADEL token (below), or
   `github` for the GitHub token (`GITHUB_TOKEN`, then `gh auth token`).
   Any other value is an error. `MCTL_AUTH=github` is **deprecated**: it
   prints a one-line warning on stderr and stops working once the API no
   longer accepts GitHub tokens (mctlhq/mctl-api#525).
3. The stored sign-in from `mctl auth login`.

With none of these, the command fails and asks you to run `mctl auth login`.
The GitHub token is never used implicitly: earlier versions fell back to it
when there was no stored sign-in, and that fallback is gone. A stored sign-in
that cannot be read or refreshed is an error as well.

### Raw ZITADEL token

`mctl auth login --zitadel` signs in directly at auth.mctl.ai (the
`mctl-cli` application of project "MCTL API") and `MCTL_AUTH=zitadel` sends
that token. It carries no tenant or admin access in mctl-api
(mctlhq/mctl-api#435, #377), so it is only useful for identity checks; use
plain `mctl auth login` for everything else. The token lives in
`<user config dir>/mctl/zitadel-token.json` (`MCTL_ZITADEL_TOKEN_FILE`);
`MCTL_ZITADEL_ISSUER` and `MCTL_ZITADEL_CLIENT_ID` override the defaults.
`mctl auth logout --zitadel` removes it.

The login requests `urn:zitadel:iam:user:resourceowner`, because mctl-api
refuses a ZITADEL token that does not name its user's organization. A login
made by an older build lacks it, and refreshing keeps the original scopes:
run `mctl auth login --zitadel` again after upgrading.

### Connect token for operator scripts

```bash
mctl auth connect-login --token-file ./connect.token
scripts/archive-collab-project.sh PROJECT_ID --token-file ./connect.token
rm ./connect.token
```

Writes one access token for the Connect endpoint (`https://connect.mctl.ai/mcp`)
to the file, for scripts that take `--token-file`. The token is a credential:
the file is created with mode 0600 in a directory that must already exist, an
existing file or a symlink is refused (`--overwrite` replaces a regular file),
and the token lives only as long as the API's access token lifetime (1 hour by
default, at most 24 hours). It cannot be renewed: no refresh token is stored
and the one the API issues is revoked. Only the file path and the expiry are
printed; the token is never printed and is not taken as an argument. Delete the
file when the script is done. It is separate from the sign-in of `mctl auth
login` and does not touch it.

## Usage

### Deploy a service

```bash
# Web service with ingress
mctl deploy -t my-team -n my-api -r mctlhq/my-api -g v1.0.0 \
  --host my-api.preview.mctl.ai

# Background worker (no --host)
mctl deploy -t my-team -n my-worker -r mctlhq/my-worker -g v1.0.0

# With env vars and secrets
mctl deploy -t my-team -n my-api -r mctlhq/my-api -g v1.0.0 \
  --host my-api.preview.mctl.ai \
  --env LOG_LEVEL=info --env PORT=3000 \
  --secret API_KEY=sk-xxx

# Wait for completion
mctl deploy -t my-team -n my-api -r mctlhq/my-api -g v1.0.0 --wait
```

### Update service config

```bash
mctl config -t my-team -n my-api --env LOG_LEVEL=debug --secret DB_PASS=newpass
```

### Delete a service

```bash
# Interactive confirmation
mctl delete -t my-team -n my-api

# Skip confirmation
mctl delete -t my-team -n my-api -y
```

### Check auth

```bash
mctl auth status
```

## How it works

`mctl` calls the mctl-api REST endpoint to trigger platform operations via Argo Workflows:

| Command | API Operation | Action |
|---------|---------------|--------|
| `mctl deploy` | deploy-service | onboard |
| `mctl config` | deploy-service | update-config |
| `mctl delete` | retire-service | — |
| `mctl status` | (read) | GET /api/v1/status |
| `mctl logs` | (read) | GET /api/v1/logs |

Authentication: see [Signing in](#signing-in).

### Experimental Personal ChatGPT sign-in

On a separate user-controlled Mac, check your plan usage and app limits in
[ChatGPT settings](https://chatgpt.com/settings/usage) before testing. The
one-shot smoke opens the browser for Personal workspace consent, checks the
account's catalog, makes one synthetic request for the selected model, and
attempts to revoke the temporary session. It prints the requested and
provider-reported model and uses no saved OpenAI credential.

```sh
go run . openai smoke --model gpt-6.2-sol
```

A separate manual invocation can test `gpt-6.2-astra`. The smoke sends no
repository content. OpenAI registers the client separately, but eligible
inference can draw on the same ChatGPT plan quota as other apps.

For persistent local sign-in, build with cgo on macOS. The CLI uses its own
macOS Keychain item. These commands operate on that one Personal registration.

```sh
go run . auth openai login
go run . auth openai status
go run . openai models
go run . auth openai logout
```

Run `mctl auth openai logout --forget-client` before connecting a different
Personal registration. This also works after an ordinary logout. It forgets
the registration on this Mac. To remove the app grant in ChatGPT, disconnect
it in ChatGPT settings.

The CLI records each refresh attempt in Keychain before sending the token.
After an interrupted or failed attempt, including a failed replacement write,
the CLI refuses to reuse that token. Restore Keychain access if needed, then
run `mctl auth openai logout` and `mctl auth openai login`.

If remote revocation could not be confirmed, disconnect the registration in
ChatGPT settings. Local SIWC availability does not grant DevLoop enrollment.

### Review a public DevLoop proposal

With a saved Personal ChatGPT session, run:

```sh
mctl openai review <service>/<slug> [--model <slug>] [--ref <40-hex commit>] [--json]
```

The default model is `gpt-6.2-sol`. Without `--ref`, the CLI resolves
`mctlhq/mctl-gitops` main once and reads the proposal at that commit. The CLI
reads GitHub anonymously and sends the public proposal files and the source
issue title and body to OpenAI in one streamed request with storage disabled.
The request can consume ChatGPT plan quota. The evidence limit is 256 KiB.
The request deadline is 300 seconds.

Use `--json` for a machine-readable report. The report includes the pinned
commit, proposal content digest, a hash of the issue text sent, the requested
and reported models, and any usage OpenAI reported. Missing measurements are
`UNMEASURED`. If the source issue cannot be read, the CLI marks
`matches_issue` as `unobserved`. Only `PASS` exits with status zero.

The report is advisory and grants no approval or DevLoop enrollment. It
cannot verify claims about the referenced repository implementation. The
command prints its findings locally and writes no review to GitHub or mctl-api.
