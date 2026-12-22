"""Exercise the actual publication check against a local index without a remote."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest


class DestinationTest(unittest.TestCase):
    def test_source_before_investigation(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        path = root / "platform-gitops/argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml"
        text = path.read_text()
        guard = text.split("# Public investigator only.", 1)[1].split("# End public source check.", 1)[0]
        guard = guard[guard.index("source_repo="):]
        self.assertLess(text.index(guard), text.index("set -- python -m orchestrator.run_issue_investigator"))
        expected = "https://github.com/mctlhq/mctl-api/issues/7"
        with tempfile.TemporaryDirectory() as tmp:
            fake = pathlib.Path(tmp) / "gh"
            fake.write_text('#!/bin/sh\necho "$RESPONSE"\nexit "$RESULT"\n')
            fake.chmod(0o700)
            def allowed(url, response=expected, rc=0):
                env = dict(PATH=tmp + ":" + os.defpath, WORKFLOW_ISSUE_URL=url,
                           GITHUB_TOKEN_FILE=os.devnull, RESPONSE=response, RESULT=str(rc))
                return subprocess.run(["sh", "-ec", guard], env=env, stderr=subprocess.PIPE).returncode == 0

            self.assertTrue(allowed(expected))
            self.assertFalse(allowed(expected, rc=1))
            for result in ("", "null", expected + "1", expected.replace("mctlhq", "other-org")):
                self.assertFalse(allowed(expected, result))
            for url in (expected + "?x", expected + "/7", expected.replace("mctlhq", "other-org"),
                        expected.replace("mctl-api", ".."), expected.replace("mctl-api", "*")):
                self.assertFalse(allowed(url, url))

    def test_investigator_scope(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        path = root / "platform-gitops/argo-workflows/cluster-templates/cwft-mctl-agents-investigate.yaml"
        guard = path.read_text().split("# A single issue must not stage", 1)[1]
        guard = guard[guard.index("source_repo="):].split("git commit -m", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                subprocess.run(["git", *args], cwd=tmp, check=True)

            def allowed(repo, number):
                url = f"https://github.com/mctlhq/{repo}/issues/{number}"
                return subprocess.run(["sh", "-ec", guard], cwd=tmp, env={"WORKFLOW_ISSUE_URL": url},
                                      stderr=subprocess.PIPE).returncode == 0

            git("init", "-q")
            for repo in ("mctl-api", "mctl-agents"):
                target = pathlib.Path(tmp) / f"platform-gitops/agents-state/{repo}/proposals/issue-71-title"
                target.mkdir(parents=True)
                (target / "requirements.md").write_text("fixture")
                git("add", ".")
                self.assertFalse(allowed(repo, 7))
                self.assertFalse(allowed("mctl-gitops", 71))
                self.assertEqual(allowed(repo, 71), repo == "mctl-api")

    def test_commit_guards(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        templates = root / "platform-gitops/argo-workflows/cluster-templates"
        guards = []
        for role in ("approve", "run", "investigate", "implement", "reconcile", "shepherd"):
            text = (templates / f"cwft-mctl-agents-{role}.yaml").read_text()
            before, commit, after = text.partition("          git commit -m ")
            self.assertTrue(commit)
            self.assertIn("git push origin HEAD:main", after)
            guards.append(re.search(r"if ! git diff --cached --quiet --no-renames .*?\n          fi\s*$",
                                    before.split("# Only reviewed public projects")[-1], re.S).group(0))
        self.assertEqual(len(set(guards)), 1)
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                subprocess.run(["git", *args], cwd=tmp, check=True)

            def allowed():
                return subprocess.run(["sh", "-c", guards[0]], cwd=tmp,
                                      stderr=subprocess.PIPE).returncode == 0

            self.assertFalse(allowed())
            git("init", "-q")
            base = pathlib.Path(tmp) / "platform-gitops/agents-state"
            public = base / "mctl-api/proposals/item/design.md"
            other = base / "unknown/proposals/item/file\nname"
            boundary = base / "mctl-api/proposals"
            boundary.parent.mkdir(parents=True)
            boundary.write_text("fixture")
            git("add", ".")
            self.assertFalse(allowed())
            boundary.unlink()
            boundary.symlink_to("other")
            git("add", ".")
            self.assertFalse(allowed())
            boundary.unlink()
            public.parent.mkdir(parents=True)
            other.parent.mkdir(parents=True)
            public.write_text("fixture")
            git("add", ".")
            self.assertTrue(allowed())
            other.write_text("fixture")
            git("add", ".")
            self.assertFalse(allowed())
            git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
            other.rename(public.with_name("another.md"))
            git("add", "-A")
            self.assertFalse(allowed())


if __name__ == "__main__":
    unittest.main()
