# Design: incident-b4d29ca9

## Confidence: LOW

## Diagnosis
This TargetDown alert is a symptom of the same fault as incident 36706b37-ddef-4006-b86d-6ecf3ddc744e (proposal incident-3ddc744e). The earlier analysis lacked logs and could not tell why the targets were down. Logs now show the agent-worker pods of labs/agent-worker-managed-preview crashlooping: each start ends with "agent api: 401: invalid credentials" and exit code 1, with a restart roughly every 5 minutes. Prometheus therefore sees the targets as down. The scrape port, ServiceMonitor and quota are not implicated by anything observed. The incident's speculation about a link to MctlAgentManagedPoolWorkerDown is not confirmed.

## Proposed Fix
Do not make an independent change. Resolve the worker credential problem described in incident-3ddc744e; once pods stay running the alert clears. If after that the alert still fires while pods are Ready, then check the metrics port and ServiceMonitor in platform-gitops/services/labs/agent-worker-managed-preview/values.yaml.

## Scope
Minimal. No edits beyond what incident-3ddc744e requires.
