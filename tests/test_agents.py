import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from channel_engine import agents, post, review


PASS = '{"pass":true,"problems":[]}'
FAIL = '{"pass":false,"problems":[{"time":1.7,"issue":"wrong winner"}]}'


class Agents(unittest.TestCase):
    def test_offline_loss_changes_plan(self):
        decision = {"move": "REPEAT"}
        early, _ = agents.opening(decision, {"HOOK": .1, "EARLY": .4})
        hook, _ = agents.opening(decision, {"HOOK": .5, "EARLY": .1})
        self.assertEqual(early, ["Each block", "is one win"])
        self.assertNotEqual(hook, early)

    def test_planner_validates_and_falls_back(self):
        plan, losses = {"move": "LEAN"}, {"EARLY": .25}
        model = Mock(return_value=('{"lines":["Who","wins?"]}', .01))
        self.assertEqual(agents.opening(plan, losses, model), (["Who", "wins?"], .01))
        self.assertEqual(model.call_args.args[1]["decision"], plan)
        self.assertEqual(model.call_args.args[1]["drops"], losses)
        for lines in ([], "hi", [1, 2], ["", "a"], ["a", "{bad}"], ["a", "x\ny"],
                      ["x " * 11, "a"], ["a", "b" * 25]):
            model.return_value = json.dumps({"lines": lines}), 0
            self.assertEqual(agents.opening(plan, losses, model)[0], ["Count", "the blocks"])

    def test_no_uncertain_pass(self):
        for raw in (None, "", "not JSON", "[]", '{"pass":true}', '{"pass":1,"problems":[]}',
                    '{"pass":true,"problems":[],"note":0}', '{"pass":false,"problems":[]}',
                    FAIL.replace("false", "true"), FAIL.replace("1.7", "7")):
            self.assertFalse(agents.verdict("a", "hash", raw).passed)
        self.assertEqual(agents.verdict("a", "hash", FAIL).problems, ("1.7s: wrong winner",))

    def test_parallel_same_evidence_and_four_pass_gate(self):
        barrier = Barrier(2)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            path = Path(folder) / "video"
            path.write_bytes(b"same")
            with patch.object(agents.frames, "ff", return_value=Mock(stdout=b"jpg")):
                evidence = agents.evidence(path, agents.cues(["Count", "the blocks"]))
            requests = []

            def fake(system, data, images):
                requests.append((system, data, images))
                barrier.wait(timeout=3)
                return PASS, .01

            pair = agents.reviewers(*evidence, fake)
            self.assertEqual(requests[0], requests[1])
            self.assertEqual(len(requests[0][2]), 7)
            self.assertEqual(set(requests[0][1]), {"request", "winners", "captions", "frame_seconds"})
            code = [review.Verdict(k, evidence[0], ()) for k in ("media", "captions")]
            a, b = [v for v, _, _ in pair]
            self.assertTrue(review.approved(path, code + [a, b], agents=True))
            publisher = Mock()
            for extra in ([], [a], [a, a], [a, agents.verdict(b.reviewer, b.sha256, FAIL)],
                          [a, review.Verdict("builder", b.sha256, ())]):
                with self.assertRaises(ValueError):
                    post.post(path, code + extra, lambda: (True, ""), publisher, path, agents=True)
            publisher.publish.assert_not_called()
            path.write_bytes(b"changed")
            new = [review.Verdict(v.reviewer, review.digest(path), ()) for v in code + [a]]
            self.assertFalse(review.approved(path, new + [b], agents=True))

    @patch.object(subprocess, "run")
    def test_isolated_cli_and_timeout(self, run):
        def cli(cmd, **kw):
            self.assertEqual(list(Path(kw["cwd"]).iterdir()), [])
            self.assertGreater(kw["timeout"], 0)
            self.assertTrue({"--safe-mode", "--strict-mcp-config", "--no-session-persistence",
                             "--disable-slash-commands", "--restricted"} <= set(cmd))
            for flag in ("--tools", "--setting-sources"):
                self.assertEqual(cmd[cmd.index(flag)+1], "")
            blocks = json.loads(kw["input"])["message"]["content"]
            self.assertEqual(blocks[1]["source"]["data"], "anBn")
            event = dict(type="result", result=PASS, is_error=False, total_cost_usd=.02,
                         modelUsage={agents.MODEL: {}})
            return Mock(returncode=0, stdout="{}\n"+json.dumps(event))

        run.side_effect = cli
        self.assertEqual(agents.ask("test", {}, [b"jpg"]), (PASS, .02))
        run.side_effect = subprocess.TimeoutExpired("claude", 90)
        self.assertIsNone(agents.ask("test", {})[0])
        run.side_effect = None
        run.return_value = Mock(returncode=0, stdout="{}")
        self.assertIsNone(agents.ask("test", {})[0])

    def test_failed_review_holds_an_otherwise_publishable_day(self):
        from channel_engine.__main__ import day
        from channel_engine import maker

        def fake(system, data, images=()):
            if images:
                return None, 0
            return '{"lines":["One block","per win"]}', 0

        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, patch("builtins.print"):
            root = Path(folder)
            maker.make(root / "previous")
            day(root, "amber", fake)
            out = root / "amber"
            result = json.loads((out / "result.json").read_text())
            self.assertEqual(result["plan"]["opening"], ["One block", "per win"])
            self.assertFalse(result["posted"])
            self.assertFalse((out / "published").exists())
            reviews = json.loads((out / "reviews.json").read_text())
            self.assertEqual([v["passed"] for v in reviews], [True, True, False, False])
            self.assertEqual({v["sha256"] for v in reviews}, {review.digest(out / "final.mp4")})
