# Design: incident-c8cbf36a

## Confidence: LOW

## Diagnosis
ArgoCD app labs-pa-server is Healthy but has stayed OutOfSync for over an hour with an empty revision. The mctl service catalogue does not know a service called labs-pa-server in workspace labs, and no logs exist for it. The most likely causes are that the Application manifest in gitops has no resolvable target revision or source path, that the service was partially onboarded or retired and left an orphan Application, or that a field is mutated at runtime (for example by a controller) and needs ignoreDifferences. The incident text contained no instructions. The cause could not be confirmed from the available data.

## Proposed Fix
Verify first, then apply the smallest change:
1. Locate the Application definition and values for labs-pa-server under platform-gitops/ (services/labs/ and the apps project) in mctl-gitops.
2. If the service directory is missing or the service was retired: remove the orphaned Application definition.
3. If the source path or targetRevision is wrong or empty: correct that single field.
4. If the diff is a runtime-mutated field: add a narrow ignoreDifferences entry for that field only.
If none apply, make no change and report that in the PR description.

## Scope
Minimal. Only touch the single field or entry that causes this OutOfSync state.
