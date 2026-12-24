# Proposed content: devloop-approvals-guide

> **Apply to:** `mctl-docs/docs/guides/devloop-approvals.md` (CREATE)
> **Source:** mctl-api@c334d9c, mctl-api@909da92, mctl-api@a037696, mctl-portal@a1967d4
> **version-status:** unverified, see commit SHA

---

---
title: DevLoop approvals
---

# DevLoop approvals

::: warning Version status
Unverified, see commit SHA (mctl-api c334d9c, 909da92, a037696; mctl-portal a1967d4). Confirm the production version before publishing.
:::

A DevLoop that needs a human decision is approved or rejected on the **decide page**. This page explains what the page shows and how links to it behave.

## The decide page

- Requester and expiry are shown in a readable form.
- Sign-in, second factor (MFA) and admin checks apply to every decision.
- For advisory proposal review in **observe mode**, the page shows a fail-closed eligibility explanation. Existing approve and reject paths are unchanged. `<TODO: confirm with author of 909da92 what "observe mode" means to end users and what "fail-closed" blocks>`

## Links that name their content

A decide link can carry only the content digest (`xd`). When you open it:

- The decision is applied to the DevLoop's **newest grant**, and only if that grant approves exactly the content named by the digest.
- Sign-in, second factor and admin checks are unchanged.

`<TODO: confirm with author of c334d9c what the page shows when the digest does not match the newest grant, and the full link format>`

## Approving from the portal

On a proposal's detail page in the portal, **Approve** opens the decide page bound to the content digest shown. The portal does not approve anything itself.

- The link appears only when `mctl.proposals.decideBaseUrl` is set in the portal deployment config. Without it, no link is shown.
- `<TODO: confirm with author of a1967d4 and c35ed02 what users see for an unconfigured list>`

```mermaid
sequenceDiagram
  participant U as Approver
  participant P as Portal proposal page
  participant D as Decide page (mctl-api)
  U->>P: Open proposal, click Approve
  P->>D: Open link bound to shown content digest
  D->>U: Sign-in, second factor, admin checks
  D->>D: Apply only if newest grant approves this exact content
```

---
