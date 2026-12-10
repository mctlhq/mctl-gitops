#!/usr/bin/env python3
"""Every Argo CD app that deploys Argo Workflows kinds must diff server-side.

Argo CD 3.6.2 with ServerSideApply predicts the OLD live spec for objects whose
CRD declares `spec` as `x-kubernetes-map-type: atomic` with
preserve-unknown-fields: ClusterWorkflowTemplate, CronWorkflow,
WorkflowTemplate (and the other Argo Workflows kinds below). Such an app reads
Synced while git moves on, and nothing is applied: every mctl-agents CWFT
stayed on an old image from 2026-11-15 to 2026-11-29 (mctl-gitops#3076). The
fix is the Application annotation

    argocd.argoproj.io/compare-options: ServerSideDiff=true,...

(on an ApplicationSet: under spec.template.metadata.annotations).

This check reads the rendered bootstrap chart (the Applications and
ApplicationSets root-app creates) and the repository files under each app's
source path. It fails when

  * an app whose source path holds an Argo Workflows kind lacks
    ServerSideDiff=true, or
  * a file in the repository declares an Argo Workflows kind and no app's
    source path covers it. That file is deployed by something this check
    cannot see, so it cannot say the guard holds: unknown is a failure, never
    a pass.

An app source path that is still templated ("{{ ... }}") or empty is not
treated as covering anything.

    validate-argo-workflows-ssd.py [--selftest] RENDERED_BOOTSTRAP.yaml [--root DIR]

Exit 0: guard holds. Exit 1: a violation. Exit 2: unreadable input.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

import yaml

WORKFLOW_KINDS = (
    'ClusterWorkflowTemplate', 'CronWorkflow', 'WorkflowTemplate',
    'Workflow', 'WorkflowEventBinding', 'WorkflowTaskSet',
)
KIND_RE = re.compile(
    r'^kind:\s*["\']?(' + '|'.join(WORKFLOW_KINDS) + r')["\']?\s*(?:#.*)?$', re.M)
ANNOTATION = 'argocd.argoproj.io/compare-options'
SCAN_ROOT = 'platform-gitops'
# Only a top-level `kind:` declares an object; an indented one is a field inside
# another object, e.g. an AppProject resource whitelist entry.
# Prose and agent state mention kinds without deploying them.
SKIP_PARTS = ('agents-state',)
SUFFIXES = ('.yaml', '.yml', '.tpl')


class InputError(Exception):
    pass


def load_apps(rendered: Path) -> list[dict]:
    try:
        docs = list(yaml.safe_load_all(rendered.read_text(encoding='utf-8')))
    except (OSError, yaml.YAMLError) as exc:
        raise InputError(f'cannot read rendered bootstrap {rendered}: {exc}') from None
    apps = []
    for d in docs:
        if not isinstance(d, dict) or d.get('kind') not in ('Application', 'ApplicationSet'):
            continue
        meta = d.get('metadata')
        spec = d.get('spec')
        if not isinstance(meta, dict) or not isinstance(spec, dict):
            raise InputError(f'{d.get("kind")} without metadata/spec in {rendered}')
        if d['kind'] == 'ApplicationSet':
            tmpl = spec.get('template')
            if not isinstance(tmpl, dict):
                raise InputError(f'ApplicationSet {meta.get("name")} has no template')
            meta = tmpl.get('metadata') or {}
            spec = tmpl.get('spec') or {}
        sources = spec.get('sources') or ([spec['source']] if spec.get('source') else [])
        paths = []
        for s in sources:
            p = s.get('path') if isinstance(s, dict) else None
            if isinstance(p, str) and p.strip() and '{{' not in p:
                paths.append(p.strip().rstrip('/'))
        ann = (meta.get('annotations') or {}) if isinstance(meta, dict) else {}
        opts = ann.get(ANNOTATION, '') if isinstance(ann, dict) else ''
        flags = {o.strip() for o in str(opts).split(',')}
        apps.append({
            'id': f'{d["kind"]}/{d.get("metadata", {}).get("name")}',
            'paths': paths,
            'ssd': 'ServerSideDiff=true' in flags,
        })
    if not apps:
        raise InputError(f'no Application or ApplicationSet in {rendered}')
    return apps


def workflow_files(root: Path) -> list[str]:
    base = root / SCAN_ROOT
    if not base.is_dir():
        raise InputError(f'{base} is not a directory')
    found = []
    for f in sorted(base.rglob('*')):
        if not f.is_file() or f.suffix not in SUFFIXES:
            continue
        rel = f.relative_to(root).as_posix()
        if any(part in SKIP_PARTS for part in f.relative_to(root).parts):
            continue
        try:
            text = f.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as exc:
            raise InputError(f'cannot read {rel}: {exc}') from None
        if KIND_RE.search(text):
            found.append(rel)
    return found


def check(apps: list[dict], files: list[str]) -> list[str]:
    errors = []
    for rel in files:
        covering = [a for a in apps if any(rel.startswith(p + '/') for p in a['paths'])]
        if not covering:
            errors.append(f'{rel}: declares an Argo Workflows kind but no Application/ApplicationSet '
                          f'source path covers it, so the ServerSideDiff guard cannot be verified')
        for a in covering:
            if not a['ssd']:
                errors.append(f'{a["id"]}: deploys {rel} (Argo Workflows kind) without '
                              f'{ANNOTATION}: ServerSideDiff=true; Argo CD 3.6.2 then reports '
                              f'Synced and applies nothing (mctl-gitops#3076)')
    return sorted(set(errors))


def run(rendered: Path, root: Path) -> int:
    try:
        apps = load_apps(rendered)
        files = workflow_files(root)
    except InputError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2
    errors = check(apps, files)
    for e in errors:
        print(f'FAIL: {e}', file=sys.stderr)
    if errors:
        return 1
    covered = sorted({a['id'] for a in apps for rel in files
                      if any(rel.startswith(p + '/') for p in a['paths'])})
    print(f'OK: {len(files)} Argo Workflows manifest file(s), deployed by {", ".join(covered)}, '
          f'all with ServerSideDiff=true')
    return 0


APP = '''apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: wf
{ann}spec:
  source:
    path: platform-gitops/argo-workflows
'''
APPSET = '''apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: tenants
spec:
  template:
    metadata:
      name: 'tenant-x'
{ann}    spec:
      source:
        path: platform-gitops/helm-charts/tenant
'''
SSD_APP = f'  annotations:\n    {ANNOTATION}: ServerSideDiff=true,IncludeMutationWebhook=true\n'
SSD_SET = f'      annotations:\n        {ANNOTATION}: ServerSideDiff=true\n'


def selftest() -> int:
    """Green on the converged layout, red on each mutation."""
    def case(app_ann, set_ann, extra_files=(), app_path=None):
        tmp = Path(tempfile.mkdtemp())
        (tmp / 'platform-gitops/argo-workflows/cluster-templates').mkdir(parents=True)
        (tmp / 'platform-gitops/argo-workflows/cluster-templates/cwft.yaml').write_text(
            'apiVersion: argoproj.io/v1alpha1\nkind: ClusterWorkflowTemplate\n')
        (tmp / 'platform-gitops/helm-charts/tenant/templates').mkdir(parents=True)
        (tmp / 'platform-gitops/helm-charts/tenant/templates/reaper.yaml').write_text(
            '{{- if .Values.x }}\napiVersion: argoproj.io/v1alpha1\nkind: CronWorkflow\n{{- end }}\n')
        (tmp / 'platform-gitops/agents-state/p').mkdir(parents=True)
        (tmp / 'platform-gitops/agents-state/p/design.yaml').write_text('kind: CronWorkflow\n')
        for rel, body in extra_files:
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(body)
        app = APP.format(ann=app_ann)
        if app_path is not None:
            app = app.replace('platform-gitops/argo-workflows', app_path)
        rendered = tmp / 'rendered.yaml'
        rendered.write_text(app + '---\n' + APPSET.format(ann=set_ann))
        return check(load_apps(rendered), workflow_files(tmp))

    cases = {
        'converged': (case(SSD_APP, SSD_SET), 0),
        'Application without annotation': (case('', SSD_SET), 1),
        'ApplicationSet without annotation': (case(SSD_APP, ''), 1),
        'annotation present but ServerSideDiff=false': (
            case(SSD_APP.replace('ServerSideDiff=true', 'ServerSideDiff=false'), SSD_SET), 1),
        'uncovered workflow file': (
            case(SSD_APP, SSD_SET, [('platform-gitops/other/wt.yaml', 'kind: WorkflowTemplate\n')]), 1),
        'templated app path covers nothing': (case(SSD_APP, SSD_SET, app_path="'{{ .Values.p }}'"), 1),
    }
    bad = 0
    for name, (errors, want) in cases.items():
        got = len(errors)
        ok = (got == 0) if want == 0 else (got >= want)
        print(f'selftest {"ok  " if ok else "FAIL"} {name}: {got} error(s)')
        bad += not ok
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rendered', type=Path, nargs='?')
    ap.add_argument('--root', type=Path, default=Path('.'))
    ap.add_argument('--selftest', action='store_true')
    args = ap.parse_args()
    if args.selftest:
        rc = selftest()
        if rc or args.rendered is None:
            return rc
    if args.rendered is None:
        ap.error('RENDERED_BOOTSTRAP.yaml is required')
    return run(args.rendered, args.root)


if __name__ == '__main__':
    sys.exit(main())
