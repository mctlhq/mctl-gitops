# Tasks: incident-d595c2d2

1. [ ] Locate the MctlTelegramSessionBorrowSlowBurn rule in mctl-gitops and read its expression.
2. [ ] Verify whether the borrow error numerator already excludes TTL expirations and per-session failures (flood wait, revoked session). If it does, make no change.
3. [ ] Only if verification shows a clear mismatch, adjust that single expression; otherwise leave files unchanged and note the finding in the PR description.
