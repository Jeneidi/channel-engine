"""A post is an observation. Never count a retry as another experiment."""
import json
from statistics import median


def lesson(history, tag):
    sides = [[], []]
    for item in history:
        if item.get("views") is not None:
            sides[item["tag"] == tag].append(item["views"])
    if min(map(len, sides)) < 3:
        return "hypothesis"
    other, chosen = map(median, sides)
    return "supported" if chosen > other else "no lift"


def record(path, result):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(result, indent=2) + "\n")
    tmp.replace(path)
