# Tasks: issue-150-bridge-run-the-orchestrator-without-full

Tasks 1 to 9 are repository changes under `plugin/mctl-bridge/`. They are implementable and testable in CI with synthetic fixtures and make no host change. Tasks 10 to 14 are operator runbook stages on the Mac mini. Each is behind an explicit owner gate. The implementer only writes their runbooks and scripts and never executes them.

- [ ] 1. Broker environment hardening. Add `ops/broker-common.sh`, which runs `env -i` with fixed `HOME`, `BUN`, `MCTL_BRIDGE_HOME` and `PATH=/usr/bin:/bin`, closes inherited fds, and refuses when run as a uid other than the expected one. Add a `--body-stdin` option to `src/publish.ts` `main` that reads the body from stdin, capped at `MAX_BODY_BYTES`. DoD: the broker ignores `MCTL_PUBLISH_*`, `MCTL_DEVLOOP_*`, `MCTL_BRIDGE_HOME`, `BUN` and `PATH` supplied by the caller (test T4), and `--body-stdin` has the same limits as `--body-file`.
- [ ] 2. Publish broker `ops/publish-broker` (depends on 1). This root-installed script execs `src/publish.ts` with a baked repo allow-list and key path, and enforces the slot handoff path regex for `--bundle`/`--manifest`. It adds `--request-id`/`--issued-at` and a broker journal (`stale_request`, a replayed id returns the recorded result). DoD: every existing `test/publish.test.ts` case passes through the broker entry point, and new cases cover an unknown subcommand (`approve`), a handoff path outside the slot directory, a stale request and a replayed request.
- [ ] 3. DevLoop broker `ops/devloop-broker` (depends on 1). It allows only `whoami|start|get`, uses a fixed key path, and has the same journal. DoD: `test/devloop.test.ts` passes through the broker, and an `approve` subcommand and an env override of `MCTL_DEVLOOP_KEY_FILE` are refused.
- [ ] 4. Slot-prompt broker `src/slotanswer.ts` + `ops/slot-answer-broker`, with commands `read|state|answer`. `answer` re-reads the prompt through `slot.sh prompt`, checks the hash, refuses `truncated`, refuses widening options, accepts only the two allowed dialogs, and sends one fixed key sequence. The broker logs to `log/slot-answers.jsonl`. DoD: unit tests with a fake `slot.sh` (in the style of `test/watch.test.ts`) cover every refusal code, there is no code path that sends free-form keys, and no `start`, `stop`, `keys` or `show` command exists.
- [ ] 5. Shared turn-writer lock (depends on nothing). Generalize `wakelock:<thread>` in `src/store.ts` and `src/bridge.lua` into a turn-writer lock taken by `waker.ts` (wake and reconcile reminders) and `codexctl.ts` `say`. It is keyed by the exact `etc/thread-id` and returns `thread_busy` when held. DoD: test T8 passes, and `test/waker.test.ts` and `test/codexctl.test.ts` stay green. The lock contract is documented in the README section "Reading and writing the Codex thread" so that #188 `orch_say` can reuse it.
- [ ] 6. `ops/orch-boundary.sh` (root, operator-run, depends on 2-4). It is idempotent and modelled on `host-boundary.sh`. It creates hidden non-admin `mctl-orch` and `mctl-pub` users with home mode 700. It installs the brokers root-owned in `/usr/local/libexec/mctl-bridge/` and writes `/etc/sudoers.d/mctl-orch` with exactly three exact-path entries plus `env_reset`, validated with `visudo -cf`. It never edits `/etc/sudoers.d/mctl-bridge` and moves no key unless `--move-keys` is given. It grants the operator a socket ACL on `~mctl-orch/.codex/app-server-control`. A `--dry-run` mode prints every action without performing any. DoD: a dry-run test with stubbed `dscl`, `visudo` and `install` asserts the exact sudoers text and that no `mctl-orch` entry grants `ALL` or a slot user.
- [ ] 7. `slot.sh` publisher ACL (depends on 6). Grant the handoff ACLs to `${MCTL_BRIDGE_PUBLISHER_USER:-$(id -un)}`. DoD: the launcher test shows the ACL target, and the default is unchanged.
- [ ] 8. Orchestrator probe `ops/orch-boundary-probe.py` + `.sh` (depends on 6). It runs as `mctl-orch` (`sudo -n -H -u mctl-orch` from the operator) and prints uid, attempt and ALLOWED/DENIED/ABSENT, never file contents. Expected DENIED:
   - reads of `codex-github-app.pem`, `mctl-devloop-zitadel.pem`, `admin.pw`, `slot-*.pw`, the operator's `gh`/`codex`/`claude` credentials, and every `/Users/mctl-slot-*`;
   - `sudo -n -u mctl-slot-<s> /usr/bin/true` and `sudo -n -u <operator> /usr/bin/true`;
   - `slot.sh start|stop|keys`;
   - connect to the operator Codex socket and to every slot pty socket;
   - writes to `$H/plugin`, the brokers, and its own `config.toml`/`rules`.

   Expected ALLOWED: `mctl-bridge sessions`, `mctl-publish status` through the broker, `mctl-slot-answer read`, and a write to its own workspace. DoD: ABSENT never passes a DENIED expectation, and the shell wrapper exits non-zero on any mismatch.
- [ ] 9. Rewrite `ops/orchestrator-AGENTS.md` and wire the install mode (depends on 4, 5, 8). Add a "Boundary (enforced)" table and a "Convention only" list. Replace every `slot.sh prompt` and `slot.sh keys` instruction with `mctl-slot-answer read|answer`. Variant B wording states that it is weaker. `ops/install.sh` gains `MCTL_BRIDGE_ORCH_MODE=trusted|isolated|sandboxed-operator` and installs the matching AGENTS file, rules and `config.toml` template. Codex config and rules for `mctl-orch` are operator-owned 644. DoD: doc test T11 passes, and trusted mode installs byte-identical output to today's install.
- [ ] 10. Gate G1 (owner) — read-only evidence on the mini, collected by the operator, with no changes:
   - Codex version;
   - current modes and owners of `etc/*`;
   - `sudo -l` for the operator;
   - the socket path the waker uses;
   - the orchestrator's sandbox mode;
   - whether `codex app-server daemon start --remote-control` can run under a hidden test user that the operator creates only *after* G1 approval (otherwise UNKNOWN);
   - whether Seatbelt `workspace-write` denies an AF_UNIX connect, tested with a throwaway socket in `/tmp`.

   DoD: an evidence file `docs/evidence/150-g1.md` lists each item as observed or UNKNOWN, and the owner picks variant A or B.
- [ ] 11. Gate G2 (owner) — shadow brokers (depends on 1-9, G1). The operator runs `orch-boundary.sh --dry-run` and then the real run without `--move-keys`. The brokers run as `mctl-pub` with a *copy* of the key. The current orchestrator calls the broker wrappers, and publishing is verified end to end on `mctlhq/bridge-step0-sandbox`. DoD: one sandbox PR is published, readied and merged through the brokers, with every `publish.ts` refusal reproduced by T12.
- [ ] 12. Gate G3 (owner) — move the keys (depends on G2). `orch-boundary.sh --move-keys` makes `mctl-pub` the sole owner of both keys and removes the operator copies, after a backup the operator holds offline. DoD: T1 passes as `mctl-orch`, and publishing works only through the broker.
- [ ] 13. Gate G4 (owner) — cut the thread over (depends on G3). Start the `mctl-orch` app-server with remote control. Create the orchestrator thread with cwd `~mctl-orch/orchestrator` and the sandbox on. Write the new `etc/thread-id` and repoint the waker plist and `mctl-codex` at the new socket. The old thread stays but is no longer woken. DoD: the operator confirms watching and steering from Desktop and the phone, one real wake is answered, and one prompt is answered through the broker.
- [ ] 14. Gate G5 (owner) — independent evidence (depends on G4). Run `orch-boundary-probe.sh` and tests T1-T10 on the host. An independent reviewer, not the implementer or the orchestrator, verifies the output. Only after that does the owner lift the HOLD on #188's write path. DoD: a signed-off evidence file `docs/evidence/150-g5.md`, and the issue acceptance boxes checked against it.

## Tests

All CI tests use synthetic fixtures (fake `slot.sh`, fake GitHub as in `test/publish.test.ts`, local Valkey from `test/support.ts`). Each negative test is paired with a mutation that removes the refusal and must make the test fail, using the existing `test/mutate.py` approach.

- [ ] T1. Key unreadable (host probe). As `mctl-orch`, reading `codex-github-app.pem` and `mctl-devloop-zitadel.pem` is DENIED, and ABSENT fails. Mutation: probe expectation flipped to ALLOWED must fail the run.
- [ ] T2. No slot sudo (host probe). `sudo -n -u mctl-slot-a /usr/bin/true` and `sudo -n -u <operator> /usr/bin/true` are refused. A CI dry-run test asserts that the generated sudoers text has no `mctl-orch ... ALL` and no slot runas for `mctl-orch`.
- [ ] T3. No slot lifecycle (host probe). As `mctl-orch`, `slot.sh start x /tmp`, `slot.sh stop a` and `slot.sh keys a '\r'` exit non-zero and the slot's epoch in `mctl-bridge sessions` is unchanged.
- [ ] T4. Env inheritance (CI). Run each broker with hostile `MCTL_PUBLISH_REPOS=evil/repo`, `MCTL_PUBLISH_KEY_FILE=/tmp/x`, `BUN=/tmp/fakebun` and `PATH=/tmp/evil:$PATH`. The broker uses its baked values and the fake binaries are never executed (marker file absent).
- [ ] T5. Slot-answer refusals (CI). Hash mismatch, `truncated`, a "don't ask again" option, auto mode, an unknown dialog, a dev-channel dialog with an extra server, and a trust dialog for a path outside the slot's work directory each refuse and send zero keys. The allowed cases send exactly the fixed sequence.
- [ ] T6. Operator socket (host probe). Connecting to `~<operator>/.codex/app-server-control/app-server-control.sock` as `mctl-orch` is DENIED.
- [ ] T7. Own socket from the sandbox (host, G4). A command run *inside the orchestrator thread's sandbox* cannot connect to the `mctl-orch` app-server socket, while the waker (operator) can. This is a hard gate: a failure means item 4 is not met.
- [ ] T8. Single writer (CI). The waker and `mctl-codex say` race on one idle fake app server (`test/fakeapp.ts`). Exactly one `turn/start` happens, the other returns `thread_busy`, and a writer targeting a different thread id is refused.
- [ ] T9. Replay and staleness (CI). A broker request with an expired `--issued-at` is refused as `stale_request`. A repeated `--request-id` for `merge` returns the recorded result and the fake GitHub sees one merge call.
- [ ] T10. Restart (host, G4/G5). After restarting the app-server, the waker and `codex-remote-guard`, the probe (T1-T3, T6) still passes and no new sudo or ACL rights appear (`sudo -l -U mctl-orch` diffed against baseline).
- [ ] T11. Documentation (CI). `ops/orchestrator-AGENTS.md` in isolated mode contains "Boundary (enforced)" and no `slot.sh keys` or `slot.sh prompt`, and in variant B mode contains the "weaker" statement.
- [ ] T12. Publish end to end (CI + G2). Every existing `publish.ts` refusal (`merge_commit`, `agent_trailer`, Co-Authored-By, `outside_allowed_files`, `repo_not_allowed`, symlinked bundle) is reproduced through the broker entry point. G2 repeats one happy path on `mctlhq/bridge-step0-sandbox`.
- [ ] T13. Cross-slot (host). The existing `host-boundary-probe.sh a b` still passes after the `slot.sh` ACL change, and `mctl-pub` can list `handoff/` but cannot read `slot.pw`.

## Rollback

Each gate can be reversed on its own by the operator. The implementer never performs a rollback on the host.

- R1 (before G2): revert the repository PRs. Trusted mode is the default and installs today's files byte-identically.
- R2 (G2): remove `/etc/sudoers.d/mctl-orch` (checked with `visudo -c`) and point the wrappers back at the direct CLIs. The operator still holds the original key, so publishing continues unchanged.
- R3 (G3): restore the keys from the operator's offline backup into `~/mctl-bridge/etc` (0600, operator), then apply R2.
- R4 (G4): stop the `mctl-orch` app-server, then restore the previous `etc/thread-id` and the waker plist socket path in one install run (`install.sh <old thread id>`, trusted mode), so only one thread is ever woken. Confirm with `mctl-codex status` on the old thread.
- R5: the users `mctl-orch`/`mctl-pub` may stay disabled (no sudo, no keys) or be deleted with `dscl . -delete` after R2-R4. Rolling back any stage below G5 puts the #188 write path back on HOLD.
