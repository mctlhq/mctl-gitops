# Tasks: issue-824-p1-academy-publication-readiness-openai

Research-only work item. The tasks below finish and verify the reviewable
package draft. None of them changes mctl-academy source, production values,
OAuth clients or identities, and none of them uploads, submits or publishes.
The follow-ups F1-F7 in design.md section 9 are separate, owner-approved work
items and are not tasks here.

- [ ] 1. Re-fetch the seven official pages (S1-S7 in design.md) and diff them against the rules recorded in the readiness matrix. — DoD: every matrix row either still holds or is updated, with a new retrieval date. Any new mandatory field is added as a row marked F or NR.
- [ ] 2. Re-probe production read-only and anonymously (depends on 1). The probes are: `mctl_get_service_status(labs, mctl-academy)`; `initialize`, `tools/list` and `resources/list` on `/mcp`; the 401 challenge on `/mcp/me`; the PRM and AS metadata; and `/privacy`, `/support`, `/terms` and `/.well-known/openai-apps-challenge`. — DoD: the "Deployed state checked" list is refreshed with the image tag and digest. Any difference from 0.1.144 is noted. No token, cookie or learner account is used.
- [ ] 3. Assemble the candidate A package draft as a directory outside the repository and outside production (depends on 2). It contains `plugin.json`, `mcp.json`, `.codex-plugin/plugin.json`, `assets/icon.png`, `assets/logo.png` and, optionally, `skills/academy-catalog/SKILL.md`, all from design.md section 3. The icons are copied byte-for-byte from `client/public/icons/icon-512.png`. — DoD:
  - the files parse as JSON or YAML front matter;
  - the icon digest equals `2ab2d49e9ab177f1cde7b060ac62f8316824462f88295b0fd0dccd12ddf123e0`;
  - the five positive and three negative cases from section 5 are expanded into `review.test_cases`;
  - every owner-only value remains literally `OWNER_INPUT`;
  - no secret, token, client id or challenge value is present.
- [ ] 4. Run offline checks against the field limits in S1 and S7 (depends on 3). These cover `name` format and length, `displayName` and `shortDescription` (30 characters or fewer), `developerName` (80 or fewer), `description` (1,024 or fewer), up to three `defaultPrompt` entries (128 or fewer, unique, no @mention), HTTPS URLs without credentials, `./` asset paths, square images between 48 and 4096 px and 5 MiB or smaller, brand color contrast of at least 2:1, the category in the allowed list, and no `apps`, hooks, `test_credentials` or `reviewer_instructions`. — DoD: every check yields PASS or FAIL. Schema validation against `https://agent-plugins.org/schemas/1.0.0/*.schema.json` is attempted, and if no executable validator is available it is reported as NOT_RUN, never PASS.
- [ ] 5. Confirm the existing issue links and check for duplicates (depends on 1). — DoD: for each follow-up F1-F7, either the existing issue that already covers it is named (#634, #683, #708, #714, #817, mctlhq/.github#427) or it is listed as "to file after owner approval". No issue is created.
- [ ] 6. Finalize the recommendation (depends on 2, 4, 5). The expected result is A GO_WITH_AMENDMENTS, B HOLD and C HOLD, with prioritized blockers and owners. — DoD: the recommendation states that readiness does not authorize submission, and lists the manual owner steps (identity verification, role, data residency, domain token, demo video, live test runs, countries, submit, publish) as unexecuted, with unknowns marked.

## Tests

- [ ] T1. Status vocabulary: every readiness-matrix row has exactly one of P, F, NR or NA per candidate, plus an evidence class (prod, op or repo). A grep for rows without a source reference returns nothing.
- [ ] T2. No-fabrication check: the package draft contains no URL that returned something other than 200 in task 2. The only exception is `termsOfServiceURL`, which is explicitly flagged as pending F1. The draft also contains no image that is not byte-identical to a repository asset.
- [ ] T3. Secret scan: a grep of the package draft for `secret`, `token`, `Bearer`, `client_secret`, `-----BEGIN` and `ghp_` returns no values.
- [ ] T4. Naming check: no certification vendor mark appears in `displayName`, `shortDescription`, `defaultPrompt` or the test prompts, consistent with `LEGAL.md`. The independence disclaimer appears in `longDescription`.
- [ ] T5. Annotation consistency: the justifications in design.md section 4 match the live `tools/list` annotations for `/mcp`, and `READ_ONLY` in `server/academy/mcp-result.mjs` for `/mcp/me`.
- [ ] T6. Scope check: the B delta requests no scope beyond `academy:progress.read` and `offline_access`, and uses `client.mode: "cimd"` with no client id or secret.

## Rollback

There is nothing to roll back in production: this work item changes no code,
configuration, OAuth state or identity, and it submits nothing. If the
proposal is rejected, delete the proposal directory and any local package
draft directory. If a draft package was shared, withdraw it; it contains no
secrets, so there is nothing to rotate. The follow-up items carry their own
rollback plans, for example removing the challenge route or turning off the
flags described in `docs/mcp-cimd.md` and `docs/mcp-public-launch.md`.
