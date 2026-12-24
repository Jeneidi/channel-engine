import json
import os
import plistlib
import re
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from channel_engine import decide, edit, frames, learn, maker, post, retention, review, schedule
from channel_engine.__main__ import history
from scripts import measure


class Analysis(unittest.TestCase):
    def test_windows(self):
        keys = list(retention.STAGES.values())

        def stage(values, engagement=0):
            good = dict(zip(keys, values), engaged_rate=engagement)
            bad = dict.fromkeys([*keys, "engaged_rate"], 0.)
            return retention.stage_for([good]*3, [bad]*3)

        for i, name in enumerate(("HOOK", "EARLY", "MID", "PAYOFF")):
            self.assertEqual(stage([0]*i + [.03]*(4-i)), name)
        self.assertEqual(stage([-.2, -.05, -.01, 0]), "UNRESOLVED")
        self.assertEqual(stage([.02]*4, .049), "TOPIC")
        self.assertEqual(stage([.02]*4, .05), "ENGAGEMENT")
        self.assertEqual(stage([.03]*3), "UNKNOWN")
        self.assertEqual(retention.stage_for([{}]*2, [{}]*3), "UNKNOWN")

    def test_own_quarters(self):
        rows = list(history(False))
        for change in (dict(views=1), dict(age_h=71), dict(duration=181)):
            self.assertEqual(retention.quarters(rows + [dict(rows[0], **change)]),
                             (rows[-3:], rows[:3]))
        self.assertEqual(retention.quarters(rows[:5]), ([], []))
        self.assertEqual(retention.stage_for(*retention.quarters(rows[:11])), "UNKNOWN")
        self.assertEqual(retention.drops([dict(rows[0], duration=20)]), {})
        self.assertAlmostEqual(retention.drops(rows)["EARLY"], .24)

    def test_ranks_and_missing_values(self):
        self.assertEqual(retention.ranks([20, 10, 20]), [2.5, 1, 2.5])
        self.assertIsNone(retention.spearman([(1, 1)]*4))
        self.assertAlmostEqual(retention.spearman([(1, 3), (2, 2), (3, 1)]), -1)
        rows = list(history(False))
        result = measure.aggregate([[dict(rows[0], r3s=None), dict(rows[1], r50=None), rows[2]]])
        self.assertEqual(result["videos"], 2)
        self.assertEqual(result["watch_ratio"]["r50"]["n"], 1)
        self.assertIsNone(result["spearman"]["channel_bootstrap_95"])
        # Two internally constant groups. Within a cluster draw only the
        # mixed draws have defined ranks. Resampling individual rows differs.
        groups = [[(1, 1), (1, 2), (1, 3)], [(2, 4), (2, 5), (2, 6)]]
        self.assertEqual(measure.association(groups, 100)["channel_bootstrap_95"], [.8783, .8783])

    def test_decisions(self):
        row = dict(tag="base", move="HISTORY", readings=[(24, 100), (72, 300)])
        base = [row]*5

        def plan(readings, copies=1):
            return decide.decide(base + [dict(row, tag="new", readings=readings)]*copies)

        self.assertEqual(decide.decide([])["move"], "NEW")
        self.assertEqual(plan([(71, 50000)])["latest"], 300)
        self.assertEqual(plan([(72, 19700)])["move"], "REPEAT")
        self.assertEqual(plan([(72, 19699)])["move"], "NEW")
        self.assertEqual(plan([(48, 200)])["move"], "LEAN")
        self.assertEqual(plan([(23, 1000), (49, 1000)])["move"], "NEW")
        self.assertEqual(plan([(24, 199), (25, 500)])["move"], "NEW")
        self.assertEqual(plan([(24, 150)], 2)["move"], "LEAN")
        self.assertEqual(plan([(24, 149)], 2)["move"], "NEW")
        self.assertEqual(plan([(72, 10000)], 2)["leader"], "new")
        self.assertEqual(decide.decide([dict(row, move="NEW")]*10)["move"], "NICHE")
        self.assertEqual(decide.decide([dict(row, readings=[(24, 3), (72, 4)])]*25 + base*4)["median"], 100)

    def test_three_per_side(self):
        a, b = dict(views=4, tag="a"), dict(views=1, tag="b")
        for i, j in [(2, 3), (3, 2)]:
            self.assertEqual(learn.lesson([a]*i + [b]*j + [dict(a, views=None)], "a"), "hypothesis")
        self.assertEqual(learn.lesson([a, b]*3, "a"), "supported")
        self.assertEqual(learn.lesson([a, b]*3, "b"), "no lift")


class Media(unittest.TestCase):
    def test_ties(self):
        states = list(maker.states())
        self.assertEqual(states[1][2][:2], ["Germany", "Brazil"])
        self.assertEqual(states[-1][2][:3], ["Brazil", "Germany", "Argentina"])
        self.assertEqual(sum(states[-1][3].values()), 18)

    def test_motion_contrast_sound_and_padding(self):
        good = dict(motion=.015, contrast=5, db=-30, padding=False)
        self.assertFalse(list(review.problems(good)))
        for bad in [dict(motion=.014), dict(contrast=4.9), dict(db=-30.1),
                    dict(db=None), dict(padding=True)]:
            self.assertTrue(list(review.problems(good | bad)))

        def image(t, b):
            return bytes(360*t) + bytes([80])*360*(640-t-b) + bytes(360*b)

        self.assertTrue(frames.black_padding(image(32, 36)))
        self.assertTrue(frames.black_padding(image(80, 144)))
        self.assertFalse(frames.black_padding(image(31, 31)))
        self.assertFalse(frames.black_padding(image(32, 37)))
        self.assertFalse(frames.black_padding(bytes(360*640)))

    def test_cues(self):
        self.assertIn(r"\pos(540,1530)", edit.captions([(0, 1.2, "One")]))
        self.assertEqual(edit.stamp(59.999), "0:01:00.00")
        for cue in [(.9, 2, "x"), (1, 2.21, "x"), (1, 1.19, "two words"),
                    (1, 2, "{override}"), (1, 2, "")]:
            with self.assertRaises(ValueError):
                edit.captions([(0, 1, "One"), cue])

    def test_safe_ink(self):
        def fails(box, scores):
            return list(review.caption_problems([box], scores))
        self.assertFalse(fails((504, 511), [35, 0]))
        self.assertTrue(fails((504, 512), [99, 99]))
        self.assertTrue(fails((505, 511), [99, 99]))
        self.assertTrue(fails((504, 511), [34, 34]))
        self.assertTrue(fails((504, 511), [None, 99]))
        mask = bytes(720) + bytes([255])*32 + bytes(360*638-32)
        self.assertEqual(review.contrast(mask, mask), 255)
        self.assertEqual(review.contrast(mask, bytes(len(mask))), 0)


class Gates(unittest.TestCase):
    def test_daily(self):
        now = datetime(2024, 2, 2, 6, tzinfo=timezone.utc)

        def gate(h, **kw):
            return post.cadence(now, {}, {"x": now-timedelta(hours=h)}, **kw)[0]
        self.assertTrue(gate(4))
        self.assertFalse(gate(3.99))
        self.assertFalse(gate(24, held=True))
        self.assertFalse(gate(5, daily=2))
        self.assertTrue(gate(6, daily=2))
        # Log beats collector lag. Shared keys count once.
        noon = now + timedelta(hours=10)
        self.assertFalse(post.cadence(noon, {}, {"x": now})[0])
        self.assertTrue(post.cadence(noon, {"x": now}, {"x": now}, daily=2)[0])
        self.assertFalse(post.cadence(noon, {"x": now-timedelta(days=3)}, {"x": now})[0])

    def test_trajectory(self):
        gate = post.trajectory
        self.assertTrue(gate([], None)[0])
        self.assertFalse(gate([], 47)[0])
        self.assertTrue(gate([], 48)[0])
        self.assertTrue(gate([], 2, public=False)[0])
        self.assertFalse(gate([(4, 9)], 4)[0])
        self.assertTrue(gate([(4, 10)], 4)[0])
        self.assertEqual(list(post.rates([(0, 0), (8, 80), (16, 160)])), [10])
        points = [(0, 0), (12, 1200)]
        self.assertFalse(gate(points, 12)[0])
        self.assertTrue(gate(points + [(24, 1380)], 24)[0])
        self.assertFalse(gate(points + [(24, 1381)], 24)[0])
        self.assertFalse(gate(points + [(24, 1212), (36, 1236)], 36)[0])
        self.assertFalse(gate([(0, 0), (12, 12000), (24, 13212)], 24)[0])
        self.assertTrue(gate([(0, 0), (12, 0)], 12)[0])
        self.assertFalse(gate(points, 12, [points]*6)[0])
        self.assertTrue(gate(points, 12, [points]*7)[0])


class Run(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_template_and_resume(self):
        job = plistlib.loads(Path("daily.plist").read_bytes())
        self.assertEqual(job["StartCalendarInterval"], {"Hour": 10, "Minute": 0})
        work = Mock(side_effect=[None, schedule.UsageLimit, None])
        self.assertEqual(schedule.run(self.root, "ab", work), "partial")
        self.assertEqual((self.root / "status").read_text(), "partial\na\n")
        self.assertEqual(schedule.run(self.root, "ab", work), "done")
        self.assertEqual([c.args[0] for c in work.call_args_list], list("abb"))

    def test_expired_checkpoint(self):
        status = self.root / "status"
        status.write_text("partial\na\n")
        old = time.time() - 20*3600
        os.utime(status, (old, old))
        work = Mock()
        schedule.run(self.root, "a", work)
        work.assert_called_once_with("a")

    def test_timeout_lock_and_failure(self):
        run = schedule.run
        self.assertEqual(run(self.root, "a", lambda _: time.sleep(1), cap=.03), "timeout")
        self.assertEqual((self.root / "status").read_text().strip(), "timeout")
        run(self.root, "a", lambda _: self.assertEqual(run(self.root, "b", Mock()), "busy"))
        with self.assertRaises(ValueError):
            run(self.root, "a", Mock(side_effect=ValueError))
        self.assertEqual((self.root / "status").read_text().strip(), "failed")

    def test_loudness_retry(self):
        stats = Mock(stderr=b'{"input_i":-18,"input_lra":9,"input_tp":-2,"input_thresh":-28,"target_offset":0}')
        wide, ok = Mock(stderr=b"LRA: 13.1 LU"), Mock(stderr=b"LRA: 13.0 LU")
        with patch.object(edit, "ff", side_effect=[stats, wide, stats, ok]):
            self.assertIn("m=100,", edit.normalize("input"))
        with patch.object(edit, "ff", side_effect=[stats, wide, stats, wide]):
            with self.assertRaises(ValueError):
                edit.normalize("input")

    def test_encoded_review(self):
        words = [(i, i+1, "One win") for i in range(6)]
        source = maker.make(self.root)
        final = edit.edit(source, words)
        log = frames.ff("-i", final, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-").stderr
        loudness = float(re.findall(rb"I:\s+([-0-9.]+) LUFS", log)[-1])
        self.assertAlmostEqual(loudness, -13, delta=1)
        self.assertTrue(review.media(final).passed)
        self.assertTrue(review.lettering(final, words).passed)
        # The exact same track is absent on the unedited source.
        self.assertFalse(review.lettering(source, words).passed)
        self.assertFalse(review.media(source).passed)

    def test_verified_post(self):
        source = self.root / "export"
        source.write_bytes(b"test")
        both = [review.Verdict(name, review.digest(source), ()) for name in ("media", "captions")]
        receipt = self.root / "receipt"
        fake = post.FakePublisher(self.root / "published")
        self.assertFalse(review.approved(source, both[:1]*2))
        failed = review.Verdict("media", review.digest(source), ("blank",))
        self.assertFalse(review.approved(source, [failed, both[1]]))
        post.post(source, both, lambda: (False, "hold"), fake, receipt)
        self.assertFalse(fake.folder.exists())
        bad = self.root / "bad"
        bad.write_bytes(b"corrupt")
        yes = lambda: (True, "open")
        with self.assertRaises(ValueError):
            post.post(source, both, yes, Mock(publish=lambda _: bad), receipt)
        self.assertFalse(receipt.exists())
        for _ in range(2):
            post.post(source, both, yes, fake, receipt)
        self.assertEqual(len(list(fake.folder.iterdir())), 1)
        self.assertEqual(json.loads(receipt.read_text())["sha256"], review.digest(source))
        source.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            post.post(source, both, yes, fake, receipt)

    def test_only_reviewed_bytes_are_published(self):
        source = self.root / "export"
        source.write_bytes(b"reviewed")
        both = [review.Verdict(name, review.digest(source), ()) for name in ("media", "captions")]
        fake = post.FakePublisher(self.root / "published")

        def swap():
            source.write_bytes(b"swapped")
            return True, "open"
        with self.assertRaises(ValueError):
            post.post(source, both, swap, fake, self.root / "receipt")
        self.assertFalse(fake.folder.exists())
        source.write_bytes(b"reviewed")
        fake.folder.mkdir()
        victim = self.root / "victim"
        victim.write_bytes(b"mine")
        name = review.digest(source)
        (fake.folder / (name + ".part")).symlink_to(victim)
        post.post(source, both, lambda: (True, "open"), fake, self.root / "receipt")
        self.assertEqual(victim.read_bytes(), b"mine")
        self.assertFalse((fake.folder / (name + ".mp4")).is_symlink())
