"""Compare mature Shorts from ONE channel. Ratios can exceed one on replay."""
from statistics import StatisticsError, correlation, median

STAGES = {"HOOK": "r3s", "EARLY": "r10s", "MID": "r50", "PAYOFF": "r_end"}


def quarters(rows):
    mature = [r for r in rows if r["age_h"] >= 72 and 0 < r["duration"] <= 180
              and r.get("views") is not None]
    if not mature:
        return [], []
    # Below 15% of the channel median a video may barely have been distributed.
    floor = .15 * median(r["views"] for r in mature)
    seeded = sorted((r for r in mature if r["views"] >= floor), key=lambda r: r["views"])
    q = len(seeded) // 4
    return (seeded[-q:], seeded[:q]) if len(seeded) >= 6 else ([], [])


def stage_for(win, lose):
    """Find where a positive winner lead grows most, ignoring tiny changes."""
    def gap(key):
        a, b = ([r[key] for r in side if r.get(key) is not None] for side in (win, lose))
        return median(a) - median(b) if a and b else None

    if min(len(win), len(lose)) < 3:
        return "UNKNOWN"
    added, prev = [], 0
    for name, key in STAGES.items():
        g = gap(key)
        if g is None:
            return "UNKNOWN"
        added.append((g - prev, name, g))
        prev = g
    # A shrinking deficit isn't a lead. Three points screen out small swings.
    inc, name, _ = max((v for v in added if v[2] > 0), default=(0, None, 0))
    if inc >= .03:
        return name
    if min(v[2] for v in added) <= -.03:
        return "UNRESOLVED"
    return "ENGAGEMENT" if (gap("engaged_rate") or 0) >= .05 else "TOPIC"


def drops(rows):
    """Descriptive loss, separate from stage_for. Keep the windows chronological."""
    # Use the first recorded second, since replays can put the start above 100%.
    keys = ["r1s", *STAGES.values()]
    full = [r for r in rows if r["duration"] > 20 and all(r.get(k) is not None for k in keys)]
    if not full:
        return {}
    levels = [median(r[k] for r in full) for k in keys]
    return dict(zip(STAGES, (a - b for a, b in zip(levels, levels[1:]))))


def ranks(values):
    ordered = sorted(range(len(values)), key=values.__getitem__)
    result = [0.] * len(values)
    pos = 0
    while pos < len(values):
        end = pos + 1
        while end < len(values) and values[ordered[end]] == values[ordered[pos]]:
            end += 1
        for index in ordered[pos:end]:
            result[index] = (pos + 1 + end) / 2
        pos = end
    return result


def spearman(pairs):
    # Average ranks for ties. Undefined correlations stay missing.
    if len(pairs) >= 3:
        try:
            return correlation(*(ranks(col) for col in zip(*pairs)))
        except StatisticsError:
            return None
