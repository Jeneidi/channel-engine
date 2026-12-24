"""Media and lettering checks plus the publication gate."""
import hashlib
from dataclasses import dataclass
from statistics import fmean, median

from .frames import ff, inspect, raw


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class Verdict:
    reviewer: str
    sha256: str
    problems: tuple

    @property
    def passed(self):
        return not self.problems


SLOTS = ("reviewer-1", "reviewer-2")


def approved(path, verdicts, *, agents=False):
    expected = digest(path)
    required = {"media", "captions"}
    if agents:
        required.update(SLOTS)
    return (len(verdicts) == len(required) and {v.reviewer for v in verdicts} == required
            and all(v.passed and v.sha256 == expected for v in verdicts))


def problems(m):
    # The race family's motion floor screens frozen starts. Contrast catches
    # blanks even when later frames move. Mono mean catches quiet or absent audio.
    if m["motion"] is None or m["motion"] < .015:
        yield "frozen opening"
    if m["contrast"] is None or m["contrast"] < 5:
        yield "blank frame zero"
    if m["db"] is None or m["db"] < -30:
        yield "quiet or missing audio"
    if m["padding"]:
        yield "black padding"


def media(path):
    sha = digest(path)
    return Verdict("media", sha, tuple(problems(inspect(path))))


def contrast(mask, frame):
    """Difference between decoded letter interiors and nearby background."""
    if len(frame) != 360 * 640 or len(mask) != len(frame):
        raise ValueError("incomplete caption sample")
    ink = [i for i, v in enumerate(mask) if v > 145]
    if len(ink) < 30:
        return None
    left = max(0, min(i % 360 for i in ink) - 3)
    right = min(360, max(i % 360 for i in ink) + 4)
    dark = [frame[i] for y in range(ink[0] // 360, ink[-1] // 360 + 1)
            for i in range(y*360 + left, y*360 + right) if mask[i] < 32]
    if dark:
        return round(fmean(frame[i] for i in ink) - fmean(dark), 1)


def caption_problems(boxes, scores):
    if not boxes or median(b + 1 - t for t, b in boxes) < 8:
        yield "missing or tiny lettering"
    if any(b >= 512 for t, b in boxes):
        yield "caption in bottom fifth"
    measured = [v for v in scores if v is not None]
    # Human inspection handles unverifiable samples in production. Fail closed here.
    if len(measured) < 2 or max(measured) < 35:
        yield "caption contrast unverified or too low"


def lettering(path, words):
    sha = digest(path)
    # Render the same track alone at 10 fps. Inspect ink, not declared font size.
    data = ff("-f", "lavfi", "-i", f"color=black:s=360x640:r=10:d={words[-1][1]}",
              "-vf", "ass=words.ass,format=gray", "-f", "rawvideo", "-",
              cwd=path.parent).stdout
    n = 360*640
    masks = [data[i:i+n] for i in range(0, len(data), n)]
    boxes = []
    for mask in masks:
        rows = [y for y in range(640) if max(mask[y*360:(y+1)*360]) > 80]
        if rows:
            boxes.append((rows[0], rows[-1]))
    times = [(a+b)/2 for a, b, _ in words]
    # ponytail: reuse the 360p masks. Demo cue centers lie on the 10 Hz grid.
    probes = sorted({times[j * len(times)//6] for j in (1, 3, 5)})
    scores = [contrast(masks[int(t*10)], raw(path, t)) for t in probes]
    return Verdict("captions", sha, tuple(caption_problems(boxes, scores)))
