"""Two synthetic channels. Offline unless --agents is selected. Local publishing only."""
import argparse
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import agents, decide, edit, frames, learn, maker, post, retention, review, schedule

ROOT = Path("demo-output")
NOW = datetime(2024, 1, 2, 15, tzinfo=timezone.utc)  # synthetic clock


def history(repeat):
    for i in range(12):
        views = 1000 + 100*i if not repeat else 9000 + 200*i
        first = 400 if i < 9 else 720
        yield dict(tag="table" if i < 9 else "race", move="HISTORY",
                   duration=36, age_h=72, views=views, readings=[(24, first), (72, views)],
                   r1s=1., r3s=.90, r10s=.55 + .02*i, r50=.46 + .02*i, r_end=.30 + .02*i)


def day(root, name, model=None):
    folder = root / name
    folder.mkdir(exist_ok=True)
    log = {}

    def gate():
        return post.cadence(NOW, {}, log)

    repeat = name == "amber"
    rows = list(history(repeat))
    print(f"\n{name} (synthetic)")
    stage = retention.stage_for(*retention.quarters(rows))
    losses = retention.drops(rows)
    print("2. Winners pull ahead at", stage, "| drops in percentage points:",
          ", ".join(f"{k} {v*100:.0f}" for k, v in losses.items()))
    # The previous upload is a shared local fixture, generated once per day.
    m = frames.inspect(root / "previous" / "board.mp4")
    print(f"3. Previous opening motion {m['motion']:.3f}, brightness {m['brightness']:.2f}, "
          f"{m['cuts_3s']} early cuts, first sound {m['first_sound']:.2f}s, "
          f"mean {m['db']} dBFS, black bars {m['padding']}.")
    plan = decide.decide(rows)
    move = plan["move"]
    action = "Repeat" if move == "REPEAT" else "Explore one change to"
    print(f"4. {action} {plan['leader']}. Day-one median {plan['median']:.0f}, "
          f"latest mature average {plan['latest']:.0f}.")
    allowed, reason = gate()
    if not allowed:
        print("HOLD -", reason)
        learn.record(folder / "result.json", dict(synthetic=True, posted=False, reason=reason))
        return
    lines, cost = agents.opening(plan, losses, model)
    plan.update(opening=lines, drops=losses)
    words = agents.cues(lines)
    print("5. Draw the World Cup race from 18 finals.")
    source = maker.make(folder)
    print("6. Burn timed words and normalize loudness.")
    final = edit.edit(source, words)
    verdicts = [review.media(final), review.lettering(final, words)]
    if model:
        pair = agents.reviewers(*agents.evidence(final, words), model)
        verdicts.extend(v for v, _, _ in pair)
        prices = [cost, *(price for _, _, price in pair)]
        plan["cost_usd"] = prices
        print("CLI list prices (USD)", prices)
    learn.record(folder / "reviews.json", [asdict(v) | {"passed": v.passed} for v in verdicts])
    for v in verdicts:
        print(f"7. {v.reviewer} {'PASS' if v.passed else v.problems} on {v.sha256[:12]}")
    # Simulate a post discovered in the log after production, before publication.
    if not repeat:
        log["recent"] = NOW - timedelta(hours=1)
    sent, reason = False, "review blocked"
    if review.approved(final, verdicts, agents=bool(model)):
        sent, reason = post.post(final, verdicts, gate, post.FakePublisher(folder / "published"),
                                 folder / "receipt.json", agents=bool(model))
    print("8.", "POSTED and verified locally" if sent else "HOLD", "-", reason)
    lesson = learn.lesson(rows, plan["leader"])
    learn.record(folder / "result.json", dict(synthetic=True, posted=sent, reason=reason,
                                              plan=plan, lesson=lesson, views=None))
    print(f"9. Recorded outcome. Historical race lift: {lesson}. No new views assumed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["demo"])
    parser.add_argument("--agents", action="store_true", help="use signed-in Claude Code for planning and review")
    args = parser.parse_args()
    root = ROOT / "agents" if args.agents else ROOT
    print("1. Start a locked local day with synthetic analytics.")

    def work(name):
        if name == "amber":
            maker.make(root / "previous")
        day(root, name, agents.ask if args.agents else None)

    state = schedule.run(root, ["amber", "blue"], work)
    if state != "done":
        raise SystemExit(state)
    print(f"Day complete. See {root}/.")


if __name__ == "__main__":
    main()
