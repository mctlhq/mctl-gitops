# Retarget the 1.58 upgrade to Backstage v1.58.1

## Context
Backstage v1.58.1 was released on 1 Jan 2027. It deprecates `@backstage/plugin-api-docs-module-protoc-gen-doc`, which cannot be installed without a workaround because a dependency is served from a host with an expired certificate. Existing proposals (`backstage-1-58-0-upgrade-plan`, `-v2`) target 1.58.0.

The portal should upgrade to the newest patch and must not break `yarn install` in CI.

## User stories
- AS a portal maintainer I WANT the upgrade pinned to 1.58.1 SO THAT we pick up the latest patch of the 1.58 line.
- AS a platform engineer I WANT CI installs to remain reliable SO THAT deploys through ArgoCD are not blocked.

## Acceptance criteria (EARS)
- WHEN the upgrade is prepared THE SYSTEM SHALL pin all `@backstage/*` packages to the 1.58.1 release manifest.
- IF `@backstage/plugin-api-docs-module-protoc-gen-doc` is present in any workspace THEN THE SYSTEM SHALL remove it or replace it with the alternative from its README.
- WHEN `yarn install --immutable` runs in CI THE SYSTEM SHALL complete without certificate errors.
- WHEN the 1.58.0 pre-flight checks run (reserved `backstage` OAuth client ID, `catalog.location.create` + `catalog.location.delete` pair) THE SYSTEM SHALL pass them.
- WHILE the upgrade is rolled out THE SYSTEM SHALL keep `labs` memory usage unchanged.

## Out of scope
- Backstage major upgrades, new plugins, and the separate CVE proposals.
