# Tasks: issue-1151-devloop-approval-queues-the-implementer

Parent design only. This proposal has no implementation task and is not to be
approved or run. Its status stays as the last implementer run left it
(`needs-triage`).

Why: the approve operation flips only a `proposed` proposal, and the operator
restart refuses a DevLoop run whose result records an implement step (design.md,
"Why every slice is a child"). So no slice can run on this proposal.

## How each slice is delivered

- One child issue of #1151 per slice in design.md, "Slices", starting with S1a.
  The child issue states its scope, tests and dependency, and cites this design by
  mctl-gitops commit and content digest, as #1160 does for #1153. This design is
  research input for the child; no approval of it carries over.
- The child's own `tasks.md` holds only that slice: its content from "Slices",
  its notes from "Slice implementation notes" and its tests from "Slice test
  matrix".
- A child with a dependency is opened or approved only after the dependency is
  merged ("Dependencies on sibling work").
- A child PR may close its own child issue. No child PR closes #1151: it uses
  `Refs mctlhq/mctl-agents#1151`, and the operator verifies before merge that
  `closingIssuesReferences` does not list #1151.

Nothing here releases, publishes or deploys.
