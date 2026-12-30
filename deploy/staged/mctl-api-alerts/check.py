"""Offline contract checks. Optional argument is a local Kubernetes Job JSON schema."""
from pathlib import Path
import json
import sys
import yaml
from render import render

if len(sys.argv) > 2:
    sys.exit("usage: python3 check.py [job-schema.json]")
if not __debug__:
    sys.exit("run without -O")
digest = "sha256:" + "a" * 64
for bad in ["", "latest", "4.190.1", digest[:-1], digest + "\n", digest.upper()]:
    try:
        render(bad)
    except ValueError:
        continue
    raise AssertionError("invalid input accepted")
job = yaml.safe_load(render(digest))
owner = yaml.safe_load(Path(__file__).with_name("owner.yaml.in").read_text())
assert job["metadata"]["namespace"] == owner["metadata"]["namespace"] == "mctl-api"
assert job["spec"]["suspend"] is True and job["spec"]["backoffLimit"] == 0
pod = job["spec"]["template"]["spec"]
assert pod["automountServiceAccountToken"] is False
assert pod["restartPolicy"] == "Never" and pod["securityContext"]["runAsNonRoot"]
container, = pod["containers"]
assert container["image"] == "ghcr.io/mctlhq/mctl-api@" + digest
assert container["command"] == ["/usr/local/bin/alerts-migrate"]
assert "envFrom" not in container and container["securityContext"]["readOnlyRootFilesystem"]
env, = container["env"]
assert env["name"] == "ALERTS_MIGRATION_URL"
ref = env["valueFrom"]["secretKeyRef"]
assert ref["optional"] is False
assert ref["name"] == owner["spec"]["target"]["name"] == "mctl-api-alerts-owner"
data, = owner["spec"]["data"]
assert ref["key"] == data["secretKey"] == "url"
assert owner["spec"]["secretStoreRef"]["name"] == "vault-backend"
if len(sys.argv) == 2:
    import jsonschema
    jsonschema.validate(job, json.loads(Path(sys.argv[1]).read_text()))
    print("PASS Job schema")
print("PASS digest, suspension, command, isolation and secret binding")
