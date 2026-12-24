"""Read one saved analysis per channel. Only fixed aggregate fields leave memory."""
import json
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import median, quantiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from channel_engine.retention import STAGES, drops, quarters, spearman, stage_for


def association(groups, draws=2000):
    def pooled(sample):
        return spearman([pair for group in sample for pair in group])

    rng = random.Random(42)
    rho = pooled(groups)
    interval = None
    if rho is not None and len(groups) >= 2:
        # Keep whole channels together and recompute pooled ranks on each draw.
        samples = [pooled(rng.choices(groups, k=len(groups))) for _ in range(draws)]
        valid = [r for r in samples if r is not None]
        if len(valid) >= 2:
            q = quantiles(valid, n=40, method="inclusive")
            interval = [round(q[i], 4) for i in (0, -1)]
    return {"pairs": sum(map(len, groups)), "channels": len(groups),
            "rho": round(rho, 4) if rho is not None else None,
            "channel_bootstrap_95": interval}


def aggregate(channels):
    measured, groups = [], []
    count = 0
    loss, gaps = Counter(), Counter()
    for rows in channels:
        curves = [r for r in rows if r.get("r3s") is not None]
        count += bool(curves)
        measured.extend(curves)
        pairs = [(r["r3s"], r["views"]) for r in curves if r.get("views") is not None]
        if pairs:
            groups.append(pairs)
        change = drops(rows)
        if change and max(change.values()) > 0:
            loss[max(change, key=change.get)] += 1
        # Split on views before examining retention, as in the daily analysis.
        stage = stage_for(*quarters(rows))
        if stage in STAGES:
            gaps[stage] += 1
    if not measured:
        raise ValueError("No measured retention")
    ratios = {}
    for key in ("r3s", "r50", "r_end"):
        values = [r[key] for r in measured if r.get(key) is not None]
        ratios[key] = {"n": len(values), "median": round(median(values), 5) if values else None}
    return {"videos": len(measured), "channels": count,
            "watch_ratio": ratios, "largest_loss_channels": loss,
            "winner_gap_channels": gaps, "spearman": association(groups)}


if __name__ == "__main__":
    paths = sorted(set(Path(p).resolve() for p in sys.argv[1:]))
    if not paths:
        sys.exit("Supply one JSON analysis per channel")
    data = aggregate([json.loads(path.read_text())["mature"] for path in paths])
    (ROOT / "results.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
