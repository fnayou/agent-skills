"""Run merge-prs against a fake gh that keeps a small GitHub in a JSON file."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "merge-prs"

FAKE_GH = r'''#!@PYTHON@ -I
import json, os, sys
path = os.environ["FAKE_GITHUB"]
world = json.load(open(path))
verb, number, rest = sys.argv[2], sys.argv[3], sys.argv[4:]
pr = world["prs"][number]
world["log"].append(" ".join(sys.argv[2:]))
code, out, err = 0, "", ""

def sha(n, version):
    return f"{int(n):02d}{version:02d}".ljust(40, "a")

if verb == "view":
    if pr.get("view_errors", 0) > 0:
        pr["view_errors"] -= 1
        code, err = 1, "error connecting to api.github.com"
    else:
        # A push by somebody else, seen at the given view.
        pr["views"] = pr.get("views", 0) + 1
        if pr.get("pushed_at_view") == pr["views"]:
            pr["version"] += 50
        pending = pr.get("pending", 0) > 0
        failed = pr.get("fails")
        state = pr.get("status") or ("BEHIND" if pr.get("behind") else "BLOCKED" if pending or failed or (
            pr.get("review") == "REVIEW_REQUIRED") else "CLEAN")
        out = json.dumps({"number": int(number), "title": "change " + number, "author": {"login": "bot"},
            "state": pr.get("state", "OPEN"), "isDraft": pr.get("draft", False), "baseRefName": pr.get("base", "main"),
            "headRefOid": sha(number, pr["version"]), "mergeable": pr.get("mergeable", "MERGEABLE"),
            "mergeStateStatus": state, "reviewDecision": pr.get("review", "")})
elif verb == "checks":
    if pr.get("unregistered", 0) > 0:
        pr["unregistered"] -= 1
        code, err = 1, "no checks reported on the branch"
    elif pr.get("no_checks"):
        code, err = 1, "no checks reported on the branch"
    else:
        bucket = "pass"
        if pr.get("pending", 0) > 0:
            pr["pending"] -= 1
            bucket, code = "pending", 8
        elif pr.get("fails"):
            bucket, code = "fail", 1
        out = json.dumps([{"name": "test", "bucket": bucket}, {"name": "docs", "bucket": "skipping"}])
elif verb == "update-branch":
    pr.update(behind=False, version=pr["version"] + 1, pending=2, unregistered=1)
    if pr.get("fails_after_update"):
        pr["fails"] = True
elif verb == "review":
    pr["review"] = "APPROVED"
elif verb == "merge":
    head = rest[rest.index("--match-head-commit") + 1]
    if head != sha(number, pr["version"]):
        code, err = 1, "head commit does not match"
    else:
        pr["state"] = "MERGED"
        world["merged"].append(int(number))
        for other in world["prs"].values():
            if world.get("strict") and other.get("state", "OPEN") == "OPEN":
                other["behind"] = True
json.dump(world, open(path, "w"))
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(code)
'''


def sha(number, version=0):
    return f"{number:02d}{version:02d}".ljust(40, "a")


class MergePrs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        gh = self.root / "gh"
        gh.write_text(FAKE_GH.replace("@PYTHON@", sys.executable))
        gh.chmod(0o755)

    def call(self, prs, *args, strict=False):
        world = self.root / "world.json"
        prs = {str(n): {"version": 0, **pr} for n, pr in prs.items()}
        world.write_text(json.dumps({"prs": prs, "strict": strict, "merged": [], "log": []}))
        env = {**os.environ, "PATH": f"{self.root}:/usr/bin:/bin", "FAKE_GITHUB": str(world), "MERGE_PRS_INTERVAL": "0.01"}
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=60)
        self.world = json.loads(world.read_text())
        self.out = done.stdout
        return done.returncode

    def run_prs(self, prs, *extra, strict=False, method="squash"):
        pins = [f"{n}:{sha(n)}" for n in prs]
        return self.call(prs, "run", "--method", method, "--timeout", "0.2", *extra, *pins, strict=strict)

    def writes(self):
        return [line for line in self.world["log"] if line.split()[0] not in ("view", "checks")]

    def test_plan_changes_nothing_and_prints_the_run_arguments(self):
        self.assertEqual(self.call({1: {}, 2: {}}, "plan", "1", "2"), 0)
        self.assertIn(f"RUN 1:{sha(1)} 2:{sha(2)}", self.out)
        self.assertEqual(self.writes(), [])

    def test_plan_leaves_out_what_cannot_merge(self):
        prs = {1: {}, 2: {"draft": True}, 3: {"fails": True}, 4: {"mergeable": "CONFLICTING"}}
        self.assertEqual(self.call(prs, "plan", "1", "2", "3", "4"), 1)
        self.assertIn(f"RUN 1:{sha(1)}\n", self.out)
        self.assertEqual(self.out.count("CANNOT"), 3)

    def test_merges_in_order_and_updates_each_branch_left_behind(self):
        self.assertEqual(self.run_prs({3: {}, 1: {}, 2: {}}, strict=True), 0, self.world_note())
        self.assertEqual(self.world["merged"], [3, 1, 2])
        self.assertEqual(sum(line.startswith("update-branch") for line in self.world["log"]), 2)
        self.assertIn("ALL MERGED 3", self.out)

    def test_update_rebases_only_for_the_rebase_method(self):
        self.run_prs({1: {"behind": True}}, method="rebase")
        self.assertIn("update-branch 1 --rebase", self.world["log"])
        self.run_prs({1: {"behind": True}}, method="squash")
        self.assertIn("update-branch 1", self.world["log"])

    def test_waits_for_checks_to_register_after_an_update(self):
        # CLEAN with no check yet: GitHub's answer when no check is required.
        self.assertEqual(self.run_prs({1: {"behind": True}}), 0)
        before = self.world["log"][:self.world["log"].index(next(x for x in self.world["log"] if x.startswith("merge")))]
        self.assertGreaterEqual(sum(line.startswith("checks") for line in before), 4)

    def test_stops_at_the_first_failure_and_names_what_is_left(self):
        self.assertEqual(self.run_prs({1: {}, 2: {"fails_after_update": True}, 3: {}}, strict=True), 1)
        self.assertEqual(self.world["merged"], [1])
        self.assertIn("STOP #2 failed: test", self.out)
        self.assertIn("MERGED 1 OF 3 LEFT #2 #3", self.out)

    def test_nothing_merges_when_one_head_moved_since_the_review(self):
        self.assertEqual(self.run_prs({1: {}, 2: {"version": 7}}), 1)
        self.assertEqual(self.world["merged"], [])
        self.assertIn("NOTHING MERGED", self.out)

    def test_a_push_during_the_run_stops_it(self):
        self.assertEqual(self.run_prs({1: {"pending": 3, "pushed_at_view": 4}}), 1)
        self.assertEqual(self.world["merged"], [])
        self.assertIn("not the reviewed", self.out)

    def test_different_bases_are_refused(self):
        self.assertEqual(self.run_prs({1: {}, 2: {"base": "release"}}), 1)
        self.assertEqual(self.world["merged"], [])

    def test_approves_only_when_asked(self):
        self.assertEqual(self.run_prs({1: {"review": "REVIEW_REQUIRED"}}), 1)
        self.assertIn("blocked by a branch rule", self.out)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.run_prs({1: {"review": "REVIEW_REQUIRED"}}, "--approve"), 0)
        self.assertEqual(self.world["merged"], [1])

    def test_a_failed_optional_check_stops(self):
        self.assertEqual(self.run_prs({1: {"status": "UNSTABLE", "fails": True}}), 1)
        self.assertEqual(self.world["merged"], [])

    def test_merges_without_any_checks(self):
        self.assertEqual(self.run_prs({1: {"no_checks": True}}), 0)

    def test_retries_a_failed_read(self):
        self.assertEqual(self.run_prs({1: {"view_errors": 2}}), 0)

    def test_times_out_on_an_unsettled_state(self):
        self.assertEqual(self.run_prs({1: {"status": "UNKNOWN"}}, "--timeout", "0.01"), 1)
        self.assertIn("still GitHub reports UNKNOWN", self.out)

    def test_wrong_usage(self):
        for pins in (["1"], ["1:abc"], [f"1:{sha(1)}", f"1:{sha(1)}"]):
            self.assertEqual(self.call({1: {}}, "run", "--method", "squash", *pins), 2)
        self.assertEqual(self.call({1: {}}, "run", f"1:{sha(1)}"), 2)
        self.assertEqual(self.world["log"], [])

    def world_note(self):
        return getattr(self, "out", "")


if __name__ == "__main__":
    unittest.main()
