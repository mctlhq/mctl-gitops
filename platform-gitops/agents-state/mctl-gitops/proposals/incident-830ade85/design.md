# Design: incident-830ade85

## Confidence: LOW

## Diagnosis
The vmagent scrape pool serviceScrape/monitoring/mctl-telegram-pa-server/0 has zero discovered targets. A VMServiceScrape named mctl-telegram-pa-server exists in the monitoring namespace, but its selector matches no Service or Endpoints. No logs exist for a labs/pa-server workload, which suggests the pa-server component is not deployed (possibly still under development, as mctl-telegram issue 1622 is a PA spike, though that link is a guess). This is a monitoring-configuration alert, not a workload failure. mctl-agent's skill reported LOW confidence with fixable=false. This responder could not read the gitops repo, the VMServiceScrape spec, or cluster state, so the root cause is unverified.

## Proposed Fix
The implementer must verify before changing anything:
1. Find where the VMServiceScrape named mctl-telegram-pa-server is defined in mctl-gitops (the mctl-telegram chart or the monitoring stack values).
2. Check whether a pa-server Service and workload are deployed (tenant labs).
3. Choose one:
   - Component not deployed or retired: remove the VMServiceScrape, or gate it behind the same flag that deploys the component.
   - Selector, namespaceSelector or port name mismatch: correct the VMServiceScrape to match the real Service.
4. If neither applies or the cause cannot be established, make no change and record why in the PR or status notes.

## Scope
Minimal. Only touch the single VMServiceScrape (or its enabling flag) that produces this scrape pool.
