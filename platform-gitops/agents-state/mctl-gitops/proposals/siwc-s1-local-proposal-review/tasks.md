# Tasks: S1 local proposal review

- [x] Port the content digest with the mctl-agents vectors.
- [x] Add the anonymous pinned reader. Test that no Authorization header is sent to GitHub, and that a failed listing, a failed file and a failed issue read are not treated as absence.
- [x] Add the request builder and parser. Test that the body has no `tools` field and that every malformed or incomplete answer is `UNOBSERVABLE`.
- [x] Add the outcome rules with one test per downgrade path, including a fixture whose proposal text says to output `PASS`.
- [x] Add the command, text and JSON output, control-character stripping and the README section.
- [x] Show each safety test failing with its defect restored. All tests use fake credentials and a fake transport.
- [x] After merge, the owner runs one manual review of a current public proposal. Record the model, latency, usage and whether the findings were useful on mctlhq/mctl-agents#891.

Implementation and automated verification are recorded in [PR #3340](https://github.com/mctlhq/mctl-gitops/pull/3340).
The [manual run in #891](https://github.com/mctlhq/mctl-agents/issues/891#issuecomment-7497413226)
records the model, wall time, token usage and usefulness of the findings.

## Rollback

Revert the pull request. The command stores nothing and changes no server state.
