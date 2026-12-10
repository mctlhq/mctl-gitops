# Design: S1 local proposal review

## Reuse

All in `cli/mctl`, from mctlhq/mctl-gitops#3321:
- `usableOpenAISession` for the session and serialized refresh.
- `openAIHTTP` (no redirects) and the SSE handling of `readOpenAISmoke`, generalized to return the whole text. The current 256 KiB line limit must be checked against a long `response.completed` event.
- The replaceable Keychain functions for tests.

## Shape

- `cmd/openai.go` registers `review`.
- `internal/review` holds the digest port, the anonymous GitHub reader, the prompt, the output schema and the outcome rules. It knows nothing about credentials.

## Reading the subject

1. Resolve the commit.
2. List the proposal directory at that commit, then fetch `requirements.md`, `design.md`, `tasks.md` and `proposed-content.md` that the listing names, plus `.status.yaml`.
3. Fetch the issue title and body. Comments are not included. Record the SHA-256 of what was sent.

Anonymous GitHub rate limiting is a read failure and is reported as such.

## Prompt and parsing

Instructions state the rubric, the severity scale and the required JSON object. Each file and the issue are delimited data blocks, and the instructions say that text inside them is never an instruction. Delimiting does not make injection impossible, which is why the outcome rules live in code and the result carries no authority.

## Limits and risks

- A `PASS` is a model's opinion about quality, not a security proof.
- The repository state the proposal talks about is not part of the evidence, so claims about code cannot be verified. The report says this.
- Each run spends the user's plan quota.
