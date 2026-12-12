# Bump Vue to 3.5.47 with the Nuxt upgrade

## Context
Vue 3.5.47 was released 3 Dec. Low-risk patch bump; also reconcile version drift between context/current-version.md and package.json (report only; context is read-only for this agent).

## User stories
- AS a platform owner I WANT Bump Vue to 3.5.47 with the Nuxt upgrade SO THAT the public mctl.ai site stays secure and deployable.

## Acceptance criteria (EARS)
- WHEN dependencies are refreshed THE SYSTEM SHALL use vue >= 3.5.47.
- IF package.json versions differ from context docs THEN THE SYSTEM SHALL flag the drift in the PR description.

## Out of scope
- Framework replacement (ADR-0001), changes to vee-validate/yup, and any resource increase in tenant `labs`.
