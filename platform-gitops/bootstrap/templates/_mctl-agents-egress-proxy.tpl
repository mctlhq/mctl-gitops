{{- /*
  Directory suffix for the mctl-agents-egress-proxy Application
  (mctl-platform/mctl-agents-egress-proxy.yaml): "" syncs stage A
  (allow-all), "-allowlist" syncs stage B. Chosen by
  .Values.mctlAgentsEgressProxy.allowlist.enabled; see bootstrap/values.yaml
  and docs/runbooks/mctl-agents-egress.md.

  Both directories hold the same objects under the same names; only
  squid.conf and the pod's config-revision annotation differ
  (tests/test_agent_egress_proxy_allowlist.py), so the switch is an in-place
  update that rolls the Deployment.

  Anything but a boolean fails the render, a missing key included: a typo
  such as "ture" must not select allow-all silently.

  It lives in a .tpl file so that the Application template stays plain YAML
  for yamllint and its default render stays byte-identical to the one before
  the flag existed.
*/ -}}
{{- define "mctlAgentsEgressProxy.pathSuffix" -}}
{{- $enabled := dig "allowlist" "enabled" "unset" (.Values.mctlAgentsEgressProxy | default dict) -}}
{{- if not (kindIs "bool" $enabled) -}}
{{- fail (printf "mctlAgentsEgressProxy.allowlist.enabled must be true or false, got %v" $enabled) -}}
{{- end -}}
{{- if $enabled -}}-allowlist{{- end -}}
{{- end -}}
