"""One channel, oldest first. Each row carries (age in hours, views) readings."""
from collections import defaultdict
from statistics import mean, median


def decide(history):
    current, first, tests, by_tag = [], [], defaultdict(list), defaultdict(list)
    for row in history:
        readings = [(age, v) for age, v in row["readings"] if v is not None]
        if not readings:
            continue
        # First day-one observation, with one day of collection slack. Never
        # substitute lifetime views when this window was missed.
        sample = min(((age, v) for age, v in readings if 24 <= age <= 48), default=None)
        if sample:
            tests[row["tag"]].append(sample[1])
        age, views = max(readings)
        if age >= 72:  # only mature uploads set the baseline and repeat target
            current.append(views)
            by_tag[row["tag"]].append(views)
            if sample:
                first.append(sample[1])

    base = median(first[-20:]) if first else 0
    score = {tag: median(v / base for v in values) for tag, values in tests.items() if base}
    # A single double earns a replication. Repeated wins need only 1.5x.
    proven = [t for t in score if len(tests[t]) >= 2 and score[t] >= 1.5]
    candidates = [t for t in score if len(tests[t]) == 1 and score[t] >= 2]
    leader = max(proven or candidates, key=score.get, default=None)
    latest = mean(current[-2:]) if current else None
    if latest is None:
        move = "NEW"
    elif latest >= 10_000:  # editorial target, distinct from relative format scores
        locked = {t: mean(v[-2:]) for t, v in by_tag.items() if len(v) >= 2 and mean(v[-2:]) >= 10_000}
        leader = max(locked, key=locked.get, default=None)
        move = "REPEAT"
    else:
        # Choose the largest deficit against the target mix, not a random draw.
        mix = ({"LEAN": .7, "NEW": .2, "NICHE": .1} if proven else
               {"LEAN": .5, "NEW": .3, "NICHE": .2} if leader else
               {"NEW": .7, "NICHE": .3})
        recent = [r["move"] for r in history if r["move"] != "HISTORY"][-10:]
        move = max(mix, key=lambda m: (mix[m] - recent.count(m) / (len(recent) or 1), mix[m]))
    return dict(move=move, leader=leader, median=base, latest=latest, scores=score)
