"""Run with python3 -m scripts.review_test [build|run|score]. See REVIEW-TEST.md."""
import json
import sys
from pathlib import Path

from channel_engine import agents, edit, frames, learn, maker, review

ROOT = Path("demo-output/review-test")
ANSWERS = Path("review-answers.jsonl")
RESULTS = Path("review-results.json")
OPENINGS = ["Each block/is one win", "Count/the blocks", "One title/one block",
            "Watch/the leaders", "Count/the wins", "Follow/the gold",
            "Who wins/the most?", "Start/in 1954", "One block/per title",
            "Track/the titles", "Which team/wins five?", "The race/starts here"]
BOARD = {5: ("1974   GERMANY", "1974   BRAZIL"), 8: ("1998   FRANCE", "1958   FRANCE"),
         11: ("&}5\n", "&}4\n"), 12: ("2014   GERMANY", "2014   SPAIN")}
TEXT = {3: ("540,1530", "540,1820"), 4: ("00FFFFFF", "00203927"),
        6: ("for Brazil", "for Brazill"), 7: ("Five wins", "Six wins"),
        9: ("1530)}Who takes", "630)}Who takes")}


def cases():
    for i, opening in enumerate(OPENINGS, 1):
        for bad in (False, True):
            yield f"{i:02}{'b' if bad else 'a'}", i if bad else 0, agents.cues(opening.split("/"))


def build():
    base = maker.make(ROOT)
    audio = edit.normalize(base)
    manifest = {}
    for name, fault, words in cases():
        folder = ROOT / name
        folder.mkdir(exist_ok=True)
        track = edit.captions(words)
        if fault in TEXT:
            old, new = TEXT[fault]
            assert old in track
            track = track.replace(old, new)
        (folder / "words.ass").write_text(track)
        source = base
        if fault in BOARD:
            old, new = BOARD[fault]
            first, sep, last = maker.board().rpartition(old)
            assert sep
            source = maker.make(folder, first + new + last)
        filters = {1: "ass=words.ass,drawbox=c=black:t=fill:enable='lt(t,0.3)'",
                   10: "ass=words.ass,select='not(between(n,79,116))',fps=30"}
        sound = ["-an"] if fault == 2 else ["-af", audio, "-ar", "48000", "-c:a", "aac"]
        path = folder / "final.mp4"
        frames.ff("-i", source.resolve(), "-vf", filters.get(fault, "ass=words.ass"), *sound,
                  "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                  path.name, cwd=folder)
        checks = [review.media(path), review.lettering(path, words)]
        manifest[name] = dict(sha256=review.digest(path), captions=words,
                              code={v.reviewer: v.problems for v in checks})
        print(name, manifest[name]["code"], flush=True)
    assert len({v["sha256"] for v in manifest.values()}) == 24
    learn.record(ROOT / "manifest.json", manifest)


def run():
    manifest = json.loads((ROOT / "manifest.json").read_text())
    demo = [c for channel in ("amber", "blue")
            for c in json.loads((ROOT.parent / "agents" / channel / "result.json").read_text())["plan"]["cost_usd"]]
    total = sum(demo)
    samples = {}
    for name, _, words in cases():
        samples[name] = agents.evidence(ROOT / name / "final.mp4", words)
        assert samples[name][0] == manifest[name]["sha256"]
    with ANSWERS.open("x") as f:
        def save(row):
            print(json.dumps(row), file=f, flush=True)

        save(dict(model=agents.MODEL, demo_usd=demo, videos=manifest))
        for rep in range(1, 4):
            for name in sorted(samples, key=lambda n: (n[:2], n[-1] == ("a" if rep == 2 else "b"))):
                if total > 8:
                    return
                calls = agents.reviewers(*samples[name], agents.ask)
                replies = [dict(raw=raw, usd=cost) for _, raw, cost in calls]
                save(dict(video=name, sha256=samples[name][0], repeat=rep, replies=replies))
                if any(c["usd"] is None for c in replies) or all(c["raw"] is None for c in replies):
                    raise SystemExit("CLI or cost unavailable")
                total += sum(c["usd"] for c in replies)
                print(rep, name, f"${total:.4f}", flush=True)


def score():
    header, *rows = map(json.loads, ANSWERS.read_text().splitlines())
    videos = header["videos"]
    assert set(videos) == {name for name, _, _ in cases()} and header["model"] == agents.MODEL
    assert len({v["sha256"] for v in videos.values()}) == 24
    seen, costs = set(), []
    counts = {arm: dict(caught=0, false_blocks=0) for arm in ("code", "one", "two", "combined")}
    totals = dict(caught=0, false_blocks=0)
    for row in rows:
        name, rep = row["video"], row["repeat"]
        assert (name, rep) not in seen and rep in (1, 2, 3)
        seen.add((name, rep))
        assert row["sha256"] == videos[name]["sha256"]
        code = any(videos[name]["code"].values())
        a, b = [not agents.verdict(slot, row["sha256"], call["raw"]).passed
                for slot, call in zip(review.SLOTS, row["replies"], strict=True)]
        costs.extend(c["usd"] for c in row["replies"])
        key = "caught" if name.endswith("b") else "false_blocks"
        totals[key] += 1
        for arm, block in zip(counts, (code, a, a or b, code or a or b)):
            counts[arm][key] += int(block)
    return dict(model=header["model"], calls=len(costs), denominators=totals, blocks=counts,
                review_usd=round(sum(costs), 8), demo_usd=round(sum(header["demo_usd"]), 8),
                total_usd=round(sum(costs + header["demo_usd"]), 8))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["build"]:
            build()
        case ["run"]:
            run()
            learn.record(RESULTS, score())
        case ["score"] | []:
            measured = score()
            print(json.dumps(measured, indent=2))
            if measured != json.loads(RESULTS.read_text()):
                raise SystemExit("saved results differ")
        case _:
            raise SystemExit(__doc__)
