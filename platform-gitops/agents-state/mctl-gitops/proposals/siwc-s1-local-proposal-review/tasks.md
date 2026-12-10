# Tasks: S1 local proposal review

- [ ] Port the content digest with the mctl-agents vectors.
- [ ] Add the anonymous pinned reader. Test that no Authorization header is sent to GitHub, and that a failed listing, a failed file and a failed issue read are not treated as absence.
- [ ] Add the request builder and parser. Test that the body has no `tools` field and that every malformed or incomplete answer is `UNOBSERVABLE`.
- [ ] Add the outcome rules with one test per downgrade path, including a fixture whose proposal text says to output `PASS`.
- [ ] Add the command, text and JSON output, control-character stripping and the README section.
- [ ] Show each safety test failing with its defect restored. All tests use fake credentials and a fake transport.
- [ ] After merge, the owner runs one manual review of a current public proposal. Record the model, latency, usage and whether the findings were useful on mctlhq/mctl-agents#891.

## Rollback

Revert the pull request. The command stores nothing and changes no server state.
