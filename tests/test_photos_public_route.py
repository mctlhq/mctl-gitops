#!/usr/bin/env python3
"""The public entry of the Immich pilot: off by default, removable, narrow.

Renders the bootstrap chart both ways and reads the route's manifests. Each
check guards something that fails silently on the cluster: a route that stays
live after it was switched off, or one that stops asking for Cloudflare's
client certificate.
"""
import copy
import pathlib
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOOTSTRAP = ROOT / "platform-gitops/bootstrap"
ROUTE = ROOT / "platform-gitops/infra-components/data/photos-public"
HOST = "Host(`photos.mctl.ai`)"
FINALIZER = "resources-finalizer.argocd.argoproj.io"


def render(*extra):
    out = subprocess.run(
        ["helm", "template", "root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml"), *extra],
        check=True, capture_output=True, text=True,
    ).stdout
    return [d for d in yaml.safe_load_all(out) if d]


def pick(docs, kind, name):
    return [d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name]


def problems(off, on, route):
    found = []
    if pick(off, "Application", "photos-public"):
        found.append("the Application renders while the switch is off")
    apps = pick(on, "Application", "photos-public")
    if len(apps) != 1:
        return found + ["the switch does not render exactly one Application"]
    app = apps[0]
    if FINALIZER not in app["metadata"].get("finalizers", []):
        found.append("no finalizer: switching off would leave the route live")
    if app["spec"]["syncPolicy"]["automated"].get("prune") is not True:
        found.append("prune is off: a removed manifest would stay live")
    if app["spec"]["source"]["path"] != str(ROUTE.relative_to(ROOT)):
        found.append("the Application syncs another path")

    # Checked on the render with the switch OFF: the permission must outlive it.
    allowed = {(k["group"], k["kind"])
               for k in pick(off, "AppProject", "photos")[0]["spec"]["namespaceResourceWhitelist"]}
    for doc in route:
        group = doc["apiVersion"].rpartition("/")[0]
        if (group, doc["kind"]) not in allowed:
            found.append(f"project photos does not permit {doc['kind']} with the switch off")
        if doc["metadata"].get("namespace") != "photos":
            found.append(f"{doc['kind']} {doc['metadata']['name']} is outside namespace photos")

    routes = [d for d in route if d["kind"] == "IngressRoute"]
    if len(routes) != 1:
        return found + ["expected exactly one IngressRoute"]
    spec = routes[0]["spec"]
    if spec.get("tls") != {}:
        found.append("tls is not empty: a named option replaces the client-certificate check")
    if spec.get("entryPoints") != ["websecure"]:
        found.append("the route is not on websecure only")
    middlewares = {d["metadata"]["name"] for d in route if d["kind"] == "Middleware"}
    for rule in spec["routes"]:
        if rule["match"] != HOST and not rule["match"].startswith(HOST + " && "):
            found.append(f"a rule matches another host: {rule['match']}")
        names = [m["name"] for m in rule.get("middlewares", [])]
        if not names or not set(names) <= middlewares:
            found.append("a rule has no rate limit, or names one that does not exist")
    login = [r for r in spec["routes"] if "auth/(login" in r["match"]]
    rest = [r for r in spec["routes"] if r["match"] == HOST]
    if len(login) != 1 or len(rest) != 1 or login[0]["priority"] <= rest[0]["priority"]:
        found.append("the sign-in rule does not win over the general one")
    return found


def main():
    off = render("--set", "photosPublic.enabled=false")
    on = render("--set", "photosPublic.enabled=true")
    route = [d for f in sorted(ROUTE.glob("*.yaml")) for d in yaml.safe_load_all(f.read_text()) if d]

    found = problems(off, on, route)
    if found:
        sys.exit("FAIL\n- " + "\n- ".join(found))

    def ingress(docs):
        return next(d for d in docs if d["kind"] == "IngressRoute")["spec"]

    def drop_kinds(off_, on_, route_):
        spec = pick(off_, "AppProject", "photos")[0]["spec"]
        spec["namespaceResourceWhitelist"] = [
            k for k in spec["namespaceResourceWhitelist"] if k["group"] != "traefik.io"]

    mutations = {
        "finalizer removed": lambda a, b, r: pick(b, "Application", "photos-public")[0]["metadata"].pop("finalizers"),
        "prune off": lambda a, b, r: pick(b, "Application", "photos-public")[0]["spec"]["syncPolicy"]["automated"].update(prune=False),
        "rendered while off": lambda a, b, r: a.extend(pick(b, "Application", "photos-public")),
        "project kinds dropped": drop_kinds,
        "named TLS option": lambda a, b, r: ingress(r).update(tls={"options": {"name": "other"}}),
        "another host": lambda a, b, r: ingress(r)["routes"][1].update(match="HostRegexp(`.*`)"),
        "no rate limit": lambda a, b, r: ingress(r)["routes"][0].pop("middlewares"),
        "priority swapped": lambda a, b, r: ingress(r)["routes"][0].update(priority=1),
    }
    for name, mutate in mutations.items():
        args = copy.deepcopy((off, on, route))
        mutate(*args)
        if not problems(*args):
            sys.exit(f"FAIL: the check does not notice: {name}")

    refused = subprocess.run(
        ["helm", "template", "root", str(BOOTSTRAP), "-f", str(BOOTSTRAP / "values.yaml"),
         "--set", "photosPublic.enabled=true", "--set-json", 'reservedPlatformHosts={"photos.mctl.ai":["labs"]}'],
        capture_output=True, text=True)
    if refused.returncode == 0 or "photosPublic needs photos.mctl.ai" not in refused.stderr:
        sys.exit("FAIL: the switch renders although another namespace owns the host")
    print(f"ok: public entry off by default, {len(mutations)} mutations noticed")


if __name__ == "__main__":
    main()
