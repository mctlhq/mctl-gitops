# Design: nodejs-december-2026-security

## Current state
Node 22 || 24 per `context/architecture.md`; nginx + Docker image deployed via mctl-gitops and ArgoCD (tenant `admins`).

## Proposed solution
Bump the Node base image tag in the Dockerfile to 22.24.0 (or 24.24.0 if the image already uses 24). Add a CI step asserting `node --version` meets the minimum. Deploy via the normal GitOps flow.

## Alternatives
- Wait for the next scheduled image rebuild: leaves High CVEs open.
- Move to Node 26: not in `engines`, larger risk.

## Platform impact
- Migrations: none. Backward compatibility: patch-level, same line.
- Resource impact: neutral; no added memory for `labs`.
- Risks: TLS strictness changes may surface cert issues on outbound calls; mitigate with smoke tests and rollout via ArgoCD.
