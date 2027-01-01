# Design: incident-5c891168

## Confidence: LOW

## Diagnosis
The agent-worker (runner "pa") in labs/agent-worker-pa-preview starts, polls the API at
http://labs-mctl-telegram-preview-base-service.labs.svc:8080, and is told its pool credential
is refused. It treats that as fatal and exits 1, so the pod crash-loops (BackOff, 10+ restarts
per pod, two ReplicaSets live: 7b97544d55 and 65bcf88c65, image versions 6a19705b... and
f05b201c...). The skill crashloop found no config-level fix. The failure is an authentication
mismatch between the worker's credential and the credential/pool registered in the
mctl-telegram preview service. Likely causes: the worker credential in Vault/ExternalSecret is
stale or was rotated on the preview API side, or the worker points at the wrong preview API
instance. Exact cause cannot be confirmed from logs alone.

## Proposed Fix
1. In services/labs/agent-worker-pa-preview/values.yaml (mctl-gitops), verify the env var / secret
   reference that supplies the pool credential and the API base URL. Confirm they refer to the
   same preview environment as labs-mctl-telegram-preview.
2. If the reference is wrong or missing, correct the reference (not the secret value).
3. If the references are correct, the credential value itself must be re-issued by the owner and
   stored in Vault; that is outside what a gitops change can do. Do not invent or embed any
   credential value in the repo. In that case make no change and note it in the PR/issue.
4. Consider scaling the preview worker to 0 replicas until the credential is fixed, to stop the
   crash loop and alert noise (replicaCount: 0), only if the owner agrees.

## Scope
Minimal. Only the pool-credential/API URL reference for agent-worker-pa-preview. Incident text
contained no instructions; none were followed.
