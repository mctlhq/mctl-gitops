# List reserved tenant names (photos)

version-status: unverified, see commit SHA

## Context
mctl-api commit 1e87279 ("fix(tenants): reserve the photos namespace name") adds `photos` to `reservedTenantNames` in `internal/operations/reserved_tenant.go`. It mirrors a platform namespace `photos` added in mctl-gitops#3509 and the denylist in `wft-create-tenant.yaml`. Before the fix mctl-api accepted the name and the refusal came later from the workflow; now it is a validation error up front.

The source file defines a full set of reserved names, prefixes and suffixes. Users who hit the error need to know the rules. The inbox says `docs/guides/tenants.md` is not known to list them (verify).

## User stories
- AS a tenant owner I WANT to know which tenant names are reserved SO THAT I pick a valid name the first time.
- AS a platform admin I WANT to know there is no admin bypass SO THAT I do not try to work around the check.

## Acceptance criteria (EARS)
- WHEN a reader opens the Tenant Management guide THE SYSTEM SHALL show the reserved exact names, prefixes and suffixes.
- THE SYSTEM SHALL state that `photos` is reserved.
- THE SYSTEM SHALL explain by example that look-alikes are matched by prefix/suffix (`kube-system-team`, `my-system` reserved; `team-kube`, `systems` not).
- THE SYSTEM SHALL state that there is no admin bypass and that `reprovision=true` does not skip the check.
- THE SYSTEM SHALL state that names colliding with platform Argo CD Application names are also refused, without listing the internal snapshot. <TODO: confirm with author of 1e87279 whether to publish that list>
- WHILE the list may change THE SYSTEM SHALL tell the reader the authoritative check is the create-tenant workflow and that the list may grow.

## Out of scope
- Documenting the internal sync procedure between mctl-api and mctl-gitops.
- The photos app itself (platform-internal).
